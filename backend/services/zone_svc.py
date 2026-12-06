# -*- coding: utf-8 -*-
"""温区改绑双写域 · cheesecave-09。

核心 invariant（题面）：
- 同一架 cave_rack 同一时刻只有一条 formal active 温区绑定；
- 每次改温必须在**同一事务**内：归档旧绑 + 落 ``zone_unbind`` 审计 + 写新绑 +
  落 ``zone_bind`` 审计 + 落正式改温账；事务内再做跨表审计联查自检；
- 缺旧区解绑审计 → 整笔回滚，正式改温计数零增，拒因码
  ``ZONE_UNBIND_AUDIT_MISSING`` 落 zone_reject / audit_log；
- 甲路径（alpha）：同步同事务整笔；乙路径（beta）：意图先入审计账册并物化
  ``zone_change_voucher`` 独立凭证（正式零增），升正时走同一套双写协议；
- 并发：``BEGIN IMMEDIATE`` + busy_timeout 串行化，部分唯一索引兜底，
  但判定以审计联查为准，禁止只靠唯一键。

列表 / 详情 / 队列 / 写口共用 ``joint_audit_report`` 的同一套码。
"""
from __future__ import annotations

import json
import secrets
import sqlite3
import uuid
from typing import Any

from db import audit as db_audit
from db import connect, ensure_db, now_iso

# ---- 稳定拒因码（列表/详情/队列/HTTP 同码） ---------------------------------
CODE_UNBIND_MISSING = "ZONE_UNBIND_AUDIT_MISSING"   # 缺旧温区解绑审计（半写）
CODE_DOUBLE_BIND = "ZONE_DOUBLE_BIND"              # 同一架双挂
CODE_RACE_CONFLICT = "ZONE_CHANGE_RACE_CONFLICT"   # 并发争用命中写锁/唯一键
CODE_SAME_ZONE = "ZONE_SAME_ZONE"                  # 目标温区与当前相同
CODE_ZONE_UNKNOWN = "ZONE_ZONE_UNKNOWN"            # 温区目录不存在/停用
CODE_RACK_NOT_FOUND = "ZONE_RACK_NOT_FOUND"        # 架不存在
CODE_ALREADY_BOUND = "ZONE_ALREADY_BOUND"          # 首次绑定前已有正式绑
CODE_VOUCHER_PENDING = "ZONE_VOUCHER_PENDING"     # 凭证待升正（信息码）
CODE_VOUCHER_PROMOTED = "ZONE_VOUCHER_PROMOTED"    # 凭证已升正，禁止重复
CODE_VOUCHER_NOT_FOUND = "ZONE_VOUCHER_NOT_FOUND"
CODE_VOUCHER_CLOSED = "ZONE_VOUCHER_CLOSED"

ZONE_CATALOG = [
    ("ZONE-A", "一号温区（低温）", 4.0),
    ("ZONE-B", "二号温区（中温）", 8.0),
    ("ZONE-C", "三号温区（常温）", 12.0),
]

GREEN_PATROL_STATUSES = {"可巡", "巡绿", "合格", "正常", "已巡", "正式"}


class ZoneRejected(ValueError):
    """温区写口拒绝；``code`` 为跨页面统一拒因码。"""

    def __init__(self, code: str, message: str, payload: dict[str, Any] | None = None):
        super().__init__(f"{code}: {message}")
        self.code = code
        self.payload = payload or {}


# --------------------------------------------------------------------------- 基础

def bootstrap() -> None:
    """应用启动 / 测试夹具调用：建表 + 温区目录幂等播种。"""
    ensure_db()
    ensure_catalog()


def ensure_catalog() -> list[dict[str, Any]]:
    ts = now_iso()
    with connect() as conn:
        for code, name, temp in ZONE_CATALOG:
            conn.execute(
                "INSERT OR IGNORE INTO cave_zone(zone_code, zone_name, temp_c, status, note, "
                "actor, created_at, updated_at) VALUES (?,?,?,?, '温区目录种子', 'system', ?, ?)",
                (code, name, temp, "启用", ts, ts),
            )
        conn.commit()
        rows = conn.execute("SELECT * FROM cave_zone ORDER BY zone_code").fetchall()
    return [dict(r) for r in rows]


def list_catalog() -> list[dict[str, Any]]:
    with connect() as conn:
        rows = conn.execute(
            "SELECT * FROM cave_zone WHERE status='启用' ORDER BY zone_code").fetchall()
    return [dict(r) for r in rows]


