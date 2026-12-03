"""全局依赖注入：数据库会话、当前用户、角色校验、分页参数。"""

from __future__ import annotations

from typing import Annotated, Callable, Generator

import jwt
from fastapi import Depends, Query
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.orm import Session

from app.core.constants import MAX_PAGE_SIZE, Roles
from app.core.exceptions import ForbiddenError, UnauthorizedError
from app.core.security import decode_token
from app.database.postgres.connection import get_session_factory
from app.database.postgres.models import User

bearer_scheme = HTTPBearer(auto_error=False, description="Bearer JWT")


def get_db() -> Generator[Session, None, None]:
    """请求级数据库会话。"""
    session = get_session_factory()()
    try:
        yield session
    finally:
        session.close()


DbSession = Annotated[Session, Depends(get_db)]


def _resolve_user(token: str | None, db: Session) -> User:
    if not token:
        raise UnauthorizedError("缺少访问令牌")
    try:
        payload = decode_token(token, expected_type="access")
    except jwt.ExpiredSignatureError as exc:
        raise UnauthorizedError("登录已过期，请重新登录") from exc
    except jwt.PyJWTError as exc:
        raise UnauthorizedError("无效的访问令牌") from exc
    user = db.get(User, int(payload.get("sub", 0)))
    if user is None:
        raise UnauthorizedError("用户不存在")
    if not user.is_active:
        raise ForbiddenError("账号已被禁用")
    return user


def get_current_user(
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(bearer_scheme)],
    db: DbSession,
) -> User:
    token = credentials.credentials if credentials else None
    return _resolve_user(token, db)


def get_optional_current_user(
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(bearer_scheme)],
    db: DbSession,
) -> User | None:
    if credentials is None:
        return None
    try:
        return _resolve_user(credentials.credentials, db)
    except (UnauthorizedError, ForbiddenError):
        return None


CurrentUser = Annotated[User, Depends(get_current_user)]
OptionalUser = Annotated[User | None, Depends(get_optional_current_user)]


def require_roles(*roles: str) -> Callable[[User], User]:
    """生成角色校验依赖：``Depends(require_roles(Roles.ADMIN))``。"""

    def _checker(user: CurrentUser) -> User:
        if user.role not in roles:
            raise ForbiddenError(f"需要角色: {', '.join(roles)}")
        return user

    return _checker


AdminUser = Annotated[User, Depends(require_roles(Roles.ADMIN))]
StaffUser = Annotated[User, Depends(require_roles(Roles.ADMIN, Roles.AGENT))]


class PaginationParams:
    def __init__(
        self,
        page: int = Query(1, ge=1, description="页码"),
        page_size: int = Query(10, ge=1, le=MAX_PAGE_SIZE, description="每页数量"),
    ) -> None:
        self.page = page
        self.page_size = page_size


Pagination = Annotated[PaginationParams, Depends(PaginationParams)]
