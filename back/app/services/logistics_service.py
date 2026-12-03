"""物流服务：物流单查询、按单号追踪与异常上报。"""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Sequence

from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from app.core.exceptions import NotFoundError
from app.database.postgres.models import Customer, Logistics, Order
from app.database.postgres.repositories.base import BaseRepository
from app.schemas.logistics import (
    ReportIssueRequest,
    ReportIssueResponse,
    TrackingResponse,
)


class LogisticsRepository(BaseRepository[Logistics]):
    """物流数据访问。"""

    model = Logistics


class LogisticsService:
    """物流业务逻辑。"""

    def __init__(self, db: Session) -> None:
        """初始化物流服务。"""
        self.db = db
        self.repo = LogisticsRepository(db)

    # ------------------------------------------------------------------ 查询
    def list_logistics(
        self,
        *,
        page: int = 1,
        page_size: int = 10,
        status: str | None = None,
        order_id: int | None = None,
        customer_id: int | None = None,
        user_id: int | None = None,
        is_abnormal: bool | None = None,
        keyword: str | None = None,
    ) -> tuple[Sequence[Logistics], int]:
        """分页查询物流单，支持状态、订单、客户与关键字过滤。"""
        conditions = []
        stmt = (
            select(Logistics)
            .join(Order, Order.id == Logistics.order_id, isouter=True)
            .join(Customer, Customer.id == Order.customer_id, isouter=True)
        )
        count_stmt = (
            select(func.count(Logistics.id))
            .select_from(Logistics)
            .join(Order, Order.id == Logistics.order_id, isouter=True)
            .join(Customer, Customer.id == Order.customer_id, isouter=True)
        )

        if status:
            conditions.append(Logistics.status == status)
        if order_id is not None:
            conditions.append(Logistics.order_id == order_id)
        if customer_id is not None:
            conditions.append(Order.customer_id == customer_id)
        if user_id is not None:
            conditions.append(Customer.user_id == user_id)
        if is_abnormal is not None:
            conditions.append(Logistics.is_abnormal.is_(is_abnormal))
        if keyword:
            pattern = f"%{keyword.strip()}%"
            conditions.append(
                or_(
                    Logistics.tracking_no.ilike(pattern),
                    Logistics.carrier.ilike(pattern),
                    Logistics.current_location.ilike(pattern),
                    Order.order_no.ilike(pattern),
                )
            )

        stmt = stmt.where(*conditions)
        count_stmt = count_stmt.where(*conditions)
        total = self.db.execute(count_stmt).scalar_one()
        stmt = (
            stmt.order_by(Logistics.id.desc())
            .offset((max(page, 1) - 1) * page_size)
            .limit(page_size)
        )
        return self.db.execute(stmt).scalars().all(), total

    def get_logistics(self, logistics_id: int) -> Logistics:
        """按 ID 获取物流单。"""
        return self.repo.get_or_404(logistics_id, f"物流单不存在: {logistics_id}")

    def track(self, tracking_no: str) -> TrackingResponse:
        """按运单号查询轨迹；也兼容传入订单号。"""
        keyword = tracking_no.strip()
        logistics = self.repo.get_by(tracking_no=keyword)
        order_no: str | None = None

        if logistics is None:
            order = self.db.execute(
                select(Order).where(Order.order_no == keyword).limit(1)
            ).scalar_one_or_none()
            if order is not None:
                order_no = order.order_no
                logistics = self.db.execute(
                    select(Logistics)
                    .where(Logistics.order_id == order.id)
                    .order_by(Logistics.id.desc())
                    .limit(1)
                ).scalar_one_or_none()

        if logistics is None:
            raise NotFoundError(f"未找到物流信息: {keyword}")

        if order_no is None:
            order = self.db.get(Order, logistics.order_id)
            order_no = order.order_no if order else None

        return TrackingResponse(
            logistics_id=logistics.id,
            tracking_no=logistics.tracking_no,
            order_id=logistics.order_id,
            order_no=order_no,
            carrier=logistics.carrier,
            carrier_phone=logistics.carrier_phone,
            status=logistics.status,
            current_location=logistics.current_location,
            events=list(logistics.events or []),
            is_abnormal=bool(logistics.is_abnormal),
            estimated_delivery_at=logistics.estimated_delivery_at,
            delivered_at=logistics.delivered_at,
        )

    # ------------------------------------------------------------------ 写入
    def report_issue(self, logistics_id: int, payload: ReportIssueRequest) -> ReportIssueResponse:
        """上报物流异常：置 is_abnormal 并追加入轨迹事件。"""
        logistics = self.get_logistics(logistics_id)
        occurred_at = payload.occurred_at or datetime.now(timezone.utc)
        events = list(logistics.events or [])
        events.append(
            {
                "timestamp": occurred_at.isoformat(),
                "location": payload.location or logistics.current_location,
                "status": "exception",
                "issue_type": payload.issue_type,
                "description": f"[{payload.issue_type}] {payload.description}",
            }
        )
        logistics.events = events
        logistics.is_abnormal = True
        if payload.location:
            logistics.current_location = payload.location
        self.db.commit()
        self.db.refresh(logistics)
        return ReportIssueResponse(
            logistics_id=logistics.id,
            tracking_no=logistics.tracking_no,
            is_abnormal=True,
            status=logistics.status,
            events=events,
            message="物流异常已上报",
        )
