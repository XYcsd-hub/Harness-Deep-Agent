"""工具：查询订单详情（只读）。

支持订单号、客户ID（用户说“我的订单”但没给单号时使用）和关键词（商品/收货人）
三种查询方式；返回订单状态、金额、商品、地址、物流与状态时间线。
"""

from __future__ import annotations

import logging
from typing import Any

from sqlalchemy import or_, select

from app.database.postgres.connection import session_scope
from app.database.postgres.models import Logistics, Order
from app.harness.tool_manager.tool_schema import tool
from app.tools import demo_data

logger = logging.getLogger(__name__)


@tool(
    name="get_order",
    description=(
        "查询订单详情：订单号、状态、金额、商品明细、收货地址、物流单号与状态时间线。"
        "用户说“我的订单”“查一下我的单子”但没提供单号时，传入 customer_id；"
        "也可以传 keyword 按商品名/收货人模糊查询。"
    ),
    parameters={
        "type": "object",
        "properties": {
            "order_no": {"type": "string", "description": "订单号，例如 SO202611280001"},
            "customer_id": {
                "type": "integer",
                "description": "客户ID，用户未提供订单号时按客户查询最近订单",
            },
            "keyword": {
                "type": "string",
                "description": "订单关键词：商品名、收货人、订单号片段",
            },
        },
        "additionalProperties": False,
    },
    permission="order:read",
    risk_level="low",
    tags=["order", "read"],
)
def get_order(
    order_no: str | None = None,
    customer_id: int | None = None,
    keyword: str | None = None,
) -> dict[str, Any]:
    """查询订单，返回 dict；查不到时返回 found=False 与提示。"""
    if not order_no and customer_id is None and not keyword:
        return {
            "found": False,
            "message": "请提供订单号，或告诉我您的客户ID，我帮您查询最近的订单。",
            "source": "demo",
        }
    try:
        with session_scope() as session:
            stmt = select(Order)
            if order_no:
                stmt = stmt.where(Order.order_no == order_no.strip())
            elif customer_id is not None:
                stmt = stmt.where(Order.customer_id == int(customer_id))
            else:
                like = f"%{keyword}%"
                stmt = stmt.where(
                    or_(
                        Order.order_no.like(like),
                        Order.receiver_name.like(like),
                        Order.remark.like(like),
                    )
                )
            order = (
                session.execute(stmt.order_by(Order.id.desc()))
                .scalars()
                .first()
            )
            if order is None:
                raise LookupError("订单不存在")
            logistics = (
                session.execute(
                    select(Logistics)
                    .where(Logistics.order_id == order.id)
                    .order_by(Logistics.id.desc())
                )
                .scalars()
                .first()
            )
            data = demo_data.order_to_dict(
                order,
                logistics=logistics,
                timeline=demo_data.build_order_timeline(
                    order.status,
                    placed_at=order.placed_at,
                    created_at=order.created_at,
                    logistics=logistics,
                ),
            )
            data["found"] = True
            data["source"] = "database"
            logger.info("get_order 命中数据库: order_no=%s", order.order_no)
            return data
    except Exception as exc:  # noqa: BLE001 - 数据库不可用时降级
        logger.warning("get_order 查询数据库失败，使用演示数据: %s", exc)

    order = demo_data.find_order(
        order_no=order_no, customer_id=customer_id, keyword=keyword
    )
    if order is None:
        return {
            "found": False,
            "message": "没有找到匹配的订单，请核对订单号后再试，或提供下单手机号。",
            "source": "demo",
        }
    data = demo_data.demo_order_detail(order)
    data["found"] = True
    return data
