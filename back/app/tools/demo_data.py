"""业务演示数据与轻量序列化辅助。

职责：
1. 提供一套完整的客户 / 订单 / 支付 / 物流 / 退款 / 投诉 / 工单 / 政策 / FAQ 演示数据，
   使系统在**没有数据库**的情况下也能完整演示智能客服对话；
2. 提供 ORM 对象到 dict 的序列化函数，保证所有业务工具只返回可 JSON 序列化的 dict；
3. 提供演示数据的查找函数，工具在数据库异常或查不到记录时回退到这里。

注意：本模块只使用标准库，不依赖数据库连接，导入安全。
"""

from __future__ import annotations

import copy
import re
from datetime import datetime, timedelta, timezone
from typing import Any

# ---------------------------------------------------------------------------
# 基础工具函数
# ---------------------------------------------------------------------------


def now() -> datetime:
    """当前 UTC 时间。"""
    return datetime.now(timezone.utc)


def iso(value: datetime | str | None) -> str | None:
    """把 datetime 转成 ISO 字符串（None 原样返回）。"""
    if value is None:
        return None
    if isinstance(value, str):
        return value
    if value.tzinfo is None:
        value = value.replace(tzinfo=timezone.utc)
    return value.isoformat()


def money(value: Any) -> float:
    """金额统一转 float，避免 Decimal 无法 JSON 序列化。"""
    try:
        return round(float(value or 0), 2)
    except (TypeError, ValueError):
        return 0.0


def _days_ago(days: int, hours: int = 0) -> datetime:
    return now() - timedelta(days=days, hours=hours)


def _dt(text: str) -> datetime:
    return datetime.fromisoformat(text)


# ---------------------------------------------------------------------------
# 演示数据：客户 / 会员
# ---------------------------------------------------------------------------

CUSTOMERS: list[dict[str, Any]] = [
    {
        "id": 1,
        "customer_no": "CU20260001",
        "name": "张伟",
        "phone": "13800001111",
        "email": "zhangwei@example.com",
        "gender": "male",
        "member_level": "gold",
        "points": 3280,
        "total_spent": 12680.50,
        "tags": ["高价值客户", "数码爱好者", "偏好顺丰"],
        "remark": "老客户，历史投诉 0 次，对物流时效敏感。",
        "last_contact_at": _days_ago(0, 2),
    },
    {
        "id": 2,
        "customer_no": "CU20260002",
        "name": "李娜",
        "phone": "13900002222",
        "email": "lina@example.com",
        "gender": "female",
        "member_level": "silver",
        "points": 860,
        "total_spent": 3560.00,
        "tags": ["新客", "价格敏感"],
        "remark": "注册 3 个月，首次购买智能手表。",
        "last_contact_at": _days_ago(1),
    },
    {
        "id": 3,
        "customer_no": "CU20260003",
        "name": "王强",
        "phone": "13700003333",
        "email": "wangqiang@example.com",
        "gender": "male",
        "member_level": "normal",
        "points": 120,
        "total_spent": 199.00,
        "tags": ["普通会员"],
        "remark": "仅购买过保温杯一次。",
        "last_contact_at": _days_ago(30),
    },
]

MEMBERSHIPS: dict[str, dict[str, Any]] = {
    "normal": {
        "level": "normal",
        "label": "普通会员",
        "discount": 1.0,
        "free_shipping_threshold": 199.0,
        "points_rate": 1.0,
        "benefits": ["积分抵现", "生日优惠券"],
        "next_level": "silver",
        "upgrade_hint": "累计消费满 2000 元升级为白银会员",
    },
    "silver": {
        "level": "silver",
        "label": "白银会员",
        "discount": 0.98,
        "free_shipping_threshold": 99.0,
        "points_rate": 1.2,
        "benefits": ["98 折会员价", "满 99 包邮", "生日双倍积分", "7 天无理由退货"],
        "next_level": "gold",
        "upgrade_hint": "累计消费满 10000 元升级为黄金会员",
    },
    "gold": {
        "level": "gold",
        "label": "黄金会员",
        "discount": 0.95,
        "free_shipping_threshold": 0.0,
        "points_rate": 1.5,
        "benefits": [
            "95 折会员价",
            "全场包邮",
            "专属客服通道",
            "退货免运费",
            "生日礼包",
            "优先发货",
        ],
        "next_level": "platinum",
        "upgrade_hint": "累计消费满 30000 元升级为铂金会员",
    },
    "platinum": {
        "level": "platinum",
        "label": "铂金会员",
        "discount": 0.9,
        "free_shipping_threshold": 0.0,
        "points_rate": 2.0,
        "benefits": ["9 折会员价", "专属客户经理", "极速退款", "免费上门取件", "优先客服"],
        "next_level": None,
        "upgrade_hint": "已是最高等级会员",
    },
}

# ---------------------------------------------------------------------------
# 演示数据：订单 / 支付 / 物流
# ---------------------------------------------------------------------------

