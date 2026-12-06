# -*- coding: utf-8 -*-
"""Framework-agnostic handlers; adapters translate Request/Response."""
from __future__ import annotations

import json
import re
from importlib import import_module
from pathlib import Path
import os
from urllib.parse import unquote

from auth import ensure_users, login, user_of
from db import ensure_db
from seed import seed_data
from session_util import COOKIE, TOKEN_HDR, current_user, require_login, require_write
from services.policy import policy_bundle
from services import GATE_MOD
from services.zone_svc import ZoneRejected, CODE_RACK_NOT_FOUND, CODE_VOUCHER_NOT_FOUND

FRONTEND = Path(os.environ.get("LAB_FRONTEND") or str(Path(__file__).resolve().parents[1] / "frontend"))


def boot() -> None:
    ensure_users()
    ensure_db()
    seed_data()
    # 温区改绑双写域：建表 + 温区目录幂等播种
    from services import zone_svc
    zone_svc.bootstrap()


def _zone_error_response(e: ZoneRejected):
    """温区域统一错误响应：列表/详情/队列/写口同一拒因码。"""
    status = 404 if e.code in (CODE_RACK_NOT_FOUND, CODE_VOUCHER_NOT_FOUND) else 400
    payload = {
        "error": str(e),
        "code": e.code,
        "reject_code": e.code,
        "detail": getattr(e, "payload", None) or {},
    }
    return json_bytes(payload, status) + (None, None, None)


def json_bytes(data, status: int = 200):
    return status, json.dumps(data, ensure_ascii=False).encode("utf-8"), "application/json; charset=utf-8"


def html_bytes(name: str):
    path = FRONTEND / name
    if not path.is_file():
        return 404, b"not found", "text/plain"
    return 200, path.read_text(encoding="utf-8").encode("utf-8"), "text/html; charset=utf-8"


def static_bytes(rel: str):
    base = FRONTEND.resolve()
    fp = (FRONTEND / rel).resolve()
    if not str(fp).startswith(str(base)) or not fp.is_file():
        return 404, b"not found", "text/plain"
    ctype = "application/octet-stream"
    if fp.suffix == ".css":
        ctype = "text/css; charset=utf-8"
    elif fp.suffix == ".js":
        ctype = "application/javascript; charset=utf-8"
    return 200, fp.read_bytes(), ctype


