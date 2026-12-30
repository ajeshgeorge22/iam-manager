"""One small stylesheet and page frame for both sample portals."""

import secrets
from html import escape
from typing import Any

from fastapi import FastAPI, Request
from fastapi.responses import HTMLResponse
from starlette.middleware.base import RequestResponseEndpoint
from starlette.responses import Response

STYLE = """
:root{color-scheme:dark}*{box-sizing:border-box}body{margin:0;background:#0e0f13;color:#ececf1;font:16px/1.5 system-ui,"Segoe UI",sans-serif}
main{max-width:720px;margin:0 auto;padding:48px 20px}header{border-bottom:1px solid #2a2c35;padding:16px 20px;font-weight:600}header span{color:#a5a7b4;font-weight:400;margin-left:12px}
h1{font-size:28px;line-height:1.2;margin:0 0 8px}p{margin:0 0 16px;color:#c4c5d0}.actions{display:flex;flex-wrap:wrap;gap:12px;margin:24px 0}
a.button,button{display:inline-block;border:1px solid #4a4d5a;border-radius:6px;padding:10px 16px;background:none;color:#ececf1;font:inherit;font-weight:600;text-decoration:none;cursor:pointer}
a.main,button.main{background:#6d4be0;border-color:#6d4be0;color:#fff}a.button:focus-visible,button:focus-visible{outline:2px solid #a08cf5;outline-offset:2px}
table{width:100%;border-collapse:collapse;margin:8px 0 28px}th,td{text-align:left;padding:10px 0;border-bottom:1px solid #2a2c35;vertical-align:top}th{color:#a5a7b4;font-weight:500}
.yes{color:#3fc56b}.no{color:#ff7a7a}h2{font-size:18px;margin:28px 0 4px}code{font-family:ui-monospace,Consolas,monospace;font-size:14px;overflow-wrap:anywhere}
"""


def page(site: str, title: str, body: str, status: int = 200) -> HTMLResponse:
    return HTMLResponse(f'<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width"><title>{escape(title)} | {escape(site)}</title>'
                        f'<link rel="stylesheet" href="/style.css"><header>{escape(site)}<span>Lab sample, invented company</span></header><main><h1>{escape(title)}</h1>{body}</main></html>', status)


def table(head: list[str], rows: list[list[str]]) -> str:
    """Cells are HTML and must already be escaped."""
    return "<table><tr>" + "".join(f"<th>{escape(h)}</th>" for h in head) + "</tr>" + "".join("<tr>" + "".join(f"<td>{c}</td>" for c in r) + "</tr>" for r in rows) + "</table>"


def protect(app: FastAPI) -> None:
    @app.get("/style.css", include_in_schema=False)
    def style() -> Response:
        return Response(STYLE, media_type="text/css")

    @app.middleware("http")
    async def headers(request: Request, next_step: RequestResponseEndpoint) -> Response:
        reply = await next_step(request)
        reply.headers.update({"Content-Security-Policy": "default-src 'none'; style-src 'self'; form-action 'self' http://localhost:8080; frame-ancestors 'none'; base-uri 'none'",
                              "X-Content-Type-Options": "nosniff", "Referrer-Policy": "no-referrer", "Cache-Control": "no-store"})
        return reply


class Sessions:
    """Server-side sessions. The browser holds only a random reference."""

    def __init__(self, cookie: str) -> None:
        self.cookie = cookie
        self.data: dict[str, dict[str, Any]] = {}

    def new(self, reply: Response, value: dict[str, Any]) -> None:
        key = secrets.token_urlsafe(32)
        if len(self.data) > 500:
            self.data.pop(next(iter(self.data)))
        self.data[key] = value
        reply.set_cookie(self.cookie, key, httponly=True, samesite="lax", max_age=1800)

    def get(self, request: Request) -> dict[str, Any] | None:
        return self.data.get(request.cookies.get(self.cookie, ""))

    def end(self, request: Request) -> dict[str, Any] | None:
        return self.data.pop(request.cookies.get(self.cookie, ""), None)
