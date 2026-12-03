# 智能客服与工单处理系统 — 实现契约（前后端共同遵守）

> 本文件是 `back/` 与 `front/` 并行开发的唯一接口契约。架构目录以
> `2-智能客服与工单处理系统(deep agent + agent harness).md` 为准；
> 技术选型不允许更改：FastAPI + PostgreSQL + Redis + Milvus +
> Ollama/OpenAI 兼容 LLM；前端 Vue 3 + Vite + Pinia + Vue Router + Axios。
>
> 已存在的基础设施（不要修改）：`app/core/*`、`app/database/**`、
> `app/dependencies.py`、`app/schemas/common.py`、`back/.env`、`.idea/**`。

## 1. 通用约定

- Python 3.12+ 语法，全部使用绝对导入 `from app.xxx import yyy`。
- ORM 使用 SQLAlchemy 2.0 同步风格；模型位于 `app/database/postgres/models/`。
- 请求/响应统一信封：`{"code": 0, "message": "success", "data": ...}`，
  一律使用 `app.core.response.ok(...)` / `page_result(...)`。
- 分页响应 `data = {"items": [...], "total": n, "page": p, "page_size": s, "pages": n}`。
- 业务异常抛 `app.core.exceptions` 中的异常类（NotFoundError / ForbiddenError ...）。
- 鉴权依赖：`from app.dependencies import DbSession, CurrentUser, Pagination, require_roles`。
  `require_roles(Roles.ADMIN)` 返回依赖函数。
- Pydantic v2：`model_config = ConfigDict(from_attributes=True)`；金额字段用 `float`。
- 时间统一 UTC（`datetime.now(timezone.utc)`），SQLAlchemy 模型已带 `created_at/updated_at`。
- 代码注释/文档字符串使用中文；每个模块顶部写一句职责说明。
- 不允许删除或重写他人负责的文件；只创建/编辑本任务清单内的文件。
- 不要修改 `back/.env`、`back/.idea/**`、`front/.idea/**`。

## 2. 后端已提供的公共能力

| 模块 | 内容 |
| --- | --- |
| `app.core.config.settings` | 全局配置：`app_name`、`api_v1_prefix`、`sqlalchemy_url`、`llm_*`、`rag_*`、`window_memory_*` 等 |
| `app.core.security` | `hash_password`、`verify_password`、`create_access_token`、`create_refresh_token`、`decode_token` |
| `app.core.response` | `ok()`、`fail()`、`page_result()` |
| `app.core.constants` | `Roles`、`OrderStatus`、`TicketStatus`、`TicketPriority`、`RefundStatus`、`TaskStatus`、`EventType`、`LifecycleState`、`MemoryScope` |
| `app.database.postgres.connection.session_scope` | 脚本/工具使用的会话上下文 |
| `app.database.postgres.repositories.base.BaseRepository` | `get/get_or_404/list/count/create/update/delete` |
| `app.database.redis.cache_repository.cache_repository` | `set_json/get_json/delete/push_list/get_list` |
| `app.database.milvus.collection_manager.CollectionManager` | `ensure_collection/insert/search/delete/count` |
| `app.dependencies` | `get_db`、`get_current_user`、`get_current_user_optional`、`Pagination`、`DbSession`、`CurrentUser` |

ORM 模型（表名）：`User(users)`、`Customer(customers)`、`Order(orders)`、
`Payment(payments)`、`Logistics(logistics)`、`Refund(refunds)`、
`Complaint(complaints)`、`Ticket(tickets)`、`AgentConfig(agent_configs)`、
`Task(tasks)`、`Conversation(conversations)`、`Message(messages)`、
`Memory(memories)`、`Permission(permissions)`、`Approval(approvals)`、
`Event(events)`。字段以源码为准。

## 3. Harness 核心层接口（`app/harness/**`，负责人：H）

### 3.1 事件 `app.harness.event_manager`

