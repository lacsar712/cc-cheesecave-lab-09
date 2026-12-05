# -*- coding: utf-8 -*-
from __future__ import annotations
import os
from starlette.applications import Starlette
from starlette.requests import Request
from starlette.responses import RedirectResponse, Response
from starlette.routing import Route
import uvicorn
from http_core import boot, handle

PORT = int(os.environ.get("CHEESECAVE_PORT") or "14100")


async def all_routes(request: Request):
    path = request.url.path
    if request.url.query:
        path = path + "?" + request.url.query
    body = None
    if request.method == "POST":
        try:
            body = await request.json()
        except Exception:
            body = {}
    st, b, ct, set_c, del_c, redir = handle(
        request.method, path, body, dict(request.cookies), {k: v for k, v in request.headers.items()}
    )
    if redir:
        return RedirectResponse(redir, status_code=302)
    resp = Response(b, status_code=st, media_type=ct)
    if set_c:
        resp.set_cookie(set_c[0], set_c[1], httponly=True, path="/", max_age=12 * 3600)
    if del_c:
        resp.delete_cookie(del_c, path="/")
    return resp


def create_app() -> Starlette:
    boot()
    return Starlette(routes=[Route("/{path:path}", all_routes, methods=["GET", "POST"]), Route("/", all_routes, methods=["GET", "POST"])])


def main() -> None:
    uvicorn.run(create_app(), host="0.0.0.0", port=PORT, log_level="info")


if __name__ == "__main__":
    main()
