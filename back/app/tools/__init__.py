"""业务工具包入口：导入全部工具模块以触发 ``@tool`` 注册。

共 19 个工具：
- customer 3：get_customer_info / update_customer_info / get_membership
- order 3：get_order / modify_order / cancel_order
- logistics 2：get_tracking_info / report_logistics_issue
- refund 3：check_refund_eligibility / create_refund / query_refund
- complaint 2：analyze_complaint / generate_solution
- ticket 4：create_ticket / assign_ticket / update_ticket / close_ticket
- knowledge 2：search_customer_policy / search_faq
"""

from __future__ import annotations

# customer
from app.tools.customer.get_customer_info import get_customer_info
from app.tools.customer.get_membership import get_membership
from app.tools.customer.update_customer_info import update_customer_info

# order
from app.tools.order.cancel_order import cancel_order
from app.tools.order.get_order import get_order
from app.tools.order.modify_order import modify_order

# logistics
from app.tools.logistics.get_tracking_info import get_tracking_info
from app.tools.logistics.report_logistics_issue import report_logistics_issue

# refund
from app.tools.refund.check_refund_eligibility import check_refund_eligibility
from app.tools.refund.create_refund import create_refund
from app.tools.refund.query_refund import query_refund

# complaint
from app.tools.complaint.analyze_complaint import analyze_complaint
from app.tools.complaint.generate_solution import generate_solution

# ticket
from app.tools.ticket.assign_ticket import assign_ticket
from app.tools.ticket.close_ticket import close_ticket
from app.tools.ticket.create_ticket import create_ticket
from app.tools.ticket.update_ticket import update_ticket

# knowledge
from app.tools.knowledge.search_customer_policy import search_customer_policy
from app.tools.knowledge.search_faq import search_faq

__all__ = [
    "get_customer_info",
    "update_customer_info",
    "get_membership",
    "get_order",
    "modify_order",
    "cancel_order",
    "get_tracking_info",
    "report_logistics_issue",
    "check_refund_eligibility",
    "create_refund",
    "query_refund",
    "analyze_complaint",
    "generate_solution",
    "create_ticket",
    "assign_ticket",
    "update_ticket",
    "close_ticket",
    "search_customer_policy",
    "search_faq",
]
