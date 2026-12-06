# -*- coding: utf-8 -*-
"""test_cave_zone_alpha.py · 甲路径（Alpha）：缺解绑 → 整笔拒写新绑。

题面契约（cheesecave-09 温区双挂）：
1. 同一架 cave_rack 改温区，必须在同一事务内写“新温区绑”并落“旧温区解绑审计”；
2. 夹具先复现“新绑在而旧解绑空”的半写挂红状态（旧绑仍 active、audit_log 无 zone_unbind）；
3. 甲路径面对缺解绑必须整笔拒写新绑：新绑不得正式、改温正式计数零增；
4. 拒因携带稳定缺解绑码 ZONE_UNBIND_AUDIT_MISSING；审计联查（跨表双写联查）而非只靠唯一键；
5. 列表 / 详情 / 队列 / HTTP 写口必须同码拒写。

纪律：本文件先于 services/zone_svc.py 实现编写，首次运行必须红；见红后才准改温区写口。
"""
from __future__ import annotations

import json
import sys
from types import SimpleNamespace
from pathlib import Path

import pytest

BACKEND = Path(__file__).resolve().parents[1] / "backend"
if str(BACKEND) not in sys.path:  # 允许直接 `pytest tests/test_cave_zone_alpha.py`
    sys.path.insert(0, str(BACKEND))

CODE_MISSING = "ZONE_UNBIND_AUDIT_MISSING"
CODE_DOUBLE = "ZONE_DOUBLE_BIND"
CODE_SAME = "ZONE_SAME_ZONE"
CODE_RACE = "ZONE_CHANGE_RACE_CONFLICT"


# --------------------------------------------------------------------------- fixtures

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

    from services import zone_svc, racks_svc, flips_svc, cave_gate
    zone_svc.bootstrap()

    token = auth.login("dispatcher", "cheesecave")
    return SimpleNamespace(
        tmp=tmp_path, db=db, auth=auth, token=token,
        zone_svc=zone_svc, racks_svc=racks_svc, flips_svc=flips_svc, cave_gate=cave_gate,
    )


# --------------------------------------------------------------------------- helpers

def make_rack(z, rack_no: str, status: str = "正式") -> dict:
    return z.racks_svc.create_item({
        "rack_no": rack_no,
        "brine_no": f"BRIN-{rack_no}",
        "shelf": f"SHELF-{rack_no}",
        "status": status,
        "note": "zone-alpha-fixture",
    }, "tester")


def http_call(z, method: str, path: str, body: dict | None = None, token: str | None = None):
    from http_core import handle
    headers = {"X-Cheesecave-Token": token if token is not None else z.token}
    st, raw, _ct, _sc, _dc, _redir = handle(method, path, body or {}, {}, headers)
    return st, json.loads(raw.decode("utf-8"))


def active_bindings(z, rack_no: str) -> list[dict]:
    conn = z.db.connect()
    try:
        rows = conn.execute(
            "SELECT * FROM rack_zone_binding WHERE rack_no=? AND status='active' "
            "ORDER BY id", (rack_no,),
        ).fetchall()
        return [dict(r) for r in rows]
    finally:
        conn.close()


def archived_bindings(z, rack_no: str) -> list[dict]:
    conn = z.db.connect()
    try:
        rows = conn.execute(
            "SELECT * FROM rack_zone_binding WHERE rack_no=? AND status='archived' "
            "ORDER BY id", (rack_no,),
        ).fetchall()
        return [dict(r) for r in rows]
    finally:
        conn.close()


def unbind_audits(z, rack_no: str) -> list[dict]:
    conn = z.db.connect()
    try:
        rows = conn.execute(
            "SELECT id, detail, created_at FROM audit_log WHERE action='zone_unbind' ORDER BY id"
        ).fetchall()
    finally:
        conn.close()
    out = []
    for r in rows:
        detail = json.loads(r["detail"] or "{}")
        if detail.get("rack_no") == rack_no:
            detail["audit_id"] = r["id"]
            detail["created_at"] = r["created_at"]
            out.append(detail)
    return out


def legacy_half_write_fixture(z, rack_no: str, new_zone: str = "ZONE-B",
                              binding_no: str | None = None) -> None:
    """复现题面故障夹具：旧温区只写了新绑，旧解绑审计空、旧绑未解。

    新 schema 的部分唯一索引是修复后的兜底；复现历史半写状态时先摘索引，
    模拟旧写口/半写事务遗留的账实撕裂。
    """
    ts = z.db.now_iso()
    conn = z.db.connect()
    try:
        conn.execute("DROP INDEX IF EXISTS uq_rzb_one_active_formal")
        conn.execute(
            "INSERT INTO rack_zone_binding("
            "binding_no, rack_no, zone_code, bind_kind, status, valid_from, valid_to, "
            "source_ref, actor, note, created_at, updated_at) "
            "VALUES (?,?,?,'formal','active',?,NULL,'LEGACY-HALF','tester',"
            "'legacy half-write: new binding only, old unbind audit missing',?,?)",
            (binding_no or f"BIND-HALF-{rack_no}-{new_zone}", rack_no, new_zone, ts, ts, ts),
        )
        conn.commit()
    finally:
        conn.close()