def _new_no(prefix: str) -> str:
    return f"{prefix}-{uuid.uuid4().hex[:12].upper()}-{secrets.token_hex(2).upper()}"


def _connect_immediate() -> sqlite3.Connection:
    """自动提交模式下显式 BEGIN IMMEDIATE，拿保留写锁串行化同架争用。"""
    conn = connect()
    conn.isolation_level = None
    conn.execute("PRAGMA busy_timeout=8000")
    return conn


def _resolve_rack(ref: Any) -> sqlite3.Row | None:
    if ref is None or str(ref).strip() == "":
        return None
    text = str(ref).strip()
    with connect() as conn:
        if text.isdigit():
            row = conn.execute("SELECT * FROM cave_rack WHERE id=?", (int(text),)).fetchone()
            if row:
                return row
        return conn.execute("SELECT * FROM cave_rack WHERE rack_no=?", (text,)).fetchone()


def _require_zone(zone_code: Any) -> str:
    code = str(zone_code or "").strip()
    if not code:
        raise ZoneRejected(CODE_ZONE_UNKNOWN, "zone_code 不能为空")
    with connect() as conn:
        row = conn.execute(
            "SELECT * FROM cave_zone WHERE zone_code=? AND status='启用'", (code,)).fetchone()
    if row is None:
        raise ZoneRejected(CODE_ZONE_UNKNOWN, f"温区 {code} 不在启用目录中")
    return code


def _parse_detail(raw: Any) -> dict[str, Any]:
    try:
        data = json.loads(raw or "{}")
        return data if isinstance(data, dict) else {}
    except Exception:
        return {}


def count_formal_changes(rack_no: str) -> int:
    """改温正式计数：仅 state='formal' 且发生旧区→新区迁移的账行（首次绑定 path=bind 不计）。"""
    with connect() as conn:
        row = conn.execute(
            "SELECT COUNT(*) AS c FROM zone_change "
            "WHERE rack_no=? AND state='formal' AND old_zone_code IS NOT NULL",
            (rack_no,),
        ).fetchone()
    return int(row["c"])


def get_voucher(voucher_no: str) -> dict[str, Any] | None:
    with connect() as conn:
        row = conn.execute(
            "SELECT * FROM zone_change_voucher WHERE voucher_no=?", (voucher_no,)).fetchone()
    return dict(row) if row else None


def list_vouchers(status: str | None = None) -> list[dict[str, Any]]:
    with connect() as conn:
        if status:
            rows = conn.execute(
                "SELECT * FROM zone_change_voucher WHERE status=? ORDER BY id DESC", (status,)).fetchall()
        else:
            rows = conn.execute(
                "SELECT * FROM zone_change_voucher ORDER BY id DESC").fetchall()
    return [dict(r) for r in rows]


def record_rejection(rack_no: str | None, code: str, message: str, actor: str,
                      payload: dict[str, Any] | None = None, path: str = "alpha") -> int:
    """拒因双落：zone_reject 账 + audit_log（详情/队列同码来源，独立事务持久化）。"""
    ts = now_iso()
    payload_text = json.dumps(payload or {}, ensure_ascii=False) if payload is not None else None
    with connect() as conn:
        cur = conn.execute(
            "INSERT INTO zone_reject(rack_no, code, path, message, payload, actor, created_at) "
            "VALUES (?,?,?,?,?,?,?)",
            (rack_no, code, path, message, payload_text, actor or "system", ts),
        )
        reject_id = int(cur.lastrowid)
        conn.execute(
            "INSERT INTO audit_log(table_name, row_id, action, detail, actor, created_at) "
            "VALUES ('zone_reject', ?, 'zone_change_reject', ?, ?, ?)",
            (reject_id,
             json.dumps({"code": code, "rack_no": rack_no, "path": path, "message": message},
                        ensure_ascii=False),
             actor or "system", ts),
        )
        conn.commit()
    return reject_id


# --------------------------------------------------------------------------- 审计联查

def _unbind_audit_entries(conn: sqlite3.Connection, rack_no: str | None = None) -> list[dict[str, Any]]:
    rows = conn.execute(
        "SELECT id, detail, actor, created_at FROM audit_log "
        "WHERE action='zone_unbind' ORDER BY id").fetchall()
    out: list[dict[str, Any]] = []
    for r in rows:
        detail = _parse_detail(r["detail"])
        if rack_no is not None and detail.get("rack_no") != rack_no:
            continue
        detail["audit_id"] = r["id"]
        detail["audit_actor"] = r["actor"]
        detail["created_at"] = r["created_at"]
        out.append(detail)
    return out


