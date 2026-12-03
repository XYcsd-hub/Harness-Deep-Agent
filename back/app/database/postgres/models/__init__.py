"""统一导出所有 ORM 模型，确保 Base.metadata 完整注册。"""

from app.database.postgres.models.agent import AgentConfig
from app.database.postgres.models.complaint import Complaint
from app.database.postgres.models.conversation import Conversation
from app.database.postgres.models.customer import Customer
from app.database.postgres.models.event import Event
from app.database.postgres.models.logistics import Logistics
from app.database.postgres.models.memory import Memory
from app.database.postgres.models.message import Message
from app.database.postgres.models.order import Order
from app.database.postgres.models.payment import Payment
from app.database.postgres.models.permission import Approval, Permission
from app.database.postgres.models.refund import Refund
from app.database.postgres.models.task import Task
from app.database.postgres.models.ticket import Ticket
from app.database.postgres.models.user import User

__all__ = [
    "User",
    "Customer",
    "Order",
    "Payment",
    "Logistics",
    "Refund",
    "Complaint",
    "Ticket",
    "AgentConfig",
    "Task",
    "Conversation",
    "Message",
    "Memory",
    "Permission",
    "Approval",
    "Event",
]