# --------------------------------------------------------------------------- tests

def test_alpha_happy_swap_writes_new_bind_and_old_unbind_in_one_txn(zenv):
    z = zenv
    rack_no = "RACK-ALPHA-OK"
    make_rack(z, rack_no)
    z.zone_svc.initial_bind({"rack_no": rack_no, "zone_code": "ZONE-A"}, "dispatcher")

    res = z.zone_svc.change_zone_alpha(
        {"rack_no": rack_no, "zone_code": "ZONE-B", "note": "alpha 同事务改温"}, "dispatcher")

    assert res["ok"] is True
    assert res["path"] == "alpha"
    assert res["old_zone_code"] == "ZONE-A"
    assert res["new_zone_code"] == "ZONE-B"
    assert bool(res["unbind_audit_id"])
    assert res["old_binding"]["binding_no"]

    act = active_bindings(z, rack_no)
    assert [(r["zone_code"], r["status"]) for r in act] == [("ZONE-B", "active")]
    arch = archived_bindings(z, rack_no)
    assert [(r["zone_code"], r["status"]) for r in arch] == [("ZONE-A", "archived")]

    audits = unbind_audits(z, rack_no)
    assert len(audits) == 1
    assert audits[0]["old_zone_code"] == "ZONE-A"
    assert audits[0]["new_zone_code"] == "ZONE-B"
    assert audits[0]["change_no"] == res["change_no"]
    assert audits[0]["binding_no"] == res["old_binding"]["binding_no"]

    assert z.zone_svc.count_formal_changes(rack_no) == 1
    report = z.zone_svc.rack_report(rack_no)
    assert report["health"] == "ok"
    assert report["code"] is None
    assert report["zone_codes"] == ["ZONE-B"]

    # 再改一次 B -> C：链完整，不双绑
    res2 = z.zone_svc.change_zone_alpha({"rack_no": rack_no, "zone_code": "ZONE-C"}, "dispatcher")
    assert res2["new_zone_code"] == "ZONE-C"
    assert z.zone_svc.count_formal_changes(rack_no) == 2
    assert len(unbind_audits(z, rack_no)) == 2
    assert [r["zone_code"] for r in active_bindings(z, rack_no)] == ["ZONE-C"]
    assert {r["zone_code"] for r in archived_bindings(z, rack_no)} == {"ZONE-A", "ZONE-B"}
    assert z.zone_svc.rack_report(rack_no)["health"] == "ok"


def test_alpha_half_write_fixture_is_red_and_alpha_rejects_with_missing_code(zenv):
    z = zenv
    rack_no = "RACK-ALPHA-HALF"
    make_rack(z, rack_no)
    z.zone_svc.initial_bind({"rack_no": rack_no, "zone_code": "ZONE-A"}, "dispatcher")

    # —— 先复现挂红：新绑在、旧解绑空、双挂 ——
    legacy_half_write_fixture(z, rack_no, "ZONE-B")
    act = active_bindings(z, rack_no)
    assert len(act) == 2
    assert {r["zone_code"] for r in act} == {"ZONE-A", "ZONE-B"}
    assert unbind_audits(z, rack_no) == []

    # —— 审计联查（跨表）必须检出缺解绑码，而不是靠唯一键 ——
    report = z.zone_svc.joint_audit_report(rack_no)
    entry = report["racks"][0]
    assert entry["health"] == "broken"
    assert CODE_MISSING in entry["codes"]
    assert CODE_DOUBLE in entry["codes"]
    assert entry["code"] == CODE_MISSING
    assert any(m["zone_code"] == "ZONE-A" and m["binding_no"] for m in entry["missing_unbind"])

    # —— 甲路径写口：整笔拒写新绑，改温正式零增 ——
    before = z.zone_svc.count_formal_changes(rack_no)
    with pytest.raises(z.zone_svc.ZoneRejected) as ei:
        z.zone_svc.change_zone_alpha({"rack_no": rack_no, "zone_code": "ZONE-C"}, "dispatcher")
    assert ei.value.code == CODE_MISSING
    assert CODE_MISSING in str(ei.value)
    assert z.zone_svc.count_formal_changes(rack_no) == before

    act_after = active_bindings(z, rack_no)
    assert {r["zone_code"] for r in act_after} == {"ZONE-A", "ZONE-B"}  # C 不得混入
    assert not any(r["zone_code"] == "ZONE-C" for r in act_after)

    # 拒因必须落 zone_reject 账册（详情可读）
    conn = z.db.connect()
    try:
        rej = conn.execute(
            "SELECT * FROM zone_reject WHERE rack_no=? ORDER BY id DESC", (rack_no,)
        ).fetchall()
    finally:
        conn.close()
    assert rej, "缺解绑拒因未写入 zone_reject"
    assert rej[0]["code"] == CODE_MISSING

    # —— HTTP 写口同码 ——
    st, body = http_call(z, "POST", "/api/racks/zone-change",
                         {"rack_no": rack_no, "zone_code": "ZONE-C"})
    assert st == 400
    assert body["code"] == CODE_MISSING
    assert body["reject_code"] == CODE_MISSING

    # —— 列表同码、双挂不得显示为绿 ——
    st, body = http_call(z, "GET", "/api/racks")
    assert st == 200
    row = next(i for i in body["items"] if i["rack_no"] == rack_no)
    assert row["zone_state"] == "broken"
    assert row["zone_code"] == CODE_MISSING
    assert row["zone_green"] is False

    # —— 详情同码且带拒因 ——
    st, body = http_call(z, "GET", f"/api/racks/zone-view?rack_no={rack_no}")
    assert st == 200
    assert body["report"]["code"] == CODE_MISSING
    assert any(r["code"] == CODE_MISSING for r in body["rejections"])

    # —— 队列（triage 与审计附页）同码 ——
    st, body = http_call(z, "GET", "/api/gate/triage")
    assert st == 200
    hit = [i for i in body["items"] if i.get("ref") == rack_no and i.get("code") == CODE_MISSING]
    assert hit, f"队列未给出同码拒写项: {body}"

    st, body = http_call(z, "GET", "/api/gate/zone-audit")
    assert st == 200
    assert any(e["rack_no"] == rack_no and e["code"] == CODE_MISSING for e in body["racks"])


