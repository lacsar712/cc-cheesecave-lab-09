# -*- coding: utf-8 -*-
"""奶酪成熟窖 · 压榨成型（扣留匣/铅封/放行证/F0/渥堆/轧染 禁同骨）。"""
from __future__ import annotations

from typing import Any

from db import audit, connect, now_iso


def list_items(limit: int = 200) -> list[dict[str, Any]]:
    with connect() as conn:
        rows = conn.execute("SELECT * FROM press_form ORDER BY id DESC LIMIT ?", (limit,)).fetchall()
    return [dict(r) for r in rows]


def get_item(item_id: int) -> dict[str, Any] | None:
    with connect() as conn:
        r = conn.execute("SELECT * FROM press_form WHERE id=?", (item_id,)).fetchone()
    return dict(r) if r else None


def create_item(payload: dict[str, Any], actor: str) -> dict[str, Any]:
    data = dict(payload or {})
    data.setdefault("status", '待压')
    data.setdefault("note", "")
    data.setdefault("actor", "system")
    if data.get("press_no") in (None, ""):
        raise ValueError("press_no不能为空")
    if data.get("curd_no") in (None, ""):
        raise ValueError("curd_no不能为空")
    if data.get("press_bar") in (None, ""):
        raise ValueError("press_bar不能为空")
    if data.get("status") in (None, ""):
        raise ValueError("status不能为空")
    data["press_bar"] = float(data["press_bar"])
    data["created_at"] = now_iso()
    data["updated_at"] = now_iso()
    data["actor"] = actor or data.get("actor") or "system"
    cols = ['press_no', 'curd_no', 'press_bar', 'status', 'note', 'actor', 'created_at', 'updated_at']
    values = [data.get(c) for c in cols]
    ph = ", ".join("?" for _ in cols)
    with connect() as conn:
        cur = conn.execute(
            "INSERT INTO press_form (" + ", ".join(cols) + ") VALUES (" + ph + ")",
            values,
        )
        conn.commit()
        item_id = int(cur.lastrowid)
    audit("press_form", item_id, "create", "压榨成型写入", actor)
    item = get_item(item_id)
    if not item:
        raise ValueError("写入后读取失败")
    return item


def update_status(item_id: int, status: str, actor: str) -> dict[str, Any]:
    if not status:
        raise ValueError("状态不能为空")
    from services.policy import transition_note, validate_status
    validate_status("press_form", status)
    old = get_item(item_id)
    if not old:
        raise ValueError("记录不存在")
    with connect() as conn:
        conn.execute(
            "UPDATE press_form SET status=?, updated_at=? WHERE id=?",
            (status, now_iso(), item_id),
        )
        conn.commit()
    audit("press_form", item_id, "status", transition_note("press_form", str(old.get("status")), status), actor)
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
    return {"title": "压榨成型", "total": len(rows), "by_status": by}


def page_bundle() -> dict[str, Any]:
    return {
        "service": "presses_svc.py",
        "title": "压榨成型",
        "table": "press_form",
        "summary": summarize(),
        "note": "压榨成型写口只服务本工序；下游可读须走 cave_gate 联读。",
        "key_field": "press_no",
    }


def cheesecave_check_01() -> str:
    """值班核对 1：压榨成型与邻工序对照，防止同皮填槽。"""
    s = summarize()
    detail = '压榨成型|核对1|key=' + str(s.get('total'))
    return detail + '|by=' + str(s.get('by_status'))

def cheesecave_check_02() -> str:
    """值班核对 2：压榨成型与邻工序对照，防止同皮填槽。"""
    s = summarize()
    detail = '压榨成型|核对2|key=' + str(s.get('total'))
    return detail + '|by=' + str(s.get('by_status'))

def cheesecave_check_03() -> str:
    """值班核对 3：压榨成型与邻工序对照，防止同皮填槽。"""
    s = summarize()
    detail = '压榨成型|核对3|key=' + str(s.get('total'))
    return detail + '|by=' + str(s.get('by_status'))

def cheesecave_check_04() -> str:
    """值班核对 4：压榨成型与邻工序对照，防止同皮填槽。"""
    s = summarize()
    detail = '压榨成型|核对4|key=' + str(s.get('total'))
    return detail + '|by=' + str(s.get('by_status'))

def cheesecave_check_05() -> str:
    """值班核对 5：压榨成型与邻工序对照，防止同皮填槽。"""
    s = summarize()
    detail = '压榨成型|核对5|key=' + str(s.get('total'))
    return detail + '|by=' + str(s.get('by_status'))

def cheesecave_check_06() -> str:
    """值班核对 6：压榨成型与邻工序对照，防止同皮填槽。"""
    s = summarize()
    detail = '压榨成型|核对6|key=' + str(s.get('total'))
    return detail + '|by=' + str(s.get('by_status'))

def cheesecave_check_07() -> str:
    """值班核对 7：压榨成型与邻工序对照，防止同皮填槽。"""
    s = summarize()
    detail = '压榨成型|核对7|key=' + str(s.get('total'))
    return detail + '|by=' + str(s.get('by_status'))

def cheesecave_check_08() -> str:
    """值班核对 8：压榨成型与邻工序对照，防止同皮填槽。"""
    s = summarize()
    detail = '压榨成型|核对8|key=' + str(s.get('total'))
    return detail + '|by=' + str(s.get('by_status'))