def handle(method: str, path: str, body: dict | None, cookies: dict, headers: dict, path_params: dict | None = None):
    """Return (status, body_bytes, content_type, set_cookie|None, del_cookie|None, redirect|None)."""
    class R:
        pass
    req = R()
    req.cookies = cookies or {}
    req.headers = headers or {}
    req.json_body = body or {}
    req.query = {}
    if "?" in path:
        path, qs = path.split("?", 1)
        for part in qs.split("&"):
            if "=" in part:
                k, v = part.split("=", 1)
                # 真实 HTTP/前端 encodeURIComponent 会百分号编码中文查询值，
                # 必须解码（直接调 handle 的测试可能传裸中文，unquote 对裸串幂等）
                req.query[unquote(k)] = unquote(v)

    path_params = path_params or {}

    def _user():
        return current_user(req)

    if method == "GET" and path == "/login":
        st, b, ct = html_bytes("login.html")
        return st, b, ct, None, None, None
    if method == "GET" and path in ("/", ""):
        if not _user():
            return 302, b"", "text/plain", None, None, "/login"
        # first page
        from services import FIRST_PAGE
        st, b, ct = html_bytes(f"{FIRST_PAGE}.html")
        return st, b, ct, None, None, None
    if method == "GET" and path.endswith(".html"):
        if not _user():
            return 302, b"", "text/plain", None, None, "/login"
        st, b, ct = html_bytes(path.lstrip("/"))
        return st, b, ct, None, None, None
    if method == "GET" and path.startswith("/static/"):
        st, b, ct = static_bytes(path[len("/static/"):])
        return st, b, ct, None, None, None

    if method == "POST" and path == "/api/login":
        token = login(str((body or {}).get("username") or ""), str((body or {}).get("password") or ""))
        if not token:
            return json_bytes({"error": "用户名或密码错误"}, 401) + (None, None, None)
        st, b, ct = json_bytes({"ok": True, "user": user_of(token), "token": token})
        return st, b, ct, (COOKIE, token), None, None
    if method == "POST" and path == "/api/logout":
        st, b, ct = json_bytes({"ok": True})
        return st, b, ct, None, COOKIE, None
    if method == "GET" and path == "/api/me":
        try:
            u = require_login(req)
        except PermissionError:
            return json_bytes({"error": "未登录"}, 401) + (None, None, None)
        return json_bytes({"user": u}) + (None, None, None)
    if method == "GET" and path == "/api/policy":
        try:
            require_login(req)
        except PermissionError:
            return json_bytes({"error": "未登录"}, 401) + (None, None, None)
        return json_bytes(policy_bundle()) + (None, None, None)

    gate = import_module(f"services.{GATE_MOD}")
    if method == "GET" and path.startswith("/api/gate/snapshot"):
        try:
            require_login(req)
        except PermissionError:
            return json_bytes({"error": "未登录"}, 401) + (None, None, None)
        return json_bytes(gate.snapshot(req.query.get("ref") or req.query.get("batch_no") or "")) + (None, None, None)
    if method == "GET" and path == "/api/gate/triage":
        try:
            require_login(req)
        except PermissionError:
            return json_bytes({"error": "未登录"}, 401) + (None, None, None)
        return json_bytes(gate.triage()) + (None, None, None)
    if method == "GET" and path == "/api/gate/board":
        try:
            require_login(req)
        except PermissionError:
            return json_bytes({"error": "未登录"}, 401) + (None, None, None)
        return json_bytes(gate.board()) + (None, None, None)
    if method == "GET" and path == "/api/gate/zone-audit":
        try:
            require_login(req)
        except PermissionError:
            return json_bytes({"error": "未登录"}, 401) + (None, None, None)
        return json_bytes(gate.zone_audit(
            req.query.get("ref") or req.query.get("rack_no") or "")) + (None, None, None)

    # ===== 温区改绑双写域：目录 / 列表联查 / 详情 / 审计附页 / 甲·乙写口 =====
    racks_mod = import_module("services.racks_svc")

    if method == "GET" and path == "/api/racks/zone-catalog":
        try:
            require_login(req)
        except PermissionError:
            return json_bytes({"error": "未登录"}, 401) + (None, None, None)
        return json_bytes({"items": racks_mod.zone_catalog()}) + (None, None, None)

    if method == "GET" and path == "/api/racks/zone-audit":
        try:
            require_login(req)
        except PermissionError:
            return json_bytes({"error": "未登录"}, 401) + (None, None, None)
        return json_bytes(racks_mod.zone_audit(
            req.query.get("ref") or req.query.get("rack_no") or "")) + (None, None, None)

    if method == "GET" and path == "/api/racks/zone-view":
        try:
            require_login(req)
        except PermissionError:
            return json_bytes({"error": "未登录"}, 401) + (None, None, None)
        try:
            data = racks_mod.zone_view(
                req.query.get("rack_no") or req.query.get("ref") or req.query.get("id"))
        except ZoneRejected as e:
            return _zone_error_response(e)
        return json_bytes(data) + (None, None, None)

    if method == "GET" and path == "/api/racks/zone-vouchers":
        try:
            require_login(req)
        except PermissionError:
            return json_bytes({"error": "未登录"}, 401) + (None, None, None)
        status_filter = req.query.get("status") or None
        return json_bytes({"items": racks_mod.list_zone_vouchers(status_filter)}) + (None, None, None)

    m_rack_detail = re.fullmatch(r"/api/racks/(\d+)", path)
    if method == "GET" and m_rack_detail:
        try:
            require_login(req)
        except PermissionError:
            return json_bytes({"error": "未登录"}, 401) + (None, None, None)
        detail = racks_mod.get_detail(int(m_rack_detail.group(1)))
        if detail is None:
            return json_bytes({"error": "架不存在", "code": CODE_RACK_NOT_FOUND}, 404) + (None, None, None)
        return json_bytes({"item": detail}) + (None, None, None)

    if method == "POST" and path == "/api/racks/zone-bind":
        try:
            u = require_write(req)
        except PermissionError as e:
            return json_bytes({"error": str(e)}, 403) + (None, None, None)
        try:
            res = racks_mod.bind_zone(body or {}, u["username"])
        except ZoneRejected as e:
            return _zone_error_response(e)
        return json_bytes(res) + (None, None, None)

    if method == "POST" and path == "/api/racks/zone-change":
        # 甲路径：同事务新绑 + 旧区解绑审计；缺解绑整笔拒写新绑
        try:
            u = require_write(req)
        except PermissionError as e:
            return json_bytes({"error": str(e)}, 403) + (None, None, None)
        try:
            res = racks_mod.change_zone(body or {}, u["username"])
        except ZoneRejected as e:
            return _zone_error_response(e)
        # 成功体显式 code=None：与错误体同构，前端/测试统一按 code 判拒因
        return json_bytes({"code": None, **res}) + (None, None, None)

    if method == "POST" and path == "/api/racks/zone-intent":
        # 乙路径第一步：意图入审计账册 + 独立凭证，正式零增
        try:
            u = require_write(req)
        except PermissionError as e:
            return json_bytes({"error": str(e)}, 403) + (None, None, None)
        try:
            res = racks_mod.create_zone_intent(body or {}, u["username"])
        except ZoneRejected as e:
            return _zone_error_response(e)
        return json_bytes(res) + (None, None, None)

    m_promote = re.fullmatch(r"/api/racks/zone-vouchers/([^/]+)/promote", path)
    if method == "POST" and m_promote:
        # 乙路径第二步：凭证升正，复用同一套同事务双写
        try:
            u = require_write(req)
        except PermissionError as e:
            return json_bytes({"error": str(e)}, 403) + (None, None, None)
        try:
            res = racks_mod.promote_zone_voucher(m_promote.group(1), u["username"])
        except ZoneRejected as e:
            return _zone_error_response(e)
        return json_bytes(res) + (None, None, None)

    from services import API_MAP
    for slug, modname in API_MAP.items():
        base = f"/api/{slug}"
        if path == base and method == "GET":
            try:
                require_login(req)
            except PermissionError:
                return json_bytes({"error": "未登录"}, 401) + (None, None, None)
            svc = import_module(f"services.{modname}")
            return json_bytes({"items": svc.list_items()}) + (None, None, None)
        if path == base + "/summary" and method == "GET":
            try:
                require_login(req)
            except PermissionError:
                return json_bytes({"error": "未登录"}, 401) + (None, None, None)
            svc = import_module(f"services.{modname}")
            return json_bytes(svc.summarize()) + (None, None, None)
        if path == base and method == "POST":
            try:
                u = require_write(req)
            except PermissionError as e:
                return json_bytes({"error": str(e)}, 403) + (None, None, None)
            svc = import_module(f"services.{modname}")
            try:
                item = svc.create_item(body or {}, u["username"])
            except ValueError as e:
                return json_bytes(
                    {"error": str(e), "code": getattr(e, "code", None)}, 400
                ) + (None, None, None)
            return json_bytes({"item": item}) + (None, None, None)
        if path.startswith(base + "/") and path.endswith("/status") and method == "POST":
            try:
                u = require_write(req)
            except PermissionError as e:
                return json_bytes({"error": str(e)}, 403) + (None, None, None)
            parts = path.strip("/").split("/")
            # api/{slug}/{id}/status
            try:
                item_id = int(parts[2])
            except Exception:
                return json_bytes({"error": "bad id"}, 400) + (None, None, None)
            svc = import_module(f"services.{modname}")
            try:
                item = svc.update_status(item_id, str((body or {}).get("status") or ""), u["username"])
            except ValueError as e:
                return json_bytes(
                    {"error": str(e), "code": getattr(e, "code", None)}, 400
                ) + (None, None, None)
            return json_bytes({"item": item}) + (None, None, None)

    return 404, b"not found", "text/plain", None, None, None
