"""认证服务：注册、登录、JWT 签发与刷新。

本模块只处理账号认证相关逻辑，不涉及具体业务域数据。
"""

from __future__ import annotations

from datetime import datetime, timezone

import jwt
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from app.core.constants import Roles
from app.core.exceptions import ConflictError, ForbiddenError, UnauthorizedError
from app.core.security import (
    create_access_token,
    create_refresh_token,
    decode_token,
    hash_password,
    verify_password,
)
from app.database.postgres.models import User
from app.schemas.auth import LoginRequest, RegisterRequest, TokenResponse
from app.schemas.user import UserOut


class AuthService:
    """账号认证服务。"""

    def __init__(self, db: Session) -> None:
        """初始化认证服务。"""
        self.db = db

    # ------------------------------------------------------------------ 查询
    def _find_by_identity(self, identity: str) -> User | None:
        """按用户名或邮箱（不区分大小写）查询用户。"""
        value = identity.strip()
        stmt = (
            select(User)
            .where(
                or_(
                    func.lower(User.username) == value.lower(),
                    func.lower(User.email) == value.lower(),
                )
            )
            .limit(1)
        )
        return self.db.execute(stmt).scalar_one_or_none()

    # ------------------------------------------------------------------ 注册
    def register(self, payload: RegisterRequest) -> TokenResponse:
        """注册新账号。公开注册强制角色为 customer。"""
        username = payload.username.strip()
        email = payload.email.strip().lower()
        existing = self._find_by_identity(username) or self._find_by_identity(email)
        if existing is not None:
            if existing.username.lower() == username.lower():
                raise ConflictError("用户名已被注册")
            raise ConflictError("邮箱已被注册")

        user = User(
            username=username,
            email=email,
            hashed_password=hash_password(payload.password),
            full_name=(payload.full_name or None),
            phone=(payload.phone or None),
            role=Roles.CUSTOMER,
            is_active=True,
            last_login_at=datetime.now(timezone.utc),
        )
        self.db.add(user)
        self.db.commit()
        self.db.refresh(user)
        return self._issue_tokens(user)

    # ------------------------------------------------------------------ 登录
    def login(self, payload: LoginRequest) -> TokenResponse:
        """用户名/邮箱 + 密码登录，成功后更新最后登录时间。"""
        user = self._find_by_identity(payload.username)
        if user is None or not verify_password(payload.password, user.hashed_password):
            raise UnauthorizedError("用户名或密码错误")
        if not user.is_active:
            raise ForbiddenError("账号已被禁用，请联系管理员")

        user.last_login_at = datetime.now(timezone.utc)
        self.db.commit()
        self.db.refresh(user)
        return self._issue_tokens(user)

    # ------------------------------------------------------------------ 刷新
    def refresh(self, refresh_token: str) -> TokenResponse:
        """校验 refresh token 并签发新的令牌对。"""
        try:
            payload = decode_token(refresh_token, expected_type="refresh")
        except jwt.ExpiredSignatureError as exc:
            raise UnauthorizedError("刷新令牌已过期，请重新登录") from exc
        except jwt.PyJWTError as exc:
            raise UnauthorizedError("无效的刷新令牌") from exc

        try:
            user_id = int(payload.get("sub", 0))
        except (TypeError, ValueError) as exc:
            raise UnauthorizedError("无效的刷新令牌") from exc
        user = self.db.get(User, user_id)
        if user is None:
            raise UnauthorizedError("用户不存在")
        if not user.is_active:
            raise ForbiddenError("账号已被禁用")
        return self._issue_tokens(user)

    # ------------------------------------------------------------------ 登出
    def logout(self) -> str:
        """无状态 JWT 登出（客户端丢弃令牌即可）。"""
        return "已退出登录"

    # ------------------------------------------------------------------ 内部
    def _issue_tokens(self, user: User) -> TokenResponse:
        """为用户签发 access/refresh token 并返回用户信息。"""
        return TokenResponse(
            access_token=create_access_token(user.id, role=user.role),
            refresh_token=create_refresh_token(user.id),
            token_type="bearer",
            user=UserOut.model_validate(user),
        )