ORDERS: list[dict[str, Any]] = [
    {
        "id": 1001,
        "order_no": "SO202611280001",
        "customer_id": 1,
        "status": "shipped",
        "total_amount": 899.00,
        "discount_amount": 44.95,
        "payable_amount": 854.05,
        "currency": "CNY",
        "payment_method": "alipay",
        "receiver_name": "张伟",
        "receiver_phone": "13800001111",
        "shipping_address": {
            "province": "上海市",
            "city": "上海市",
            "district": "浦东新区",
            "detail": "世纪大道 100 号 8 栋 1201 室",
        },
        "items": [
            {
                "sku": "SKU-1001",
                "name": "智能降噪耳机 Pro",
                "quantity": 1,
                "price": 899.00,
                "spec": "曜石黑",
            }
        ],
        "remark": "请放门卫，勿放快递柜。",
        "placed_at": _days_ago(4),
    },
    {
        "id": 1002,
        "order_no": "SO202611290002",
        "customer_id": 1,
        "status": "delivered",
        "total_amount": 299.00,
        "discount_amount": 0.00,
        "payable_amount": 299.00,
        "currency": "CNY",
        "payment_method": "wechat",
        "receiver_name": "张伟",
        "receiver_phone": "13800001111",
        "shipping_address": {
            "province": "浙江省",
            "city": "杭州市",
            "district": "西湖区",
            "detail": "文三路 478 号 A 座 902",
        },
        "items": [
            {
                "sku": "SKU-2002",
                "name": "运动手环 5 代",
                "quantity": 1,
                "price": 299.00,
                "spec": "午夜蓝",
            }
        ],
        "remark": "",
        "placed_at": _days_ago(5),
    },
    {
        "id": 1003,
        "order_no": "SO202612010003",
        "customer_id": 2,
        "status": "paid",
        "total_amount": 1599.00,
        "discount_amount": 31.98,
        "payable_amount": 1567.02,
        "currency": "CNY",
        "payment_method": "alipay",
        "receiver_name": "李娜",
        "receiver_phone": "13900002222",
        "shipping_address": {
            "province": "北京市",
            "city": "北京市",
            "district": "朝阳区",
            "detail": "望京 SOHO T3 座 2201",
        },
        "items": [
            {
                "sku": "SKU-3003",
                "name": "智能手表 GT5",
                "quantity": 1,
                "price": 1599.00,
                "spec": "星光银",
            }
        ],
        "remark": "工作日送货，提前电话联系。",
        "placed_at": _days_ago(1),
    },
    {
        "id": 1004,
        "order_no": "SO202610150004",
        "customer_id": 3,
        "status": "completed",
        "total_amount": 199.00,
        "discount_amount": 0.00,
        "payable_amount": 199.00,
        "currency": "CNY",
        "payment_method": "wechat",
        "receiver_name": "王强",
        "receiver_phone": "13700003333",
        "shipping_address": {
            "province": "广东省",
            "city": "深圳市",
            "district": "南山区",
            "detail": "科技园南路 18 号 3 栋 501",
        },
        "items": [
            {
                "sku": "SKU-4004",
                "name": "真空保温杯 500ml",
                "quantity": 1,
                "price": 199.00,
                "spec": "钛金灰",
            }
        ],
        "remark": "",
        "placed_at": _days_ago(48),
    },
]

PAYMENTS: list[dict[str, Any]] = [
    {
        "id": 1,
        "payment_no": "PAY20261128000101",
        "order_id": 1001,
        "order_no": "SO202611280001",
        "amount": 854.05,
        "method": "alipay",
        "status": "succeeded",
        "transaction_id": "2026112822001440071234567890",
        "paid_at": _days_ago(4),
    },
    {
        "id": 2,
        "payment_no": "PAY20261129000201",
        "order_id": 1002,
        "order_no": "SO202611290002",
        "amount": 299.00,
        "method": "wechat",
        "status": "succeeded",
        "transaction_id": "4200001887202611291234567890",
        "paid_at": _days_ago(5),
    },
    {
        "id": 3,
        "payment_no": "PAY20261201000301",
        "order_id": 1003,
        "order_no": "SO202612010003",
        "amount": 1567.02,
        "method": "alipay",
        "status": "succeeded",
        "transaction_id": "2026120122001440079876543210",
        "paid_at": _days_ago(1),
    },
    {
        "id": 4,
        "payment_no": "PAY20261015000401",
        "order_id": 1004,
        "order_no": "SO202610150004",
        "amount": 199.00,
        "method": "wechat",
        "status": "succeeded",
        "transaction_id": "4200001887202610151234567890",
        "paid_at": _days_ago(48),
    },
]

