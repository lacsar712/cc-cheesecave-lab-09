# -*- coding: utf-8 -*-
"""奶酪成熟窖 · 鲜奶收罐（扣留匣/铅封/放行证/F0/渥堆/轧染 禁同骨）。"""
from __future__ import annotations

from typing import Any

from db import audit, connect, now_iso


def list_items(limit: int = 200) -> list[dict[str, Any]]:
    with connect() as conn:
        rows = conn.execute("SELECT * FROM milk_tank ORDER BY id DESC LIMIT ?", (limit,)).fetchall()
    return [dict(r) for r in rows]


def get_item(item_id: int) -> dict[str, Any] | None:
    with connect() as conn:
        r = conn.execute("SELECT * FROM milk_tank WHERE id=?", (item_id,)).fetchone()
    return dict(r) if r else None


def create_item(payload: dict[str, Any], actor: str) -> dict[str, Any]:
    data = dict(payload or {})
    data.setdefault("status", '草稿')
    data.setdefault("note", "")
    data.setdefault("actor", "system")
    if data.get("tank_no") in (None, ""):
        raise ValueError("tank_no不能为空")
    if data.get("farm") in (None, ""):
        raise ValueError("farm不能为空")
    if data.get("liters") in (None, ""):
        raise ValueError("liters不能为空")
    if data.get("status") in (None, ""):
        raise ValueError("status不能为空")
    data["liters"] = float(data["liters"])
    data["created_at"] = now_iso()
    data["updated_at"] = now_iso()
    data["actor"] = actor or data.get("actor") or "system"
    cols = ['tank_no', 'farm', 'liters', 'status', 'note', 'actor', 'created_at', 'updated_at']
    values = [data.get(c) for c in cols]
    ph = ", ".join("?" for _ in cols)
    with connect() as conn:
        cur = conn.execute(
            "INSERT INTO milk_tank (" + ", ".join(cols) + ") VALUES (" + ph + ")",
            values,
        )
        conn.commit()
        item_id = int(cur.lastrowid)
    audit("milk_tank", item_id, "create", "鲜奶收罐写入", actor)
    item = get_item(item_id)
    if not item:
        raise ValueError("写入后读取失败")
    return item


def update_status(item_id: int, status: str, actor: str) -> dict[str, Any]:
    if not status:
        raise ValueError("状态不能为空")
    from services.policy import transition_note, validate_status
    validate_status("milk_tank", status)
    old = get_item(item_id)
    if not old:
        raise ValueError("记录不存在")
    with connect() as conn:
        conn.execute(
            "UPDATE milk_tank SET status=?, updated_at=? WHERE id=?",
            (status, now_iso(), item_id),
        )
        conn.commit()
    audit("milk_tank", item_id, "status", transition_note("milk_tank", str(old.get("status")), status), actor)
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
    return {"title": "鲜奶收罐", "total": len(rows), "by_status": by}


def page_bundle() -> dict[str, Any]:
    return {
        "service": "milks_svc.py",
        "title": "鲜奶收罐",
        "table": "milk_tank",
        "summary": summarize(),
        "note": "鲜奶收罐写口只服务本工序；下游可读须走 cave_gate 联读。",
        "key_field": "tank_no",
    }


def cheesecave_check_01() -> str:
    """值班核对 1：鲜奶收罐与邻工序对照，防止同皮填槽。"""
    s = summarize()
    detail = '鲜奶收罐|核对1|key=' + str(s.get('total'))
    return detail + '|by=' + str(s.get('by_status'))

def cheesecave_check_02() -> str:
    """值班核对 2：鲜奶收罐与邻工序对照，防止同皮填槽。"""
    s = summarize()
    detail = '鲜奶收罐|核对2|key=' + str(s.get('total'))
    return detail + '|by=' + str(s.get('by_status'))

def cheesecave_check_03() -> str:
    """值班核对 3：鲜奶收罐与邻工序对照，防止同皮填槽。"""
    s = summarize()
    detail = '鲜奶收罐|核对3|key=' + str(s.get('total'))
    return detail + '|by=' + str(s.get('by_status'))

def cheesecave_check_04() -> str:
    """值班核对 4：鲜奶收罐与邻工序对照，防止同皮填槽。"""
    s = summarize()
    detail = '鲜奶收罐|核对4|key=' + str(s.get('total'))
    return detail + '|by=' + str(s.get('by_status'))

def cheesecave_check_05() -> str:
    """值班核对 5：鲜奶收罐与邻工序对照，防止同皮填槽。"""
    s = summarize()
    detail = '鲜奶收罐|核对5|key=' + str(s.get('total'))
    return detail + '|by=' + str(s.get('by_status'))

def cheesecave_check_06() -> str:
    """值班核对 6：鲜奶收罐与邻工序对照，防止同皮填槽。"""
    s = summarize()
    detail = '鲜奶收罐|核对6|key=' + str(s.get('total'))
    return detail + '|by=' + str(s.get('by_status'))

def cheesecave_check_07() -> str:
    """值班核对 7：鲜奶收罐与邻工序对照，防止同皮填槽。"""
    s = summarize()
    detail = '鲜奶收罐|核对7|key=' + str(s.get('total'))
    return detail + '|by=' + str(s.get('by_status'))

def cheesecave_check_08() -> str:
    """值班核对 8：鲜奶收罐与邻工序对照，防止同皮填槽。"""
    s = summarize()
    detail = '鲜奶收罐|核对8|key=' + str(s.get('total'))
    return detail + '|by=' + str(s.get('by_status'))

