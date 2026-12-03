"""全局异常定义。

业务异常统一继承 ``AppException``，由 ``exception_handler`` 转成
``{"code": ..., "message": ..., "data": None}`` 响应。
"""

from __future__ import annotations

from typing import Any


class AppException(Exception):
    status_code: int = 400
    code: int = 40000
    message: str = "请求处理失败"

    def __init__(
        self,
        message: str | None = None,
        *,
        code: int | None = None,
        status_code: int | None = None,
        data: Any = None,
    ) -> None:
        self.message = message or self.__class__.message
        self.code = code if code is not None else self.__class__.code
        self.status_code = (
            status_code if status_code is not None else self.__class__.status_code
        )
        self.data = data
        super().__init__(self.message)


class ValidationError(AppException):
    status_code = 422
    code = 42200
    message = "参数校验失败"


class UnauthorizedError(AppException):
    status_code = 401
    code = 40100
    message = "未认证或登录已过期"


class ForbiddenError(AppException):
    status_code = 403
    code = 40300
    message = "没有权限执行该操作"


class NotFoundError(AppException):
    status_code = 404
    code = 40400
    message = "资源不存在"


class ConflictError(AppException):
    status_code = 409
    code = 40900
    message = "资源冲突"


class BusinessError(AppException):
    status_code = 400
    code = 40000
    message = "业务处理失败"


class ApprovalRequiredError(AppException):
    status_code = 409
    code = 40901
    message = "该操作需要人工审批"


class ServiceUnavailableError(AppException):
    status_code = 503
    code = 50300
    message = "依赖服务不可用"