LOGISTICS: list[dict[str, Any]] = [
    {
        "id": 1,
        "tracking_no": "SF1234567890123",
        "order_id": 1001,
        "order_no": "SO202611280001",
        "carrier": "顺丰速运",
        "carrier_phone": "95338",
        "status": "in_transit",
        "current_location": "杭州转运中心",
        "is_abnormal": False,
        "estimated_delivery_at": _days_ago(0, -6),
        "delivered_at": None,
        "events": [
            {"time": iso(_days_ago(4)), "location": "上海市", "description": "快件已揽收"},
            {"time": iso(_days_ago(3)), "location": "上海转运中心", "description": "快件已发出"},
            {"time": iso(_days_ago(1, 6)), "location": "杭州转运中心", "description": "快件已到达杭州转运中心"},
            {"time": iso(_days_ago(0, 8)), "location": "杭州西湖营业点", "description": "快件正在派送中，请保持电话畅通"},
        ],
    },
    {
        "id": 2,
        "tracking_no": "YT9876543210987",
        "order_id": 1002,
        "order_no": "SO202611290002",
        "carrier": "圆通速递",
        "carrier_phone": "95554",
        "status": "delayed",
        "current_location": "杭州西湖网点",
        "is_abnormal": True,
        "estimated_delivery_at": _days_ago(0, -24),
        "delivered_at": None,
        "events": [
            {"time": iso(_days_ago(5)), "location": "深圳市", "description": "快件已揽收"},
            {"time": iso(_days_ago(4)), "location": "深圳转运中心", "description": "快件已发出"},
            {"time": iso(_days_ago(3)), "location": "杭州转运中心", "description": "快件已到达杭州转运中心"},
            {"time": iso(_days_ago(3, 2)), "location": "杭州西湖网点", "description": "快件滞留网点，等待分拣（异常）"},
        ],
    },
    {
        "id": 3,
        "tracking_no": "JD0001112223334",
        "order_id": 1003,
        "order_no": "SO202612010003",
        "carrier": "京东物流",
        "carrier_phone": "950618",
        "status": "pending",
        "current_location": "北京亦庄仓",
        "is_abnormal": False,
        "estimated_delivery_at": _days_ago(0, -48),
        "delivered_at": None,
        "events": [
            {"time": iso(_days_ago(1)), "location": "北京亦庄仓", "description": "订单已进入仓库，等待出库"},
        ],
    },
    {
        "id": 4,
        "tracking_no": "ZTO5566778899001",
        "order_id": 1004,
        "order_no": "SO202610150004",
        "carrier": "中通快递",
        "carrier_phone": "95311",
        "status": "delivered",
        "current_location": "深圳市南山区",
        "is_abnormal": False,
        "estimated_delivery_at": _days_ago(47),
        "delivered_at": _days_ago(47),
        "events": [
            {"time": iso(_days_ago(48)), "location": "广州市", "description": "快件已揽收"},
            {"time": iso(_days_ago(47)), "location": "深圳市南山区", "description": "快件已签收，签收人：本人"},
        ],
    },
]

# ---------------------------------------------------------------------------
# 演示数据：退款 / 投诉 / 工单
# ---------------------------------------------------------------------------

REFUNDS: list[dict[str, Any]] = [
    {
        "id": 1,
        "refund_no": "RF202612010001",
        "order_no": "SO202611290002",
        "order_id": 1002,
        "customer_id": 1,
        "amount": 299.00,
        "reason": "质量问题",
        "description": "手环屏幕出现亮点，申请退款。",
        "status": "pending",
        "eligibility": {
            "eligible": True,
            "reasons": ["签收未超过 7 天", "商品支持 7 天无理由退货"],
            "suggested_amount": 299.00,
        },
        "created_at": _days_ago(1),
    },
    {
        "id": 2,
        "refund_no": "RF202611200002",
        "order_no": "SO202610150004",
        "order_id": 1004,
        "customer_id": 3,
        "amount": 199.00,
        "reason": "不想要了",
        "description": "超出退货时效，申请退款未通过。",
        "status": "rejected",
        "eligibility": {
            "eligible": False,
            "reasons": ["签收已超过 7 天", "商品已拆封使用"],
            "suggested_amount": 0.0,
        },
        "created_at": _days_ago(12),
    },
]

COMPLAINTS: list[dict[str, Any]] = [
    {
        "id": 1,
        "complaint_no": "CP202612010001",
        "customer_id": 1,
        "order_no": "SO202611290002",
        "category": "logistics",
        "title": "物流滞留三天未派送",
        "content": "我的运动手环显示到杭州西湖网点后一直不派送，已经三天了，联系客服也没人处理，非常失望！",
        "sentiment": "negative",
        "severity": "high",
        "status": "open",
        "solution": None,
        "created_at": _days_ago(1),
    },
    {
        "id": 2,
        "complaint_no": "CP202611260002",
        "customer_id": 2,
        "order_no": "SO202612010003",
        "category": "service",
        "title": "客服响应慢",
        "content": "咨询发货时间，等了很久才有人回复。",
        "sentiment": "neutral",
        "severity": "normal",
        "status": "resolved",
        "solution": "已致歉并补偿 20 元优惠券。",
        "created_at": _days_ago(6),
    },
]

