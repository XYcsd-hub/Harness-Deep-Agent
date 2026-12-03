"""工单服务：创建（含投诉/会话来源）、分配、状态流转、关闭与统计。"""

from __future__ import annotations

import random
import uuid
from datetime import datetime, timedelta, timezone
from typing import Sequence

from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from app.core.constants import TicketPriority, TicketStatus
from app.core.exceptions import BusinessError, ConflictError, NotFoundError
from app.database.postgres.models import Complaint, Customer, Order, Ticket
from app.database.postgres.repositories.base import BaseRepository
from app.schemas.ticket import (
    TicketAssignRequest,
    TicketCloseRequest,
    TicketCreate,
    TicketStatsOut,
    TicketStatusRequest,
    TicketUpdate,
)
from app.services.user_service import UserService

# 各优先级 SLA 时长（小时）
_SLA_HOURS = {
    TicketPriority.URGENT: 2,
    TicketPriority.HIGH: 8,
    TicketPriority.NORMAL: 24,
    TicketPriority.LOW: 72,
}

# 工单状态允许流转关系
_ALLOWED_TRANSITIONS: dict[str, set[str]] = {
    TicketStatus.OPEN: {
        TicketStatus.ASSIGNED,
        TicketStatus.IN_PROGRESS,
        TicketStatus.PENDING_CUSTOMER,
        TicketStatus.RESOLVED,
        TicketStatus.CLOSED,
    },
    TicketStatus.ASSIGNED: {
        TicketStatus.OPEN,
        TicketStatus.IN_PROGRESS,
        TicketStatus.PENDING_CUSTOMER,
        TicketStatus.RESOLVED,
        TicketStatus.CLOSED,
    },
    TicketStatus.IN_PROGRESS: {
        TicketStatus.PENDING_CUSTOMER,
        TicketStatus.RESOLVED,
        TicketStatus.CLOSED,
    },
    TicketStatus.PENDING_CUSTOMER: {
        TicketStatus.IN_PROGRESS,
        TicketStatus.RESOLVED,
        TicketStatus.CLOSED,
    },
    TicketStatus.RESOLVED: {
        TicketStatus.IN_PROGRESS,
        TicketStatus.CLOSED,
    },
    TicketStatus.CLOSED: set(),
}

# 严重程度到优先级的映射
_SEVERITY_PRIORITY = {
    "urgent": TicketPriority.URGENT,
    "high": TicketPriority.HIGH,
    "normal": TicketPriority.NORMAL,
    "low": TicketPriority.LOW,
}

_VALID_SOURCES = ("manual", "complaint", "chat")


class TicketRepository(BaseRepository[Ticket]):
    """工单数据访问。"""

    model = Ticket


