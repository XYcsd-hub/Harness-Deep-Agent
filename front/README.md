# 智能客服与工单处理系统 · 前端

基于 **Vue 3.5 + Vite 7 + Vue Router 4 + Pinia 3 + Axios + Element Plus 2** 的客服工作台前端，
对接 `back/` 提供的 FastAPI 服务（REST 前缀 `/api/v1`，契约见 `back/CONTRACT.md` 第 5、6 章）。

## 快速开始

```bash
cd front
npm install
npm run dev      # http://127.0.0.1:5173
npm run build    # 产物输出到 dist/
npm run preview  # 预览构建产物
```

开发时 `/api` 由 Vite 代理到 `http://127.0.0.1:8000`；生产环境由网关反代同名前缀，
接口地址统一来自 `VITE_API_BASE_URL`（`.env.development` / `.env.production`）。

默认演示账号：`admin / admin123`（由后端初始化，前端仅在登录页提示）。

## 目录结构

严格对应架构文档第 302~517 行：

```
src/
├── api/           # 19 个业务模块 + request.js（Axios 统一封装）
├── assets/        # styles(全局样式/CSS 变量)、images、icons
├── components/    # common/customer/order/logistics/refund/complaint/ticket/chat/agent/harness/knowledge
├── composables/   # useSSE / useChat / useAgentTask / usePermission
├── layouts/       # MainLayout（深色侧栏 + 白色顶栏）/ AuthLayout（渐变登录态）
├── router/        # index.js 路由表 + permission.js 路由守卫
├── stores/        # user / customer / chat / agent / task / ticket / harness
├── utils/         # auth / format / constants / eventParser
└── views/         # auth/dashboard/user/customer/order/logistics/refund/complaint/ticket/chat/agent/harness/knowledge/permission/monitor
```

## 关键实现说明

- **请求信封解包**：后端返回 `{code, message, data}`，`api/request.js` 在响应拦截器中直接返回 `data`；
  `code !== 0` 时长提示并按 reject 处理；401 清除本地令牌并跳转 `/login`。
- **流式对话**：`/chat` 页面使用 `fetch` + `ReadableStream` 消费 `POST /api/v1/chat/stream`，
  按 `data:` 行解析 SSE，逐条渲染 `thinking / plan / tool_call / tool_result / message / done`，
  支持停止生成、复制回复、清空会话。
- **降级策略**：所有列表页具备 loading / 空状态 / 分页；Harness 面板在接口 404 或后端未启动时
  展示占位说明而不是白屏；字段缺失统一走 `pickItems()` 容错（`data?.items || data || []`）。
- **样式**：主色 `#4f6ef7`，侧边栏 `#111a2e`，卡片圆角 12px，`<1200px` 自动收起侧边栏。

## 与契约的偏差 / 假设（需后端确认）

| 项 | 前端实现 | 说明 |
| --- | --- | --- |
| 列表查询参数 | 客户 `keyword/member_level`、订单 `keyword/status/customer_id`、物流 `keyword/status/is_abnormal`、退款 `keyword/status/order_id`、工单 `keyword/status/priority/category` | 已按 `back/app/api/v1/*.py` 实际 Query 参数对齐；早期契约未细化到参数名 |
| 会话列表搜索 | 前端对当前页标题做过滤 | 后端 `/chat/conversations` 仅支持 `status/customer_id`，无 `keyword` |
| 角色权限保存 | `PUT /permissions/roles/{role}/permissions` body `{permissions: ["refund:approve", ...]}` | 后端 `RolePermissionsUpdate.permissions` 支持数组或字典；页面会提示「保存后通配符将被精确权限替换」 |
| 退款审批 | body `{remark, review_remark}` | 后端只取 `remark`，多余字段被忽略 |
| 工具试运行 | `POST /tools/{name}/execute` body `{arguments: {...}}` | 与 `ToolExecuteRequest` 一致 |
| 注册 | 不提交角色字段 | 后端 `RegisterRequest.role` 为兼容字段且强制 customer，页面已提示需管理员开通客服账号 |
| 客户历史路由 | 额外增加 `/customers/:id/history` | 文档目录含 `views/customer/CustomerHistory.vue` 但路由清单未列，为让该页可达而补充 |
| Harness 响应 | `request.js` 解包 `{code,data}` 后，`stores/harness.js` 再解包 `{component,available,data,error}` | 后端 `/harness/*` 为组件信封，面板按 `available=false` 展示空态 |
| SSE 事件体 | 同时兼容 `{type,data,timestamp}` 与 `{event,payload}` | 见 `src/utils/eventParser.js`，并过滤 `: ping` 心跳 |

> 契约端点、路由清单、目录结构与技术栈均未改动；以上仅为后端 schema 未明确处的实现选择。