TICKETS: list[dict[str, Any]] = [
    {
        "id": 1,
        "ticket_no": "TK202612010001",
        "title": "物流滞留三天未派送",
        "description": "订单 SO202611290002 物流滞留杭州西湖网点，客户要求尽快派送并给出解释。",
        "category": "logistics",
        "priority": "high",
        "status": "in_progress",
        "source": "chat",
        "customer_id": 1,
        "order_no": "SO202611290002",
        "assignee_id": 2,
        "tags": ["物流异常", "高优先级", "顺丰/圆通"],
        "created_at": _days_ago(1),
        "resolved_at": None,
        "closed_at": None,
    },
    {
        "id": 2,
        "ticket_no": "TK202611250002",
        "title": "发票信息咨询",
        "description": "客户咨询电子发票开具方式。",
        "category": "invoice",
        "priority": "normal",
        "status": "closed",
        "source": "chat",
        "customer_id": 2,
        "order_no": "SO202612010003",
        "assignee_id": 3,
        "tags": ["发票"],
        "created_at": _days_ago(7),
        "resolved_at": _days_ago(6),
        "closed_at": _days_ago(6),
    },
]

# ---------------------------------------------------------------------------
# 演示数据：知识（政策 / FAQ）
# ---------------------------------------------------------------------------

POLICIES: list[dict[str, Any]] = [
    {
        "title": "七天无理由退货政策",
        "category": "退货",
        "content": (
            "自商品签收之日起 7 个自然日内，商品保持完好、不影响二次销售的情况下，"
            "客户可申请无理由退货。定制类、生鲜类、已激活的数码产品、拆封的贴身用品"
            "不支持无理由退货。黄金会员退货免运费，其他会员需自行承担退回运费。"
        ),
    },
    {
        "title": "退款到账时效",
        "category": "退款",
        "content": (
            "退款审核通过后 1 个工作日内原路退回。支付宝/微信支付通常 1-3 个工作日到账，"
            "银行卡 3-7 个工作日到账。若超时未到账，请提供退款单号联系人工客服核查。"
            "退款金额按实付金额计算，优惠券、积分抵扣部分不退还现金。"
        ),
    },
    {
        "title": "物流异常赔付标准",
        "category": "物流",
        "content": (
            "快件超过承诺时效 48 小时未更新物流信息，视为物流异常。"
            "经核实后可按订单实付金额的 5%-10% 发放补偿（最高 50 元），"
            "或提供等值优惠券；因物流原因导致的商品损坏可全额退款或补发。"
        ),
    },
    {
        "title": "订单修改与取消规则",
        "category": "订单",
        "content": (
            "未发货订单可修改收货地址、联系电话、发票信息，也可直接取消并全额退款；"
            "已发货订单无法修改地址，可联系快递改派或申请拒收后退款；"
            "已签收订单需走退货流程。订单取消后，优惠券在有效期内自动返还。"
        ),
    },
    {
        "title": "会员等级与权益",
        "category": "会员",
        "content": (
            "会员分为普通、白银、黄金、铂金四个等级，按累计消费金额自动升级。"
            "黄金会员享 95 折、全场包邮、专属客服和退货免运费；"
            "铂金会员享 9 折、专属客户经理、极速退款。积分可在下单时抵现，100 积分抵 1 元。"
        ),
    },
    {
        "title": "工单处理时效承诺",
        "category": "工单",
        "content": (
            "普通工单 24 小时内响应，高优先级工单 4 小时内响应，紧急工单 1 小时内响应。"
            "工单处理过程会同步到会话中，客户可在“我的工单”查看进度。"
        ),
    },
]

FAQS: list[dict[str, Any]] = [
    {
        "question": "如何修改收货地址？",
        "answer": (
            "订单未发货时，可在订单详情页点击“修改地址”，或直接把新地址发给客服由客服修改。"
            "订单已发货时无法直接修改，建议联系快递改派，或拒收后重新下单。"
        ),
        "category": "订单",
    },
    {
        "question": "退款多久能到账？",
        "answer": "审核通过后 1 个工作日内原路退回，支付宝/微信一般 1-3 个工作日，银行卡 3-7 个工作日。",
        "category": "退款",
    },
    {
        "question": "物流信息一直不更新怎么办？",
        "answer": "物流超过 48 小时未更新可判定为异常，客服会联系快递核实；确认丢件可全额退款或补发。",
        "category": "物流",
    },
    {
        "question": "如何联系人工客服？",
        "answer": "在对话中输入“转人工”，或拨打客服热线 400-800-1234（9:00-21:00），黄金及以上会员享专属通道。",
        "category": "服务",
    },
    {
        "question": "会员等级如何提升？",
        "answer": "按累计消费金额自动升级：满 2000 元升白银，满 10000 元升黄金，满 30000 元升铂金。",
        "category": "会员",
    },
    {
        "question": "订单可以取消吗？",
        "answer": "未发货订单可随时取消并全额退款；已发货订单可拒收后退款；已签收订单需申请退货。",
        "category": "订单",
    },
    {
        "question": "支持开发票吗？",
        "answer": "支持电子普通发票和增值税专用发票，可在订单详情页申请，1-3 个工作日开具并发送到邮箱。",
        "category": "发票",
    },
]


