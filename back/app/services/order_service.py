"""订单服务：订单查询、创建、修改、取消与状态时间线。"""

from __future__ import annotations

import random
import uuid
from datetime import datetime, timezone
from typing import Sequence

from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from app.core.constants import OrderStatus
from app.core.exceptions import BusinessError, ConflictError, NotFoundError
from app.database.postgres.models import Customer, Logistics, Order, Payment
from app.database.postgres.repositories.base import BaseRepository
from app.schemas.order import (
    OrderCancelRequest,
    OrderCancelResponse,
    OrderCreate,
    OrderTimelineResponse,
    OrderUpdate,
    TimelineNode,
)

# 取消订单允许的状态
_CANCELLABLE_STATUS = (OrderStatus.PENDING_PAYMENT, OrderStatus.PAID)

# 订单状态推进顺序（已完成订单不参与取消）
_STATUS_RANK = {
    OrderStatus.PENDING_PAYMENT: 0,
    OrderStatus.PAID: 1,
    OrderStatus.SHIPPED: 2,
    OrderStatus.DELIVERED: 3,
    OrderStatus.COMPLETED: 4,
}


class OrderRepository(BaseRepository[Order]):
    """订单数据访问。"""

    model = Order


class OrderService:
    """订单业务逻辑。"""

    def __init__(self, db: Session) -> None:
        """初始化订单服务。"""
        self.db = db
        self.repo = OrderRepository(db)

    # ------------------------------------------------------------------ 查询
    def list_orders(
        self,
        *,
        page: int = 1,
        page_size: int = 10,
        status: str | None = None,
        customer_id: int | None = None,
        user_id: int | None = None,
        keyword: str | None = None,
    ) -> tuple[Sequence[Order], int]:
        """分页查询订单。

        支持状态、客户 ID、登录用户 ID（关联客户）与关键字
        （订单号 / 客户手机号 / 客户姓名）过滤。
        """
        conditions = []
        need_customer_join = False

        stmt = select(Order)
        count_stmt = select(func.count(Order.id))

        if status:
            conditions.append(Order.status == status)
        if customer_id is not None:
            conditions.append(Order.customer_id == customer_id)

        if user_id is not None:
            stmt = stmt.join(Customer, Customer.id == Order.customer_id)
            count_stmt = count_stmt.join(Customer, Customer.id == Order.customer_id)
            conditions.append(Customer.user_id == user_id)
            need_customer_join = True

        if keyword:
            pattern = f"%{keyword.strip()}%"
            if not need_customer_join:
                stmt = stmt.join(Customer, Customer.id == Order.customer_id, isouter=True)
                count_stmt = count_stmt.join(
                    Customer, Customer.id == Order.customer_id, isouter=True
                )
            conditions.append(
                or_(
                    Order.order_no.ilike(pattern),
                    Customer.phone.ilike(pattern),
                    Customer.name.ilike(pattern),
                )
            )

        stmt = stmt.where(*conditions)
        count_stmt = count_stmt.where(*conditions)
        total = self.db.execute(count_stmt).scalar_one()
        stmt = (
            stmt.order_by(Order.id.desc())
            .offset((max(page, 1) - 1) * page_size)
            .limit(page_size)
        )
        return self.db.execute(stmt).scalars().all(), total

    def get_order(self, order_id: int) -> Order:
        """按 ID 获取订单。"""
        return self.repo.get_or_404(order_id, f"订单不存在: {order_id}")

    def get_order_by_no(self, order_no: str) -> Order | None:
        """按订单号查询订单。"""
        return self.repo.get_by(order_no=order_no.strip())

    # ------------------------------------------------------------------ 写入
    def create_order(self, payload: OrderCreate) -> Order:
        """创建订单，订单号为空时自动生成。"""
        customer = self.db.get(Customer, payload.customer_id)
        if customer is None:
            raise NotFoundError(f"客户不存在: {payload.customer_id}")

        order_no = (payload.order_no or "").strip()
        if order_no:
            if self.repo.get_by(order_no=order_no) is not None:
                raise ConflictError("订单号已存在")
        else:
            order_no = self._generate_order_no()

        total = round(float(payload.total_amount), 2)
        discount = round(float(payload.discount_amount), 2)
        payable = payload.payable_amount
        payable = round(float(payable), 2) if payable is not None else round(max(total - discount, 0), 2)

        return self.repo.create(
            order_no=order_no,
            customer_id=customer.id,
            status=payload.status,
            total_amount=total,
            discount_amount=discount,
            payable_amount=payable,
            currency=payload.currency or "CNY",
            payment_method=payload.payment_method,
            receiver_name=payload.receiver_name,
            receiver_phone=payload.receiver_phone,
            shipping_address=payload.shipping_address or {},
            items=payload.items or [],
            remark=payload.remark,
            placed_at=payload.placed_at or datetime.now(timezone.utc),
        )

    def update_order(self, order_id: int, payload: OrderUpdate) -> Order:
        """修改订单。取消订单请使用 cancel_order，避免绕过业务规则。"""
        order = self.get_order(order_id)
        data = payload.model_dump(exclude_unset=True)

        if data.get("status") == OrderStatus.CANCELLED and order.status != OrderStatus.CANCELLED:
            raise BusinessError("请使用取消接口取消订单")

        raw_total = data.get("total_amount")
        raw_discount = data.get("discount_amount")
        total = float(raw_total if raw_total is not None else (order.total_amount or 0))
        discount = float(
            raw_discount if raw_discount is not None else (order.discount_amount or 0)
        )
        if "payable_amount" not in data and (
            "total_amount" in data or "discount_amount" in data
        ):
            data["payable_amount"] = round(max(total - discount, 0), 2)

        for field in ("total_amount", "discount_amount", "payable_amount"):
            if field in data and data[field] is not None:
                data[field] = round(float(data[field]), 2)

        return self.repo.update(order, **data)

    def cancel_order(
        self, order_id: int, payload: OrderCancelRequest | None = None
    ) -> OrderCancelResponse:
        """取消订单；仅待付款/已付款状态可取消。"""
        order = self.get_order(order_id)
        if order.status == OrderStatus.CANCELLED:
            raise ConflictError("订单已取消")
        if order.status not in _CANCELLABLE_STATUS:
            raise BusinessError(
                f"当前状态（{order.status}）不可取消，仅待付款/已付款订单可取消"
            )

        order.status = OrderStatus.CANCELLED
        reason = (payload.reason or "").strip() if payload else ""
        if reason:
            prefix = f"{order.remark} | " if order.remark else ""
            order.remark = f"{prefix}取消原因: {reason}"
        self.db.commit()
        self.db.refresh(order)
        return OrderCancelResponse(
            order_id=order.id,
            order_no=order.order_no,
            status=order.status,
            message="订单已取消",
        )

    # ------------------------------------------------------------------ 时间线
    def get_timeline(self, order_id: int) -> OrderTimelineResponse:
        """构建订单状态节点时间线。"""
        order = self.get_order(order_id)
        payment = self.db.execute(
            select(Payment)
            .where(Payment.order_id == order.id)
            .order_by(Payment.id.desc())
            .limit(1)
        ).scalar_one_or_none()
        logistics = self.db.execute(
            select(Logistics)
            .where(Logistics.order_id == order.id)
            .order_by(Logistics.id.desc())
            .limit(1)
        ).scalar_one_or_none()

        created_at = order.placed_at or order.created_at
        if order.status == OrderStatus.CANCELLED:
            nodes = [
                TimelineNode(
                    status=OrderStatus.PENDING_PAYMENT,
                    label="待付款",
                    timestamp=created_at,
                    description="订单已创建",
                    completed=True,
                ),
                TimelineNode(
                    status=OrderStatus.CANCELLED,
                    label="已取消",
                    timestamp=order.updated_at,
                    description="订单已取消",
                    completed=True,
                ),
            ]
            return OrderTimelineResponse(
                order_id=order.id,
                order_no=order.order_no,
                current_status=order.status,
                nodes=nodes,
            )

        rank = _STATUS_RANK.get(order.status, 0)
        if order.status in (OrderStatus.REFUNDING, OrderStatus.REFUNDED):
            rank = 1
        paid_at = payment.paid_at if payment else None
        shipped_at = logistics.updated_at if logistics else None
        delivered_at = logistics.delivered_at if logistics else None

        nodes = [
            TimelineNode(
                status=OrderStatus.PENDING_PAYMENT,
                label="待付款",
                timestamp=created_at,
                description="订单已创建，等待付款",
                completed=True,
            ),
            TimelineNode(
                status=OrderStatus.PAID,
                label="已付款",
                timestamp=paid_at or (order.updated_at if rank >= 1 else None),
                description="订单已支付，等待发货",
                completed=rank >= 1,
            ),
            TimelineNode(
                status=OrderStatus.SHIPPED,
                label="已发货",
                timestamp=shipped_at if rank >= 2 else None,
                description="商品已交付承运商",
                completed=rank >= 2,
            ),
            TimelineNode(
                status=OrderStatus.DELIVERED,
                label="已签收",
                timestamp=delivered_at or (order.updated_at if rank >= 3 else None),
                description="商品已送达客户",
                completed=rank >= 3,
            ),
            TimelineNode(
                status=OrderStatus.COMPLETED,
                label="已完成",
                timestamp=order.updated_at if rank >= 4 else None,
                description="订单交易完成",
                completed=rank >= 4,
            ),
        ]
        if order.status == OrderStatus.REFUNDING:
            nodes.append(
                TimelineNode(
                    status=OrderStatus.REFUNDING,
                    label="退款中",
                    timestamp=order.updated_at,
                    description="订单退款处理中",
                    completed=True,
                )
            )
        elif order.status == OrderStatus.REFUNDED:
            nodes.append(
                TimelineNode(
                    status=OrderStatus.REFUNDED,
                    label="已退款",
                    timestamp=order.updated_at,
                    description="订单已退款",
                    completed=True,
                )
            )
        return OrderTimelineResponse(
            order_id=order.id,
            order_no=order.order_no,
            current_status=order.status,
            nodes=nodes,
        )

    # ------------------------------------------------------------------ 内部
    def _generate_order_no(self) -> str:
        """生成订单号：ORD + 时间戳 + 3 位序号，冲突时追加 uuid 后缀。"""
        now = datetime.now(timezone.utc)
        for _ in range(5):
            candidate = f"ORD{now:%Y%m%d%H%M%S}{random.randint(0, 999):03d}"
            if self.repo.get_by(order_no=candidate) is None:
                return candidate
        return f"ORD{now:%Y%m%d%H%M%S}{uuid.uuid4().hex[:6].upper()}"
