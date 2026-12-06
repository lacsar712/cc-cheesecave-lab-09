# -*- coding: utf-8 -*-
"""test_cave_zone_beta.py · 乙路径（Beta）：意图入审计账册 + 独立凭证，正式零增，升正后读新温集。

题面契约：
- 乙路径改温意图写入 audit_log 审计账册，并物化独立凭证 zone_change_voucher；
- 凭证待升正期间正式绑定/正式改温计数零增；
- 升正（promote）同事务完成：新绑正式、旧温绑进只读归档、落旧区解绑审计；
- 升正后翻面巡检（flips_svc）改读新温集合，双挂/缺解绑不得被刷成“可巡绿”；
- 禁止只靠唯一键而无审计联查：半修“只加新绑不写解绑”（唯一键已满足、审计缺行）时，
  乙路径的假绿门闩必须仍然红。
"""
from __future__ import annotations

import json
import sys
from types import SimpleNamespace
from pathlib import Path

import pytest

BACKEND = Path(__file__).resolve().parents[1] / "backend"
if str(BACKEND) not in sys.path:
    sys.path.insert(0, str(BACKEND))

CODE_MISSING = "ZONE_UNBIND_AUDIT_MISSING"
CODE_DOUBLE = "ZONE_DOUBLE_BIND"
CODE_PENDING = "ZONE_VOUCHER_PENDING"
CODE_PROMOTED = "ZONE_VOUCHER_PROMOTED"
GREEN_STATUSES = {"可巡", "巡绿", "合格", "正常", "已巡", "正式"}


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


def make_rack(z, rack_no: str) -> dict:
    return z.racks_svc.create_item({
        "rack_no": rack_no,
        "brine_no": f"BRIN-{rack_no}",
        "shelf": f"SHELF-{rack_no}",
        "status": "正式",
        "note": "zone-beta-fixture",
    }, "tester")


def http_call(z, method: str, path: str, body: dict | None = None, token: str | None = None):
    from http_core import handle
    headers = {"X-Cheesecave-Token": token if token is not None else z.token}
    st, raw, _ct, _sc, _dc, _redir = handle(method, path, body or {}, {}, headers)
    return st, json.loads(raw.decode("utf-8"))


def active_zones(z, rack_no: str) -> list[str]:
    conn = z.db.connect()
    try:
        rows = conn.execute(
            "SELECT zone_code FROM rack_zone_binding WHERE rack_no=? AND status='active' "
            "AND bind_kind='formal' ORDER BY id", (rack_no,),
        ).fetchall()
        return [r["zone_code"] for r in rows]
    finally:
        conn.close()


def archived_zones(z, rack_no: str) -> list[dict]:
    conn = z.db.connect()
    try:
        rows = conn.execute(
            "SELECT binding_no, zone_code, status FROM rack_zone_binding "
            "WHERE rack_no=? AND status='archived' ORDER BY id", (rack_no,),
        ).fetchall()
        return [dict(r) for r in rows]
    finally:
        conn.close()


def unbind_audits(z, rack_no: str) -> list[dict]:
    conn = z.db.connect()
    try:
        rows = conn.execute(
            "SELECT detail FROM audit_log WHERE action='zone_unbind' ORDER BY id").fetchall()
    finally:
        conn.close()
    out = []
    for r in rows:
        d = json.loads(r["detail"] or "{}")
        if d.get("rack_no") == rack_no:
            out.append(d)
    return out


def double_hang_fixture(z, rack_no: str, new_zone: str = "ZONE-B") -> None:
    """双挂夹具：新绑写入、旧绑仍 active、无解绑审计（题面乙红复现）。"""
    ts = z.db.now_iso()
    conn = z.db.connect()
    try:
        conn.execute("DROP INDEX IF EXISTS uq_rzb_one_active_formal")
        conn.execute(
            "INSERT INTO rack_zone_binding("
            "binding_no, rack_no, zone_code, bind_kind, status, valid_from, valid_to, "
            "source_ref, actor, note, created_at, updated_at) "
            "VALUES (?,?,?,'formal','active',?,NULL,'LEGACY-DOUBLE','tester',"
            "'beta false-green fixture: double hung zones',?,?)",
            (f"BIND-DOUBLE-{rack_no}", rack_no, new_zone, ts, ts, ts),
        )
        conn.commit()
    finally:
        conn.close()


