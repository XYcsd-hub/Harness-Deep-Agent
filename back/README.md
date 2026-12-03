# 智能客服与工单处理系统 · 后端（back）

基于 **FastAPI + Deep Agent + Agent Harness** 的智能客服与工单处理后端。
用户不仅可以向客服提问，还可以要求 Agent 调查订单、分析问题、查询物流、
修改订单、申请退款、处理投诉，并跟踪整个处理过程。

> 架构设计依据：
> `2-智能客服与工单处理系统(deep agent + agent harness).md`
> 技术选型保持不变：**FastAPI / PostgreSQL / Redis / Milvus / Ollama 或 OpenAI 兼容 LLM**。

---

## 1. 技术栈

| 层次 | 选型 |
| --- | --- |
| Web 框架 | FastAPI + Uvicorn，OpenAPI 文档 `/docs` |
| 数据校验 | Pydantic v2 + pydantic-settings |
| 主数据库 | PostgreSQL 16（SQLAlchemy 2.0 同步 ORM + Alembic） |
| 缓存 / 短期记忆 | Redis 7（不可用时自动降级进程内存储） |
| 向量库 | Milvus 2.4（不可用时自动降级内存向量检索） |
| 大模型 | OpenAI 兼容接口 / Ollama，`LLM_PROVIDER=mock` 可离线演示 |
| 检索 | BM25 + 向量混合检索 + RRF 融合 + 可选 BGE Reranker |
| 认证 | JWT（PyJWT）+ PBKDF2-SHA256 密码散列 |
| 测试 | pytest + httpx TestClient（SQLite 独立测试库） |

---

## 2. 系统分层

```
请求 → app/api/v1/*            Web 接口层
        ↓
      app/services/*           业务逻辑层
        ↓
      app/database/*           持久化层（PostgreSQL / Redis / Milvus）

对话请求 → app/services/chat_service.py
        ↓
      app/harness/runtime/agent_runner.py
        ↓
      app/agents/supervisor        主控：理解 → 规划 → 调度 → 汇总
        ├── planner                复杂任务拆解
        ├── executor               计划执行
        ├── subagents/*            订单/支付/物流/工单/知识/客户 专家 Agent
        ├── reflection             结果反思与校验
        └── context                上下文组装与压缩
        ↓
      app/harness/*（Runtime / Lifecycle / Tool / Permission / Memory / Skill / Event / State）
        ↓
      app/tools/*（19 个业务工具）  app/rag/*（知识库）  app/llm/*（大模型）
```

一次对话会通过 SSE 实时推送：`thinking` → `plan` → `tool_call` → `tool_result`
→ `message` → `done`，并同时写入事件表、记忆与任务状态，可在「Harness 管理」与
「系统监控」页面回放。

---

## 3. 目录说明

```
back/
├── app/
│   ├── main.py                 FastAPI 入口（lifespan、路由、异常、CORS）
│   ├── dependencies.py         DB 会话 / JWT 用户 / 角色 / 分页依赖
│   ├── api/v1/                 20 个 REST 模块（auth/orders/chat/harness/...）
│   ├── schemas/                18+ 组 Pydantic 模型
│   ├── services/               业务服务
│   ├── harness/                8 大 Harness 子系统
│   ├── agents/                 Supervisor / Planner / Executor / 子 Agent / 反思 / 上下文
│   ├── tools/                  19 个业务工具（customer/order/logistics/refund/complaint/ticket/knowledge）
│   ├── skills/builtin/         SKILL.md 技能流程
│   ├── rag/                    文档加载 / 切分 / 向量 / BM25 / 混合检索 / 重排
│   ├── llm/                    LLM 工厂、管理器、Ollama & OpenAI Provider
│   ├── database/               postgres / redis / milvus
│   ├── core/                   配置、安全、异常、响应、日志、中间件
│   └── monitor/                任务 / Agent / 工具 / 事件 / 日志 / 指标
├── tests/                      unit / integration / api / agent
├── migrations/                 Alembic
├── scripts/init_db.py          建表 + 演示数据
├── docker/docker-compose.yml   PostgreSQL + Redis + Milvus + Backend
├── Dockerfile
├── requirements.txt
├── .env.example
└── CONTRACT.md                 前后端与内部模块实现契约
```

---

## 4. 快速开始

### 4.1 环境要求

- Python 3.12+（已在 3.14 上验证）
- Node.js 20+（仅前端）
- PostgreSQL / Redis / Milvus：可用 Docker 一键启动（可选，缺失时自动降级）

### 4.2 安装依赖

```powershell
cd back
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
```

### 4.3 配置

```powershell
Copy-Item .env.example .env
# 按需修改 PG_URL / REDIS_* / MILVUS_* / LLM_*
```

当前仓库的 `back/.env` 已存在，请勿覆盖；缺少的键会自动使用默认值。
> 注意：历史 `.env` 中的 `MYSQL_*`、`CHROMA_*` 变量不属于本项目选型，代码不会使用；
> 主数据库以 `PG_URL`（PostgreSQL）为准。

### 4.4 初始化数据库与演示数据

```powershell
# 使用 PostgreSQL（推荐）
python scripts/init_db.py --seed --with-knowledge

# 本地没有 PostgreSQL 时，用 SQLite 快速体验
$env:DATABASE_URL="sqlite:///./data/app.db"
python scripts/init_db.py --seed --with-knowledge
```

