# -*- coding: utf-8 -*-
"""test_cave_zone_race.py · 争用路径（Race）：双会话同架双改温不得双绑/账实撕裂。

题面契约：
- 两个会话/线程对同一架 cave_rack 并发发起改温（含 HTTP 双请求）；
- 旧实现无行级序列化、无同事务双写，会“双成功 + 双挂 + 解绑审计空”，账实撕裂；
- 修复后以 BEGIN IMMEDIATE 写锁 + 同事务新绑/解绑审计 + 部分唯一索引兜底 +
  审计联查保证：同一时刻只有一条正式 active 绑定，每次已归档旧绑都有匹配解绑审计，
  正式改温计数与成功应用次数一致；同目标重复请求至多一笔正式变更。

另附 scripts/zone_concurrency.py 作为对运行中服务的温区并发双请求脚本。
"""
from __future__ import annotations

import json
import sys
import threading
from types import SimpleNamespace
from pathlib import Path

import pytest

BACKEND = Path(__file__).resolve().parents[1] / "backend"
if str(BACKEND) not in sys.path:
    sys.path.insert(0, str(BACKEND))

CODE_MISSING = "ZONE_UNBIND_AUDIT_MISSING"
CODE_DOUBLE = "ZONE_DOUBLE_BIND"
CODE_SAME = "ZONE_SAME_ZONE"
CODE_RACE = "ZONE_CHANGE_RACE_CONFLICT"
REJECT_CODES = {CODE_MISSING, CODE_DOUBLE, CODE_SAME, CODE_RACE}


@pytest.fixture()
def zenv(tmp_path, monkeypatch):
    data_dir = tmp_path / "data"
    data_dir.mkdir(parents=True, exist_ok=True)
    monkeypatch.setenv("CHEESECAVE_DATA", str(data_dir))
    monkeypatch.setenv("LAB_FRONTEND", str(Path(__file__).resolve().parents[1] / "frontend"))

    import db
    monkeypatch.setattr(db, "DATA", data_dir)
    monkeypatch.setattr(db, "DB_PATH", data_dir / "cheesecave.sqlite3")
    db.ensure_db()

    import auth
    auth.ensure_users()

    from services import zone_svc, racks_svc
    zone_svc.bootstrap()
    token = auth.login("dispatcher", "cheesecave")
    return SimpleNamespace(tmp=tmp_path, db=db, auth=auth, token=token,
                          zone_svc=zone_svc, racks_svc=racks_svc)


def make_rack(z, rack_no: str) -> None:
    z.racks_svc.create_item({
        "rack_no": rack_no, "brine_no": f"BRIN-{rack_no}",
        "shelf": f"SHELF-{rack_no}", "status": "正式", "note": "zone-race-fixture",
    }, "tester")
    z.zone_svc.initial_bind({"rack_no": rack_no, "zone_code": "ZONE-A"}, "tester")


def snapshot_state(z, rack_no: str) -> dict:
    conn = z.db.connect()
    try:
        act = [dict(r) for r in conn.execute(
            "SELECT zone_code, binding_no, status FROM rack_zone_binding "
            "WHERE rack_no=? AND status='active' ORDER BY id", (rack_no,)).fetchall()]
        arch = [dict(r) for r in conn.execute(
            "SELECT zone_code, binding_no, status FROM rack_zone_binding "
            "WHERE rack_no=? AND status='archived' ORDER BY id", (rack_no,)).fetchall()]
        audits = [json.loads(r["detail"] or "{}") for r in conn.execute(
            "SELECT detail FROM audit_log WHERE action='zone_unbind'").fetchall()]
    finally:
        conn.close()
    audits = [a for a in audits if a.get("rack_no") == rack_no]
    return {
        "active": act,
        "archived": arch,
        "unbind_audits": audits,
        "formal_changes": z.zone_svc.count_formal_changes(rack_no),
        "report": z.zone_svc.rack_report(rack_no),
    }


