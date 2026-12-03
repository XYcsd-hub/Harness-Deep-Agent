"""全局异常处理器：把异常统一转换为标准响应结构。"""

from __future__ import annotations

import logging

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse

from app.core.config import settings
from app.core.exceptions import AppException
from app.core.response import fail

logger = logging.getLogger(__name__)


def register_exception_handlers(app: FastAPI) -> None:
    @app.exception_handler(AppException)
    async def _app_exception_handler(request: Request, exc: AppException):
        logger.warning(
            "业务异常 %s %s -> %s(%s): %s",
            request.method,
            request.url.path,
            exc.__class__.__name__,
            exc.status_code,
            exc.message,
        )
        return JSONResponse(
            status_code=exc.status_code,
            content=fail(exc.message, code=exc.code, data=exc.data),
        )

    @app.exception_handler(RequestValidationError)
    async def _validation_handler(request: Request, exc: RequestValidationError):
        details = []
        for error in exc.errors():
            location = ".".join(str(part) for part in error.get("loc", ()))
            details.append({"field": location, "message": error.get("msg", "")})
        return JSONResponse(
            status_code=422,
            content=fail("参数校验失败", code=42200, data=details),
        )

    @app.exception_handler(Exception)
    async def _unhandled_handler(request: Request, exc: Exception):
        logger.exception(
            "未处理异常 %s %s", request.method, request.url.path
        )
        message = "服务器内部错误" if not settings.debug else f"{type(exc).__name__}: {exc}"
        return JSONResponse(status_code=500, content=fail(message, code=50000))