def half_fix_no_unbind(z, rack_no: str, new_zone: str = "ZONE-B") -> None:
    """半修夹具：旧绑归档 + 新绑 active（唯一键满足、仅一条 active），但不写解绑审计。"""
    ts = z.db.now_iso()
    conn = z.db.connect()
    try:
        old = conn.execute(
            "SELECT id FROM rack_zone_binding WHERE rack_no=? AND status='active' "
            "AND bind_kind='formal' ORDER BY id LIMIT 1", (rack_no,),
        ).fetchone()
        assert old is not None
        conn.execute(
            "UPDATE rack_zone_binding SET status='archived', valid_to=?, updated_at=? WHERE id=?",
            (ts, ts, old["id"]),
        )
        conn.execute(
            "INSERT INTO rack_zone_binding("
            "binding_no, rack_no, zone_code, bind_kind, status, valid_from, valid_to, "
            "source_ref, actor, note, created_at, updated_at) "
            "VALUES (?,?,?,'formal','active',?,NULL,'HALF-FIX-NO-UNBIND','tester',"
            "'half fix: new bind added, unbind audit skipped',?,?)",
            (f"BIND-HALFFIX-{rack_no}", rack_no, new_zone, ts, ts, ts),
        )
        conn.commit()
    finally:
        conn.close()


# --------------------------------------------------------------------------- tests

def test_beta_intent_writes_audit_ledger_and_voucher_with_zero_formal(zenv):
    z = zenv
    rack_no = "RACK-BETA-INTENT"
    make_rack(z, rack_no)
    z.zone_svc.initial_bind({"rack_no": rack_no, "zone_code": "ZONE-A"}, "dispatcher")

    res = z.zone_svc.create_zone_intent(
        {"rack_no": rack_no, "zone_code": "ZONE-B", "note": "乙路径改温意图"}, "dispatcher")

    assert res["ok"] is True
    assert res["path"] == "beta"
    voucher = res["voucher"]
    assert voucher["voucher_no"].startswith("VCH-")
    assert voucher["status"] == "待升正"
    assert voucher["rack_no"] == rack_no
    assert voucher["old_zone_code"] == "ZONE-A"
    assert voucher["new_zone_code"] == "ZONE-B"

    # 审计账册落意图行
    conn = z.db.connect()
    try:
        arows = conn.execute(
            "SELECT * FROM audit_log WHERE action='zone_change_intent' "
            "ORDER BY id DESC LIMIT 1").fetchall()
    finally:
        conn.close()
    assert arows, "改温意图未写入审计账册"
    intent_detail = json.loads(arows[0]["detail"])
    assert intent_detail["voucher_no"] == voucher["voucher_no"]
    assert intent_detail["rack_no"] == rack_no
    assert intent_detail["new_zone_code"] == "ZONE-B"

    # 正式零增：绑定集合不变，无正式改温账
    assert active_zones(z, rack_no) == ["ZONE-A"]
    assert z.zone_svc.count_formal_changes(rack_no) == 0
    assert [v["voucher_no"] for v in z.zone_svc.list_vouchers("待升正")] == [voucher["voucher_no"]]

    # HTTP 意图口
    st, body = http_call(z, "POST", "/api/racks/zone-intent",
                         {"rack_no": rack_no, "zone_code": "ZONE-C"})
    assert st == 200, body
    assert body["voucher"]["status"] == "待升正"
    assert z.zone_svc.count_formal_changes(rack_no) == 0