def assert_chain_consistent(state: dict) -> None:
    """账实一致：单 active；每个 archived 旧绑都有 binding_no 匹配的解绑审计。"""
    assert len(state["active"]) == 1, f"双挂未消除: {state['active']}"
    audit_bindings = {a.get("binding_no") for a in state["unbind_audits"]}
    for b in state["archived"]:
        assert b["binding_no"] in audit_bindings, f"旧绑 {b['binding_no']} 无解绑审计"
    assert len(state["unbind_audits"]) == len(state["archived"])
    assert state["report"]["health"] == "ok", state["report"]


def run_two_threads(targets, call):
    barrier = threading.Barrier(2)
    outcomes: list[tuple] = []
    lock = threading.Lock()

    def worker(target):
        barrier.wait(timeout=15)
        try:
            res = call(target)
            with lock:
                outcomes.append(("ok", res))
        except z_zone_rejected() as e:  # type: ignore[misc]
            with lock:
                outcomes.append(("reject", getattr(e, "code", None)))
        except Exception as e:  # noqa: BLE001 - 争用测试要把异常原样暴露
            with lock:
                outcomes.append(("error", f"{type(e).__name__}: {e}"))

    threads = [threading.Thread(target=worker, args=(t,)) for t in targets]
    for t in threads:
        t.start()
    for t in threads:
        t.join(timeout=30)
    assert all(not t.is_alive() for t in threads), "并发线程超时未结束"
    return outcomes


def z_zone_rejected():
    # 延迟取类，避免模块导入顺序问题
    from services import zone_svc
    return zone_svc.ZoneRejected


def test_race_same_rack_same_target_two_sessions_only_one_formal(zenv):
    z = zenv
    rack_no = "RACK-RACE-SAME"
    make_rack(z, rack_no)

    def call(target):
        return z.zone_svc.change_zone_alpha(
            {"rack_no": rack_no, "zone_code": target}, "race-session")

    outcomes = run_two_threads(("ZONE-B", "ZONE-B"), call)

    assert len(outcomes) == 2, outcomes
    oks = [o for o in outcomes if o[0] == "ok"]
    rejects = [o for o in outcomes if o[0] == "reject"]
    errors = [o for o in outcomes if o[0] == "error"]
    assert not errors, errors
    assert len(oks) == 1, f"同目标双改温不应双成功: {outcomes}"
    assert len(rejects) == 1
    assert rejects[0][1] in REJECT_CODES, outcomes

    state = snapshot_state(z, rack_no)
    assert [b["zone_code"] for b in state["active"]] == ["ZONE-B"]
    assert [b["zone_code"] for b in state["archived"]] == ["ZONE-A"]
    assert state["formal_changes"] == 1
    assert_chain_consistent(state)


