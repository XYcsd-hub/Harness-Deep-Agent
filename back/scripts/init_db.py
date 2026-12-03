"""数据库初始化与演示数据脚本。

用法：
    python scripts/init_db.py              # 建表
    python scripts/init_db.py --seed       # 建表 + 演示数据
    python scripts/init_db.py --seed --with-knowledge   # 额外导入知识库示例
    python scripts/init_db.py --drop       # 删除所有表后重建（危险，仅开发）

默认使用 back/.env 中的 PG_URL；本地无 PostgreSQL 时可：
    DATABASE_URL=sqlite:///./data/app.db AUTO_INIT_DB=true python scripts/init_db.py --seed
"""

from __future__ import annotations

import argparse
import sys
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

# Windows 控制台默认 GBK，统一输出编码避免 emoji/中文报错
try:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")
except Exception:  # pragma: no cover
    pass

from sqlalchemy import func, select  # noqa: E402

from app.core.config import settings  # noqa: E402
from app.core.security import hash_password  # noqa: E402
from app.database.postgres.base import Base  # noqa: E402
from app.database.postgres.connection import get_engine, session_scope  # noqa: E402
from app.database.postgres.models import (  # noqa: E402
    AgentConfig,
    Approval,
    Complaint,
    Conversation,
    Customer,
    Event,
    Logistics,
    Message,
    Order,
    Payment,
    Refund,
    Task,
    Ticket,
    User,
)

NOW = datetime.now(timezone.utc)


def days_ago(days: int) -> datetime:
    return NOW - timedelta(days=days)


def init_schema(drop: bool = False) -> None:
    import app.database.postgres.models  # noqa: F401

    engine = get_engine()
    if drop:
        print("[!] 正在删除所有表 ...")
        Base.metadata.drop_all(bind=engine)
    Base.metadata.create_all(bind=engine)
    print(f"[+] 表结构已创建：{settings.sqlalchemy_url.split('@')[-1]}")


def _seed_users(session) -> dict[str, User]:
    users = {
        "admin": User(
            username=settings.admin_username,
            email=settings.admin_email,
            hashed_password=hash_password(settings.admin_password),
            full_name="系统管理员",
            phone="13800000001",
            role="admin",
            is_active=True,
        ),
        "agent": User(
            username="agent",
            email="agent@example.com",
            hashed_password=hash_password("agent123"),
            full_name="客服专员·林悦",
            phone="13800000002",
            role="agent",
            is_active=True,
        ),
        "customer": User(
            username="customer",
            email="customer@example.com",
            hashed_password=hash_password("customer123"),
            full_name="张伟",
            phone="13900000001",
            role="customer",
            is_active=True,
        ),
    }
    session.add_all(users.values())
    session.flush()
    return users


def _seed_customers(session, users) -> dict[int, Customer]:
    data = [
        (1, "张伟", "13900000001", "zhangwei@example.com", "gold", 2860, "13800.00", ["高价值", "数码爱好者"]),
        (2, "李娜", "13900000002", "lina@example.com", "silver", 980, "5260.00", ["母婴", "复购"]),
        (3, "王强", "13900000003", "wangqiang@example.com", "normal", 120, "890.00", ["新客"]),
        (4, "赵敏", "13900000004", "zhaomin@example.com", "platinum", 5120, "32800.00", ["企业客户", "重点维护"]),
        (5, "陈晨", "13900000005", "chenchen@example.com", "normal", 60, "320.00", ["价格敏感"]),
    ]
    customers: dict[int, Customer] = {}
    for index, (_, name, phone, email, level, points, spent, tags) in enumerate(data, start=1):
        customer = Customer(
            customer_no=f"CUST{1000 + index}",
            user_id=users["customer"].id if index == 1 else None,
            name=name,
            phone=phone,
            email=email,
            member_level=level,
            points=points,
            total_spent=Decimal(spent),
            tags=tags,
            remark="演示数据",
            last_contact_at=days_ago(index),
        )
        session.add(customer)
        customers[index] = customer
    session.flush()
    return customers


