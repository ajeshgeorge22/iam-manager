"""Errors in RFC 9457 problem format. Internal details stay in the log."""

import structlog
from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from redis.exceptions import RedisError
from sqlalchemy.exc import InterfaceError, OperationalError
from starlette.exceptions import HTTPException

log = structlog.get_logger()


class Problem(Exception):
    def __init__(self, status: int, title: str, detail: str = "", reasons: list[str] | None = None) -> None:
        super().__init__(title)
        self.status, self.title, self.detail, self.reasons = status, title, detail, reasons or []


def _reply(status: int, title: str, detail: str = "", **extra: object) -> JSONResponse:
    body = {"type": "about:blank", "title": title, "status": status, "detail": detail, **extra}
    headers = {"WWW-Authenticate": "Bearer"} if status == 401 else None
    return JSONResponse(body, status, headers=headers, media_type="application/problem+json")


def install(app: FastAPI) -> None:
    @app.exception_handler(Problem)
    async def problem(_: Request, exc: Problem) -> JSONResponse:
        return _reply(exc.status, exc.title, exc.detail, reasons=exc.reasons)

    @app.exception_handler(HTTPException)
    async def http(_: Request, exc: HTTPException) -> JSONResponse:
        return _reply(exc.status_code, str(exc.detail))

    @app.exception_handler(RequestValidationError)
    async def invalid(_: Request, exc: RequestValidationError) -> JSONResponse:
        errors = [{"field": ".".join(str(p) for p in e["loc"][1:]), "problem": e["msg"]} for e in exc.errors()]
        return _reply(422, "The request is not valid", errors=errors)

    async def unavailable(request: Request, exc: Exception) -> JSONResponse:
        log.error("dependency_unavailable", path=request.url.path, error=type(exc).__name__)
        return _reply(503, "A service this page needs is not available", "Try again in a moment.")

    for kind in (RedisError, OperationalError, InterfaceError):
        app.add_exception_handler(kind, unavailable)

    @app.exception_handler(Exception)
    async def unexpected(request: Request, exc: Exception) -> JSONResponse:
        log.exception("unhandled_error", path=request.url.path)
        return _reply(500, "Something went wrong", "The error was logged.")
