"""工具：修改订单（写操作，高风险，需权限 order:write）。

支持修改收货人、联系电话、收货地址和备注；仅未发货订单可修改。
数据库不可用时更新演示数据，便于无库演示。
"""

from __future__ import annotations

import logging
from typing import Any

from sqlalchemy import select

from app.database.postgres.connection import session_scope
from app.database.postgres.models import Order
from app.harness.tool_manager.tool_schema import tool
from app.tools import demo_data

logger = logging.getLogger(__name__)

_EDITABLE_STATUS = {"pending_payment", "paid"}


@tool(
    name="modify_order",
    description=(
        "修改未发货订单的收货人、联系电话、收货地址或备注。"
        "属于写操作，需要 order:write 权限；已发货订单不能修改地址，需引导改派或拒收。"
    ),
    parameters={
        "type": "object",
        "properties": {
            "order_no": {"type": "string", "description": "订单号（必填）"},
            "receiver_name": {"type": "string", "description": "新的收货人姓名"},
            "receiver_phone": {"type": "string", "description": "新的收货人电话"},
            "shipping_address": {
                "type": "object",
                "description": "新的收货地址，建议传 province/city/district/detail",
                "properties": {
                    "province": {"type": "string"},
                    "city": {"type": "string"},
                    "district": {"type": "string"},
                    "detail": {"type": "string"},
                },
                "additionalProperties": True,
            },
            "remark": {"type": "string", "description": "新的订单备注"},
        },
        "required": ["order_no"],
        "additionalProperties": False,
    },
    permission="order:write",
    risk_level="high",
    tags=["order", "write"],
)
def modify_order(
    order_no: str,
    receiver_name: str | None = None,
    receiver_phone: str | None = None,
    shipping_address: dict[str, Any] | None = None,
    remark: str | None = None,
) -> dict[str, Any]:
    """修改订单信息，返回修改前后的对比。"""
    updates: dict[str, Any] = {}
    if receiver_name is not None:
        updates["receiver_name"] = receiver_name
    if receiver_phone is not None:
        updates["receiver_phone"] = receiver_phone
    if shipping_address is not None:
        updates["shipping_address"] = shipping_address
    if remark is not None:
        updates["remark"] = remark
    if not updates:
        return {
            "modified": False,
            "order_no": order_no,
            "message": "请提供需要修改的字段（收货人/电话/地址/备注）。",
        }

    try:
        with session_scope() as session:
            order = (
                session.execute(select(Order).where(Order.order_no == order_no.strip()))
                .scalars()
                .first()
            )
            if order is None:
                raise LookupError("订单不存在")
            if order.status not in _EDITABLE_STATUS:
                return {
                    "modified": False,
                    "order_no": order.order_no,
                    "order_status": order.status,
                    "message": "订单已发货或已结束，无法直接修改。可联系快递改派，或拒收后重新下单。",
                    "source": "database",
                }
            before = {
                "receiver_name": order.receiver_name,
                "receiver_phone": order.receiver_phone,
                "shipping_address": dict(order.shipping_address or {}),
                "remark": order.remark,
            }
            for field, value in updates.items():
                setattr(order, field, value)
            session.flush()
            after = {
                "receiver_name": order.receiver_name,
                "receiver_phone": order.receiver_phone,
                "shipping_address": dict(order.shipping_address or {}),
                "remark": order.remark,
            }
            return {
                "modified": True,
                "order_no": order.order_no,
                "order_status": order.status,
                "before": before,
                "after": after,
                "changed_fields": list(updates.keys()),
                "source": "database",
            }
    except Exception as exc:  # noqa: BLE001
        if isinstance(exc, LookupError):
            logger.info("modify_order 演示回退：%s", exc)
        else:
            logger.warning("modify_order 数据库操作失败，回退演示数据: %s", exc)

    order = demo_data.find_order(order_no=order_no)
    if order is None:
        return {
            "modified": False,
            "order_no": order_no,
            "message": "未找到该订单。",
            "source": "demo",
        }
    if order["status"] not in _EDITABLE_STATUS:
        return {
            "modified": False,
            "order_no": order["order_no"],
            "order_status": order["status"],
            "message": "订单已发货或已结束，无法直接修改。可联系快递改派，或拒收后重新下单。",
            "source": "demo",
        }
    before = {
        "receiver_name": order.get("receiver_name"),
        "receiver_phone": order.get("receiver_phone"),
        "shipping_address": dict(order.get("shipping_address") or {}),
        "remark": order.get("remark"),
    }
    for stored in demo_data.ORDERS:
        if stored["order_no"] == order["order_no"]:
            stored.update(updates)
            break
    after = {
        "receiver_name": updates.get("receiver_name", before["receiver_name"]),
        "receiver_phone": updates.get("receiver_phone", before["receiver_phone"]),
        "shipping_address": updates.get("shipping_address", before["shipping_address"]),
        "remark": updates.get("remark", before["remark"]),
    }
    return {
        "modified": True,
        "order_no": order["order_no"],
        "order_status": order["status"],
        "before": before,
        "after": after,
        "changed_fields": list(updates.keys()),
        "source": "demo",
        "note": "当前为演示数据模式，修改仅在本次进程内生效。",
    }