```python
# event_schema.py
EventDict = {
  "id": str, "type": str, "source": str,
  "correlation_id": str | None, "session_id": str | None,
  "timestamp": str, "payload": dict,
}
class EventTypeEnum(str, Enum): ...      # 可复用 constants.EventType
def make_event(type, payload=None, *, source="system", correlation_id=None, session_id=None) -> EventDict

# event_bus.py
class EventBus:
    def publish(self, event_type: str, payload: dict | None = None, *,
                source="system", correlation_id=None, session_id=None) -> EventDict
    def subscribe(self, handler: Callable[[EventDict], None]) -> None
    def subscribe_type(self, event_type: str, handler) -> None
    def unsubscribe(self, handler) -> None
    def history(self, limit: int = 100, correlation_id: str | None = None) -> list[EventDict]
    def open_stream(self, correlation_id: str | None = None) -> asyncio.Queue
    def close_stream(self, queue) -> None
    def clear(self) -> None
event_bus = EventBus()

# event_manager.py
class EventManager:
    def publish(...) -> EventDict          # 转发 event_bus，并做统计 + 可选入库
    def recent(self, limit=50) -> list[EventDict]
    def stats(self) -> dict                # {"total": int, "by_type": {...}}
    def open_stream(...) / close_stream(...)
event_manager = EventManager()

# event_repository.py
class EventRepository:                     # 可选入库，DB 不可用时静默降级
    def save(self, event: EventDict) -> None
    def query(self, *, event_type=None, correlation_id=None, limit=100) -> list[dict]

# sse_handler.py
class SSEHandler:
    @staticmethod
    def format(event: EventDict) -> str   # "id: ...\nevent: message\ndata: {...}\n\n"
    @staticmethod
    def stream_response(source) -> StreamingResponse   # source: AsyncIterator[EventDict]
```

### 3.2 工具 `app.harness.tool_manager`

```python
# tool_schema.py
@dataclass
class ToolSpec:
    name: str; description: str; parameters: dict; permission: str
    risk_level: str = "low"; tags: list[str] = field(default_factory=list)
    func: Callable | None = None
    def to_dict(self) -> dict            # 不含 func，含 requires_approval
def tool(name, description, parameters=None, *, permission="tool:execute",
         risk_level="low", tags=None) -> Callable   # 装饰器，注册到 registry

# tool_result.py
def success_result(tool, data, duration_ms=0.0) -> dict
def error_result(tool, error, duration_ms=0.0) -> dict
# {"tool": str, "success": bool, "data": Any, "error": str | None, "duration_ms": float}

# tool_registry.py
class ToolRegistry:
    def register(self, spec: ToolSpec) -> None
    def unregister(self, name: str) -> None
    def get(self, name: str) -> ToolSpec | None
    def list(self, role: str | None = None) -> list[ToolSpec]
    def names(self) -> list[str]
tool_registry = ToolRegistry()

# tool_manager.py
class ToolManager:
    def list_tools(self, role: str | None = None) -> list[dict]
    def get(self, name: str) -> ToolSpec | None
    def execute(self, name: str, arguments: dict | None = None, *,
                role: str = "admin", actor: str | None = None) -> dict  # 见 tool_result
    def to_openai_tools(self, role: str | None = None) -> list[dict]
tool_manager = ToolManager()
```

### 3.3 权限与审批 `app.harness.permission_manager`

```python
# access_policy.py
DEFAULT_ROLE_POLICIES: dict[str, list[str]]   # role -> 允许的 permission（支持 * 通配）
def is_permitted(role: str, permission: str) -> bool

# permission_checker.py
class PermissionChecker:
    def check(self, role: str, permission: str, context: dict | None = None) -> bool
    def require(self, role: str, permission: str, context=None) -> None  # 抛 ForbiddenError

# permission_manager.py
class PermissionManager:
    def is_allowed(self, role: str, resource: str, action: str = "execute") -> bool
    def require(self, role: str, resource: str, action: str = "execute") -> None
    def get_role_permissions(self, role: str) -> dict
    def set_role_permissions(self, role: str, permissions: dict) -> dict
    def snapshot(self) -> dict
permission_manager = PermissionManager()

# approval_manager.py
class ApprovalManager:
    def request(self, tool_name: str, arguments: dict | None = None, *,
                session_id=None, agent_name=None, reason="", risk_level="medium",
                requested_by=None) -> dict
    def get(self, approval_no: str) -> dict | None
    def list(self, status: str | None = None) -> list[dict]
    def decide(self, approval_no: str, approved: bool, *,
               decided_by="human", comment=None) -> dict
    def snapshot(self) -> dict
approval_manager = ApprovalManager()
```