def _seed_orders(session, customers) -> dict[int, Order]:
    rows = [
        (1, 1, "ORD20261201001", "delivered", "399.00", "0.00", 8, "智能降噪耳机 × 1"),
        (2, 2, "ORD20261202002", "shipped", "259.00", "20.00", 2, "婴儿恒温壶 × 1"),
        (3, 1, "ORD20261203003", "paid", "129.00", "0.00", 1, "Type-C 快充线 × 2"),
        (4, 3, "ORD20261201004", "pending_payment", "89.00", "0.00", 3, "手机支架 × 1"),
        (5, 4, "ORD20261128005", "completed", "1299.00", "100.00", 5, "智能手表 Pro × 1"),
        (6, 5, "ORD20261125006", "cancelled", "59.90", "0.00", 10, "收纳盒 × 1"),
    ]
    orders: dict[int, Order] = {}
    for index, customer_id, order_no, status, total, discount, ago, item_name in rows:
        order = Order(
            order_no=order_no,
            customer_id=customers[customer_id].id,
            status=status,
            total_amount=Decimal(total),
            discount_amount=Decimal(discount),
            payable_amount=Decimal(total) - Decimal(discount),
            currency="CNY",
            payment_method="wechat" if status != "pending_payment" else None,
            receiver_name=customers[customer_id].name,
            receiver_phone=customers[customer_id].phone,
            shipping_address={"province": "浙江省", "city": "杭州市", "detail": "西湖区文三路 100 号"},
            items=[{"sku": f"SKU-{1000 + index}", "name": item_name, "qty": 1, "price": float(total)}],
            remark="演示订单",
            placed_at=days_ago(ago),
        )
        session.add(order)
        orders[index] = order
    session.flush()
    return orders


def _seed_payments(session, orders) -> None:
    for index, order in orders.items():
        if order.status in ("pending_payment", "cancelled"):
            continue
        session.add(
            Payment(
                payment_no=f"PAY2026120{index}",
                order_id=order.id,
                amount=order.payable_amount,
                method=order.payment_method or "wechat",
                status="paid",
                transaction_id=f"WX{202612030000 + index}",
                paid_at=order.placed_at,
            )
        )


def _seed_logistics(session, orders) -> None:
    rows = [
        (orders[1], "SF1234567890001", "顺丰速运", "delivered", "杭州市西湖区", 1),
        (orders[2], "SF1234567890002", "顺丰速运", "in_transit", "杭州市转运中心", 2),
        (orders[3], "JD9876543210003", "京东物流", "pending", "待揽收", 1),
    ]
    for order, tracking_no, carrier, status, location, ago in rows:
        session.add(
            Logistics(
                tracking_no=tracking_no,
                order_id=order.id,
                carrier=carrier,
                carrier_phone="95338",
                status=status,
                current_location=location,
                events=[
                    {"time": days_ago(ago).isoformat(), "status": "已揽收", "location": "杭州市"},
                    {"time": days_ago(ago - 1).isoformat(), "status": "运输中", "location": location},
                ],
                is_abnormal=order is orders[2],
                delivered_at=days_ago(1) if status == "delivered" else None,
            )
        )


def _seed_refunds(session, customers, orders) -> None:
    session.add_all(
        [
            Refund(
                refund_no="RF20261202001",
                order_id=orders[2].id,
                customer_id=customers[2].id,
                amount=Decimal("259.00"),
                reason="物流太慢，不想要了",
                description="下单两天仍未收到，申请仅退款",
                status="pending",
                eligibility={"eligible": True, "reasons": ["订单已支付且未签收"]},
            ),
            Refund(
                refund_no="RF20261130002",
                order_id=orders[5].id,
                customer_id=customers[4].id,
                amount=Decimal("1299.00"),
                reason="商品质量问题",
                description="手表屏幕有划痕",
                status="approved",
                eligibility={"eligible": True, "reasons": ["签收 7 天内"]},
                review_remark="同意退款",
                refunded_at=days_ago(2),
            ),
        ]
    )