def _build_entry(conn: sqlite3.Connection, rack_no: str) -> dict[str, Any]:
    bindings = [dict(r) for r in conn.execute(
        "SELECT b.*, z.zone_name, z.temp_c FROM rack_zone_binding b "
        "LEFT JOIN cave_zone z ON z.zone_code = b.zone_code "
        "WHERE b.rack_no=? ORDER BY b.id", (rack_no,)).fetchall()]

    active_formal = [b for b in bindings if b["status"] == "active" and b["bind_kind"] == "formal"]
    archived_formal = [b for b in bindings if b["status"] == "archived" and b["bind_kind"] == "formal"]
    audits = _unbind_audit_entries(conn, rack_no)
    audit_by_binding = {a.get("binding_no"): a for a in audits if a.get("binding_no")}

    missing_unbind: list[dict[str, Any]] = []
    # 1) 已归档主表却没有匹配解绑审计 → 半修/漏解绑
    for b in archived_formal:
        if b["binding_no"] not in audit_by_binding:
            missing_unbind.append({
                "binding_no": b["binding_no"], "binding_id": b["id"],
                "zone_code": b["zone_code"],
                "reason": "archived_binding_without_zone_unbind_audit",
            })
    # 2) 多条 active formal（双挂）：除最新一条外，旧活绑即“新绑在而旧解绑空”
    double_bind: list[dict[str, Any]] = []
    if len(active_formal) > 1:
        double_bind = [{"binding_no": b["binding_no"], "binding_id": b["id"],
                        "zone_code": b["zone_code"]} for b in active_formal]
        newest_id = max(int(b["id"]) for b in active_formal)
        for b in active_formal:
            if int(b["id"]) != newest_id and b["binding_no"] not in audit_by_binding:
                missing_unbind.append({
                    "binding_no": b["binding_no"], "binding_id": b["id"],
                    "zone_code": b["zone_code"],
                    "reason": "old_active_still_hung_without_unbind_audit",
                })

    codes: list[str] = []
    if missing_unbind:
        codes.append(CODE_UNBIND_MISSING)
    if len(active_formal) > 1:
        codes.append(CODE_DOUBLE_BIND)
    # 去重保序
    seen: set[str] = set()
    codes = [c for c in codes if not (c in seen or seen.add(c))]

    if codes:
        health = "broken"
    elif not bindings:
        health = "unbound"
    else:
        health = "ok"
    primary = codes[0] if codes else None

    if health == "broken":
        summary = (f"温区账实不一致：缺解绑审计 {len(missing_unbind)} 条、"
                   f"active 正式绑 {len(active_formal)} 条；同码拒写")
    elif health == "unbound":
        summary = "尚未建立温区绑定"
    else:
        cur = active_formal[0]["zone_code"] if active_formal else ""
        summary = f"温区审计联查正常，当前温区 {cur}"

    vouchers = [dict(r) for r in conn.execute(
        "SELECT * FROM zone_change_voucher WHERE rack_no=? ORDER BY id DESC", (rack_no,)).fetchall()]
    rejections = [dict(r) for r in conn.execute(
        "SELECT * FROM zone_reject WHERE rack_no=? ORDER BY id DESC LIMIT 10", (rack_no,)).fetchall()]

    canonical_codes = [b["zone_code"] for b in active_formal] if health == "ok" else []
    return {
        "rack_no": rack_no,
        "health": health,                 # ok / broken / unbound
        "state": health,                  # 别名，便于前端/队列使用
        "code": primary,                  # 列表/详情/队列/写口统一主码
        "codes": codes,
        "summary": summary,
        "active_zones": active_formal,
        "archived_zones": archived_formal,
        "double_bind": double_bind,
        "missing_unbind": missing_unbind,
        "unbind_audits": audits,
        "vouchers": vouchers,
        "rejections": rejections,
        "zone_codes": canonical_codes,
        "zone_green": health == "ok" and len(active_formal) == 1,
    }


