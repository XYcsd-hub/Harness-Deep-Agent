"""退款服务：退款资格判断、申请创建与审核。"""

from __future__ import annotations

import random
import uuid
from datetime import datetime, timezone
from typing import Sequence

from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from app.core.constants import OrderStatus, RefundStatus
from app.core.exceptions import BusinessError, ConflictError, NotFoundError
from app.database.postgres.models import Customer, Logistics, Order, Refund
from app.database.postgres.repositories.base import BaseRepository
from app.schemas.refund import (
    RefundCreate,
    RefundEligibilityOut,
    RefundReviewRequest,
    RefundReviewResponse,
    RefundUpdate,
)

# 签收后可申请退款的天数
_REFUND_WINDOW_DAYS = 7

# 允许发起退款的订单状态
_REFUNDABLE_STATUSES = (
    OrderStatus.PAID,
    OrderStatus.SHIPPED,
    OrderStatus.DELIVERED,
    OrderStatus.COMPLETED,
)

# 已存在进行中的退款
_ACTIVE_REFUND_STATUSES = (
    RefundStatus.PENDING,
    RefundStatus.APPROVED,
    RefundStatus.PROCESSING,
)


class RefundRepository(BaseRepository[Refund]):
    """退款数据访问。"""

    model = Refund


class RefundService:
    """退款业务逻辑。"""

    def __init__(self, db: Session) -> None:
        """初始化退款服务。"""
        self.db = db
        self.repo = RefundRepository(db)

    # ------------------------------------------------------------------ 查询
    def list_refunds(
        self,
        *,
        page: int = 1,
        page_size: int = 10,
        status: str | None = None,
        customer_id: int | None = None,
        order_id: int | None = None,
        user_id: int | None = None,
        keyword: str | None = None,
    ) -> tuple[Sequence[Refund], int]:
        """分页查询退款单。"""
        conditions = []
        stmt = select(Refund).join(Order, Order.id == Refund.order_id, isouter=True)
        count_stmt = (
            select(func.count(Refund.id))
            .select_from(Refund)
            .join(Order, Order.id == Refund.order_id, isouter=True)
        )

        if status:
            conditions.append(Refund.status == status)
        if customer_id is not None:
            conditions.append(Refund.customer_id == customer_id)
        if order_id is not None:
            conditions.append(Refund.order_id == order_id)
        if user_id is not None:
            stmt = stmt.join(Customer, Customer.id == Refund.customer_id)
            count_stmt = count_stmt.join(Customer, Customer.id == Refund.customer_id)
            conditions.append(Customer.user_id == user_id)
        if keyword:
            pattern = f"%{keyword.strip()}%"
            conditions.append(
                or_(Refund.refund_no.ilike(pattern), Order.order_no.ilike(pattern))
            )

        stmt = stmt.where(*conditions)
        count_stmt = count_stmt.where(*conditions)
        total = self.db.execute(count_stmt).scalar_one()
        stmt = (
            stmt.order_by(Refund.id.desc())
            .offset((max(page, 1) - 1) * page_size)
            .limit(page_size)
        )
        return self.db.execute(stmt).scalars().all(), total

    def get_refund(self, refund_id: int) -> Refund:
        """按 ID 获取退款单。"""
        return self.repo.get_or_404(refund_id, f"退款单不存在: {refund_id}")

    # ------------------------------------------------------------------ 资格判断
    def check_eligibility(self, order_id: int) -> RefundEligibilityOut:
        """按订单状态、签收时间与历史退款判断退款资格。"""
        order = self.db.get(Order, order_id)
        if order is None:
            raise NotFoundError(f"订单不存在: {order_id}")

        reasons: list[str] = []
        eligible = True
        suggested_amount = 0.0
        max_refundable = round(float(order.payable_amount or order.total_amount or 0), 2)
        delivered_at: datetime | None = None
        days_since_delivery: int | None = None
        order_status_before = order.status

        if order.status == OrderStatus.PENDING_PAYMENT:
            eligible = False
            reasons.append("订单尚未支付，无需退款")
        elif order.status == OrderStatus.CANCELLED:
            eligible = False
            reasons.append("订单已取消，无需退款")
        elif order.status == OrderStatus.REFUNDED:
            eligible = False
            reasons.append("订单已退款")
        elif order.status == OrderStatus.REFUNDING:
            eligible = False
            reasons.append("订单退款处理中，请勿重复申请")
        elif order.status not in _REFUNDABLE_STATUSES:
            eligible = False
            reasons.append(f"订单状态（{order.status}）不支持退款")
        else:
            reasons.append(f"订单状态（{order.status}）支持退款")
            suggested_amount = max_refundable

        # 已存在进行中的退款
        active_refund = self.db.execute(
            select(Refund)
            .where(
                Refund.order_id == order.id,
                Refund.status.in_(_ACTIVE_REFUND_STATUSES),
            )
            .order_by(Refund.id.desc())
            .limit(1)
        ).scalar_one_or_none()
        if active_refund is not None:
            eligible = False
            reasons.append(
                f"已存在退款申请 {active_refund.refund_no}（状态 {active_refund.status}），请勿重复提交"
            )
            suggested_amount = 0.0

        # 签收时间窗口
        if order.status in (OrderStatus.DELIVERED, OrderStatus.COMPLETED):
            logistics = self.db.execute(
                select(Logistics)
                .where(Logistics.order_id == order.id)
                .order_by(Logistics.id.desc())
                .limit(1)
            ).scalar_one_or_none()
            delivered_at = (
                logistics.delivered_at if logistics and logistics.delivered_at else order.updated_at
            )
            if delivered_at is not None:
                if delivered_at.tzinfo is None:
                    delivered_at = delivered_at.replace(tzinfo=timezone.utc)
                days_since_delivery = max(
                    (datetime.now(timezone.utc) - delivered_at).days, 0
                )
                if days_since_delivery > _REFUND_WINDOW_DAYS:
                    eligible = False
                    suggested_amount = 0.0
                    reasons.append(
                        f"已签收 {days_since_delivery} 天，超过 {_REFUND_WINDOW_DAYS} 天退款期限"
                    )
                else:
                    reasons.append(
                        f"签收 {days_since_delivery} 天，在 {_REFUND_WINDOW_DAYS} 天退款期限内"
                    )

        return RefundEligibilityOut(
            order_id=order.id,
            order_no=order.order_no,
            order_status=order.status,
            eligible=eligible,
            reasons=reasons,
            suggested_amount=round(suggested_amount, 2),
            max_refundable_amount=max_refundable,
            delivered_at=delivered_at,
            days_since_delivery=days_since_delivery,
            policy={
                "window_days": _REFUND_WINDOW_DAYS,
                "refundable_statuses": list(_REFUNDABLE_STATUSES),
                "full_refund_before_shipping": True,
                "description": "支持未支付取消，已支付订单在签收后 7 天内可申请退款",
            },
            order_status_before=order_status_before,
        )

    # ------------------------------------------------------------------ 创建
    def create_refund(self, payload: RefundCreate) -> Refund:
        """创建退款申请：先校验资格，通过后锁定订单为退款中。"""
        eligibility = self.check_eligibility(payload.order_id)
        if not eligibility.eligible:
            raise BusinessError("不满足退款条件：" + "；".join(eligibility.reasons))

        order = self.db.get(Order, payload.order_id)
        if order is None:  # pragma: no cover - check_eligibility 已校验
            raise NotFoundError(f"订单不存在: {payload.order_id}")

        amount = payload.amount
        amount = round(float(amount), 2) if amount is not None else eligibility.suggested_amount
        if amount <= 0:
            raise BusinessError("退款金额必须大于 0")
        if amount > eligibility.max_refundable_amount + 0.001:
            raise BusinessError(
                f"退款金额不能超过可退金额 {eligibility.max_refundable_amount:.2f}"
            )

        # 双重检查，避免并发重复提交
        exists = self.db.execute(
            select(Refund.id)
            .where(
                Refund.order_id == order.id,
                Refund.status.in_(_ACTIVE_REFUND_STATUSES),
            )
            .limit(1)
        ).scalar_one_or_none()
        if exists is not None:
            raise ConflictError("该订单已存在进行中的退款申请")

        refund = self.repo.create(
            refund_no=self._generate_refund_no(),
            order_id=order.id,
            customer_id=order.customer_id,
            amount=amount,
            reason=payload.reason,
            description=payload.description,
            status=RefundStatus.PENDING,
            eligibility=eligibility.model_dump(mode="json"),
        )
        order.status = OrderStatus.REFUNDING
        self.db.commit()
        self.db.refresh(refund)
        return refund

    def update_refund(self, refund_id: int, payload: RefundUpdate) -> Refund:
        """更新退款申请（管理端）。"""
        refund = self.get_refund(refund_id)
        return self.repo.update(refund, **payload.model_dump(exclude_unset=True))

    # ------------------------------------------------------------------ 审核
    def approve(
        self, refund_id: int, reviewer_id: int, payload: RefundReviewRequest | None = None
    ) -> RefundReviewResponse:
        """审批通过退款：更新退款单与订单状态。"""
        refund = self.get_refund(refund_id)
        if refund.status != RefundStatus.PENDING:
            raise ConflictError(f"当前退款状态（{refund.status}）不可审批")

        order = self.db.get(Order, refund.order_id)
        if order is None:
            raise NotFoundError(f"订单不存在: {refund.order_id}")

        request = payload or RefundReviewRequest()
        if request.amount is not None:
            if request.amount > float(refund.amount):
                raise BusinessError("核准金额不能超过申请金额")
            refund.amount = round(float(request.amount), 2)

        refund.status = RefundStatus.APPROVED
        refund.reviewer_id = reviewer_id
        refund.review_remark = request.remark
        refund.refunded_at = datetime.now(timezone.utc)
        order.status = OrderStatus.REFUNDED
        self.db.commit()
        self.db.refresh(refund)
        return RefundReviewResponse(
            refund_id=refund.id,
            refund_no=refund.refund_no,
            status=refund.status,
            order_id=refund.order_id,
            order_status=order.status,
            message="退款已通过",
        )

    def reject(
        self, refund_id: int, reviewer_id: int, payload: RefundReviewRequest | None = None
    ) -> RefundReviewResponse:
        """驳回退款：恢复订单原状态。"""
        refund = self.get_refund(refund_id)
        if refund.status != RefundStatus.PENDING:
            raise ConflictError(f"当前退款状态（{refund.status}）不可审批")

        order = self.db.get(Order, refund.order_id)
        if order is None:
            raise NotFoundError(f"订单不存在: {refund.order_id}")

        request = payload or RefundReviewRequest()
        refund.status = RefundStatus.REJECTED
        refund.reviewer_id = reviewer_id
        refund.review_remark = request.remark

        previous_status = None
        if isinstance(refund.eligibility, dict):
            previous_status = refund.eligibility.get("order_status_before")
        if order.status == OrderStatus.REFUNDING:
            order.status = (
                previous_status
                if previous_status in OrderStatus.ALL
                else OrderStatus.PAID
            )

        self.db.commit()
        self.db.refresh(refund)
        return RefundReviewResponse(
            refund_id=refund.id,
            refund_no=refund.refund_no,
            status=refund.status,
            order_id=refund.order_id,
            order_status=order.status,
            message="退款已驳回",
        )

    # ------------------------------------------------------------------ 内部
    def _generate_refund_no(self) -> str:
        """生成退款单号：RF + 时间戳 + 随机后缀。"""
        now = datetime.now(timezone.utc)
        for _ in range(5):
            candidate = f"RF{now:%Y%m%d%H%M%S}{random.randint(0, 999):03d}"
            if self.repo.get_by(refund_no=candidate) is None:
                return candidate
        return f"RF{now:%Y%m%d%H%M%S}{uuid.uuid4().hex[:6].upper()}"