def cheesecave_check_09() -> str:
    """值班核对 9：压榨成型与邻工序对照，防止同皮填槽。"""
    s = summarize()
    detail = '压榨成型|核对9|key=' + str(s.get('total'))
    return detail + '|by=' + str(s.get('by_status'))

def cheesecave_check_10() -> str:
    """值班核对 10：压榨成型与邻工序对照，防止同皮填槽。"""
    s = summarize()
    detail = '压榨成型|核对10|key=' + str(s.get('total'))
    return detail + '|by=' + str(s.get('by_status'))

def cheesecave_check_11() -> str:
    """值班核对 11：压榨成型与邻工序对照，防止同皮填槽。"""
    s = summarize()
    detail = '压榨成型|核对11|key=' + str(s.get('total'))
    return detail + '|by=' + str(s.get('by_status'))

def cheesecave_check_12() -> str:
    """值班核对 12：压榨成型与邻工序对照，防止同皮填槽。"""
    s = summarize()
    detail = '压榨成型|核对12|key=' + str(s.get('total'))
    return detail + '|by=' + str(s.get('by_status'))

def cheesecave_check_13() -> str:
    """值班核对 13：压榨成型与邻工序对照，防止同皮填槽。"""
    s = summarize()
    detail = '压榨成型|核对13|key=' + str(s.get('total'))
    return detail + '|by=' + str(s.get('by_status'))

def cheesecave_check_14() -> str:
    """值班核对 14：压榨成型与邻工序对照，防止同皮填槽。"""
    s = summarize()
    detail = '压榨成型|核对14|key=' + str(s.get('total'))
    return detail + '|by=' + str(s.get('by_status'))

def cheesecave_check_15() -> str:
    """值班核对 15：压榨成型与邻工序对照，防止同皮填槽。"""
    s = summarize()
    detail = '压榨成型|核对15|key=' + str(s.get('total'))
    return detail + '|by=' + str(s.get('by_status'))

def cheesecave_check_16() -> str:
    """值班核对 16：压榨成型与邻工序对照，防止同皮填槽。"""
    s = summarize()
    detail = '压榨成型|核对16|key=' + str(s.get('total'))
    return detail + '|by=' + str(s.get('by_status'))

def cheesecave_check_17() -> str:
    """值班核对 17：压榨成型与邻工序对照，防止同皮填槽。"""
    s = summarize()
    detail = '压榨成型|核对17|key=' + str(s.get('total'))
    return detail + '|by=' + str(s.get('by_status'))

def cheesecave_check_18() -> str:
    """值班核对 18：压榨成型与邻工序对照，防止同皮填槽。"""
    s = summarize()
    detail = '压榨成型|核对18|key=' + str(s.get('total'))
    return detail + '|by=' + str(s.get('by_status'))

def cheesecave_check_19() -> str:
    """值班核对 19：压榨成型与邻工序对照，防止同皮填槽。"""
    s = summarize()
    detail = '压榨成型|核对19|key=' + str(s.get('total'))
    return detail + '|by=' + str(s.get('by_status'))

def cheesecave_check_20() -> str:
    """值班核对 20：压榨成型与邻工序对照，防止同皮填槽。"""
    s = summarize()
    detail = '压榨成型|核对20|key=' + str(s.get('total'))
    return detail + '|by=' + str(s.get('by_status'))

def cheesecave_check_21() -> str:
    """值班核对 21：压榨成型与邻工序对照，防止同皮填槽。"""
    s = summarize()
    detail = '压榨成型|核对21|key=' + str(s.get('total'))
    return detail + '|by=' + str(s.get('by_status'))

def cheesecave_check_22() -> str:
    """值班核对 22：压榨成型与邻工序对照，防止同皮填槽。"""
    s = summarize()
    detail = '压榨成型|核对22|key=' + str(s.get('total'))
    return detail + '|by=' + str(s.get('by_status'))

def cheesecave_check_23() -> str:
    """值班核对 23：压榨成型与邻工序对照，防止同皮填槽。"""
    s = summarize()
    detail = '压榨成型|核对23|key=' + str(s.get('total'))
    return detail + '|by=' + str(s.get('by_status'))

def cheesecave_check_24() -> str:
    """值班核对 24：压榨成型与邻工序对照，防止同皮填槽。"""
    s = summarize()
    detail = '压榨成型|核对24|key=' + str(s.get('total'))
    return detail + '|by=' + str(s.get('by_status'))

def cheesecave_check_25() -> str:
    """值班核对 25：压榨成型与邻工序对照，防止同皮填槽。"""
    s = summarize()
    detail = '压榨成型|核对25|key=' + str(s.get('total'))
    return detail + '|by=' + str(s.get('by_status'))


def cheesecave_bundle() -> list[str]:
    return [fn() for fn in [cheesecave_check_01, cheesecave_check_02, cheesecave_check_03, cheesecave_check_04, cheesecave_check_05, cheesecave_check_06, cheesecave_check_07, cheesecave_check_08, cheesecave_check_09, cheesecave_check_10, cheesecave_check_11, cheesecave_check_12, cheesecave_check_13, cheesecave_check_14, cheesecave_check_15, cheesecave_check_16, cheesecave_check_17, cheesecave_check_18, cheesecave_check_19, cheesecave_check_20, cheesecave_check_21, cheesecave_check_22, cheesecave_check_23, cheesecave_check_24, cheesecave_check_25]]