### 3.4 记忆 `app/harness/memory_manager`

```python
class MemoryManager:
    def add_message(self, session_id: str, role: str, content: str,
                    metadata: dict | None = None) -> dict
    def get_short_term(self, session_id: str) -> list[dict]
    def clear_short_term(self, session_id: str) -> None
    def summarize(self, session_id: str, force: bool = False) -> str
    def remember(self, owner_type: str, owner_id: str, content: str, *,
                 scope: str = "long_term", metadata: dict | None = None,
                 importance: float = 0.5) -> dict
    def recall(self, query: str, owner_id: str | None = None,
               top_k: int = 3) -> list[dict]
    def get_profile(self, owner_id: str) -> dict
    def build_context(self, session_id: str, query: str = "") -> dict
    # {"short_term": [...], "summary": str, "long_term": [...], "profile": {...}}
memory_manager = MemoryManager()
```
Redis 不可用自动降级进程内存储；Milvus 不可用降级内存向量；DB 不可用时记忆仍可用。

### 3.5 技能 `app.harness.skill_manager`

```python
@dataclass
class SkillSpec:
    name: str; description: str; content: str; path: str | None = None
    metadata: dict = field(default_factory=dict)
    def to_dict(self) -> dict            # 含 name/description/content/metadata（不含 path）
class SkillManager:
    def list_skills(self) -> list[dict]
    def get_skill(self, name: str) -> dict | None
    def get(self, name: str) -> SkillSpec | None
    def get_content(self, name: str) -> str
    def reload(self) -> list[dict]
skill_manager = SkillManager()
```
从 `app/skills/builtin/*/SKILL.md` 加载（YAML front matter: name/description/keywords）。

### 3.6 生命周期 `app/harness/lifecycle`

```python
class LifecycleState(str, Enum): ...   # created/initializing/ready/running/paused/stopped/failed/destroyed
class LifecycleManager:
    def register(self, agent_id: str, initial: str = "created") -> dict
    def transition(self, agent_id: str, state: str, detail: str | None = None) -> dict
    def get(self, agent_id: str) -> dict | None
    def list_all(self) -> list[dict]
    def on(self, state: str, hook: Callable[[dict], None]) -> None
    def snapshot(self) -> dict
lifecycle_manager = LifecycleManager()
# 状态记录：{"agent_id", "state", "previous", "detail", "updated_at", "history": [...]}
```

### 3.7 状态 `app/harness/state_manager`

```python
class StateManager:
    def create(self, agent_id: str, session_id: str | None = None,
               initial: dict | None = None) -> dict
    def get(self, agent_id: str) -> dict | None
    def update(self, agent_id: str, **fields) -> dict
    def save_checkpoint(self, agent_id: str, label: str | None = None) -> dict
    def restore(self, checkpoint_id: str) -> dict | None
    def list_checkpoints(self, agent_id: str | None = None) -> list[dict]
    def snapshot(self) -> dict
state_manager = StateManager()
```

### 3.8 运行时 `app/harness/runtime`