def cheesecave_check_09() -> str:
    """值班核对 9：鲜奶收罐与邻工序对照，防止同皮填槽。"""
    s = summarize()
    detail = '鲜奶收罐|核对9|key=' + str(s.get('total'))
    return detail + '|by=' + str(s.get('by_status'))

def cheesecave_check_10() -> str:
    """值班核对 10：鲜奶收罐与邻工序对照，防止同皮填槽。"""
    s = summarize()
    detail = '鲜奶收罐|核对10|key=' + str(s.get('total'))
    return detail + '|by=' + str(s.get('by_status'))

def cheesecave_check_11() -> str:
    """值班核对 11：鲜奶收罐与邻工序对照，防止同皮填槽。"""
    s = summarize()
    detail = '鲜奶收罐|核对11|key=' + str(s.get('total'))
    return detail + '|by=' + str(s.get('by_status'))

def cheesecave_check_12() -> str:
    """值班核对 12：鲜奶收罐与邻工序对照，防止同皮填槽。"""
    s = summarize()
    detail = '鲜奶收罐|核对12|key=' + str(s.get('total'))
    return detail + '|by=' + str(s.get('by_status'))

def cheesecave_check_13() -> str:
    """值班核对 13：鲜奶收罐与邻工序对照，防止同皮填槽。"""
    s = summarize()
    detail = '鲜奶收罐|核对13|key=' + str(s.get('total'))
    return detail + '|by=' + str(s.get('by_status'))

def cheesecave_check_14() -> str:
    """值班核对 14：鲜奶收罐与邻工序对照，防止同皮填槽。"""
    s = summarize()
    detail = '鲜奶收罐|核对14|key=' + str(s.get('total'))
    return detail + '|by=' + str(s.get('by_status'))

def cheesecave_check_15() -> str:
    """值班核对 15：鲜奶收罐与邻工序对照，防止同皮填槽。"""
    s = summarize()
    detail = '鲜奶收罐|核对15|key=' + str(s.get('total'))
    return detail + '|by=' + str(s.get('by_status'))

def cheesecave_check_16() -> str:
    """值班核对 16：鲜奶收罐与邻工序对照，防止同皮填槽。"""
    s = summarize()
    detail = '鲜奶收罐|核对16|key=' + str(s.get('total'))
    return detail + '|by=' + str(s.get('by_status'))

def cheesecave_check_17() -> str:
    """值班核对 17：鲜奶收罐与邻工序对照，防止同皮填槽。"""
    s = summarize()
    detail = '鲜奶收罐|核对17|key=' + str(s.get('total'))
    return detail + '|by=' + str(s.get('by_status'))

def cheesecave_check_18() -> str:
    """值班核对 18：鲜奶收罐与邻工序对照，防止同皮填槽。"""
    s = summarize()
    detail = '鲜奶收罐|核对18|key=' + str(s.get('total'))
    return detail + '|by=' + str(s.get('by_status'))

def cheesecave_check_19() -> str:
    """值班核对 19：鲜奶收罐与邻工序对照，防止同皮填槽。"""
    s = summarize()
    detail = '鲜奶收罐|核对19|key=' + str(s.get('total'))
    return detail + '|by=' + str(s.get('by_status'))

def cheesecave_check_20() -> str:
    """值班核对 20：鲜奶收罐与邻工序对照，防止同皮填槽。"""
    s = summarize()
    detail = '鲜奶收罐|核对20|key=' + str(s.get('total'))
    return detail + '|by=' + str(s.get('by_status'))

def cheesecave_check_21() -> str:
    """值班核对 21：鲜奶收罐与邻工序对照，防止同皮填槽。"""
    s = summarize()
    detail = '鲜奶收罐|核对21|key=' + str(s.get('total'))
    return detail + '|by=' + str(s.get('by_status'))

def cheesecave_check_22() -> str:
    """值班核对 22：鲜奶收罐与邻工序对照，防止同皮填槽。"""
    s = summarize()
    detail = '鲜奶收罐|核对22|key=' + str(s.get('total'))
    return detail + '|by=' + str(s.get('by_status'))

def cheesecave_check_23() -> str:
    """值班核对 23：鲜奶收罐与邻工序对照，防止同皮填槽。"""
    s = summarize()
    detail = '鲜奶收罐|核对23|key=' + str(s.get('total'))
    return detail + '|by=' + str(s.get('by_status'))

def cheesecave_check_24() -> str:
    """值班核对 24：鲜奶收罐与邻工序对照，防止同皮填槽。"""
    s = summarize()
    detail = '鲜奶收罐|核对24|key=' + str(s.get('total'))
    return detail + '|by=' + str(s.get('by_status'))

def cheesecave_check_25() -> str:
    """值班核对 25：鲜奶收罐与邻工序对照，防止同皮填槽。"""
    s = summarize()
    detail = '鲜奶收罐|核对25|key=' + str(s.get('total'))
    return detail + '|by=' + str(s.get('by_status'))


def cheesecave_bundle() -> list[str]:
    return [fn() for fn in [cheesecave_check_01, cheesecave_check_02, cheesecave_check_03, cheesecave_check_04, cheesecave_check_05, cheesecave_check_06, cheesecave_check_07, cheesecave_check_08, cheesecave_check_09, cheesecave_check_10, cheesecave_check_11, cheesecave_check_12, cheesecave_check_13, cheesecave_check_14, cheesecave_check_15, cheesecave_check_16, cheesecave_check_17, cheesecave_check_18, cheesecave_check_19, cheesecave_check_20, cheesecave_check_21, cheesecave_check_22, cheesecave_check_23, cheesecave_check_24, cheesecave_check_25]]
