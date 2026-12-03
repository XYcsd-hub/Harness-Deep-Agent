"""订单表模型。"""

from __future__ import annotations

from datetime import datetime
from decimal import Decimal

from sqlalchemy import DateTime, ForeignKey, JSON, Numeric, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.core.constants import OrderStatus
from app.database.postgres.base import Base, TimestampMixin


class Order(Base, TimestampMixin):
    __tablename__ = "orders"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    order_no: Mapped[str] = mapped_column(String(64), unique=True, index=True)
    customer_id: Mapped[int] = mapped_column(
        ForeignKey("customers.id", ondelete="RESTRICT"), index=True
    )
    status: Mapped[str] = mapped_column(
        String(32), default=OrderStatus.PENDING_PAYMENT, index=True
    )
    total_amount: Mapped[Decimal] = mapped_column(Numeric(12, 2), default=0)
    discount_amount: Mapped[Decimal] = mapped_column(Numeric(12, 2), default=0)
    payable_amount: Mapped[Decimal] = mapped_column(Numeric(12, 2), default=0)
    currency: Mapped[str] = mapped_column(String(8), default="CNY")
    payment_method: Mapped[str | None] = mapped_column(String(32), nullable=True)
    receiver_name: Mapped[str | None] = mapped_column(String(64), nullable=True)
    receiver_phone: Mapped[str | None] = mapped_column(String(32), nullable=True)
    shipping_address: Mapped[dict | None] = mapped_column(JSON, default=dict)
    items: Mapped[list | None] = mapped_column(JSON, default=list)
    remark: Mapped[str | None] = mapped_column(Text, nullable=True)
    placed_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )

    def __repr__(self) -> str:  # pragma: no cover
        return f"<Order id={self.id} no={self.order_no!r} status={self.status!r}>"