def joint_audit_report(rack_no: str | None = None) -> dict[str, Any]:
    """解绑审计与绑定主表跨表联查（队列附页核审计的唯一读口）。"""
    with connect() as conn:
        numbers = [r["rack_no"] for r in conn.execute(
            "SELECT rack_no FROM cave_rack ORDER BY id").fetchall()]
        for sql in (
            "SELECT DISTINCT rack_no FROM rack_zone_binding WHERE rack_no IS NOT NULL",
            "SELECT DISTINCT rack_no FROM zone_change_voucher WHERE rack_no IS NOT NULL",
            "SELECT DISTINCT rack_no FROM zone_reject WHERE rack_no IS NOT NULL",
        ):
            for r in conn.execute(sql).fetchall():
                if r["rack_no"] and r["rack_no"] not in numbers:
                    numbers.append(r["rack_no"])
        if rack_no:
            numbers = [n for n in numbers if n == str(rack_no)]
            if not numbers:
                numbers = [str(rack_no)]
        entries = [_build_entry(conn, n) for n in numbers]

    broken = [e for e in entries if e["health"] == "broken"]
    all_codes: list[str] = []
    for e in broken:
        for c in e["codes"]:
            if c not in all_codes:
                all_codes.append(c)
    return {
        "generated_at": now_iso(),
        "ref": rack_no or "",
        "rack_count": len(entries),
        "broken_count": len(broken),
        "codes": all_codes,
        "racks": entries,
    }


def rack_report(rack_no: str) -> dict[str, Any]:
    return joint_audit_report(str(rack_no))["racks"][0]


def rack_zone_view(ref: Any) -> dict[str, Any]:
    rack = _resolve_rack(ref)
    if rack is None:
        raise ZoneRejected(CODE_RACK_NOT_FOUND, f"架不存在: {ref}")
    entry = rack_report(rack["rack_no"])
    return {
        "rack": dict(rack),
        "report": entry,
        "vouchers": entry["vouchers"],
        "rejections": entry["rejections"],
    }


def list_rack_zone_states() -> dict[str, dict[str, Any]]:
    """racks 列表 enrichment：列表停双挂——broken 行只给码、绝不显示为绿。"""
    report = joint_audit_report()
    out: dict[str, dict[str, Any]] = {}
    for e in report["racks"]:
        out[e["rack_no"]] = {
            "rack_no": e["rack_no"],
            "zone_state": e["health"],
            "zone_code": e["code"],
            "codes": e["codes"],
            "zone_codes": e["zone_codes"],
            "zone_green": e["zone_green"],
            "zone_summary": e["summary"],
        }
    return out


def patrol_readiness(rack_no: str) -> dict[str, Any]:
    """flips 翻面巡检温区门闩：只有审计联查 ok 且唯一当前温区才允许刷可巡绿。"""
    try:
        entry = rack_report(str(rack_no))
    except Exception:
        return {"rack_no": str(rack_no), "green": False, "inspectable": False,
                "code": CODE_RACK_NOT_FOUND, "codes": [], "zone_codes": [],
                "zone_state": "missing", "reason": "温区联查不可用"}
    green = bool(entry["zone_green"])
    return {
        "rack_no": str(rack_no),
        "green": green,
        "inspectable": green,
        "code": entry["code"],
        "codes": entry["codes"],
        "zone_codes": entry["zone_codes"] if green else [],
        "zone_state": entry["health"],
        "reason": entry["summary"],
    }


def assert_patrol_green(rack_no: str) -> dict[str, Any]:
    readiness = patrol_readiness(rack_no)
    if not readiness["green"]:
        code = readiness["code"] or CODE_DOUBLE_BIND
        raise ZoneRejected(
            code,
            f"{code}: 架 {rack_no} 温区核对未过（{readiness['reason']}），"
            "翻面巡检不得刷为可巡绿",
            payload=readiness,
        )
    return readiness


# --------------------------------------------------------------------------- 同事务双写

def _insert_unbind_audit(conn: sqlite3.Connection, *, old_binding: dict[str, Any],
                         new_zone: str, change_no: str, path: str, actor: str,
                         ts: str, voucher_no: str | None = None) -> int:
    """旧温区解绑审计（与新绑同事务跨表双写的一半）。"""
    detail: dict[str, Any] = {
        "op": "zone_unbind",
        "code": "ZONE_UNBIND",
        "rack_no": old_binding["rack_no"],
        "binding_no": old_binding["binding_no"],
        "old_zone_code": old_binding["zone_code"],
        "new_zone_code": new_zone,
        "change_no": change_no,
        "path": path,
    }
    if voucher_no:
        detail["voucher_no"] = voucher_no
    cur = conn.execute(
        "INSERT INTO audit_log(table_name, row_id, action, detail, actor, created_at) "
        "VALUES ('rack_zone_binding', ?, 'zone_unbind', ?, ?, ?)",
        (old_binding["id"], json.dumps(detail, ensure_ascii=False), actor or "system", ts),
    )
    return int(cur.lastrowid)


