"""客户服务：客户资料、会员信息、客户订单与历史记录聚合。"""

from __future__ import annotations

import random
import uuid
from datetime import datetime, timezone
from typing import Sequence

from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from app.core.constants import Roles
from app.core.exceptions import ConflictError, ForbiddenError, NotFoundError
from app.database.postgres.models import (
    Complaint,
    Customer,
    Order,
    Refund,
    Ticket,
    User,
)
from app.database.postgres.repositories.base import BaseRepository
from app.schemas.complaint import ComplaintOut
from app.schemas.customer import (
    CustomerCreate,
    CustomerHistoryOut,
    CustomerOut,
    CustomerUpdate,
)
from app.schemas.order import OrderOut
from app.schemas.refund import RefundOut
from app.schemas.ticket import TicketOut
from app.services.complaint_service import ComplaintService
from app.services.order_service import OrderService
from app.services.refund_service import RefundService
from app.services.ticket_service import TicketService


class CustomerRepository(BaseRepository[Customer]):
    """客户数据访问。"""

    model = Customer


class CustomerService:
    """客户管理业务逻辑。"""

    def __init__(self, db: Session) -> None:
        """初始化客户服务。"""
        self.db = db
        self.repo = CustomerRepository(db)

    # ------------------------------------------------------------------ 查询
    def list_customers(
        self,
        *,
        page: int = 1,
        page_size: int = 10,
        keyword: str | None = None,
        member_level: str | None = None,
        user_id: int | None = None,
    ) -> tuple[Sequence[Customer], int]:
        """分页查询客户，支持姓名/手机号/客户编号关键字与会员等级过滤。"""
        conditions = []
        if keyword:
            pattern = f"%{keyword.strip()}%"
            conditions.append(
                or_(
                    Customer.name.ilike(pattern),
                    Customer.phone.ilike(pattern),
                    Customer.customer_no.ilike(pattern),
                    Customer.email.ilike(pattern),
                )
            )
        if member_level:
            conditions.append(Customer.member_level == member_level)
        if user_id is not None:
            conditions.append(Customer.user_id == user_id)

        stmt = select(Customer).where(*conditions)
        count_stmt = select(func.count(Customer.id)).where(*conditions)
        total = self.db.execute(count_stmt).scalar_one()
        stmt = (
            stmt.order_by(Customer.id.desc())
            .offset((max(page, 1) - 1) * page_size)
            .limit(page_size)
        )
        return self.db.execute(stmt).scalars().all(), total

    def get_customer(self, customer_id: int) -> Customer:
        """按 ID 获取客户，不存在抛 NotFoundError。"""
        return self.repo.get_or_404(customer_id, f"客户不存在: {customer_id}")

    # ------------------------------------------------------------------ 写入
    def create_customer(self, payload: CustomerCreate) -> Customer:
        """创建客户，客户编号为空时自动生成。"""
        data = payload.model_dump()
        customer_no = (data.pop("customer_no", None) or "").strip()
        if customer_no:
            if self.repo.get_by(customer_no=customer_no) is not None:
                raise ConflictError("客户编号已存在")
        else:
            customer_no = self._generate_customer_no()

        user_id = data.get("user_id")
        if user_id is not None:
            self._validate_link_user(user_id)

        return self.repo.create(customer_no=customer_no, **data)

    def update_customer(self, customer_id: int, payload: CustomerUpdate) -> Customer:
        """更新客户资料。"""
        customer = self.get_customer(customer_id)
        data = payload.model_dump(exclude_unset=True)

        user_id = data.get("user_id")
        if user_id is not None and user_id != customer.user_id:
            self._validate_link_user(user_id, exclude_customer_id=customer.id)

        return self.repo.update(customer, **data)

    def delete_customer(self, customer_id: int) -> None:
        """删除客户；存在关联订单/退款/投诉/工单时禁止删除。"""
        customer = self.get_customer(customer_id)
        related = {
            "订单": Order,
            "退款": Refund,
            "投诉": Complaint,
            "工单": Ticket,
        }
        for label, model in related.items():
            count = self.db.execute(
                select(func.count(model.id)).where(model.customer_id == customer.id)
            ).scalar_one()
            if count:
                raise ConflictError(f"客户存在 {count} 条关联{label}，无法删除")
        self.repo.delete(customer)

    # ------------------------------------------------------------------ 关联数据
    def get_customer_orders(
        self, customer_id: int, *, page: int = 1, page_size: int = 10
    ) -> tuple[Sequence, int]:
        """查询客户名下订单（分页）。"""
        self.get_customer(customer_id)
        return OrderService(self.db).list_orders(
            page=page, page_size=page_size, customer_id=customer_id
        )

    def get_history(self, customer_id: int, *, limit: int = 5) -> CustomerHistoryOut:
        """聚合客户最近订单、工单、退款与投诉。"""
        customer = self.get_customer(customer_id)
        orders, _ = OrderService(self.db).list_orders(
            page=1, page_size=limit, customer_id=customer_id
        )
        tickets, _ = TicketService(self.db).list_tickets(
            page=1, page_size=limit, customer_id=customer_id
        )
        refunds, _ = RefundService(self.db).list_refunds(
            page=1, page_size=limit, customer_id=customer_id
        )
        complaints, _ = ComplaintService(self.db).list_complaints(
            page=1, page_size=limit, customer_id=customer_id
        )
        return CustomerHistoryOut(
            customer=CustomerOut.model_validate(customer),
            orders=[OrderOut.model_validate(item) for item in orders],
            tickets=[TicketOut.model_validate(item) for item in tickets],
            refunds=[RefundOut.model_validate(item) for item in refunds],
            complaints=[ComplaintOut.model_validate(item) for item in complaints],
        )

    # ------------------------------------------------------------------ 权限辅助
    def get_customer_id_for_user(self, user: User) -> int | None:
        """返回登录用户关联的客户 ID；无映射时返回 None。"""
        if user.role != Roles.CUSTOMER:
            return None
        stmt = select(Customer.id).where(Customer.user_id == user.id).limit(1)
        return self.db.execute(stmt).scalar_one_or_none()

    def assert_customer_access(self, user: User, customer_id: int | None) -> None:
        """校验 customer 角色只能访问自己的数据；无法映射时放行。"""
        if user.role != Roles.CUSTOMER:
            return
        own_customer_id = self.get_customer_id_for_user(user)
        if own_customer_id is not None and customer_id is not None:
            if own_customer_id != customer_id:
                raise ForbiddenError("只能访问自己的客户数据")

    def resolve_list_customer_id(self, user: User) -> int | None:
        """列表查询的客户过滤条件：customer 角色返回自身客户 ID。"""
        if user.role != Roles.CUSTOMER:
            return None
        return self.get_customer_id_for_user(user)

    # ------------------------------------------------------------------ 内部
    def _validate_link_user(self, user_id: int, exclude_customer_id: int | None = None) -> None:
        """校验关联用户存在且未被其他客户绑定。"""
        user = self.db.get(User, user_id)
        if user is None:
            raise NotFoundError(f"关联用户不存在: {user_id}")
        stmt = select(Customer.id).where(Customer.user_id == user_id)
        if exclude_customer_id is not None:
            stmt = stmt.where(Customer.id != exclude_customer_id)
        if self.db.execute(stmt.limit(1)).scalar_one_or_none() is not None:
            raise ConflictError("该用户已绑定其他客户档案")

    def _generate_customer_no(self) -> str:
        """生成客户编号：CUS + 时间戳 + 随机后缀。"""
        now = datetime.now(timezone.utc)
        for _ in range(5):
            candidate = f"CUS{now:%Y%m%d%H%M%S}{random.randint(0, 999):03d}"
            if self.repo.get_by(customer_no=candidate) is None:
                return candidate
        return f"CUS{now:%Y%m%d%H%M%S}{uuid.uuid4().hex[:6].upper()}"