# ---------------------------------------------------------------------------
# ORM 对象序列化（工具层使用，保证返回 dict）
# ---------------------------------------------------------------------------


def customer_to_dict(customer: Any) -> dict[str, Any]:
    """客户 ORM 对象 → dict。"""
    return {
        "customer_id": getattr(customer, "id", None),
        "customer_no": getattr(customer, "customer_no", None),
        "name": getattr(customer, "name", None),
        "phone": getattr(customer, "phone", None),
        "email": getattr(customer, "email", None),
        "gender": getattr(customer, "gender", None),
        "member_level": getattr(customer, "member_level", "normal"),
        "points": getattr(customer, "points", 0),
        "total_spent": money(getattr(customer, "total_spent", 0)),
        "tags": list(getattr(customer, "tags", None) or []),
        "remark": getattr(customer, "remark", None),
        "last_contact_at": iso(getattr(customer, "last_contact_at", None)),
        "created_at": iso(getattr(customer, "created_at", None)),
    }


def membership_to_dict(level: str, customer: Any | None = None) -> dict[str, Any]:
    """会员等级 → 权益 dict，附带该客户当前积分 / 消费。"""
    info = copy.deepcopy(MEMBERSHIPS.get(level or "normal", MEMBERSHIPS["normal"]))
    if customer is not None:
        info.update(
            {
                "customer_id": getattr(customer, "id", None),
                "name": getattr(customer, "name", None),
                "points": getattr(customer, "points", 0),
                "total_spent": money(getattr(customer, "total_spent", 0)),
            }
        )
    return info


def payment_to_dict(payment: Any) -> dict[str, Any]:
    """支付 ORM 对象 → dict。"""
    return {
        "payment_no": getattr(payment, "payment_no", None),
        "order_id": getattr(payment, "order_id", None),
        "amount": money(getattr(payment, "amount", 0)),
        "method": getattr(payment, "method", None),
        "status": getattr(payment, "status", None),
        "transaction_id": getattr(payment, "transaction_id", None),
        "paid_at": iso(getattr(payment, "paid_at", None)),
    }


def logistics_to_dict(item: Any) -> dict[str, Any]:
    """物流 ORM 对象 → dict。"""
    events = []
    for event in getattr(item, "events", None) or []:
        if isinstance(event, dict):
            events.append(
                {
                    "time": event.get("time"),
                    "location": event.get("location"),
                    "description": event.get("description") or event.get("status"),
                }
            )
    return {
        "tracking_no": getattr(item, "tracking_no", None),
        "order_id": getattr(item, "order_id", None),
        "carrier": getattr(item, "carrier", None),
        "carrier_phone": getattr(item, "carrier_phone", None),
        "status": getattr(item, "status", None),
        "current_location": getattr(item, "current_location", None),
        "is_abnormal": bool(getattr(item, "is_abnormal", False)),
        "events": events,
        "estimated_delivery_at": iso(getattr(item, "estimated_delivery_at", None)),
        "delivered_at": iso(getattr(item, "delivered_at", None)),
    }