```python
# runtime_config.py
@dataclass
class RuntimeConfig:
    max_concurrency: int = settings.max_concurrent_tasks
    task_timeout: int = settings.task_timeout_seconds
    enable_memory: bool = True
    enable_rag: bool = True

# execution_context.py
@dataclass
class ExecutionContext:
    task_no: str; session_id: str; agent_name: str
    started_at: datetime; metadata: dict; events: list
    def add_event(self, event_type: str, payload: dict | None = None) -> None

# task_scheduler.py
class TaskScheduler:
    def __init__(self, max_concurrency: int | None = None)
    async def run(self, task_no: str, coro_factory: Callable[[], Awaitable[T]]) -> T
    def cancel(self, task_no: str) -> bool
    def snapshot(self) -> dict   # {"running": int, "pending": int, "max_concurrency": int, "tasks": [...]}
task_scheduler = TaskScheduler()

# agent_runner.py
class AgentRunner:
    async def run(self, message: str, *, session_id: str,
                  customer_id: int | None = None,
                  task_no: str | None = None) -> dict      # 转发 supervisor
    async def stream(self, message: str, *, session_id: str,
                     customer_id: int | None = None,
                     task_no: str | None = None)          # AsyncIterator[dict]
agent_runner = AgentRunner()

# runtime.py
class AgentRuntime:
    def status(self) -> dict
    def bind_runner(self, runner) -> None
    def snapshot(self) -> dict
agent_runtime = AgentRuntime()
```

> `AgentRunner` 延迟导入 `app.agents.supervisor.supervisor_agent.get_supervisor_agent()`，
> 避免循环导入。

### 3.9 LLM `app/llm/**`

```python
# llm_manager.py
class LLMManager:
    @property
    def provider(self) -> str
    def is_available(self) -> bool                   # mock 模式也返回 True
    def chat(self, messages: list[dict], *, temperature=None, max_tokens=None) -> str
    async def achat(self, messages: list[dict], *, temperature=None, max_tokens=None) -> str
    def chat_json(self, messages: list[dict], **kwargs) -> dict   # 解析失败返回 {}
llm_manager = LLMManager()
```
`settings.llm_provider` 为 `mock` 或远程调用失败时，返回结构化中文兜底回复
（不能抛异常，保证 Agent 流程可用）。`providers/openai_provider.py` 使用
httpx 调 `/chat/completions`；`providers/ollama_provider.py` 调 `/api/chat`。

### 3.10 监控 `app/monitor/**`

```python
# metrics.py
class MetricsCollector:
    def record_task(self, status: str, duration_ms: float = 0) -> None
    def record_tool_call(self, tool: str, success: bool, duration_ms: float) -> None
    def record_event(self, event_type: str) -> None
    def snapshot(self) -> dict
metrics = MetricsCollector()

# task_monitor.py / agent_monitor.py / tool_monitor.py / event_monitor.py / log_monitor.py
类中提供 list_running() / snapshot() / stats() / trace(correlation_id) / query(limit, level)
等只读查询函数，数据源为上述 harness 单例，全部不得抛异常。
```

## 4. 业务域 Agent 层（`app/agents|tools|skills|rag`，负责人：A）

### 4.1 业务工具

- 每个工具模块暴露一个用 `@tool(...)` 装饰的函数，参数使用显式关键字参数
  （工具 JSON Schema 写在装饰器 `parameters` 里）。
- 工具内部通过 `session_scope()` 访问 ORM；**数据库不可用时返回内置演示数据**
  （`app/tools/demo_data.py`），保证无数据库也能演示对话。
- `app/tools/__init__.py` 必须导入全部工具子模块完成注册。
- 工具清单与文档一致：customer 3、order 3、logistics 2、refund 3、complaint 2、
  ticket 4、knowledge 2，共 19 个。
- 工具返回 dict，字段语义清晰；写操作工具 `risk_level="high"`。

### 4.2 子 Agent 与主控