def test_beta_promote_swaps_formal_and_flips_reads_new_zone_archive_old(zenv):
    z = zenv
    rack_no = "RACK-BETA-PROMOTE"
    make_rack(z, rack_no)
    z.zone_svc.initial_bind({"rack_no": rack_no, "zone_code": "ZONE-A"}, "dispatcher")

    intent = z.zone_svc.create_zone_intent(
        {"rack_no": rack_no, "zone_code": "ZONE-B"}, "dispatcher")
    vno = intent["voucher"]["voucher_no"]

    prom = z.zone_svc.promote_voucher(vno, "dispatcher")
    assert prom["ok"] is True
    assert prom["change_no"]
    voucher = z.zone_svc.get_voucher(vno)
    assert voucher["status"] == "已升正"
    assert voucher["promoted_at"]
    assert voucher["promotion_change_no"] == prom["change_no"]

    # 升正后：新温绑正式，旧温绑只读归档，解绑审计齐
    assert active_zones(z, rack_no) == ["ZONE-B"]
    arch = archived_zones(z, rack_no)
    assert any(a["zone_code"] == "ZONE-A" and a["status"] == "archived" for a in arch)
    audits = unbind_audits(z, rack_no)
    assert len(audits) == 1
    assert audits[0]["old_zone_code"] == "ZONE-A"
    assert audits[0]["new_zone_code"] == "ZONE-B"
    assert audits[0]["voucher_no"] == vno
    assert audits[0]["change_no"] == prom["change_no"]

    conn = z.db.connect()
    try:
        zc = conn.execute(
            "SELECT * FROM zone_change WHERE rack_no=? AND state='formal' ORDER BY id",
            (rack_no,)).fetchall()
    finally:
        conn.close()
    assert len(zc) == 1
    assert zc[0]["path"] == "beta" and zc[0]["voucher_no"] == vno

    # 翻面巡检改读新温集合 → 可巡绿
    readiness = z.flips_svc.zone_readiness(rack_no)
    assert readiness["green"] is True
    assert readiness["zone_codes"] == ["ZONE-B"]
    assert readiness["code"] is None

    flip = z.flips_svc.create_item({
        "flip_no": "FLIP-BETA-OK", "rack_no": rack_no, "flip_n": 2,
        "status": "可巡", "note": "乙路径升正后翻面巡检",
    }, "dispatcher")
    assert flip["zone_readiness"]["green"] is True

    st, body = http_call(z, "POST", "/api/flips", {
        "flip_no": "FLIP-BETA-HTTP", "rack_no": rack_no, "flip_n": 3, "status": "可巡"})
    assert st == 200, body

    # 凭证不得重复升正
    with pytest.raises(z.zone_svc.ZoneRejected) as ei:
        z.zone_svc.promote_voucher(vno, "dispatcher")
    assert ei.value.code == CODE_PROMOTED


def test_beta_double_hang_cannot_be_brushed_green_in_flips_or_gate(zenv):
    z = zenv
    rack_no = "RACK-BETA-FALSEGREEN"
    make_rack(z, rack_no)
    z.zone_svc.initial_bind({"rack_no": rack_no, "zone_code": "ZONE-A"}, "dispatcher")
    double_hang_fixture(z, rack_no, "ZONE-B")

    # flips 温区核对必须判红，给缺解绑码
    readiness = z.flips_svc.zone_readiness(rack_no)
    assert readiness["green"] is False
    assert readiness["code"] == CODE_MISSING
    assert CODE_DOUBLE in readiness["codes"]

    # 直接写“可巡绿”巡检 → 拒
    with pytest.raises(z.zone_svc.ZoneRejected) as ei:
        z.flips_svc.create_item({
            "flip_no": "FLIP-BETA-BAD", "rack_no": rack_no, "flip_n": 1, "status": "可巡"},
            "dispatcher")
    assert ei.value.code == CODE_MISSING

    # 先建未齐巡检，再试图把状态刷成正式绿 → 同码拒写且状态不变
    flip = z.flips_svc.create_item({
        "flip_no": "FLIP-BETA-STUCK", "rack_no": rack_no, "flip_n": 1, "status": "未齐"},
        "dispatcher")
    with pytest.raises(ValueError) as ei2:
        z.flips_svc.update_status(flip["id"], "正式", "dispatcher")
    assert getattr(ei2.value, "code", None) == CODE_MISSING
    assert z.flips_svc.get_item(flip["id"])["status"] == "未齐"

    # HTTP 巡检写口同码（error 文案带码，通用包装保留 code 字段）
    st, body = http_call(z, "POST", "/api/flips", {
        "flip_no": "FLIP-BETA-HTTP-BAD", "rack_no": rack_no, "flip_n": 1, "status": "可巡"})
    assert st == 400
    assert CODE_MISSING in str(body.get("error"))
    assert body.get("code") in (CODE_MISSING, None) and CODE_MISSING in str(body.get("error"))

    # flips 列表不得把双挂架显示成绿
    rows = z.flips_svc.list_items()
    row = next(r for r in rows if r["flip_no"] == "FLIP-BETA-STUCK")
    assert row["zone_green"] is False
    assert row["zone_code"] == CODE_MISSING
    st, body = http_call(z, "GET", "/api/flips")
    hrow = next(r for r in body["items"] if r["flip_no"] == "FLIP-BETA-STUCK")
    assert hrow["zone_code"] == CODE_MISSING

    # cave_gate 联读/队列/附页三处同码
    za = z.cave_gate.zone_audit()
    entry = next(e for e in za["racks"] if e["rack_no"] == rack_no)
    assert entry["code"] == CODE_MISSING
    triage = z.cave_gate.triage()
    assert any(i.get("ref") == rack_no and i.get("code") == CODE_MISSING for i in triage["items"])
    snap = z.cave_gate.snapshot()
    assert "zone_audit" in snap
    zone_checks = [c for c in snap["readiness"]["checks"] if str(c.get("title", "")).startswith("zone:")]
    assert any(c["ok"] is False and CODE_MISSING in c["detail"] for c in zone_checks)

    st, body = http_call(z, "GET", "/api/gate/triage")
    assert st == 200
    assert any(i.get("ref") == rack_no and CODE_MISSING in str(i.get("text")) for i in body["items"])