def _seed_complaints(session, customers, orders, tickets) -> None:
    session.add_all(
        [
            Complaint(
                complaint_no="CMP20261203001",
                customer_id=customers[2].id,
                order_id=orders[2].id,
                ticket_id=tickets[0].id if tickets else None,
                category="logistics",
                title="物流三天未更新，客服未回复",
                content="订单显示运输中已经三天没有更新，联系客服也没有人回复，非常失望。",
                sentiment="negative",
                severity="high",
                analysis={"root_cause": "物流停滞", "suggestions": ["优先催促物流", "主动补偿优惠券"]},
                status="processing",
            ),
            Complaint(
                complaint_no="CMP20261128002",
                customer_id=customers[4].id,
                order_id=orders[5].id,
                category="quality",
                title="手表屏幕有划痕",
                content="收到的手表屏幕有轻微划痕，希望换货。",
                sentiment="neutral",
                severity="normal",
                analysis={"root_cause": "质检疏漏", "suggestions": ["换货或补偿"]},
                solution="已安排换货并补偿 50 元优惠券",
                status="resolved",
            ),
        ]
    )


def _seed_tickets(session, users, customers, orders) -> list[Ticket]:
    rows = [
        ("TK20261203001", "物流三天未更新", "订单 ORD20261202002 物流停滞，客户要求解释", "logistics", "urgent", "open", 2, 2, 0),
        ("TK20261203002", "退款申请待审核", "客户申请订单 ORD20261202002 仅退款 259 元", "refund", "high", "assigned", 2, 2, 1),
        ("TK20261202003", "商品质量问题换货", "智能手表 Pro 屏幕划痕，需安排换货", "quality", "normal", "in_progress", 4, 5, 2),
        ("TK20261130004", "会员积分未到账", "客户反馈双十一积分未到账", "membership", "normal", "resolved", 1, None, 4),
        ("TK20261125005", "发票开具申请", "客户需要电子发票", "invoice", "low", "closed", 3, 4, 8),
        ("TK20261203006", "咨询优惠券使用规则", "客户询问满减券能否叠加", "consult", "low", "pending_customer", 5, None, 1),
    ]
    tickets: list[Ticket] = []
    for ticket_no, title, desc, category, priority, status, customer_index, order_index, ago in rows:
        ticket = Ticket(
            ticket_no=ticket_no,
            title=title,
            description=desc,
            category=category,
            priority=priority,
            status=status,
            source="chat" if ago <= 2 else "manual",
            customer_id=customers[customer_index].id,
            order_id=orders[order_index].id if order_index else None,
            assignee_id=users["agent"].id if status not in ("open",) else None,
            creator_id=users["admin"].id,
            tags=[category, "演示"],
            sla_due_at=NOW + timedelta(hours=8),
            resolved_at=days_ago(ago - 1) if status in ("resolved", "closed") else None,
            closed_at=days_ago(ago - 1) if status == "closed" else None,
        )
        session.add(ticket)
        tickets.append(ticket)
    session.flush()
    return tickets


def _seed_conversations(session, users, customers) -> None:
    conversation = Conversation(
        conversation_no="CONV20261203001",
        customer_id=customers[2].id,
        user_id=users["customer"].id,
        channel="web",
        title="物流异常咨询",
        status="active",
        last_message_at=days_ago(0),
    )
    session.add(conversation)
    session.flush()
    session.add_all(
        [
            Message(
                conversation_id=conversation.id,
                role="user",
                content="我的订单 ORD20261202002 物流三天没更新了，能帮我看看吗？",
                meta={"source": "web"},
            ),
            Message(
                conversation_id=conversation.id,
                role="assistant",
                content="您好，已为您查询到该订单物流在杭州转运中心停留，已为您登记催件并升级为工单，请耐心等待。",
                meta={"source": "agent"},
            ),
        ]
    )