def _verify_swap(conn: sqlite3.Connection, *, rack_no: str, old: dict[str, Any] | None,
                  target: str, change_no: str, new_binding_id: int,
                  unbind_audit_id: int | None) -> dict[str, Any]:
    """事务内审计联查自检：新绑在 + 旧绑归档 + 解绑审计行且键链匹配。"""
    problems: list[str] = []
    active_count = conn.execute(
        "SELECT COUNT(*) AS c FROM rack_zone_binding "
        "WHERE rack_no=? AND status='active' AND bind_kind='formal'", (rack_no,)).fetchone()["c"]
    if active_count != 1:
        problems.append(f"active_formal_count={active_count}")
    new_row = conn.execute(
        "SELECT zone_code FROM rack_zone_binding WHERE id=?", (new_binding_id,)).fetchone()
    if new_row is None or new_row["zone_code"] != target:
        problems.append("new_binding_zone_mismatch")
    if old is not None:
        if not unbind_audit_id:
            problems.append("missing_unbind_audit_id")
        else:
            arow = conn.execute(
                "SELECT action, detail FROM audit_log WHERE id=?", (unbind_audit_id,)).fetchone()
            if arow is None or arow["action"] != "zone_unbind":
                problems.append("zone_unbind_audit_row_missing")
            else:
                detail = _parse_detail(arow["detail"])
                if detail.get("change_no") != change_no:
                    problems.append("unbind_audit_change_no_mismatch")
                if detail.get("binding_no") != old["binding_no"]:
                    problems.append("unbind_audit_binding_no_mismatch")
        old_row = conn.execute(
            "SELECT status FROM rack_zone_binding WHERE id=?", (old["id"],)).fetchone()
        if old_row is None or old_row["status"] != "archived":
            problems.append("old_binding_not_archived")
    return {"ok": not problems, "problems": problems}


def _apply_swap(conn: sqlite3.Connection, *, rack_no: str, target: str, actor: str,
                note: str, path: str, voucher_no: str | None = None) -> dict[str, Any]:
    """在已开启的 IMMEDIATE 事务内执行一次完整改温双写；不提交。"""
    actives = [dict(r) for r in conn.execute(
        "SELECT * FROM rack_zone_binding WHERE rack_no=? AND status='active' "
        "AND bind_kind='formal' ORDER BY id", (rack_no,)).fetchall()]
    if len(actives) > 1:
        raise ZoneRejected(CODE_DOUBLE_BIND,
                           f"架 {rack_no} 已存在 {len(actives)} 条 active 正式绑，先联查修复再改温",
                           payload={"active": [b["binding_no"] for b in actives]})
    old = actives[0] if actives else None
    if old is not None and old["zone_code"] == target:
        raise ZoneRejected(CODE_SAME_ZONE, f"目标温区 {target} 与当前一致，无需改温")

    ts = now_iso()
    change_no = _new_no("ZC")
    unbind_audit_id: int | None = None
    if old is not None:
        # 1) 旧绑主表归档（只读归档）
        conn.execute(
            "UPDATE rack_zone_binding SET status='archived', valid_to=?, updated_at=? WHERE id=?",
            (ts, ts, old["id"]),
        )
        # 2) 旧区解绑审计（同事务跨表双写）
        unbind_audit_id = _insert_unbind_audit(
            conn, old_binding=old, new_zone=target, change_no=change_no,
            path=path, actor=actor, ts=ts, voucher_no=voucher_no)

    # 3) 新温区绑（主表正式 active；部分唯一索引兜底）
    binding_no = _new_no("BIND")
    cur = conn.execute(
        "INSERT INTO rack_zone_binding("
        "binding_no, rack_no, zone_code, bind_kind, status, valid_from, valid_to, "
        "source_ref, actor, note, created_at, updated_at) "
        "VALUES (?,?,?,'formal','active',?,NULL,?,?,?,?,?)",
        (binding_no, rack_no, target, ts, change_no, actor, note or "", ts, ts),
    )
    new_binding_id = int(cur.lastrowid)
    conn.execute(
        "INSERT INTO audit_log(table_name, row_id, action, detail, actor, created_at) "
        "VALUES ('rack_zone_binding', ?, 'zone_bind', ?, ?, ?)",
        (new_binding_id,
         json.dumps({"op": "zone_bind", "rack_no": rack_no, "binding_no": binding_no,
                      "zone_code": target, "change_no": change_no, "path": path,
                      "voucher_no": voucher_no}, ensure_ascii=False),
         actor, ts),
    )

    # 4) 正式改温账册（计数来源；只有双写完整才到这一步）
    conn.execute(
        "INSERT INTO zone_change("
        "change_no, rack_no, old_zone_code, new_zone_code, path, state, voucher_no, "
        "binding_no, unbind_audit_id, reject_code, actor, note, created_at, updated_at) "
        "VALUES (?,?,?,?,?, 'formal', ?, ?, ?, NULL, ?, ?, ?, ?)",
        (change_no, rack_no, old["zone_code"] if old else None, target, path,
         voucher_no, binding_no, unbind_audit_id, actor, note or "", ts, ts),
    )

    # 5) 同事务审计联查自检（禁止只靠唯一键）
    verify = _verify_swap(
        conn, rack_no=rack_no, old=old, target=target, change_no=change_no,
        new_binding_id=new_binding_id, unbind_audit_id=unbind_audit_id)
    if not verify["ok"]:
        raise ZoneRejected(CODE_UNBIND_MISSING,
                           f"同事务审计联查失败：{';'.join(verify['problems'])}，整笔回滚",
                           payload=verify)

    new_binding = dict(conn.execute(
        "SELECT * FROM rack_zone_binding WHERE id=?", (new_binding_id,)).fetchone())
    return {
        "change_no": change_no,
        "old_zone_code": old["zone_code"] if old else None,
        "new_zone_code": target,
        "old_binding": old,
        "binding": new_binding,
        "binding_no": binding_no,
        "unbind_audit_id": unbind_audit_id,
        "verify": verify,
    }


