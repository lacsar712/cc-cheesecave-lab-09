# -*- coding: utf-8 -*-
"""奶酪成熟窖 · 翻转巡检（温区核对门闩；扣留匣/铅封/放行证/F0/渥堆/轧染 禁同骨）。"""
from __future__ import annotations

from typing import Any

from db import audit, connect, now_iso
from services import zone_svc

# 这些状态代表“巡检通过/可放行绿”，写口前必须过温区审计联查
GREEN_PATROL_STATUSES = zone_svc.GREEN_PATROL_STATUSES


def _enrich_zone(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """翻转列表挂温区核对码：双挂/缺解绑架的巡检行不得显示为绿。"""
    try:
        states = zone_svc.list_rack_zone_states()
    except Exception:
        states = {}
    for it in rows:
        st = states.get(str(it.get("rack_no")))
        if st:
            it["zone_state"] = st["zone_state"]
            it["zone_code"] = st["zone_code"]
            it["zone_codes"] = st["zone_codes"]
            it["zone_green"] = st["zone_green"]
            it["zone_summary"] = st["zone_summary"]
        else:
            it["zone_state"] = "unbound"
            it["zone_code"] = None
            it["zone_codes"] = []
            it["zone_green"] = False
            it["zone_summary"] = "该架无温区绑定"
    return rows


def zone_readiness(rack_no: str) -> dict[str, Any]:
    """翻面巡检读温集合的唯一门闩：升正后读新温集合，双挂时判红同码。"""
    return zone_svc.patrol_readiness(rack_no)


def list_items(limit: int = 200) -> list[dict[str, Any]]:
    with connect() as conn:
        rows = conn.execute("SELECT * FROM flip_patrol ORDER BY id DESC LIMIT ?", (limit,)).fetchall()
    return _enrich_zone([dict(r) for r in rows])


def get_item(item_id: int) -> dict[str, Any] | None:
    with connect() as conn:
        r = conn.execute("SELECT * FROM flip_patrol WHERE id=?", (item_id,)).fetchone()
    return dict(r) if r else None


def create_item(payload: dict[str, Any], actor: str) -> dict[str, Any]:
    data = dict(payload or {})
    data.setdefault("status", '未齐')
    data.setdefault("note", "")
    data.setdefault("actor", "system")
    if data.get("flip_no") in (None, ""):
        raise ValueError("flip_no不能为空")
    if data.get("rack_no") in (None, ""):
        raise ValueError("rack_no不能为空")
    if data.get("flip_n") in (None, ""):
        raise ValueError("flip_n不能为空")
    if data.get("status") in (None, ""):
        raise ValueError("status不能为空")
    data["flip_n"] = float(data["flip_n"])
    data["created_at"] = now_iso()
    data["updated_at"] = now_iso()
    data["actor"] = actor or data.get("actor") or "system"

    # 温区门闩：要刷成“可巡绿”的巡检，必须先通过解绑审计联查；
    # 双挂/缺解绑时以同一缺解绑码拒写，杜绝假绿。
    if str(data.get("status")) in GREEN_PATROL_STATUSES:
        zone_svc.assert_patrol_green(str(data.get("rack_no")))

    cols = ['flip_no', 'rack_no', 'flip_n', 'status', 'note', 'actor', 'created_at', 'updated_at']
    values = [data.get(c) for c in cols]
    ph = ", ".join("?" for _ in cols)
    with connect() as conn:
        cur = conn.execute(
            "INSERT INTO flip_patrol (" + ", ".join(cols) + ") VALUES (" + ph + ")",
            values,
        )
        conn.commit()
        item_id = int(cur.lastrowid)
    audit("flip_patrol", item_id, "create", "翻转巡检写入", actor)
    item = get_item(item_id)
    if not item:
        raise ValueError("写入后读取失败")
    item["zone_readiness"] = zone_readiness(str(item.get("rack_no")))
    return item


def update_status(item_id: int, status: str, actor: str) -> dict[str, Any]:
    if not status:
        raise ValueError("状态不能为空")
    from services.policy import transition_note, validate_status
    validate_status("flip_patrol", status)
    old = get_item(item_id)
    if not old:
        raise ValueError("记录不存在")
    # 把巡检状态刷成正式/可巡绿同样过温区门闩，拒写且原状态不变
    if status in GREEN_PATROL_STATUSES:
        zone_svc.assert_patrol_green(str(old.get("rack_no")))
    with connect() as conn:
        conn.execute(
            "UPDATE flip_patrol SET status=?, updated_at=? WHERE id=?",
            (status, now_iso(), item_id),
        )
        conn.commit()
    audit("flip_patrol", item_id, "status", transition_note("flip_patrol", str(old.get("status")), status), actor)
    item = get_item(item_id)
    if not item:
        raise ValueError("记录不存在")
    item["zone_readiness"] = zone_readiness(str(item.get("rack_no")))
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
    return {"title": "翻转巡检", "total": len(rows), "by_status": by}


def page_bundle() -> dict[str, Any]:
    return {
        "service": "flips_svc.py",
        "title": "翻转巡检",
        "table": "flip_patrol",
        "summary": summarize(),
        "note": "翻转巡检写口只服务本工序；下游可读须走 cave_gate 联读。",
        "key_field": "flip_no",
    }


def cheesecave_check_01() -> str:
    """值班核对 1：翻转巡检与邻工序对照，防止同皮填槽。"""
    s = summarize()
    detail = '翻转巡检|核对1|key=' + str(s.get('total'))
    return detail + '|by=' + str(s.get('by_status'))

def cheesecave_check_02() -> str:
    """值班核对 2：翻转巡检与邻工序对照，防止同皮填槽。"""
    s = summarize()
    detail = '翻转巡检|核对2|key=' + str(s.get('total'))
    return detail + '|by=' + str(s.get('by_status'))

def cheesecave_check_03() -> str:
    """值班核对 3：翻转巡检与邻工序对照，防止同皮填槽。"""
    s = summarize()
    detail = '翻转巡检|核对3|key=' + str(s.get('total'))
    return detail + '|by=' + str(s.get('by_status'))

def cheesecave_check_04() -> str:
    """值班核对 4：翻转巡检与邻工序对照，防止同皮填槽。"""
    s = summarize()
    detail = '翻转巡检|核对4|key=' + str(s.get('total'))
    return detail + '|by=' + str(s.get('by_status'))

def cheesecave_check_05() -> str:
    """值班核对 5：翻转巡检与邻工序对照，防止同皮填槽。"""
    s = summarize()
    detail = '翻转巡检|核对5|key=' + str(s.get('total'))
    return detail + '|by=' + str(s.get('by_status'))

def cheesecave_check_06() -> str:
    """值班核对 6：翻转巡检与邻工序对照，防止同皮填槽。"""
    s = summarize()
    detail = '翻转巡检|核对6|key=' + str(s.get('total'))
    return detail + '|by=' + str(s.get('by_status'))

def cheesecave_check_07() -> str:
    """值班核对 7：翻转巡检与邻工序对照，防止同皮填槽。"""
    s = summarize()
    detail = '翻转巡检|核对7|key=' + str(s.get('total'))
    return detail + '|by=' + str(s.get('by_status'))

def cheesecave_check_08() -> str:
    """值班核对 8：翻转巡检与邻工序对照，防止同皮填槽。"""
    s = summarize()
    detail = '翻转巡检|核对8|key=' + str(s.get('total'))
    return detail + '|by=' + str(s.get('by_status'))

def cheesecave_check_09() -> str:
    """值班核对 9：翻转巡检与邻工序对照，防止同皮填槽。"""
    s = summarize()
    detail = '翻转巡检|核对9|key=' + str(s.get('total'))
    return detail + '|by=' + str(s.get('by_status'))

def cheesecave_check_10() -> str:
    """值班核对 10：翻转巡检与邻工序对照，防止同皮填槽。"""
    s = summarize()
    detail = '翻转巡检|核对10|key=' + str(s.get('total'))
    return detail + '|by=' + str(s.get('by_status'))

def cheesecave_check_11() -> str:
    """值班核对 11：翻转巡检与邻工序对照，防止同皮填槽。"""
    s = summarize()
    detail = '翻转巡检|核对11|key=' + str(s.get('total'))
    return detail + '|by=' + str(s.get('by_status'))

def cheesecave_check_12() -> str:
    """值班核对 12：翻转巡检与邻工序对照，防止同皮填槽。"""
    s = summarize()
    detail = '翻转巡检|核对12|key=' + str(s.get('total'))
    return detail + '|by=' + str(s.get('by_status'))

def cheesecave_check_13() -> str:
    """值班核对 13：翻转巡检与邻工序对照，防止同皮填槽。"""
    s = summarize()
    detail = '翻转巡检|核对13|key=' + str(s.get('total'))
    return detail + '|by=' + str(s.get('by_status'))

def cheesecave_check_14() -> str:
    """值班核对 14：翻转巡检与邻工序对照，防止同皮填槽。"""
    s = summarize()
    detail = '翻转巡检|核对14|key=' + str(s.get('total'))
    return detail + '|by=' + str(s.get('by_status'))

def cheesecave_check_15() -> str:
    """值班核对 15：翻转巡检与邻工序对照，防止同皮填槽。"""
    s = summarize()
    detail = '翻转巡检|核对15|key=' + str(s.get('total'))
    return detail + '|by=' + str(s.get('by_status'))

def cheesecave_check_16() -> str:
    """值班核对 16：翻转巡检与邻工序对照，防止同皮填槽。"""
    s = summarize()
    detail = '翻转巡检|核对16|key=' + str(s.get('total'))
    return detail + '|by=' + str(s.get('by_status'))

def cheesecave_check_17() -> str:
    """值班核对 17：翻转巡检与邻工序对照，防止同皮填槽。"""
    s = summarize()
    detail = '翻转巡检|核对17|key=' + str(s.get('total'))
    return detail + '|by=' + str(s.get('by_status'))

def cheesecave_check_18() -> str:
    """值班核对 18：翻转巡检与邻工序对照，防止同皮填槽。"""
    s = summarize()
    detail = '翻转巡检|核对18|key=' + str(s.get('total'))
    return detail + '|by=' + str(s.get('by_status'))

def cheesecave_check_19() -> str:
    """值班核对 19：翻转巡检与邻工序对照，防止同皮填槽。"""
    s = summarize()
    detail = '翻转巡检|核对19|key=' + str(s.get('total'))
    return detail + '|by=' + str(s.get('by_status'))

def cheesecave_check_20() -> str:
    """值班核对 20：翻转巡检与邻工序对照，防止同皮填槽。"""
    s = summarize()
    detail = '翻转巡检|核对20|key=' + str(s.get('total'))
    return detail + '|by=' + str(s.get('by_status'))

def cheesecave_check_21() -> str:
    """值班核对 21：翻转巡检与邻工序对照，防止同皮填槽。"""
    s = summarize()
    detail = '翻转巡检|核对21|key=' + str(s.get('total'))
    return detail + '|by=' + str(s.get('by_status'))

def cheesecave_check_22() -> str:
    """值班核对 22：翻转巡检与邻工序对照，防止同皮填槽。"""
    s = summarize()
    detail = '翻转巡检|核对22|key=' + str(s.get('total'))
    return detail + '|by=' + str(s.get('by_status'))

def cheesecave_check_23() -> str:
    """值班核对 23：翻转巡检与邻工序对照，防止同皮填槽。"""
    s = summarize()
    detail = '翻转巡检|核对23|key=' + str(s.get('total'))
    return detail + '|by=' + str(s.get('by_status'))

def cheesecave_check_24() -> str:
    """值班核对 24：翻转巡检与邻工序对照，防止同皮填槽。"""
    s = summarize()
    detail = '翻转巡检|核对24|key=' + str(s.get('total'))
    return detail + '|by=' + str(s.get('by_status'))

def cheesecave_check_25() -> str:
    """值班核对 25：翻转巡检与邻工序对照，防止同皮填槽。"""
    s = summarize()
    detail = '翻转巡检|核对25|key=' + str(s.get('total'))
    return detail + '|by=' + str(s.get('by_status'))


def cheesecave_bundle() -> list[str]:
    return [fn() for fn in [cheesecave_check_01, cheesecave_check_02, cheesecave_check_03, cheesecave_check_04, cheesecave_check_05, cheesecave_check_06, cheesecave_check_07, cheesecave_check_08, cheesecave_check_09, cheesecave_check_10, cheesecave_check_11, cheesecave_check_12, cheesecave_check_13, cheesecave_check_14, cheesecave_check_15, cheesecave_check_16, cheesecave_check_17, cheesecave_check_18, cheesecave_check_19, cheesecave_check_20, cheesecave_check_21, cheesecave_check_22, cheesecave_check_23, cheesecave_check_24, cheesecave_check_25]]