def _seed_agents(session) -> None:
    configs = [
        (
            "客服主控 Agent",
            "supervisor",
            "理解用户诉求，规划并协调专业子 Agent 完成闭环处理",
            ["get_order", "get_tracking_info", "check_refund_eligibility", "create_ticket"],
            ["after_sales_analysis"],
        ),
        (
            "订单调查 Agent",
            "order",
            "查询订单、核对商品与金额、处理改单/取消",
            ["get_order", "modify_order", "cancel_order", "get_customer_info"],
            ["order_investigation"],
        ),
        (
            "支付退款 Agent",
            "payment",
            "支付状态排查、退款资格判断与退款申请",
            ["get_order", "check_refund_eligibility", "create_refund", "query_refund"],
            ["refund_processing"],
        ),
        (
            "物流调查 Agent",
            "logistics",
            "物流轨迹跟踪、异常识别与催件",
            ["get_tracking_info", "report_logistics_issue"],
            ["logistics_investigation"],
        ),
        (
            "投诉工单 Agent",
            "ticket",
            "投诉分析、工单创建/分配/闭环",
            [
                "analyze_complaint",
                "generate_solution",
                "create_ticket",
                "assign_ticket",
                "update_ticket",
                "close_ticket",
            ],
            ["complaint_handling"],
        ),
        (
            "知识检索 Agent",
            "knowledge",
            "客服政策、FAQ 与售后规则检索",
            ["search_customer_policy", "search_faq"],
            ["after_sales_analysis"],
        ),
        (
            "客户会员 Agent",
            "account",
            "客户资料、会员等级与历史行为分析",
            ["get_customer_info", "get_membership", "update_customer_info"],
            ["after_sales_analysis"],
        ),
    ]
    for name, agent_type, description, tools, skills in configs:
        session.add(
            AgentConfig(
                name=name,
                agent_type=agent_type,
                description=description,
                model=None,
                system_prompt=None,
                tools=tools,
                skills=skills,
                config={"temperature": 0.3, "max_steps": 6},
                is_enabled=True,
            )
        )


def _seed_tasks(session, agents: list[AgentConfig]) -> None:
    """演示 Agent 任务（供任务监控/Agent 任务页展示）。"""
    if not agents:
        return
    by_type = {agent.agent_type: agent for agent in agents}
    session.add_all(
        [
            Task(
                task_no="TASK20261203001",
                agent_id=by_type.get("logistics", agents[0]).id,
                conversation_id=1,
                task_type="chat",
                title="物流停滞催件",
                input={"message": "订单 ORD20261202002 物流三天没更新"},
                status="succeeded",
                result={"answer": "已登记物流异常并安排催件", "tool_calls": 2},
                progress=100,
                started_at=days_ago(1),
                finished_at=days_ago(1),
            ),
            Task(
                task_no="TASK20261203002",
                agent_id=by_type.get("payment", agents[0]).id,
                conversation_id=1,
                task_type="refund",
                title="退款资格审核",
                input={"message": "订单 ORD20261202002 申请退款 259 元"},
                status="running",
                result={"progress": 60},
                progress=60,
                started_at=days_ago(0),
            ),
            Task(
                task_no="TASK20261203003",
                agent_id=by_type.get("order", agents[0]).id,
                conversation_id=1,
                task_type="chat",
                title="订单改址",
                input={"message": "帮我修改订单收货地址"},
                status="failed",
                error="上游物流接口超时",
                result={},
                progress=30,
                started_at=days_ago(2),
                finished_at=days_ago(2),
            ),
        ]
    )


def _seed_approval(session) -> None:
    session.add(
        Approval(
            approval_no="AP20261203001",
            session_id="conv:1",
            agent_name="payment",
            tool_name="create_refund",
            arguments={"order_no": "ORD20261202002", "amount": 259, "reason": "物流延迟"},
            reason="退款金额超过 200 元，需要人工复核",
            risk_level="high",
            status="pending",
            requested_by="supervisor",
            expires_at=NOW + timedelta(hours=24),
        )
    )


