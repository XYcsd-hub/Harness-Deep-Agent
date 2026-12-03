"""用户数据结构：后台用户创建、更新与输出模型。"""

from __future__ import annotations

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.core.constants import Roles

RoleLiteral = Literal["admin", "agent", "customer"]


class UserCreate(BaseModel):
    """创建用户请求。"""

    username: str = Field(..., min_length=3, max_length=64, description="登录用户名")
    email: str = Field(..., max_length=128, description="邮箱")
    password: str = Field(..., min_length=6, max_length=128, description="登录密码")
    full_name: str | None = Field(None, max_length=64, description="姓名")
    phone: str | None = Field(None, max_length=32, description="手机号")
    role: RoleLiteral = Field(Roles.CUSTOMER, description="角色")
    is_active: bool = Field(True, description="是否启用")

    @field_validator("email")
    @classmethod
    def _check_email(cls, value: str) -> str:
        """轻量邮箱格式校验，避免额外依赖。"""
        value = value.strip().lower()
        if "@" not in value or "." not in value.split("@")[-1]:
            raise ValueError("邮箱格式不正确")
        return value


class UserUpdate(BaseModel):
    """更新用户请求（字段均可选）。"""

    email: str | None = Field(None, max_length=128)
    full_name: str | None = Field(None, max_length=64)
    phone: str | None = Field(None, max_length=32)
    role: RoleLiteral | None = None
    is_active: bool | None = None

    @field_validator("email")
    @classmethod
    def _check_email(cls, value: str | None) -> str | None:
        """邮箱格式校验。"""
        if value is None:
            return None
        value = value.strip().lower()
        if "@" not in value or "." not in value.split("@")[-1]:
            raise ValueError("邮箱格式不正确")
        return value


class UserOut(BaseModel):
    """用户输出模型（不包含密码散列）。"""

    model_config = ConfigDict(from_attributes=True)

    id: int
    username: str
    email: str
    full_name: str | None = None
    phone: str | None = None
    role: str
    is_active: bool
    last_login_at: datetime | None = None
    created_at: datetime | None = None
    updated_at: datetime | None = None


class PasswordResetRequest(BaseModel):
    """管理员重置密码请求；不传则自动生成随机密码。"""

    new_password: str | None = Field(
        None, min_length=6, max_length=128, description="新密码，留空则自动生成"
    )


class PasswordResetResponse(BaseModel):
    """重置密码结果。"""

    message: str = "密码已重置"
    new_password: str | None = Field(None, description="自动生成的新密码（仅自动生成时返回）")