def test_race_same_rack_different_targets_serialized_chain_not_torn(zenv):
    z = zenv
    rack_no = "RACK-RACE-DIFF"
    make_rack(z, rack_no)

    def call(target):
        return z.zone_svc.change_zone_alpha(
            {"rack_no": rack_no, "zone_code": target}, "race-session")

    outcomes = run_two_threads(("ZONE-B", "ZONE-C"), call)
    errors = [o for o in outcomes if o[0] == "error"]
    assert not errors, outcomes
    # 不同目标在写锁下串行化：两笔都可成功，但账实链必须完整
    assert len([o for o in outcomes if o[0] == "ok"]) == 2, outcomes

    state = snapshot_state(z, rack_no)
    active_zones = [b["zone_code"] for b in state["active"]]
    archived_zones = {b["zone_code"] for b in state["archived"]}
    # 不同目标在写锁下串行化：两笔都成功，但 Barrier 同时释放后谁先拿到写锁
    # 由调度决定，因此合法链有两种顺序：A→B→C（终态 C，归档 {A,B}）或
    # A→C→B（终态 B，归档 {A,C}）。测试只钉链式不变量，不钉线程先后。
    assert len(active_zones) == 1
    assert active_zones[0] in ("ZONE-B", "ZONE-C")
    assert archived_zones in ({"ZONE-A", "ZONE-B"}, {"ZONE-A", "ZONE-C"})
    assert state["formal_changes"] == 2
    assert_chain_consistent(state)
    codes = {(a["old_zone_code"], a["new_zone_code"]) for a in state["unbind_audits"]}
    valid_paths = [
        {("ZONE-A", "ZONE-B"), ("ZONE-B", "ZONE-C")},  # B 先 C 后，终态 C
        {("ZONE-A", "ZONE-C"), ("ZONE-C", "ZONE-B")},  # C 先 B 后，终态 B
    ]
    assert codes in valid_paths, f"迁移边未构成完整链: {codes}"
    terminal_new = active_zones[0]
    assert any(pair[1] == terminal_new and pair in codes for pair in codes)
    # 无论串行顺序如何，每段迁移都有解绑审计且无重复绑定
    assert len({a["change_no"] for a in state["unbind_audits"]}) == 2


def test_race_http_double_request_same_rack_one_200_one_code_reject(zenv):
    z = zenv
    rack_no = "RACK-RACE-HTTP"
    make_rack(z, rack_no)

    from http_core import handle
    barrier = threading.Barrier(2)
    results: list[tuple[int, str | None, bool]] = []
    rlock = threading.Lock()

    def http_worker():
        barrier.wait(timeout=15)
        st, raw, _ct, _sc, _dc, _redir = handle(
            "POST", "/api/racks/zone-change",
            {"rack_no": rack_no, "zone_code": "ZONE-B"},
            {}, {"X-Cheesecave-Token": z.token},
        )
        body = json.loads(raw.decode("utf-8"))
        with rlock:
            results.append((st, body.get("code"), bool(body.get("ok"))))

    threads = [threading.Thread(target=http_worker) for _ in range(2)]
    for t in threads:
        t.start()
    for t in threads:
        t.join(timeout=30)
    assert len(results) == 2, results
    statuses = sorted(r[0] for r in results)
    assert statuses == [200, 400], results
    success = [r for r in results if r[0] == 200]
    rejected = [r for r in results if r[0] == 400]
    assert len(success) == 1 and success[0][2] is True
    assert rejected[0][1] in REJECT_CODES, results

    state = snapshot_state(z, rack_no)
    assert [b["zone_code"] for b in state["active"]] == ["ZONE-B"]
    assert state["formal_changes"] == 1
    assert_chain_consistent(state)


def test_race_concurrent_beta_promote_single_voucher_once(zenv):
    """同一凭证并发升正：只能一笔升正成功，不得产生双正式绑。"""
    z = zenv
    rack_no = "RACK-RACE-VOUCHER"
    make_rack(z, rack_no)
    intent = z.zone_svc.create_zone_intent({"rack_no": rack_no, "zone_code": "ZONE-B"}, "dispatcher")
    vno = intent["voucher"]["voucher_no"]

    def call(_target):
        return z.zone_svc.promote_voucher(vno, "race-session")

    outcomes = run_two_threads((vno, vno), call)
    errors = [o for o in outcomes if o[0] == "error"]
    assert not errors, outcomes
    oks = [o for o in outcomes if o[0] == "ok"]
    rejects = [o for o in outcomes if o[0] == "reject"]
    assert len(oks) == 1, outcomes
    assert len(rejects) == 1
    assert rejects[0][1] == "ZONE_VOUCHER_PROMOTED"

    state = snapshot_state(z, rack_no)
    assert [b["zone_code"] for b in state["active"]] == ["ZONE-B"]
    assert state["formal_changes"] == 1
    assert_chain_consistent(state)
    assert z.zone_svc.get_voucher(vno)["status"] == "已升正"