def _seed_events(session) -> None:
    session.add_all(
        [
            Event(event_type="task.created", source="seed", correlation_id="seed-1", payload={"task_no": "TASK20261203001"}),
            Event(event_type="tool.call", source="seed", correlation_id="seed-1", payload={"tool": "get_order"}),
            Event(event_type="tool.result", source="seed", correlation_id="seed-1", payload={"tool": "get_order", "success": True}),
            Event(event_type="task.completed", source="seed", correlation_id="seed-1", payload={"duration_ms": 1830}),
        ]
    )


def seed_data(with_knowledge: bool = False) -> None:
    with session_scope() as session:
        existing = session.execute(select(func.count()).select_from(User)).scalar_one()
        if existing:
            print(f"[=] 检测到已有 {existing} 个用户，跳过演示数据写入（幂等）")
            return

        users = _seed_users(session)
        customers = _seed_customers(session, users)
        orders = _seed_orders(session, customers)
        _seed_payments(session, orders)
        _seed_logistics(session, orders)
        _seed_refunds(session, customers, orders)
        tickets = _seed_tickets(session, users, customers, orders)
        _seed_complaints(session, customers, orders, tickets)
        _seed_conversations(session, users, customers)
        _seed_agents(session)
        session.flush()
        _seed_tasks(session, session.query(AgentConfig).order_by(AgentConfig.id).all())
        _seed_approval(session)
        _seed_events(session)

    print("[+] 演示数据写入完成")
    print(f"    管理员: {settings.admin_username} / {settings.admin_password}")
    print("    客服:   agent / agent123")
    print("    客户:   customer / customer123")

    if with_knowledge:
        _seed_knowledge()


def _seed_knowledge() -> None:
    try:
        from app.rag.rag_service import rag_service

        docs = [
            (
                "退款与售后政策",
                "签收后 7 天内支持无理由退货；商品质量问题 15 天内可换货。"
                "退款到账时间：原路退回，微信/支付宝 1-3 个工作日，银行卡 3-7 个工作日。"
                "定制类商品、已激活的数码产品不支持无理由退货。",
            ),
            (
                "物流时效与异常处理",
                "普通快递 48 小时内发货，偏远地区 72 小时。"
                "物流超过 72 小时未更新可判定为异常，客服应主动催件并视情况补偿 10-20 元优惠券。"
                "丢件需在确认后 24 小时内发起理赔流程。",
            ),
            (
                "会员权益说明",
                "普通会员积分 1 元 = 1 分；白银会员 1.2 倍；黄金会员 1.5 倍；铂金会员 2 倍。"
                "黄金及以上会员享受专属客服与优先退款通道，铂金会员每年 2 次免费换新。",
            ),
        ]
        for title, content in docs:
            rag_service.ingest_text(f"{title}\n{content}", metadata={"title": title, "source": "seed"})
        print(f"[+] 已导入 {len(docs)} 篇知识库示例文档")
    except Exception as exc:  # pragma: no cover - 依赖 RAG 实现
        print(f"[!] 知识库示例导入跳过: {exc}")


def main() -> None:
    parser = argparse.ArgumentParser(description="初始化数据库与演示数据")
    parser.add_argument("--seed", action="store_true", help="写入演示数据")
    parser.add_argument("--with-knowledge", action="store_true", help="导入知识库示例")
    parser.add_argument("--drop", action="store_true", help="先删除全部表（危险）")
    args = parser.parse_args()

    print(f"[*] 目标数据库: {settings.sqlalchemy_url.split('@')[-1]}")
    init_schema(drop=args.drop)
    if args.seed:
        seed_data(with_knowledge=args.with_knowledge)
    print("[OK] 完成")


if __name__ == "__main__":
    main()