def order_to_dict(
    order: Any,
    *,
    logistics: Any | None = None,
    timeline: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    """订单 ORM 对象 → dict（含商品、地址、物流与状态时间线）。"""
    items = []
    for item in getattr(order, "items", None) or []:
        if isinstance(item, dict):
            items.append(
                {
                    "sku": item.get("sku"),
                    "name": item.get("name"),
                    "quantity": item.get("quantity", 1),
                    "price": money(item.get("price", 0)),
                    "spec": item.get("spec"),
                }
            )
    return {
        "order_id": getattr(order, "id", None),
        "order_no": getattr(order, "order_no", None),
        "customer_id": getattr(order, "customer_id", None),
        "status": getattr(order, "status", None),
        "total_amount": money(getattr(order, "total_amount", 0)),
        "discount_amount": money(getattr(order, "discount_amount", 0)),
        "payable_amount": money(getattr(order, "payable_amount", 0)),
        "currency": getattr(order, "currency", "CNY"),
        "payment_method": getattr(order, "payment_method", None),
        "receiver_name": getattr(order, "receiver_name", None),
        "receiver_phone": getattr(order, "receiver_phone", None),
        "shipping_address": getattr(order, "shipping_address", None) or {},
        "items": items,
        "remark": getattr(order, "remark", None),
        "placed_at": iso(getattr(order, "placed_at", None)),
        "created_at": iso(getattr(order, "created_at", None)),
        "logistics": logistics_to_dict(logistics) if logistics is not None else None,
        "timeline": timeline or [],
    }


def refund_to_dict(refund: Any) -> dict[str, Any]:
    """退款 ORM 对象 → dict。"""
    return {
        "refund_no": getattr(refund, "refund_no", None),
        "order_id": getattr(refund, "order_id", None),
        "customer_id": getattr(refund, "customer_id", None),
        "amount": money(getattr(refund, "amount", 0)),
        "reason": getattr(refund, "reason", None),
        "description": getattr(refund, "description", None),
        "status": getattr(refund, "status", None),
        "eligibility": getattr(refund, "eligibility", None) or {},
        "review_remark": getattr(refund, "review_remark", None),
        "created_at": iso(getattr(refund, "created_at", None)),
        "refunded_at": iso(getattr(refund, "refunded_at", None)),
    }


def complaint_to_dict(complaint: Any) -> dict[str, Any]:
    """投诉 ORM 对象 → dict。"""
    return {
        "complaint_no": getattr(complaint, "complaint_no", None),
        "customer_id": getattr(complaint, "customer_id", None),
        "order_id": getattr(complaint, "order_id", None),
        "category": getattr(complaint, "category", None),
        "title": getattr(complaint, "title", None),
        "content": getattr(complaint, "content", None),
        "sentiment": getattr(complaint, "sentiment", None),
        "severity": getattr(complaint, "severity", "normal"),
        "analysis": getattr(complaint, "analysis", None) or {},
        "solution": getattr(complaint, "solution", None),
        "status": getattr(complaint, "status", None),
        "created_at": iso(getattr(complaint, "created_at", None)),
    }


def ticket_to_dict(ticket: Any) -> dict[str, Any]:
    """工单 ORM 对象 → dict。"""
    return {
        "ticket_no": getattr(ticket, "ticket_no", None),
        "title": getattr(ticket, "title", None),
        "description": getattr(ticket, "description", None),
        "category": getattr(ticket, "category", None),
        "priority": getattr(ticket, "priority", None),
        "status": getattr(ticket, "status", None),
        "source": getattr(ticket, "source", "manual"),
        "customer_id": getattr(ticket, "customer_id", None),
        "order_id": getattr(ticket, "order_id", None),
        "assignee_id": getattr(ticket, "assignee_id", None),
        "tags": list(getattr(ticket, "tags", None) or []),
        "created_at": iso(getattr(ticket, "created_at", None)),
        "resolved_at": iso(getattr(ticket, "resolved_at", None)),
        "closed_at": iso(getattr(ticket, "closed_at", None)),
    }


def build_order_timeline(
    status: str,
    *,
    placed_at: Any = None,
    created_at: Any = None,
    logistics: Any | None = None,
) -> list[dict[str, Any]]:
    """按订单状态与物流事件拼装状态时间线。"""
    timeline: list[dict[str, Any]] = []
    first_time = iso(placed_at) or iso(created_at) or iso(now())
    timeline.append({"time": first_time, "status": "created", "description": "订单已创建"})
    status_text = {
        "pending_payment": ("pending_payment", "等待买家付款"),
        "paid": ("paid", "买家已付款，等待发货"),
        "shipped": ("shipped", "商家已发货"),
        "delivered": ("delivered", "包裹已送达"),
        "completed": ("completed", "订单已完成"),
        "cancelled": ("cancelled", "订单已取消"),
        "refunding": ("refunding", "退款处理中"),
        "refunded": ("refunded", "退款已完成"),
    }.get(status or "")
    if status_text:
        timeline.append(
            {"time": first_time, "status": status_text[0], "description": status_text[1]}
        )
    if logistics is not None:
        for event in getattr(logistics, "events", None) or []:
            if not isinstance(event, dict):
                continue
            timeline.append(
                {
                    "time": event.get("time"),
                    "status": "logistics",
                    "description": f"{event.get('location', '')} {event.get('description', '')}".strip(),
                }
            )
    return timeline


# ---------------------------------------------------------------------------
# 演示数据查找函数（工具回退使用）
# ---------------------------------------------------------------------------


def find_customer(
    *,
    customer_id: int | None = None,
    phone: str | None = None,
    keyword: str | None = None,
) -> dict[str, Any] | None:
    """按客户 ID / 手机号 / 关键词查找演示客户。"""
    for customer in CUSTOMERS:
        if customer_id is not None and int(customer["id"]) == int(customer_id):
            return copy.deepcopy(customer)
    for customer in CUSTOMERS:
        if phone and customer.get("phone") == phone:
            return copy.deepcopy(customer)
    if keyword:
        for customer in CUSTOMERS:
            text = f"{customer['name']} {customer.get('phone', '')} {customer['customer_no']}"
            if keyword in text:
                return copy.deepcopy(customer)
    return None


def find_customer_orders(customer_id: int) -> list[dict[str, Any]]:
    """某客户的演示订单列表（按时间倒序）。"""
    return [
        copy.deepcopy(order)
        for order in ORDERS
        if int(order["customer_id"]) == int(customer_id)
    ]


def find_order(
    *,
    order_no: str | None = None,
    customer_id: int | None = None,
    keyword: str | None = None,
) -> dict[str, Any] | None:
    """按订单号 / 客户 / 关键词查找演示订单。"""
    if order_no:
        normalized = order_no.strip().upper()
        for order in ORDERS:
            if order["order_no"].upper() == normalized:
                return copy.deepcopy(order)
        # 支持模糊：用户可能只记得后几位
        for order in ORDERS:
            if normalized and normalized in order["order_no"]:
                return copy.deepcopy(order)
    if customer_id is not None:
        candidates = find_customer_orders(customer_id)
        if candidates:
            return sorted(candidates, key=lambda item: item["id"], reverse=True)[0]
    if keyword:
        for order in ORDERS:
            item_names = " ".join(str(item.get("name", "")) for item in order.get("items", []))
            text = (
                f"{order['order_no']} {item_names} "
                f"{order.get('receiver_name', '')} {order.get('remark', '')}"
            )
            if keyword in text:
                return copy.deepcopy(order)
    return None


def find_order_by_id(order_id: int) -> dict[str, Any] | None:
    """按主键查找演示订单。"""
    for order in ORDERS:
        if int(order["id"]) == int(order_id):
            return copy.deepcopy(order)
    return None


def find_logistics(
    *,
    order_no: str | None = None,
    tracking_no: str | None = None,
    customer_id: int | None = None,
) -> dict[str, Any] | None:
    """查找演示物流记录（支持订单号 / 运单号 / 客户）。"""
    if tracking_no:
        for item in LOGISTICS:
            if item["tracking_no"].upper() == tracking_no.strip().upper():
                return copy.deepcopy(item)
    order = None
    if order_no:
        order = find_order(order_no=order_no)
    elif customer_id is not None:
        order = find_order(customer_id=customer_id)
    if order is None:
        return None
    for item in LOGISTICS:
        if item["order_no"] == order["order_no"]:
            return copy.deepcopy(item)
    return None


def find_payment(
    *, order_no: str | None = None, customer_id: int | None = None
) -> dict[str, Any] | None:
    """查找演示支付记录。"""
    if order_no:
        for item in PAYMENTS:
            if item["order_no"].upper() == order_no.strip().upper():
                return copy.deepcopy(item)
    if customer_id is not None:
        orders = {order["order_no"] for order in find_customer_orders(customer_id)}
        for item in PAYMENTS:
            if item["order_no"] in orders:
                return copy.deepcopy(item)
    return None


def find_refund(
    *,
    refund_no: str | None = None,
    order_no: str | None = None,
    customer_id: int | None = None,
) -> dict[str, Any] | None:
    """查找演示退款记录。"""
    if refund_no:
        for item in REFUNDS:
            if item["refund_no"].upper() == refund_no.strip().upper():
                return copy.deepcopy(item)
    if order_no:
        for item in REFUNDS:
            if item["order_no"].upper() == order_no.strip().upper():
                return copy.deepcopy(item)
    if customer_id is not None:
        candidates = [
            item for item in REFUNDS if int(item["customer_id"]) == int(customer_id)
        ]
        if candidates:
            return copy.deepcopy(sorted(candidates, key=lambda x: x["id"], reverse=True)[0])
    return None


def find_complaint(
    *,
    complaint_no: str | None = None,
    customer_id: int | None = None,
    keyword: str | None = None,
) -> dict[str, Any] | None:
    """查找演示投诉记录。"""
    if complaint_no:
        for item in COMPLAINTS:
            if item["complaint_no"].upper() == complaint_no.strip().upper():
                return copy.deepcopy(item)
    candidates = list(COMPLAINTS)
    if customer_id is not None:
        candidates = [item for item in candidates if int(item["customer_id"]) == int(customer_id)]
    if keyword:
        candidates = [
            item
            for item in candidates
            if keyword in f"{item['title']} {item['content']}"
        ]
    if candidates:
        return copy.deepcopy(sorted(candidates, key=lambda x: x["id"], reverse=True)[0])
    return None


def find_ticket(
    *,
    ticket_no: str | None = None,
    customer_id: int | None = None,
    order_no: str | None = None,
) -> dict[str, Any] | None:
    """查找演示工单。"""
    if ticket_no:
        for item in TICKETS:
            if item["ticket_no"].upper() == ticket_no.strip().upper():
                return copy.deepcopy(item)
    candidates = list(TICKETS)
    if customer_id is not None:
        candidates = [item for item in candidates if item.get("customer_id") == customer_id]
    if order_no:
        candidates = [item for item in candidates if item.get("order_no") == order_no]
    if candidates:
        return copy.deepcopy(sorted(candidates, key=lambda x: x["id"], reverse=True)[0])
    return None


def search_policies(query: str, top_k: int = 3) -> list[dict[str, Any]]:
    """在演示政策中做关键词匹配。"""
    tokens = _tokens(query)
    scored: list[tuple[float, dict[str, Any]]] = []
    for policy in POLICIES:
        text = f"{policy['title']} {policy['category']} {policy['content']}"
        score = _overlap(tokens, text)
        if score > 0:
            scored.append((score, policy))
    scored.sort(key=lambda item: item[0], reverse=True)
    results = []
    for score, policy in scored[: max(1, top_k)]:
        item = copy.deepcopy(policy)
        item["score"] = round(min(1.0, score), 4)
        item["source"] = "builtin-policy"
        results.append(item)
    return results


def search_faqs(query: str, top_k: int = 3) -> list[dict[str, Any]]:
    """在演示 FAQ 中做关键词匹配。"""
    tokens = _tokens(query)
    scored: list[tuple[float, dict[str, Any]]] = []
    for faq in FAQS:
        text = f"{faq['question']} {faq['answer']} {faq['category']}"
        score = _overlap(tokens, text)
        if score > 0:
            scored.append((score, faq))
    scored.sort(key=lambda item: item[0], reverse=True)
    results = []
    for score, faq in scored[: max(1, top_k)]:
        item = copy.deepcopy(faq)
        item["score"] = round(min(1.0, score), 4)
        item["source"] = "builtin-faq"
        results.append(item)
    return results


def as_object(payload: dict[str, Any]) -> Any:
    """把演示 dict 包装成属性访问对象，复用 ORM 序列化函数。"""

    class _Obj:
        pass

    obj = _Obj()
    obj.__dict__.update(payload)
    if "id" in payload:
        obj.id = payload["id"]
    return obj


def demo_order_detail(order: dict[str, Any]) -> dict[str, Any]:
    """演示订单 → 完整订单 dict（含物流与状态时间线）。"""
    logistics = next(
        (item for item in LOGISTICS if item["order_no"] == order["order_no"]), None
    )
    data = order_to_dict(
        as_object(order),
        logistics=as_object(logistics) if logistics else None,
        timeline=build_order_timeline(
            order.get("status", ""),
            placed_at=order.get("placed_at"),
            logistics=as_object(logistics) if logistics else None,
        ),
    )
    data["source"] = "demo"
    return data


def demo_logistics_detail(item: dict[str, Any]) -> dict[str, Any]:
    """演示物流 → dict（附带订单摘要与异常判断）。"""
    data = logistics_to_dict(as_object(item))
    order = next(
        (order for order in ORDERS if order["order_no"] == item.get("order_no")), None
    )
    data["order_no"] = item.get("order_no")
    data["order"] = (
        {
            "order_no": order["order_no"],
            "status": order["status"],
            "payable_amount": money(order["payable_amount"]),
            "receiver_name": order.get("receiver_name"),
        }
        if order
        else None
    )
    data["abnormal_analysis"] = analyze_logistics_abnormal(data)
    data["source"] = "demo"
    return data


def analyze_logistics_abnormal(data: dict[str, Any]) -> dict[str, Any]:
    """根据物流状态给出异常判断与建议（工具与子 Agent 共用）。"""
    status = str(data.get("status") or "").lower()
    is_abnormal = bool(data.get("is_abnormal")) or status in {"delayed", "exception", "lost"}
    events = data.get("events") or []
    last_event_time = events[-1].get("time") if events else None
    stale_hours: float | None = None
    if last_event_time:
        try:
            last_dt = datetime.fromisoformat(str(last_event_time))
            if last_dt.tzinfo is None:
                last_dt = last_dt.replace(tzinfo=timezone.utc)
            stale_hours = round((now() - last_dt).total_seconds() / 3600, 1)
        except (TypeError, ValueError):
            stale_hours = None
    if stale_hours is not None and stale_hours >= 48:
        is_abnormal = True
    suggestions: list[str] = []
    if is_abnormal:
        suggestions = [
            "联系承运商核实包裹状态并催促派送",
            "向客户同步异常原因与预计派送时间",
            "若 24 小时内仍无进展，按物流异常补偿标准发放补偿或补发",
        ]
    return {
        "is_abnormal": is_abnormal,
        "status": status or "unknown",
        "stale_hours": stale_hours,
        "suggestions": suggestions,
    }


def next_serial(prefix: str, existing: int = 0) -> str:
    """生成演示用业务单号，例如 ``TK202612030001``。"""
    stamp = now().strftime("%Y%m%d")
    return f"{prefix}{stamp}{existing + 1:04d}"


def _tokens(text: str) -> set[str]:
    """中英文混合分词：英文按词，中文按字 + 2-gram。"""
    text = (text or "").lower()
    words = set(re.findall(r"[a-z0-9]+", text))
    chinese = re.findall(r"[\u4e00-\u9fff]", text)
    words.update(chinese)
    for index in range(len(chinese) - 1):
        words.add(chinese[index] + chinese[index + 1])
    return words


def _overlap(tokens: set[str], text: str) -> float:
    """计算查询词与文本的重合度（0~1）。"""
    if not tokens:
        return 0.0
    text_tokens = _tokens(text)
    if not text_tokens:
        return 0.0
    return len(tokens & text_tokens) / len(tokens)