class TicketService:
    """工单业务逻辑。"""

    def __init__(self, db: Session) -> None:
        """初始化工单服务。"""
        self.db = db
        self.repo = TicketRepository(db)

    # ------------------------------------------------------------------ 查询
    def list_tickets(
        self,
        *,
        page: int = 1,
        page_size: int = 10,
        status: str | None = None,
        priority: str | None = None,
        category: str | None = None,
        assignee_id: int | None = None,
        customer_id: int | None = None,
        user_id: int | None = None,
        keyword: str | None = None,
    ) -> tuple[Sequence[Ticket], int]:
        """分页查询工单。"""
        conditions = []
        stmt = select(Ticket)
        count_stmt = select(func.count(Ticket.id))

        if status:
            conditions.append(Ticket.status == status)
        if priority:
            conditions.append(Ticket.priority == priority)
        if category:
            conditions.append(Ticket.category == category)
        if assignee_id is not None:
            conditions.append(Ticket.assignee_id == assignee_id)
        if customer_id is not None:
            conditions.append(Ticket.customer_id == customer_id)
        if user_id is not None:
            stmt = stmt.join(Customer, Customer.id == Ticket.customer_id)
            count_stmt = count_stmt.join(Customer, Customer.id == Ticket.customer_id)
            conditions.append(Customer.user_id == user_id)
        if keyword:
            pattern = f"%{keyword.strip()}%"
            conditions.append(
                or_(Ticket.ticket_no.ilike(pattern), Ticket.title.ilike(pattern))
            )

        stmt = stmt.where(*conditions)
        count_stmt = count_stmt.where(*conditions)
        total = self.db.execute(count_stmt).scalar_one()
        stmt = (
            stmt.order_by(Ticket.id.desc())
            .offset((max(page, 1) - 1) * page_size)
            .limit(page_size)
        )
        return self.db.execute(stmt).scalars().all(), total

    def get_ticket(self, ticket_id: int) -> Ticket:
        """按 ID 获取工单。"""
        return self.repo.get_or_404(ticket_id, f"工单不存在: {ticket_id}")

    # ------------------------------------------------------------------ 创建
    def create_ticket(self, payload: TicketCreate, creator_id: int | None = None) -> Ticket:
        """创建工单，自动生成编号、优先级与 SLA。

        支持从投诉（``complaint_id``）或会话（``conversation_id``）创建并补全信息。
        """
        source = (payload.source or "manual").strip()
        if source not in _VALID_SOURCES:
            raise BusinessError(f"工单来源不合法，可选: {', '.join(_VALID_SOURCES)}")

        customer_id = payload.customer_id
        order_id = payload.order_id
        category = payload.category or "other"
        title = payload.title
        description = payload.description
        severity: str | None = None
        complaint: Complaint | None = None
        tags = list(payload.tags or [])

        if payload.complaint_id is not None:
            complaint = self.db.get(Complaint, payload.complaint_id)
            if complaint is None:
                raise NotFoundError(f"投诉不存在: {payload.complaint_id}")
            source = "complaint"
            customer_id = customer_id or complaint.customer_id
            order_id = order_id or complaint.order_id
            category = complaint.category or category
            title = title or f"投诉工单：{complaint.title}"
            description = description or complaint.content
            severity = complaint.severity

        if payload.conversation_id is not None:
            source = "chat"
            tags.append(f"conversation:{payload.conversation_id}")
            title = title or f"会话工单：{payload.conversation_id}"
            description = description or f"由客服会话 {payload.conversation_id} 创建的工单"

        title = (title or "").strip()
        description = (description or "").strip()
        if not title:
            raise BusinessError("工单标题不能为空")
        if not description:
            raise BusinessError("工单描述不能为空")

        if customer_id is not None and self.db.get(Customer, customer_id) is None:
            raise NotFoundError(f"客户不存在: {customer_id}")
        if order_id is not None:
            order = self.db.get(Order, order_id)
            if order is None:
                raise NotFoundError(f"订单不存在: {order_id}")
            if customer_id is not None and order.customer_id != customer_id:
                raise BusinessError("订单不属于该客户")
            customer_id = customer_id or order.customer_id

        priority = payload.priority or _SEVERITY_PRIORITY.get(severity or "", TicketPriority.NORMAL)
        if priority not in TicketPriority.ALL:
            raise BusinessError(f"优先级不合法: {priority}")

        assignee_id = payload.assignee_id
        if assignee_id is not None:
            UserService(self.db).require_assignable(assignee_id)

        status = payload.status or TicketStatus.OPEN
        if assignee_id is not None and status == TicketStatus.OPEN:
            status = TicketStatus.ASSIGNED

        now = datetime.now(timezone.utc)
        sla_due_at = payload.sla_due_at or (
            now + timedelta(hours=_SLA_HOURS.get(priority, 24))
        )

        ticket = self.repo.create(
            ticket_no=self._generate_ticket_no(),
            title=title,
            description=description,
            category=category,
            priority=priority,
            status=status,
            source=source,
            customer_id=customer_id,
            order_id=order_id,
            assignee_id=assignee_id,
            creator_id=creator_id,
            tags=tags,
            sla_due_at=sla_due_at,
        )

        if complaint is not None:
            complaint.ticket_id = ticket.id
            self.db.commit()

        return ticket

    # ------------------------------------------------------------------ 更新
    def update_ticket(self, ticket_id: int, payload: TicketUpdate) -> Ticket:
        """更新工单；已关闭工单不可修改。"""
        ticket = self.get_ticket(ticket_id)
        if ticket.status == TicketStatus.CLOSED:
            raise BusinessError("工单已关闭，不可修改")

        data = payload.model_dump(exclude_unset=True)

        if data.get("assignee_id") is not None:
            UserService(self.db).require_assignable(data["assignee_id"])

        target_status = data.pop("status", None)
        if target_status is not None:
            self._apply_status(ticket, target_status)

        if data:
            ticket = self.repo.update(ticket, **data)
        return ticket

    def assign(self, ticket_id: int, payload: TicketAssignRequest) -> Ticket:
        """分配工单给管理员/客服。"""
        ticket = self.get_ticket(ticket_id)
        if ticket.status == TicketStatus.CLOSED:
            raise BusinessError("工单已关闭，不可分配")
        if ticket.status in (TicketStatus.RESOLVED,):
            raise BusinessError("工单已解决，请先重新打开再分配")

        UserService(self.db).require_assignable(payload.assignee_id)
        ticket.assignee_id = payload.assignee_id
        if ticket.status in (
            TicketStatus.OPEN,
            TicketStatus.ASSIGNED,
            TicketStatus.PENDING_CUSTOMER,
        ):
            ticket.status = TicketStatus.ASSIGNED
        self.db.commit()
        self.db.refresh(ticket)
        return ticket

    def change_status(
        self, ticket_id: int, payload: TicketStatusRequest
    ) -> Ticket:
        """按流转规则变更工单状态。"""
        ticket = self.get_ticket(ticket_id)
        self._apply_status(ticket, payload.status)
        return ticket

    def close_ticket(
        self, ticket_id: int, payload: TicketCloseRequest | None = None
    ) -> Ticket:
        """关闭工单；已关闭时返回冲突错误。"""
        ticket = self.get_ticket(ticket_id)
        if ticket.status == TicketStatus.CLOSED:
            raise ConflictError("工单已关闭")
        ticket.status = TicketStatus.CLOSED
        ticket.closed_at = datetime.now(timezone.utc)
        if ticket.resolved_at is None:
            ticket.resolved_at = ticket.closed_at
        self.db.commit()
        self.db.refresh(ticket)
        return ticket

    # ------------------------------------------------------------------ 统计
    def stats_overview(self) -> TicketStatsOut:
        """工单统计：各状态/优先级数量、今日新增、平均处理时长与 SLA 超时。"""
        by_status = {status: 0 for status in TicketStatus.ALL}
        by_priority = {priority: 0 for priority in TicketPriority.ALL}

        for status, count in self.db.execute(
            select(Ticket.status, func.count(Ticket.id)).group_by(Ticket.status)
        ).all():
            by_status[status] = int(count)
        for priority, count in self.db.execute(
            select(Ticket.priority, func.count(Ticket.id)).group_by(Ticket.priority)
        ).all():
            by_priority[priority] = int(count)

        total = sum(by_status.values())
        now = datetime.now(timezone.utc)
        today_start = now.replace(hour=0, minute=0, second=0, microsecond=0)
        today_created = self.db.execute(
            select(func.count(Ticket.id)).where(Ticket.created_at >= today_start)
        ).scalar_one()

        rows = self.db.execute(
            select(Ticket.created_at, Ticket.resolved_at).where(
                Ticket.resolved_at.is_not(None)
            )
        ).all()
        durations: list[float] = []
        for created_at, resolved_at in rows:
            if created_at is None or resolved_at is None:
                continue
            if created_at.tzinfo is None:
                created_at = created_at.replace(tzinfo=timezone.utc)
            if resolved_at.tzinfo is None:
                resolved_at = resolved_at.replace(tzinfo=timezone.utc)
            durations.append((resolved_at - created_at).total_seconds() / 3600)
        avg_hours = round(sum(durations) / len(durations), 2) if durations else 0

        sla_overdue = self.db.execute(
            select(func.count(Ticket.id)).where(
                Ticket.sla_due_at.is_not(None),
                Ticket.sla_due_at < now,
                Ticket.status.not_in((TicketStatus.RESOLVED, TicketStatus.CLOSED)),
            )
        ).scalar_one()

        open_count = sum(
            by_status.get(status, 0)
            for status in (
                TicketStatus.OPEN,
                TicketStatus.ASSIGNED,
                TicketStatus.IN_PROGRESS,
                TicketStatus.PENDING_CUSTOMER,
            )
        )
        return TicketStatsOut(
            total=total,
            by_status=by_status,
            by_priority=by_priority,
            today_created=int(today_created),
            avg_handling_hours=float(avg_hours),
            sla_overdue=int(sla_overdue),
            open_count=int(open_count),
            closed_count=by_status.get(TicketStatus.CLOSED, 0),
        )

    # ------------------------------------------------------------------ 内部
    def _apply_status(self, ticket: Ticket, target: str) -> Ticket:
        """校验并应用工单状态流转。"""
        if target not in TicketStatus.ALL:
            raise BusinessError(f"工单状态不合法: {target}")
        if ticket.status == TicketStatus.CLOSED:
            raise BusinessError("工单已关闭，不可再变更状态")
        if target == ticket.status:
            return ticket

        allowed = _ALLOWED_TRANSITIONS.get(ticket.status, set())
        if target not in allowed:
            raise BusinessError(
                f"不允许从 {ticket.status} 流转到 {target}，可流转状态: "
                f"{', '.join(sorted(allowed)) or '无'}"
            )

        previous_status = ticket.status
        ticket.status = target
        now = datetime.now(timezone.utc)
        if target == TicketStatus.RESOLVED and ticket.resolved_at is None:
            ticket.resolved_at = now
        if target == TicketStatus.CLOSED:
            ticket.closed_at = now
            if ticket.resolved_at is None:
                ticket.resolved_at = now
        if target == TicketStatus.IN_PROGRESS:
            ticket.closed_at = None
            if previous_status == TicketStatus.RESOLVED:
                ticket.resolved_at = None
        self.db.commit()
        self.db.refresh(ticket)
        return ticket

    def _generate_ticket_no(self) -> str:
        """生成工单号：TK + 时间戳 + 随机后缀。"""
        now = datetime.now(timezone.utc)
        for _ in range(5):
            candidate = f"TK{now:%Y%m%d%H%M%S}{random.randint(0, 999):03d}"
            if self.repo.get_by(ticket_no=candidate) is None:
                return candidate
        return f"TK{now:%Y%m%d%H%M%S}{uuid.uuid4().hex[:6].upper()}"