演示账号：

| 角色 | 账号 | 密码 |
| --- | --- | --- |
| 管理员 | `admin` | `admin123` |
| 客服 | `agent` | `agent123` |
| 客户 | `customer` | `customer123` |

### 4.5 启动

```powershell
uvicorn app.main:app --reload --host 0.0.0.0 --port 8000
# 或
python -m app.main
```

- Swagger：<http://127.0.0.1:8000/docs>
- ReDoc：<http://127.0.0.1:8000/redoc>
- 健康检查：<http://127.0.0.1:8000/health>

### 4.6 Docker

```powershell
cd docker
docker compose up -d postgres redis etcd minio milvus
# 后端
docker compose up -d backend
```

---

## 5. 环境变量（节选）

| 变量 | 说明 | 默认 |
| --- | --- | --- |
| `DATABASE_URL` | 显式覆盖数据库连接串 | 空 |
| `PG_URL` | PostgreSQL 连接串（优先） | 空 |
| `REDIS_HOST/PORT` | Redis | localhost:6379 |
| `MILVUS_HOST/PORT` | Milvus | localhost:19530 |
| `LLM_PROVIDER` | `mock` / `openai` / `ollama` / `auto` | `mock` |
| `LLM_URL` / `LLM_KEY` / `LLM_NAME` | OpenAI 兼容接口 | 空 |
| `OLLAMA_BASE_URL` / `OLLAMA_MODEL` | Ollama | localhost:11434 |
| `AUTO_INIT_DB` | 启动时自动建表 | false |
| `JWT` 相关 | `SECRET_KEY`、`ACCESS_TOKEN_EXPIRE_MINUTES` | 开发默认值 |

完整列表见 `.env.example`。

---

## 6. API 概览

统一响应：`{"code": 0, "message": "success", "data": ...}`；分页 `data.items/total/page/page_size/pages`。

| 分组 | 路径 |
| --- | --- |
| 认证 | `POST /api/v1/auth/register`、`/login`、`/refresh`、`/logout`；`GET /auth/me` |
| 用户/客户 | `/api/v1/users`、`/api/v1/customers` |
| 业务 | `/api/v1/orders`、`/logistics`、`/refunds`、`/complaints`、`/tickets` |
| 对话 | `POST /api/v1/chat/stream`（SSE）、`/chat/completions`、`/chat/conversations` |
| Agent | `/api/v1/agents`、`/agents/{id}/run` |
| Harness | `/api/v1/harness/overview|runtime|lifecycle|tools|permissions|memory|skills|events|state` |
| 工具/技能 | `/api/v1/tools`、`/api/v1/skills` |
| 记忆/知识 | `/api/v1/memory`、`/api/v1/knowledge` |
| 权限审批 | `/api/v1/permissions` |
| 任务/事件 | `/api/v1/tasks`、`/api/v1/events`（含 SSE） |
| 监控 | `/api/v1/monitor` |
| 健康 | `/health`、`/health/live`、`/health/ready` |

SSE 事件格式：

```json
{"type": "tool_call", "data": {"tool": "get_order", "arguments": {"order_no": "ORD20261201001"}}, "timestamp": "..."}
```

---

## 7. 运行测试

```powershell
cd back
.\.venv\Scripts\python.exe -m pytest
```

测试使用独立 SQLite 数据库（`data/test_app.db`），不需要启动 PostgreSQL/Redis/Milvus；
LLM 自动使用 mock，聊天流式链路也能离线跑通。

---

## 8. 扩展指南

### 新增业务工具

1. 在 `app/tools/<domain>/` 新建模块；
2. 用 `@tool(name=..., description=..., parameters={...}, permission="...", risk_level="...")`
   装饰函数；
3. 在 `app/tools/__init__.py` 导入该模块；
4. 工具会自动出现在 `/api/v1/tools` 与主控 Agent 的可用工具列表中。

### 新增技能

在 `app/skills/builtin/<skill_name>/SKILL.md` 编写带 front matter 的流程说明：

```markdown
---
name: order_investigation
description: 订单调查标准流程
keywords: [订单, 查单, 物流]
---
1. 调用 get_order 获取订单...
```

### 接入真实模型

```env
LLM_PROVIDER=openai
LLM_URL=https://api.deepseek.com/v1
LLM_KEY=sk-xxx
LLM_NAME=deepseek-chat
```

或在本地启动 Ollama 后设置 `LLM_PROVIDER=ollama`。

### 新增审批策略

在 `app/harness/permission_manager/access_policy.py` 调整角色权限矩阵；
高风险工具默认返回 `requires_approval`，审批记录持久化在 `approvals` 表，
可在前端「权限审批 → 审批中心」处理。

---

## 9. 实现说明与限制

- PostgreSQL 是主数据库；Redis/Milvus 不可用时系统自动降级，便于脚手架阶段无依赖开发。
- `LLM_PROVIDER=mock` 时 Agent 使用规则 + 工具结果生成回复，完整链路可演示、可测试。
- RAG 默认使用确定性 hash 向量（1024 维），生产环境建议接入真实 Embedding 与 BGE Reranker。
- 已提供 Alembic 配置；首次接入数据库可先 `scripts/init_db.py` 建表，之后用
  `alembic revision --autogenerate` 管理演进。
- 安全：JWT 无状态，退出登录由前端清除 token；生产环境务必修改 `SECRET_KEY` 与演示账号密码。