```python
class BaseSubAgent(ABC):
    name: str; description: str; keywords: list[str]; tools: list[str]
    async def handle(self, query: str, context: dict) -> dict
    # {"agent": str, "summary": str, "tool_calls": [tool_result...], "data": dict}

class SupervisorAgent:
    async def run(self, message: str, *, session_id: str,
                  customer_id: int | None = None,
                  task_no: str | None = None) -> dict
    # {"answer", "intent", "plan": [{"step","title","agent","status"}],
    #  "tool_calls": [...], "session_id", "task_no", "elapsed_ms"}
    async def stream(self, message: str, *, session_id: str,
                     customer_id: int | None = None,
                     task_no: str | None = None) -> AsyncIterator[dict]
    # 每个 yield: {"type": "thinking|plan|tool_call|tool_result|message|done|error",
    #              "data": {...}, "timestamp": iso}
def get_supervisor_agent() -> SupervisorAgent
```
- `SupervisorAgent` 会调用 `event_manager.publish` 同步事件，并把用户/助手消息写入
  `memory_manager.add_message`。
- 规划器（planner）根据关键词 + LLM 生成 2~4 步计划；执行器（executor）按计划
  调用子 Agent；反思器（reflection）做结果校验；`context` 负责上下文压缩。
- 主控使用 `llm_manager.achat` 生成最终回答；LLM 不可用时用工具结果拼装中文回复。
- 子 Agent 关键词路由：订单 / 支付退款 / 物流 / 投诉工单 / 知识政策 / 客户会员。

### 4.3 RAG

```python
class RAGService:
    def ingest_text(self, text: str, metadata: dict | None = None) -> dict
    def ingest_file(self, path: str, metadata: dict | None = None) -> dict
    def search(self, query: str, top_k: int | None = None,
               filters: dict | None = None) -> list[dict]
    # [{"content", "score", "metadata", "source"}]
    def list_documents(self) -> list[dict]
    def delete_document(self, doc_id: str) -> bool
    def stats(self) -> dict
rag_service = RAGService()
```
- 文档与元数据持久化到 `settings.knowledge_path`（`documents.json`），向量写入 Milvus；
  Milvus 不可用时 `CollectionManager` 自动降级内存检索。
- embedding 默认使用确定性 hash 向量（1024 维，归一化），保证离线可运行；
  预留 `EmbeddingService.embed_texts` 接入远程 embedding。
- 检索链路：BM25 (`bm25_retriever`) + 向量 (`vector_retriever`) → `rrf_fusion` →
  `reranker`（无模型时按融合分数）→ `context_builder`。

## 5. REST API（前缀 `/api/v1`）

> 除 `auth/register|login|refresh`、`health*`、`chat/stream` 外均需 Bearer Token。
> 角色：`admin` / `agent` / `customer`。分页参数 `page`、`page_size`。

### 5.1 业务域（负责人：D）

| 模块 | 方法 & 路径 |
| --- | --- |
| auth | POST `/auth/register`、POST `/auth/login`、POST `/auth/refresh`、POST `/auth/logout`、GET `/auth/me` |
| users | GET/POST `/users`、GET/PUT/DELETE `/users/{id}`、POST `/users/{id}/reset-password` |
| customers | GET/POST `/customers`、GET/PUT/DELETE `/customers/{id}`、GET `/customers/{id}/orders`、GET `/customers/{id}/history` |
| orders | GET/POST `/orders`、GET/PUT `/orders/{id}`、POST `/orders/{id}/cancel`、GET `/orders/{id}/timeline` |
| logistics | GET `/logistics`、GET `/logistics/{id}`、GET `/logistics/track/{tracking_no}`、POST `/logistics/{id}/report-issue` |
| refunds | GET/POST `/refunds`、GET `/refunds/{id}`、POST `/refunds/eligibility`、POST `/refunds/{id}/approve`、POST `/refunds/{id}/reject` |
| complaints | GET/POST `/complaints`、GET `/complaints/{id}`、POST `/complaints/{id}/analyze`、POST `/complaints/{id}/handle` |
| tickets | GET/POST `/tickets`、GET/PUT `/tickets/{id}`、POST `/tickets/{id}/assign`、POST `/tickets/{id}/status`、POST `/tickets/{id}/close`、GET `/tickets/stats/overview` |
| health | GET `/health`、GET `/health/live`、GET `/health/ready`（同时在根路径 `/health` 暴露） |

登录/注册返回 `{"access_token","refresh_token","token_type":"bearer","user":UserOut}`。

