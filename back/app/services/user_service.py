"""用户服务：后台用户查询、创建、更新、删除与密码重置。"""

from __future__ import annotations

import secrets
from typing import Sequence

from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from app.core.constants import Roles
from app.core.exceptions import BusinessError, ConflictError, NotFoundError
from app.core.security import hash_password
from app.database.postgres.models import User
from app.database.postgres.repositories.base import BaseRepository
from app.schemas.user import UserCreate, UserUpdate


class UserRepository(BaseRepository[User]):
    """用户数据访问。"""

    model = User


class UserService:
    """用户管理业务逻辑。"""

    def __init__(self, db: Session) -> None:
        """初始化用户服务。"""
        self.db = db
        self.repo = UserRepository(db)

    # ------------------------------------------------------------------ 查询
    def list_users(
        self,
        *,
        page: int = 1,
        page_size: int = 10,
        keyword: str | None = None,
        role: str | None = None,
        is_active: bool | None = None,
    ) -> tuple[Sequence[User], int]:
        """分页查询用户，支持关键字（用户名/邮箱/姓名）、角色与状态过滤。"""
        conditions = []
        if keyword:
            pattern = f"%{keyword.strip()}%"
            conditions.append(
                or_(
                    User.username.ilike(pattern),
                    User.email.ilike(pattern),
                    User.full_name.ilike(pattern),
                )
            )
        if role:
            conditions.append(User.role == role)
        if is_active is not None:
            conditions.append(User.is_active.is_(is_active))

        stmt = select(User).where(*conditions)
        count_stmt = select(func.count(User.id)).where(*conditions)
        total = self.db.execute(count_stmt).scalar_one()
        stmt = (
            stmt.order_by(User.id.desc())
            .offset((max(page, 1) - 1) * page_size)
            .limit(page_size)
        )
        return self.db.execute(stmt).scalars().all(), total

    def get_user(self, user_id: int) -> User:
        """按 ID 获取用户，不存在抛 NotFoundError。"""
        return self.repo.get_or_404(user_id, f"用户不存在: {user_id}")

    # ------------------------------------------------------------------ 写入
    def create_user(self, payload: UserCreate) -> User:
        """管理员创建用户。"""
        username = payload.username.strip()
        email = payload.email.strip().lower()
        if self._identity_exists(username=username):
            raise ConflictError("用户名已存在")
        if self._identity_exists(email=email):
            raise ConflictError("邮箱已存在")

        return self.repo.create(
            username=username,
            email=email,
            hashed_password=hash_password(payload.password),
            full_name=payload.full_name,
            phone=payload.phone,
            role=payload.role,
            is_active=payload.is_active,
        )

    def update_user(self, user_id: int, payload: UserUpdate) -> User:
        """更新用户资料。"""
        user = self.get_user(user_id)
        data = payload.model_dump(exclude_unset=True)

        email = data.get("email")
        if email is not None:
            email = email.strip().lower()
            conflict = self.db.execute(
                select(User).where(func.lower(User.email) == email, User.id != user.id)
            ).scalar_one_or_none()
            if conflict is not None:
                raise ConflictError("邮箱已被其他用户使用")
            data["email"] = email

        role = data.get("role")
        if role is not None and role not in Roles.ALL:
            raise BusinessError(f"角色不合法: {role}")

        return self.repo.update(user, **data)

    def delete_user(self, user_id: int, *, operator_id: int | None = None) -> None:
        """删除用户；禁止删除当前登录账号。"""
        user = self.get_user(user_id)
        if operator_id is not None and user.id == operator_id:
            raise BusinessError("不能删除当前登录账号")
        self.repo.delete(user)

    def reset_password(self, user_id: int, new_password: str | None = None) -> tuple[User, str | None]:
        """重置密码，未指定时生成随机密码。

        返回 ``(用户, 自动生成的密码或 None)``。
        """
        user = self.get_user(user_id)
        generated: str | None = None
        if not new_password:
            generated = secrets.token_urlsafe(9)
            new_password = generated
        if len(new_password) < 6:
            raise BusinessError("密码长度不能少于 6 位")

        user.hashed_password = hash_password(new_password)
        self.db.commit()
        self.db.refresh(user)
        return user, generated

    # ------------------------------------------------------------------ 内部
    def _identity_exists(self, *, username: str | None = None, email: str | None = None) -> bool:
        """判断用户名或邮箱是否已被占用。"""
        conditions = []
        if username:
            conditions.append(func.lower(User.username) == username.lower())
        if email:
            conditions.append(func.lower(User.email) == email.lower())
        if not conditions:
            return False
        stmt = select(User.id).where(or_(*conditions)).limit(1)
        return self.db.execute(stmt).scalar_one_or_none() is not None

    def get_by_id(self, user_id: int) -> User | None:
        """按 ID 查询用户（不存在返回 None）。"""
        if user_id <= 0:
            return None
        return self.db.get(User, user_id)

    def require_assignable(self, user_id: int) -> User:
        """校验用户可作为工单受理人。"""
        user = self.get_by_id(user_id)
        if user is None:
            raise NotFoundError(f"受理人不存在: {user_id}")
        if not user.is_active:
            raise BusinessError("受理人账号已被禁用")
        if user.role not in (Roles.ADMIN, Roles.AGENT):
            raise BusinessError("受理人必须是管理员或客服")
        return user
