# 智能客服与工单处理系统

基于 **Deep Agent + Agent Harness** 的智能客服与工单处理系统。
用户不仅能咨询问题，还可以让 Agent 调查订单、分析问题、查询物流、修改订单、
申请退款、处理投诉，并实时跟踪整个处理过程。

- 后端：`back/`（FastAPI + PostgreSQL + Redis + Milvus + Deep Agent + Harness）
- 前端：`front/`（Vue 3 + Vite + Pinia + Vue Router + Element Plus）
- 架构设计：`back/CONTRACT.md` 与项目架构文档保持一致

## 快速开始

### 后端

```powershell
cd back
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt

# 无 PostgreSQL 时可先用 SQLite 体验
$env:DATABASE_URL="sqlite:///./data/app.db"
python scripts/init_db.py --seed --with-knowledge

uvicorn app.main:app --reload --port 8000
```

- API 文档：<http://127.0.0.1:8000/docs>
- 演示账号：`admin / admin123`、`agent / agent123`、`customer / customer123`

### 前端

```powershell
cd front
npm install
npm run dev
```

访问 <http://localhost:5173>，Vite 已把 `/api` 代理到 `http://127.0.0.1:8000`。

## 核心能力

| 模块 | 说明 |
| --- | --- |
| 智能客服 | SSE 流式对话，实时展示 Agent 思考、计划、工具调用与结果 |
| 业务处理 | 客户、订单、物流、退款、投诉、工单全流程 |
| Deep Agent | Supervisor 规划调度 6 类专业子 Agent，带反思与上下文压缩 |
| Agent Harness | Runtime / Lifecycle / Tool / Permission / Memory / Skill / Event / State 八大子系统 |
| 知识库 | 文档导入、BM25 + 向量混合检索、RRF 融合、重排 |
| 安全与审批 | 角色权限矩阵、高风险工具人工审批、JWT 认证 |
| 可观测性 | 任务/事件/工具/日志/性能监控与事件溯源 |

## 文档

- 后端说明：[back/README.md](back/README.md)
- 实现契约：[back/CONTRACT.md](back/CONTRACT.md)
- 前端说明：[front/README.md](front/README.md)