def test_alpha_unbind_audit_failure_rolls_back_new_bind(zenv, monkeypatch):
    z = zenv
    rack_no = "RACK-ALPHA-ATOM"
    make_rack(z, rack_no)
    z.zone_svc.initial_bind({"rack_no": rack_no, "zone_code": "ZONE-A"}, "dispatcher")

    def boom(_conn, **_kw):
        raise RuntimeError("simulated unbind audit sink failure")

    monkeypatch.setattr(z.zone_svc, "_insert_unbind_audit", boom)

    with pytest.raises(z.zone_svc.ZoneRejected) as ei:
        z.zone_svc.change_zone_alpha({"rack_no": rack_no, "zone_code": "ZONE-B"}, "dispatcher")
    assert ei.value.code == CODE_MISSING

    # 同事务回滚：旧绑仍 active，新绑不存在，正式计数零增，无解绑行
    assert [(r["zone_code"], r["status"]) for r in active_bindings(z, rack_no)] == [("ZONE-A", "active")]
    assert archived_bindings(z, rack_no) == []
    assert z.zone_svc.count_formal_changes(rack_no) == 0
    assert unbind_audits(z, rack_no) == []


def test_alpha_http_happy_path_and_observer_write_forbidden(zenv):
    z = zenv
    rack_no = "RACK-ALPHA-HTTP"
    make_rack(z, rack_no)
    z.zone_svc.initial_bind({"rack_no": rack_no, "zone_code": "ZONE-A"}, "dispatcher")

    st, body = http_call(z, "POST", "/api/racks/zone-change",
                         {"rack_no": rack_no, "zone_code": "ZONE-B"})
    assert st == 200, body
    assert body["ok"] is True
    assert body["code"] is None or "code" not in body
    assert body["new_zone_code"] == "ZONE-B"

    observer = z.auth.login("observer", "cheesecave")
    st, body = http_call(z, "POST", "/api/racks/zone-change",
                         {"rack_no": rack_no, "zone_code": "ZONE-C"}, token=observer)
    assert st == 403
    # 只读账号不得造成任何改温
    assert z.zone_svc.count_formal_changes(rack_no) == 1


def test_alpha_unknown_zone_and_same_zone_are_rejected(zenv):
    z = zenv
    rack_no = "RACK-ALPHA-EDGE"
    make_rack(z, rack_no)
    z.zone_svc.initial_bind({"rack_no": rack_no, "zone_code": "ZONE-A"}, "dispatcher")

    with pytest.raises(z.zone_svc.ZoneRejected) as ei:
        z.zone_svc.change_zone_alpha({"rack_no": rack_no, "zone_code": "ZONE-X"}, "dispatcher")
    assert ei.value.code == "ZONE_ZONE_UNKNOWN"

    with pytest.raises(z.zone_svc.ZoneRejected) as ei2:
        z.zone_svc.change_zone_alpha({"rack_no": rack_no, "zone_code": "ZONE-A"}, "dispatcher")
    assert ei2.value.code == CODE_SAME
    assert z.zone_svc.count_formal_changes(rack_no) == 0