def initial_bind(payload: dict[str, Any], actor: str) -> dict[str, Any]:
    """架首次入温区绑定（上架即定温）；无旧区故无需解绑审计。"""
    p = dict(payload or {})
    rack = _resolve_rack(p.get("rack_no") or p.get("rack_id"))
    if rack is None:
        raise ZoneRejected(CODE_RACK_NOT_FOUND, f"架不存在: {p.get('rack_no') or p.get('rack_id')}")
    rack_no = rack["rack_no"]
    target = _require_zone(p.get("zone_code"))
    note = str(p.get("note") or "")
    actor = actor or "system"

    conn = _connect_immediate()
    try:
        conn.execute("BEGIN IMMEDIATE")
        existing = conn.execute(
            "SELECT COUNT(*) AS c FROM rack_zone_binding WHERE rack_no=? "
            "AND status='active' AND bind_kind='formal'", (rack_no,)).fetchone()["c"]
        if existing:
            raise ZoneRejected(CODE_ALREADY_BOUND,
                                f"{CODE_ALREADY_BOUND}: 架 {rack_no} 已有正式温区绑定，改温请走 zone-change")
        ts = now_iso()
        binding_no = _new_no("BIND")
        change_no = _new_no("ZC")
        cur = conn.execute(
            "INSERT INTO rack_zone_binding("
            "binding_no, rack_no, zone_code, bind_kind, status, valid_from, valid_to, "
            "source_ref, actor, note, created_at, updated_at) "
            "VALUES (?,?,?,'formal','active',?,NULL,?,?,?,?,?)",
            (binding_no, rack_no, target, ts, change_no, actor, note, ts, ts),
        )
        binding_id = int(cur.lastrowid)
        conn.execute(
            "INSERT INTO audit_log(table_name, row_id, action, detail, actor, created_at) "
            "VALUES ('rack_zone_binding', ?, 'zone_bind', ?, ?, ?)",
            (binding_id, json.dumps({"op": "zone_bind_initial", "rack_no": rack_no,
                                     "binding_no": binding_no, "zone_code": target,
                                     "change_no": change_no, "path": "bind"}, ensure_ascii=False),
             actor, ts),
        )
        # 首绑是“上架定温”事件：落绑定主表 + zone_bind 审计即可；
        # zone_change 是改温账册（仅真实旧区→新区迁移写 formal 行），
        # 故首绑不写 state='formal' 改温账，保证 `zone_change WHERE state='formal'`
        # 的行数 == 实际改温次数（count_formal_changes 同口径）。
        conn.commit()
    except ZoneRejected as e:
        conn.rollback()
        record_rejection(rack_no, e.code, str(e), actor, getattr(e, "payload", None), path="bind")
        raise
    except sqlite3.IntegrityError as e:
        conn.rollback()
        record_rejection(rack_no, CODE_RACE_CONFLICT, f"{CODE_RACE_CONFLICT}: {e}", actor,
                          {"error": str(e)}, path="bind")
        raise ZoneRejected(CODE_RACE_CONFLICT, f"并发首绑命中唯一约束，已回滚：{e}") from e
    finally:
        conn.close()
    return {"ok": True, "path": "bind", "rack_no": rack_no, "zone_code": target,
            "binding_no": binding_no, "change_no": change_no}