def test_beta_half_fix_new_bind_only_without_unbind_still_red(zenv):
    """半修只加新绑、不写解绑审计：唯一键已满足（单 active），审计联查仍必须判红。"""
    z = zenv
    rack_no = "RACK-BETA-HALFFIX"
    make_rack(z, rack_no)
    z.zone_svc.initial_bind({"rack_no": rack_no, "zone_code": "ZONE-A"}, "dispatcher")
    half_fix_no_unbind(z, rack_no, "ZONE-B")

    # 唯一键视角：只有一条 active，不会触发唯一约束 —— 但审计联查必须检出
    assert active_zones(z, rack_no) == ["ZONE-B"]
    report = z.zone_svc.joint_audit_report(rack_no)
    entry = report["racks"][0]
    assert entry["health"] == "broken"
    assert entry["code"] == CODE_MISSING
    assert any(m["zone_code"] == "ZONE-A" for m in entry["missing_unbind"])

    readiness = z.flips_svc.zone_readiness(rack_no)
    assert readiness["green"] is False
    assert readiness["code"] == CODE_MISSING

    with pytest.raises(z.zone_svc.ZoneRejected) as ei:
        z.flips_svc.create_item({
            "flip_no": "FLIP-BETA-HALF", "rack_no": rack_no, "flip_n": 1, "status": "可巡"},
            "dispatcher")
    assert ei.value.code == CODE_MISSING


def test_beta_http_voucher_promote_route(zenv):
    z = zenv
    rack_no = "RACK-BETA-HTTP"
    make_rack(z, rack_no)
    z.zone_svc.initial_bind({"rack_no": rack_no, "zone_code": "ZONE-A"}, "dispatcher")

    st, body = http_call(z, "POST", "/api/racks/zone-intent",
                         {"rack_no": rack_no, "zone_code": "ZONE-C"})
    assert st == 200, body
    vno = body["voucher"]["voucher_no"]

    st, body = http_call(z, "POST", f"/api/racks/zone-vouchers/{vno}/promote", {})
    assert st == 200, body
    assert body["ok"] is True
    assert active_zones(z, rack_no) == ["ZONE-C"]
    assert z.flips_svc.zone_readiness(rack_no)["zone_codes"] == ["ZONE-C"]

    st, body = http_call(z, "GET", "/api/racks/zone-vouchers?status=已升正")
    assert st == 200
    assert any(v["voucher_no"] == vno and v["status"] == "已升正" for v in body["items"])


def test_beta_http_percent_encoded_chinese_query_is_decoded(zenv):
    """真实浏览器/脚本会 encodeURIComponent 中文 query；handle 必须解码后再过滤。"""
    import urllib.parse
    z = zenv
    rack_no = "RACK-BETA-ENCODE"
    make_rack(z, rack_no)
    z.zone_svc.initial_bind({"rack_no": rack_no, "zone_code": "ZONE-A"}, "dispatcher")
    intent = z.zone_svc.create_zone_intent({"rack_no": rack_no, "zone_code": "ZONE-B"}, "dispatcher")
    vno = intent["voucher"]["voucher_no"]

    encoded = urllib.parse.quote("待升正")
    st, body = http_call(z, "GET", f"/api/racks/zone-vouchers?status={encoded}")
    assert st == 200, body
    assert any(v["voucher_no"] == vno and v["status"] == "待升正" for v in body["items"]), body

    # 编码的 rack_no 过滤同样要能解码（zone-audit?ref=）
    st, body = http_call(z, "GET", f"/api/gate/zone-audit?ref={urllib.parse.quote(rack_no)}")
    assert st == 200
    assert any(e["rack_no"] == rack_no for e in body["racks"]), body
