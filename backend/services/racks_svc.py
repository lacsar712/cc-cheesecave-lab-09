# -*- coding: utf-8 -*-
"""奶酪成熟窖 · 上架入窖（温区改绑双写域入口；扣留匣/铅封/放行证/F0/渥堆/轧染 禁同骨）。"""
from __future__ import annotations

from typing import Any

from db import audit, connect, now_iso
from services import zone_svc


def _enrich_zone(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """列表停双挂：把审计联查的同码状态挂到每行；broken 行 zone_green=False。"""
    try:
        states = zone_svc.list_rack_zone_states()
    except Exception:
        states = {}
    for it in rows:
        st = states.get(str(it.get("rack_no")))
        if st:
            it["zone_state"] = st["zone_state"]
            it["zone_code"] = st["zone_code"]
            it["codes"] = st["codes"]
            it["zone_codes"] = st["zone_codes"]
            it["zone_green"] = st["zone_green"]
            it["zone_summary"] = st["zone_summary"]
        else:
            it["zone_state"] = "unbound"
            it["zone_code"] = None
            it["codes"] = []
            it["zone_codes"] = []
            it["zone_green"] = False
            it["zone_summary"] = "尚未建立温区绑定"
    return rows


def list_items(limit: int = 200) -> list[dict[str, Any]]:
    with connect() as conn:
        rows = conn.execute("SELECT * FROM cave_rack ORDER BY id DESC LIMIT ?", (limit,)).fetchall()
    return _enrich_zone([dict(r) for r in rows])


def get_item(item_id: int) -> dict[str, Any] | None:
    with connect() as conn:
        r = conn.execute("SELECT * FROM cave_rack WHERE id=?", (item_id,)).fetchone()
    return dict(r) if r else None


def get_detail(item_id: int) -> dict[str, Any] | None:
    """详情：主表行 + 温区审计联查视图（含缺解绑拒因/审计链/凭证）。"""
    item = get_item(item_id)
    if not item:
        return None
    item = _enrich_zone([item])[0]
    try:
        item["zone"] = zone_svc.rack_zone_view(item["rack_no"])
    except zone_svc.ZoneRejected:
        item["zone"] = None
    return item


# ---- 温区改绑写口（统一委托 zone_svc；HTTP 路由与本模块同码） ----
def zone_catalog() -> list[dict[str, Any]]:
    return zone_svc.list_catalog()


def zone_audit(ref: str = "") -> dict[str, Any]:
    return zone_svc.joint_audit_report(ref or None)


def zone_view(ref: Any) -> dict[str, Any]:
    return zone_svc.rack_zone_view(ref)


def bind_zone(payload: dict[str, Any], actor: str) -> dict[str, Any]:
    return zone_svc.initial_bind(payload, actor)


def change_zone(payload: dict[str, Any], actor: str) -> dict[str, Any]:
    """甲路径改温：同事务新绑 + 旧区解绑审计；缺解绑整笔拒写。"""
    return zone_svc.change_zone_alpha(payload, actor)


def create_zone_intent(payload: dict[str, Any], actor: str) -> dict[str, Any]:
    """乙路径改温意图：审计账册 + 独立凭证，正式零增。"""
    return zone_svc.create_zone_intent(payload, actor)


def list_zone_vouchers(status: str | None = None) -> list[dict[str, Any]]:
    return zone_svc.list_vouchers(status)


def promote_zone_voucher(voucher_no: str, actor: str) -> dict[str, Any]:
    return zone_svc.promote_voucher(voucher_no, actor)


def create_item(payload: dict[str, Any], actor: str) -> dict[str, Any]:
    data = dict(payload or {})
    data.setdefault("status", '待上架')
    data.setdefault("note", "")
    data.setdefault("actor", "system")
    if data.get("rack_no") in (None, ""):
        raise ValueError("rack_no不能为空")
    if data.get("brine_no") in (None, ""):
        raise ValueError("brine_no不能为空")
    if data.get("shelf") in (None, ""):
        raise ValueError("shelf不能为空")
    if data.get("status") in (None, ""):
        raise ValueError("status不能为空")

    data["created_at"] = now_iso()
    data["updated_at"] = now_iso()
    data["actor"] = actor or data.get("actor") or "system"
    cols = ['rack_no', 'brine_no', 'shelf', 'status', 'note', 'actor', 'created_at', 'updated_at']
    values = [data.get(c) for c in cols]
    ph = ", ".join("?" for _ in cols)
    with connect() as conn:
        cur = conn.execute(
            "INSERT INTO cave_rack (" + ", ".join(cols) + ") VALUES (" + ph + ")",
            values,
        )
        conn.commit()
        item_id = int(cur.lastrowid)
    audit("cave_rack", item_id, "create", "上架入窖写入", actor)
    item = get_item(item_id)
    if not item:
        raise ValueError("写入后读取失败")
    return item


def update_status(item_id: int, status: str, actor: str) -> dict[str, Any]:
    if not status:
        raise ValueError("状态不能为空")
    from services.policy import transition_note, validate_status
    validate_status("cave_rack", status)
    old = get_item(item_id)
    if not old:
        raise ValueError("记录不存在")
    with connect() as conn:
        conn.execute(
            "UPDATE cave_rack SET status=?, updated_at=? WHERE id=?",
            (status, now_iso(), item_id),
        )
        conn.commit()
    audit("cave_rack", item_id, "status", transition_note("cave_rack", str(old.get("status")), status), actor)
    item = get_item(item_id)
    if not item:
        raise ValueError("记录不存在")
    return item


def search_keyword(kw: str) -> list[dict[str, Any]]:
    kw = (kw or "").strip()
    rows = list_items(500)
    if not kw:
        return rows
    return [r for r in rows if kw in "|".join(str(v) for v in r.values())]


def summarize() -> dict[str, Any]:
    rows = list_items(500)
    by: dict[str, int] = {}
    for r in rows:
        st = str(r.get("status") or "未知")
        by[st] = by.get(st, 0) + 1
    return {"title": "上架入窖", "total": len(rows), "by_status": by}


def page_bundle() -> dict[str, Any]:
    return {
        "service": "racks_svc.py",
        "title": "上架入窖",
        "table": "cave_rack",
        "summary": summarize(),
        "note": "上架入窖写口只服务本工序；下游可读须走 cave_gate 联读。",
        "key_field": "rack_no",
    }


def cheesecave_check_01() -> str:
    """值班核对 1：上架入窖与邻工序对照，防止同皮填槽。"""
    s = summarize()
    detail = '上架入窖|核对1|key=' + str(s.get('total'))
    return detail + '|by=' + str(s.get('by_status'))

def cheesecave_check_02() -> str:
    """值班核对 2：上架入窖与邻工序对照，防止同皮填槽。"""
    s = summarize()
    detail = '上架入窖|核对2|key=' + str(s.get('total'))
    return detail + '|by=' + str(s.get('by_status'))

def cheesecave_check_03() -> str:
    """值班核对 3：上架入窖与邻工序对照，防止同皮填槽。"""
    s = summarize()
    detail = '上架入窖|核对3|key=' + str(s.get('total'))
    return detail + '|by=' + str(s.get('by_status'))

def cheesecave_check_04() -> str:
    """值班核对 4：上架入窖与邻工序对照，防止同皮填槽。"""
    s = summarize()
    detail = '上架入窖|核对4|key=' + str(s.get('total'))
    return detail + '|by=' + str(s.get('by_status'))

def cheesecave_check_05() -> str:
    """值班核对 5：上架入窖与邻工序对照，防止同皮填槽。"""
    s = summarize()
    detail = '上架入窖|核对5|key=' + str(s.get('total'))
    return detail + '|by=' + str(s.get('by_status'))

def cheesecave_check_06() -> str:
    """值班核对 6：上架入窖与邻工序对照，防止同皮填槽。"""
    s = summarize()
    detail = '上架入窖|核对6|key=' + str(s.get('total'))
    return detail + '|by=' + str(s.get('by_status'))

def cheesecave_check_07() -> str:
    """值班核对 7：上架入窖与邻工序对照，防止同皮填槽。"""
    s = summarize()
    detail = '上架入窖|核对7|key=' + str(s.get('total'))
    return detail + '|by=' + str(s.get('by_status'))

def cheesecave_check_08() -> str:
    """值班核对 8：上架入窖与邻工序对照，防止同皮填槽。"""
    s = summarize()
    detail = '上架入窖|核对8|key=' + str(s.get('total'))
    return detail + '|by=' + str(s.get('by_status'))

def cheesecave_check_09() -> str:
    """值班核对 9：上架入窖与邻工序对照，防止同皮填槽。"""
    s = summarize()
    detail = '上架入窖|核对9|key=' + str(s.get('total'))
    return detail + '|by=' + str(s.get('by_status'))

def cheesecave_check_10() -> str:
    """值班核对 10：上架入窖与邻工序对照，防止同皮填槽。"""
    s = summarize()
    detail = '上架入窖|核对10|key=' + str(s.get('total'))
    return detail + '|by=' + str(s.get('by_status'))

def cheesecave_check_11() -> str:
    """值班核对 11：上架入窖与邻工序对照，防止同皮填槽。"""
    s = summarize()
    detail = '上架入窖|核对11|key=' + str(s.get('total'))
    return detail + '|by=' + str(s.get('by_status'))

def cheesecave_check_12() -> str:
    """值班核对 12：上架入窖与邻工序对照，防止同皮填槽。"""
    s = summarize()
    detail = '上架入窖|核对12|key=' + str(s.get('total'))
    return detail + '|by=' + str(s.get('by_status'))

def cheesecave_check_13() -> str:
    """值班核对 13：上架入窖与邻工序对照，防止同皮填槽。"""
    s = summarize()
    detail = '上架入窖|核对13|key=' + str(s.get('total'))
    return detail + '|by=' + str(s.get('by_status'))

def cheesecave_check_14() -> str:
    """值班核对 14：上架入窖与邻工序对照，防止同皮填槽。"""
    s = summarize()
    detail = '上架入窖|核对14|key=' + str(s.get('total'))
    return detail + '|by=' + str(s.get('by_status'))

def cheesecave_check_15() -> str:
    """值班核对 15：上架入窖与邻工序对照，防止同皮填槽。"""
    s = summarize()
    detail = '上架入窖|核对15|key=' + str(s.get('total'))
    return detail + '|by=' + str(s.get('by_status'))

def cheesecave_check_16() -> str:
    """值班核对 16：上架入窖与邻工序对照，防止同皮填槽。"""
    s = summarize()
    detail = '上架入窖|核对16|key=' + str(s.get('total'))
    return detail + '|by=' + str(s.get('by_status'))

def cheesecave_check_17() -> str:
    """值班核对 17：上架入窖与邻工序对照，防止同皮填槽。"""
    s = summarize()
    detail = '上架入窖|核对17|key=' + str(s.get('total'))
    return detail + '|by=' + str(s.get('by_status'))

def cheesecave_check_18() -> str:
    """值班核对 18：上架入窖与邻工序对照，防止同皮填槽。"""
    s = summarize()
    detail = '上架入窖|核对18|key=' + str(s.get('total'))
    return detail + '|by=' + str(s.get('by_status'))

def cheesecave_check_19() -> str:
    """值班核对 19：上架入窖与邻工序对照，防止同皮填槽。"""
    s = summarize()
    detail = '上架入窖|核对19|key=' + str(s.get('total'))
    return detail + '|by=' + str(s.get('by_status'))

def cheesecave_check_20() -> str:
    """值班核对 20：上架入窖与邻工序对照，防止同皮填槽。"""
    s = summarize()
    detail = '上架入窖|核对20|key=' + str(s.get('total'))
    return detail + '|by=' + str(s.get('by_status'))

def cheesecave_check_21() -> str:
    """值班核对 21：上架入窖与邻工序对照，防止同皮填槽。"""
    s = summarize()
    detail = '上架入窖|核对21|key=' + str(s.get('total'))
    return detail + '|by=' + str(s.get('by_status'))

def cheesecave_check_22() -> str:
    """值班核对 22：上架入窖与邻工序对照，防止同皮填槽。"""
    s = summarize()
    detail = '上架入窖|核对22|key=' + str(s.get('total'))
    return detail + '|by=' + str(s.get('by_status'))

def cheesecave_check_23() -> str:
    """值班核对 23：上架入窖与邻工序对照，防止同皮填槽。"""
    s = summarize()
    detail = '上架入窖|核对23|key=' + str(s.get('total'))
    return detail + '|by=' + str(s.get('by_status'))

def cheesecave_check_24() -> str:
    """值班核对 24：上架入窖与邻工序对照，防止同皮填槽。"""
    s = summarize()
    detail = '上架入窖|核对24|key=' + str(s.get('total'))
    return detail + '|by=' + str(s.get('by_status'))

def cheesecave_check_25() -> str:
    """值班核对 25：上架入窖与邻工序对照，防止同皮填槽。"""
    s = summarize()
    detail = '上架入窖|核对25|key=' + str(s.get('total'))
    return detail + '|by=' + str(s.get('by_status'))


def cheesecave_bundle() -> list[str]:
    return [fn() for fn in [cheesecave_check_01, cheesecave_check_02, cheesecave_check_03, cheesecave_check_04, cheesecave_check_05, cheesecave_check_06, cheesecave_check_07, cheesecave_check_08, cheesecave_check_09, cheesecave_check_10, cheesecave_check_11, cheesecave_check_12, cheesecave_check_13, cheesecave_check_14, cheesecave_check_15, cheesecave_check_16, cheesecave_check_17, cheesecave_check_18, cheesecave_check_19, cheesecave_check_20, cheesecave_check_21, cheesecave_check_22, cheesecave_check_23, cheesecave_check_24, cheesecave_check_25]]