def change_zone_alpha(payload: dict[str, Any], actor: str) -> dict[str, Any]:
    """甲路径：缺解绑/已双挂 → 整笔拒写；健康架同事务新绑+旧解绑审计双写。"""
    p = dict(payload or {})
    rack = _resolve_rack(p.get("rack_no") or p.get("rack_id"))
    if rack is None:
        raise ZoneRejected(CODE_RACK_NOT_FOUND,
                           f"架不存在: {p.get('rack_no') or p.get('rack_id')}")
    rack_no = rack["rack_no"]
    target = _require_zone(p.get("zone_code"))
    note = str(p.get("note") or "")
    actor = actor or "system"

    # 写前审计联查：历史半写/双挂架一律同码拒写，不允许在撕裂状态上继续叠加
    entry = rack_report(rack_no)
    if entry["health"] == "broken":
        msg = (f"{entry['code']}: 架 {rack_no} 温区审计联查异常（{entry['summary']}），"
               "甲路径整笔拒写新绑")
        record_rejection(rack_no, entry["code"], msg, actor,
                         {"codes": entry["codes"], "missing_unbind": entry["missing_unbind"]},
                         path="alpha")
        raise ZoneRejected(entry["code"], msg, payload=entry)

    conn = _connect_immediate()
    try:
        conn.execute("BEGIN IMMEDIATE")
        applied = _apply_swap(conn, rack_no=rack_no, target=target, actor=actor,
                              note=note, path="alpha")
        conn.commit()
    except ZoneRejected as e:
        conn.rollback()
        record_rejection(rack_no, e.code, str(e), actor, getattr(e, "payload", None), path="alpha")
        raise
    except sqlite3.IntegrityError as e:
        conn.rollback()
        record_rejection(rack_no, CODE_RACE_CONFLICT, f"{CODE_RACE_CONFLICT}: {e}", actor,
                          {"error": str(e)}, path="alpha")
        raise ZoneRejected(CODE_RACE_CONFLICT,
                           f"{CODE_RACE_CONFLICT}: 并发改温命中写锁/唯一约束，已整笔回滚") from e
    except Exception as e:  # 解绑审计伴生写入失败等：按缺解绑半写拒绝，正式零增
        conn.rollback()
        record_rejection(rack_no, CODE_UNBIND_MISSING,
                         f"{CODE_UNBIND_MISSING}: 改温同事务双写失败，整笔回滚：{e}",
                         actor, {"error": repr(e)}, path="alpha")
        raise ZoneRejected(CODE_UNBIND_MISSING,
                           f"{CODE_UNBIND_MISSING}: 旧温区解绑审计未落，改温整笔拒写（{e}）") from e
    finally:
        conn.close()

    return {"ok": True, "path": "alpha", "rack_no": rack_no,
            "formal_change_count": count_formal_changes(rack_no), **applied}


# --------------------------------------------------------------------------- 乙路径凭证

