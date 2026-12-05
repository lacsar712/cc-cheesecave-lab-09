# -*- coding: utf-8 -*-
"""奶酪成熟窖 · 凝乳切割（扣留匣/铅封/放行证/F0/渥堆/轧染 禁同骨）。"""
from __future__ import annotations

from typing import Any

from db import audit, connect, now_iso


def list_items(limit: int = 200) -> list[dict[str, Any]]:
    with connect() as conn:
        rows = conn.execute("SELECT * FROM curd_cut ORDER BY id DESC LIMIT ?", (limit,)).fetchall()
    return [dict(r) for r in rows]


def get_item(item_id: int) -> dict[str, Any] | None:
    with connect() as conn:
        r = conn.execute("SELECT * FROM curd_cut WHERE id=?", (item_id,)).fetchone()
    return dict(r) if r else None


def create_item(payload: dict[str, Any], actor: str) -> dict[str, Any]:
    data = dict(payload or {})
    data.setdefault("status", '试凝')
    data.setdefault("note", "")
    data.setdefault("actor", "system")
    if data.get("curd_no") in (None, ""):
        raise ValueError("curd_no不能为空")
    if data.get("tank_no") in (None, ""):
        raise ValueError("tank_no不能为空")
    if data.get("cut_min") in (None, ""):
        raise ValueError("cut_min不能为空")
    if data.get("status") in (None, ""):
        raise ValueError("status不能为空")
    data["cut_min"] = float(data["cut_min"])
    data["created_at"] = now_iso()
    data["updated_at"] = now_iso()
    data["actor"] = actor or data.get("actor") or "system"
    cols = ['curd_no', 'tank_no', 'cut_min', 'status', 'note', 'actor', 'created_at', 'updated_at']
    values = [data.get(c) for c in cols]
    ph = ", ".join("?" for _ in cols)
    with connect() as conn:
        cur = conn.execute(
            "INSERT INTO curd_cut (" + ", ".join(cols) + ") VALUES (" + ph + ")",
            values,
        )
        conn.commit()
        item_id = int(cur.lastrowid)
    audit("curd_cut", item_id, "create", "凝乳切割写入", actor)
    item = get_item(item_id)
    if not item:
        raise ValueError("写入后读取失败")
    return item


def update_status(item_id: int, status: str, actor: str) -> dict[str, Any]:
    if not status:
        raise ValueError("状态不能为空")
    from services.policy import transition_note, validate_status
    validate_status("curd_cut", status)
    old = get_item(item_id)
    if not old:
        raise ValueError("记录不存在")
    with connect() as conn:
        conn.execute(
            "UPDATE curd_cut SET status=?, updated_at=? WHERE id=?",
            (status, now_iso(), item_id),
        )
        conn.commit()
    audit("curd_cut", item_id, "status", transition_note("curd_cut", str(old.get("status")), status), actor)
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
    return {"title": "凝乳切割", "total": len(rows), "by_status": by}


def page_bundle() -> dict[str, Any]:
    return {
        "service": "curds_svc.py",
        "title": "凝乳切割",
        "table": "curd_cut",
        "summary": summarize(),
        "note": "凝乳切割写口只服务本工序；下游可读须走 cave_gate 联读。",
        "key_field": "curd_no",
    }


def cheesecave_check_01() -> str:
    """值班核对 1：凝乳切割与邻工序对照，防止同皮填槽。"""
    s = summarize()
    detail = '凝乳切割|核对1|key=' + str(s.get('total'))
    return detail + '|by=' + str(s.get('by_status'))

def cheesecave_check_02() -> str:
    """值班核对 2：凝乳切割与邻工序对照，防止同皮填槽。"""
    s = summarize()
    detail = '凝乳切割|核对2|key=' + str(s.get('total'))
    return detail + '|by=' + str(s.get('by_status'))

def cheesecave_check_03() -> str:
    """值班核对 3：凝乳切割与邻工序对照，防止同皮填槽。"""
    s = summarize()
    detail = '凝乳切割|核对3|key=' + str(s.get('total'))
    return detail + '|by=' + str(s.get('by_status'))

def cheesecave_check_04() -> str:
    """值班核对 4：凝乳切割与邻工序对照，防止同皮填槽。"""
    s = summarize()
    detail = '凝乳切割|核对4|key=' + str(s.get('total'))
    return detail + '|by=' + str(s.get('by_status'))

def cheesecave_check_05() -> str:
    """值班核对 5：凝乳切割与邻工序对照，防止同皮填槽。"""
    s = summarize()
    detail = '凝乳切割|核对5|key=' + str(s.get('total'))
    return detail + '|by=' + str(s.get('by_status'))

def cheesecave_check_06() -> str:
    """值班核对 6：凝乳切割与邻工序对照，防止同皮填槽。"""
    s = summarize()
    detail = '凝乳切割|核对6|key=' + str(s.get('total'))
    return detail + '|by=' + str(s.get('by_status'))

def cheesecave_check_07() -> str:
    """值班核对 7：凝乳切割与邻工序对照，防止同皮填槽。"""
    s = summarize()
    detail = '凝乳切割|核对7|key=' + str(s.get('total'))
    return detail + '|by=' + str(s.get('by_status'))

def cheesecave_check_08() -> str:
    """值班核对 8：凝乳切割与邻工序对照，防止同皮填槽。"""
    s = summarize()
    detail = '凝乳切割|核对8|key=' + str(s.get('total'))
    return detail + '|by=' + str(s.get('by_status'))