### 5.2 平台域（负责人：P）

| 模块 | 方法 & 路径 |
| --- | --- |
| chat | POST `/chat/conversations`、GET `/chat/conversations`、GET `/chat/conversations/{id}`、GET `/chat/conversations/{id}/messages`、DELETE `/chat/conversations/{id}`、POST `/chat/completions`、POST `/chat/stream`(SSE)、GET `/chat/stream`(SSE) |
| agents | GET/POST `/agents`、GET/PUT/DELETE `/agents/{id}`、POST `/agents/{id}/run`、GET `/agents/{id}/status`、GET `/agents/{id}/tasks` |
| harness | GET `/harness/overview`、GET `/harness/runtime`、GET `/harness/lifecycle`、GET `/harness/tools`、GET `/harness/permissions`、GET `/harness/memory`、GET `/harness/skills`、GET `/harness/events`、GET `/harness/state` |
| tools | GET `/tools`、GET `/tools/{name}`、POST `/tools/{name}/execute` |
| skills | GET `/skills`、GET `/skills/{name}`、POST `/skills/reload` |
| memory | GET `/memory/{owner_id}`、POST `/memory/remember`、POST `/memory/recall`、DELETE `/memory/{id}` |
| knowledge | GET `/knowledge/documents`、POST `/knowledge/documents/upload`、POST `/knowledge/documents/text`、DELETE `/knowledge/documents/{doc_id}`、POST `/knowledge/search`、GET `/knowledge/stats` |
| permissions | GET `/permissions/roles`、GET `/permissions/roles/{role}/permissions`、PUT `/permissions/roles/{role}/permissions`、GET `/permissions/approvals`、POST `/permissions/approvals/{approval_no}/approve`、POST `/permissions/approvals/{approval_no}/reject` |
| tasks | GET/POST `/tasks`、GET `/tasks/{id}`、POST `/tasks/{id}/cancel`、GET `/tasks/{id}/events`、GET `/tasks/stats/overview` |
| events | GET `/events`、GET `/events/stream`(SSE)、GET `/events/{id}` |
| monitor | GET `/monitor/overview`、GET `/monitor/tasks`、GET `/monitor/tools`、GET `/monitor/events`、GET `/monitor/logs`、GET `/monitor/metrics` |

SSE 事件体（`text/event-stream`，`data:` 为 JSON）：
`{"type": "thinking|plan|tool_call|tool_result|message|done|error", "data": {...}, "timestamp": "..."}`，
结束事件固定为 `{"type":"done","data":{"answer": "...", ...}}`。

## 6. 前端约定（负责人：F）

- 目录结构严格按文档第 302~517 行，所有 `.vue/.js` 文件均需有实质内容。
- 依赖：`vue@3`、`vue-router@4`、`pinia`、`axios`、`element-plus`、`@element-plus/icons-vue`；
  构建工具 `vite`；包管理器 npm。
- `vite.config.js` 配置 `@` → `src`，代理 `/api` → `http://127.0.0.1:8000`。
- 登录页默认账号提示 `admin / admin123`；Token 存 `localStorage`，Axios 拦截器注入
  `Authorization: Bearer`，401 跳转登录；响应统一解包 `res.data.data`（后端信封）。
- 路由守卫校验 token；`MainLayout` 左侧菜单按：概览、智能客服、业务管理（客户/订单/
  物流/退款/投诉/工单）、Agent 管理、Harness 管理、知识库、权限审批、系统监控。
- 聊天页通过 `fetch` + `ReadableStream` 消费 `/api/v1/chat/stream`（POST JSON），
  逐条渲染 thinking / plan / tool_call / tool_result / message / done。
- 所有列表页具备 loading、空状态、分页；数据字段以后端返回为准，缺失时容错。
- 设计风格：现代后台管理系统，主色 `#4f6ef7`，浅色内容区 + 深色侧边栏，圆角卡片。
- `npm run build` 必须成功；不得把 `node_modules`、`dist` 提交。