def create_zone_intent(payload: dict[str, Any], actor: str) -> dict[str, Any]:
    """乙路径第一步：改温意图写入审计账册 + 物化独立凭证；正式零增。"""
    p = dict(payload or {})
    rack = _resolve_rack(p.get("rack_no") or p.get("rack_id"))
    if rack is None:
        raise ZoneRejected(CODE_RACK_NOT_FOUND,
                           f"架不存在: {p.get('rack_no') or p.get('rack_id')}")
    rack_no = rack["rack_no"]
    target = _require_zone(p.get("zone_code"))
    note = str(p.get("note") or "")
    actor = actor or "system"

    entry = rack_report(rack_no)
    if entry["health"] == "broken":
        msg = (f"{entry['code']}: 架 {rack_no} 温区审计联查异常（{entry['summary']}），"
               "乙路径意图不予入账")
        record_rejection(rack_no, entry["code"], msg, actor,
                         {"codes": entry["codes"]}, path="beta-intent")
        raise ZoneRejected(entry["code"], msg, payload=entry)

    old_zone = entry["active_zones"][0]["zone_code"] if entry["active_zones"] else None
    voucher_no = _new_no("VCH")
    ts = now_iso()
    with connect() as conn:
        cur = conn.execute(
            "INSERT INTO zone_change_voucher("
            "voucher_no, rack_no, old_zone_code, new_zone_code, status, intent_detail, "
            "actor, note, created_at, updated_at) "
            "VALUES (?,?,?,?, '待升正', ?, ?, ?, ?, ?)",
            (voucher_no, rack_no, old_zone, target,
             json.dumps(p, ensure_ascii=False), actor, note, ts, ts),
        )
        voucher_id = int(cur.lastrowid)
        conn.commit()

    db_audit("zone_change_voucher", voucher_id, "zone_change_intent",
            json.dumps({"op": "zone_change_intent", "code": CODE_VOUCHER_PENDING,
                        "voucher_no": voucher_no, "rack_no": rack_no,
                        "old_zone_code": old_zone, "new_zone_code": target,
                        "note": note}, ensure_ascii=False),
            actor)

    return {"ok": True, "path": "beta", "voucher": get_voucher(voucher_no),
            "formal_change_count": count_formal_changes(rack_no)}


def promote_voucher(voucher_no: str, actor: str) -> dict[str, Any]:
    """乙路径第二步（升正）：凭证驱动同事务双写；升正后 flips 改读新温集合。"""
    voucher = get_voucher(voucher_no)
    if voucher is None:
        raise ZoneRejected(CODE_VOUCHER_NOT_FOUND, f"凭证不存在: {voucher_no}")
    if voucher["status"] == "已升正":
        raise ZoneRejected(CODE_VOUCHER_PROMOTED, f"凭证 {voucher_no} 已升正，不得重复升正")
    if voucher["status"] != "待升正":
        raise ZoneRejected(CODE_VOUCHER_CLOSED, f"凭证 {voucher_no} 状态为 {voucher['status']}")

    rack_no = voucher["rack_no"]
    target = _require_zone(voucher["new_zone_code"])
    actor = actor or voucher.get("actor") or "system"

    conn = _connect_immediate()
    try:
        conn.execute("BEGIN IMMEDIATE")
        vrow = conn.execute(
            "SELECT * FROM zone_change_voucher WHERE voucher_no=?", (voucher_no,)).fetchone()
        if vrow is None:
            raise ZoneRejected(CODE_VOUCHER_NOT_FOUND, f"凭证不存在: {voucher_no}")
        if vrow["status"] == "已升正":
            raise ZoneRejected(CODE_VOUCHER_PROMOTED, f"凭证 {voucher_no} 已被其他会话升正")
        applied = _apply_swap(conn, rack_no=rack_no, target=target, actor=actor,
                              note=voucher.get("note") or "", path="beta",
                              voucher_no=voucher_no)
        ts = now_iso()
        conn.execute(
            "UPDATE zone_change_voucher SET status='已升正', promoted_at=?, "
            "promotion_change_no=?, updated_at=? WHERE id=?",
            (ts, applied["change_no"], ts, vrow["id"]),
        )
        conn.commit()
    except ZoneRejected as e:
        conn.rollback()
        record_rejection(rack_no, e.code, str(e), actor, getattr(e, "payload", None),
                          path="beta-promote")
        raise
    except sqlite3.IntegrityError as e:
        conn.rollback()
        record_rejection(rack_no, CODE_RACE_CONFLICT, f"{CODE_RACE_CONFLICT}: {e}", actor,
                          {"error": str(e)}, path="beta-promote")
        raise ZoneRejected(CODE_RACE_CONFLICT,
                           f"{CODE_RACE_CONFLICT}: 凭证升正并发冲突，已整笔回滚") from e
    except Exception as e:
        conn.rollback()
        record_rejection(rack_no, CODE_UNBIND_MISSING,
                         f"{CODE_UNBIND_MISSING}: 凭证升正双写失败，整笔回滚：{e}",
                         actor, {"error": repr(e)}, path="beta-promote")
        raise ZoneRejected(CODE_UNBIND_MISSING,
                           f"{CODE_UNBIND_MISSING}: 升正缺旧区解绑审计，整笔拒写（{e}）") from e
    finally:
        conn.close()

    return {"ok": True, "path": "beta-promote", "voucher": get_voucher(voucher_no),
            "rack_no": rack_no, "readiness": patrol_readiness(rack_no), **applied}