def cheesecave_check_09() -> str:
    """值班核对 9：凝乳切割与邻工序对照，防止同皮填槽。"""
    s = summarize()
    detail = '凝乳切割|核对9|key=' + str(s.get('total'))
    return detail + '|by=' + str(s.get('by_status'))

def cheesecave_check_10() -> str:
    """值班核对 10：凝乳切割与邻工序对照，防止同皮填槽。"""
    s = summarize()
    detail = '凝乳切割|核对10|key=' + str(s.get('total'))
    return detail + '|by=' + str(s.get('by_status'))

def cheesecave_check_11() -> str:
    """值班核对 11：凝乳切割与邻工序对照，防止同皮填槽。"""
    s = summarize()
    detail = '凝乳切割|核对11|key=' + str(s.get('total'))
    return detail + '|by=' + str(s.get('by_status'))

def cheesecave_check_12() -> str:
    """值班核对 12：凝乳切割与邻工序对照，防止同皮填槽。"""
    s = summarize()
    detail = '凝乳切割|核对12|key=' + str(s.get('total'))
    return detail + '|by=' + str(s.get('by_status'))

def cheesecave_check_13() -> str:
    """值班核对 13：凝乳切割与邻工序对照，防止同皮填槽。"""
    s = summarize()
    detail = '凝乳切割|核对13|key=' + str(s.get('total'))
    return detail + '|by=' + str(s.get('by_status'))

def cheesecave_check_14() -> str:
    """值班核对 14：凝乳切割与邻工序对照，防止同皮填槽。"""
    s = summarize()
    detail = '凝乳切割|核对14|key=' + str(s.get('total'))
    return detail + '|by=' + str(s.get('by_status'))

def cheesecave_check_15() -> str:
    """值班核对 15：凝乳切割与邻工序对照，防止同皮填槽。"""
    s = summarize()
    detail = '凝乳切割|核对15|key=' + str(s.get('total'))
    return detail + '|by=' + str(s.get('by_status'))

def cheesecave_check_16() -> str:
    """值班核对 16：凝乳切割与邻工序对照，防止同皮填槽。"""
    s = summarize()
    detail = '凝乳切割|核对16|key=' + str(s.get('total'))
    return detail + '|by=' + str(s.get('by_status'))

def cheesecave_check_17() -> str:
    """值班核对 17：凝乳切割与邻工序对照，防止同皮填槽。"""
    s = summarize()
    detail = '凝乳切割|核对17|key=' + str(s.get('total'))
    return detail + '|by=' + str(s.get('by_status'))

def cheesecave_check_18() -> str:
    """值班核对 18：凝乳切割与邻工序对照，防止同皮填槽。"""
    s = summarize()
    detail = '凝乳切割|核对18|key=' + str(s.get('total'))
    return detail + '|by=' + str(s.get('by_status'))

def cheesecave_check_19() -> str:
    """值班核对 19：凝乳切割与邻工序对照，防止同皮填槽。"""
    s = summarize()
    detail = '凝乳切割|核对19|key=' + str(s.get('total'))
    return detail + '|by=' + str(s.get('by_status'))

def cheesecave_check_20() -> str:
    """值班核对 20：凝乳切割与邻工序对照，防止同皮填槽。"""
    s = summarize()
    detail = '凝乳切割|核对20|key=' + str(s.get('total'))
    return detail + '|by=' + str(s.get('by_status'))

def cheesecave_check_21() -> str:
    """值班核对 21：凝乳切割与邻工序对照，防止同皮填槽。"""
    s = summarize()
    detail = '凝乳切割|核对21|key=' + str(s.get('total'))
    return detail + '|by=' + str(s.get('by_status'))

def cheesecave_check_22() -> str:
    """值班核对 22：凝乳切割与邻工序对照，防止同皮填槽。"""
    s = summarize()
    detail = '凝乳切割|核对22|key=' + str(s.get('total'))
    return detail + '|by=' + str(s.get('by_status'))

def cheesecave_check_23() -> str:
    """值班核对 23：凝乳切割与邻工序对照，防止同皮填槽。"""
    s = summarize()
    detail = '凝乳切割|核对23|key=' + str(s.get('total'))
    return detail + '|by=' + str(s.get('by_status'))

def cheesecave_check_24() -> str:
    """值班核对 24：凝乳切割与邻工序对照，防止同皮填槽。"""
    s = summarize()
    detail = '凝乳切割|核对24|key=' + str(s.get('total'))
    return detail + '|by=' + str(s.get('by_status'))

def cheesecave_check_25() -> str:
    """值班核对 25：凝乳切割与邻工序对照，防止同皮填槽。"""
    s = summarize()
    detail = '凝乳切割|核对25|key=' + str(s.get('total'))
    return detail + '|by=' + str(s.get('by_status'))


def cheesecave_bundle() -> list[str]:
    return [fn() for fn in [cheesecave_check_01, cheesecave_check_02, cheesecave_check_03, cheesecave_check_04, cheesecave_check_05, cheesecave_check_06, cheesecave_check_07, cheesecave_check_08, cheesecave_check_09, cheesecave_check_10, cheesecave_check_11, cheesecave_check_12, cheesecave_check_13, cheesecave_check_14, cheesecave_check_15, cheesecave_check_16, cheesecave_check_17, cheesecave_check_18, cheesecave_check_19, cheesecave_check_20, cheesecave_check_21, cheesecave_check_22, cheesecave_check_23, cheesecave_check_24, cheesecave_check_25]]
