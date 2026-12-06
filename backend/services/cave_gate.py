# -*- coding: utf-8 -*-
"""联读门闩 · 奶酪成熟窖。"""
from __future__ import annotations
from typing import Any
from db import connect


def snapshot(ref: str = "") -> dict[str, Any]:
    with connect() as conn:
        packs = {
        "milks": conn.execute("SELECT * FROM milk_tank ORDER BY id DESC LIMIT 8").fetchall(),
        "curds": conn.execute("SELECT * FROM curd_cut ORDER BY id DESC LIMIT 8").fetchall(),
        "presses": conn.execute("SELECT * FROM press_form ORDER BY id DESC LIMIT 8").fetchall(),
        "brines": conn.execute("SELECT * FROM brine_bath ORDER BY id DESC LIMIT 8").fetchall(),
        "racks": conn.execute("SELECT * FROM cave_rack ORDER BY id DESC LIMIT 8").fetchall(),
        "flips": conn.execute("SELECT * FROM flip_patrol ORDER BY id DESC LIMIT 8").fetchall(),
        "ripenings": conn.execute("SELECT * FROM ripen_judge ORDER BY id DESC LIMIT 8").fetchall(),
        "crates": conn.execute("SELECT * FROM crate_seal ORDER BY id DESC LIMIT 8").fetchall(),
        }
    out = {k: [dict(r) for r in rows] for k, rows in packs.items()}
    checks = []
    for k, rows in out.items():
        ok = bool(rows)
        checks.append({
            "title": k,
            "ok": ok,
            "detail": ("已有记录" if ok else "尚无记录") + (f" · 引用={ref}" if ref else ""),
        })
    # 温区改绑审计联查：双挂/缺解绑以同一拒因码进入就绪门闩
    from services import zone_svc
    zone_report = zone_svc.joint_audit_report()
    for e in zone_report["racks"]:
        if e["health"] == "broken":
            checks.append({
                "title": f"zone:{e['rack_no']}",
                "ok": False,
                "code": e["code"],
                "detail": f"[{e['code']}] {e['summary']}",
            })
    if zone_report["broken_count"] == 0:
        checks.append({
            "title": "zone-audit",
            "ok": True,
            "detail": f"温区解绑审计联查正常（{zone_report['rack_count']} 架）",
        })
    from services.rules import rules_bundle
    return {
        "ref": ref,
        "pages": out,
        "rules": rules_bundle(),
        "zone_audit": zone_report,
        "readiness": {
            "summary_zh": "联读齐套概览（含温区改绑审计联查门闩）",
            "checks": checks,
        },
    }


def zone_audit(ref: str = "") -> dict[str, Any]:
    """队列附页：解绑审计与绑定主表跨表联查（列表/详情/队列同码来源）。"""
    from services import zone_svc
    report = zone_svc.joint_audit_report(ref or None)
    report["vouchers_pending"] = zone_svc.list_vouchers("待升正")
    return report


def triage() -> dict[str, Any]:
    items = []
    snap = snapshot()
    for c in snap["readiness"]["checks"]:
        if not c["ok"]:
            items.append({"kind": "缺册", "ref": c["title"], "text": c["detail"]})
    # 温区同码拒写项：队列与列表/详情/写口共用 ZONE_UNBIND_AUDIT_MISSING 等码
    for e in snap.get("zone_audit", {}).get("racks", []):
        if e["health"] == "broken":
            items.append({
                "kind": "温区审计",
                "ref": e["rack_no"],
                "code": e["code"],
                "text": f"[{e['code']}] {e['summary']}；列表·详情·队列同码拒写",
            })
    # 乙路径待升正凭证（信息项，正式零增）
    from services import zone_svc
    for v in zone_svc.list_vouchers("待升正"):
        items.append({
            "kind": "温区凭证",
            "ref": v["voucher_no"],
            "code": "ZONE_VOUCHER_PENDING",
            "text": f"乙路径改温意图待升正：{v['rack_no']} "
                    f"{v.get('old_zone_code') or '∅'}→{v['new_zone_code']}（正式零增）",
        })
    from services.rules import all_rule_entries
    for e in all_rule_entries():
        if e.get("status") in {"草稿", "试焙", "试煮", "试凝", "试拆", "试配", "失败"}:
            items.append({"kind": "规则提示", "ref": e["slug"], "text": e["hint"]})
    return {"count": len(items), "items": items}


def board() -> dict[str, Any]:
    t = triage()
    from services.rules import rules_bundle
    return {"title": '奶酪成熟窖', "triage": t, "chain": '鲜奶收罐 → 凝乳切割 → 压榨成型 → 盐渍 → 上架入窖 → 翻转巡检 → 成熟终点 → 出窖封箱', "rules": rules_bundle()}
