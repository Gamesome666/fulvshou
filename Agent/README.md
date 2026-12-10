# Agent 目录说明（DeepAgent 版）

本目录承载福禄寿应用内「小花」AI 助手。运行层已从固定六阶段 CTO 链升级为 **DeepAgent** 智能体框架，服务监听 8001 端口，前端悬浮组件从这里取数据。

## 架构总览

```text
Agent/
├── server.py              FastAPI 入口，路由对话/语音/识物/每日推荐 + admin
├── deepagent.py           DeepAgent 框架：规划→工具→校验→反思→交付
├── tools.py               工具注册表（RAG/ASR/识物/每日/设备/MCP）
├── rag.py                 本地 BM25 知识库检索
├── vector_store.py        轻量向量数据库（长期记忆 + 语义检索，持久化）
├── memory.py              短期记忆 + 用户画像 + 长期记忆统一入口
├── moderation.py          违禁词边界（输入拦截 + 输出脱敏）
├── admin.py               管理员认证（salted-SHA256，令牌登录）
├── config.py / prompt_loader.py / llm.py / mcp_client.py / asr_engine.py
├── knowledge/             知识库 JSONL（dialect_lexicon, dialect_guangdong,
│                          health_qa, health_tips, object_health）
├── data/                  运行时数据（画像/向量库/违禁词/admin），已 git 忽略
├── prompts/               提示词（规则边界/CTO 思维链/四条业务链路/验收）
├── build_health_qa.py     把手册 docx 转成 health_qa.jsonl
├── build_dialect_guangdong.py  生成广东方言词库
└── selfcheck.py           验收自检
```

## DeepAgent 流程

一次问答由 `DeepAgent.run()` 编排，逐阶段以 SSE step 事件推给前端：

1. `guard` 输入边界：命中违禁词直接拒答。
2. `plan` 任务规划：按意图选工具序列，拼入用户画像。
3. `act` 工具执行：逐个调用工具（RAG/ASR/识物/设备/MCP），失败降级。
4. `verify` 证据校验：统计命中数与证据缺口。
5. `reflect` 反思补充：在线且零命中时追加语义检索；模型失败降级离线模板。
6. `guard` 输出边界：模型输出违禁词脱敏。
7. `deliver` 结论交付：写回短期/长期记忆与画像。

意图：`chat` 健康咨询、`dialect` 方言对话、`vision` 拍照识物、`daily` 每日养生。

## 记忆系统

- 短期记忆：`MemoryManager._short`，每会话滑窗 20 轮，内存态，重启清空。
- 用户画像：`data/profiles/<user_id>.json`，结构化字段（年龄/慢病/过敏/忌口/方言偏好/关注话题），随交互增量更新。
- 长期记忆：`data/vector/long_term_memory.jsonl`，向量库按语义检索召回，重启保留。

## 知识库

- `health_qa.jsonl`：附件《老年人养生知识问答手册》170 条问答，按十个板块打标签。
- `dialect_guangdong.jsonl`：49 条广东方言（粤语/广府话）词条。
- `dialect_lexicon.jsonl`：原有 31 条多方言词条（粤语/四川话/闽南语/吴语/客家话/东北话/湖南话）。
- `health_tips.jsonl` / `object_health.jsonl`：原有每日养生与物品养生库。

重建知识库：

```bash
cd fulvshou/Agent
python build_health_qa.py          # 需要 python-docx 与 _manual_raw.json
python build_dialect_guangdong.py
```

## 启动

```bash
cd fulvshou/Agent
pip install fastapi "uvicorn[standard]" python-dotenv python-multipart
python server.py
```

健康检查：`http://127.0.0.1:8001/api/health`，返回框架名、知识库、向量库、违禁词统计。

密钥写在 `Agent/.env` 的 `DASHSCOPE_API_KEY`。留空时进入离线验收模式，RAG、方言、识物、画像、记忆、违禁词、admin 均可用。

## 违禁词边界

`moderation.py` 维护三张表：`input_block`（输入拦截）、`output_block`（输出脱敏）、`sensitive_patterns`（处方/剂量越界正则）。命中输入直接返回边界回复；命中输出用 `＊` 替换并追加用药提示。默认开启，admin 可增删改查。

## Admin 管理员

默认账号首次启动初始化：`admin` / `admin123`（可在 `.env` 用 `ADMIN_USERNAME`/`ADMIN_PASSWORD` 覆盖，之后以 `data/admin.json` 为准）。密码 salted-SHA256 存储，登录发放 8 小时内存令牌。

### 角色与权限（RBAC）

不同角色 -> 不同权限 -> 不同菜单，登录后 `/api/admin/login` 与 `/api/admin/me` 直接返回该角色的 `permissions` 与 `menus`，前端据 `menus` 渲染侧边栏。

| 角色 | 标签 | 权限 | 菜单 |
|---|---|---|---|
| super_admin | 超级管理员 | 全部 | 概览/用户画像/画像分析/违禁词边界/账号管理 |
| analyst | 数据分析员 | profile:read, analytics:read | 概览/用户画像/画像分析 |
| moderator | 内容审核员 | moderation:read, moderation:write | 违禁词边界 |
| user | 普通用户 | 无 | 无（拒绝进后台） |

每个 admin 接口用 `require_perm("<权限位>")` 依赖做服务端二次校验，越权返回 403。前端页面：`pages/admin/admin.vue`，路由 `/#/pages/admin/admin`。

管理接口（需 `Authorization: Bearer <token>`，按权限拦截）：

```text
POST /api/admin/login                 登录，返回 token + 角色 + 权限 + 菜单
GET  /api/admin/me                    当前登录者角色/权限/菜单
GET  /api/admin/roles                 角色与权限对照（user:manage）
POST /api/admin/logout                注销
GET  /api/admin/users                 账号列表（user:manage）
POST /api/admin/users                 新增账号，role 可选 super_admin/analyst/moderator/user
POST /api/admin/users/role            修改角色（user:manage）
DEL  /api/admin/users/{username}      删除账号（user:manage）
GET  /api/admin/profiles              全部用户画像（profile:read）
GET  /api/admin/profiles/{user_id}    单用户画像 + 长期记忆（profile:read）
GET  /api/admin/analytics             画像聚合分析（analytics:read）
GET  /api/admin/moderation            查看违禁词策略（moderation:read）
POST /api/admin/moderation/words      追加违禁词（moderation:write）
POST /api/admin/moderation/words/remove 删除违禁词（moderation:write）
POST /api/admin/moderation/set        整体替换词表（moderation:write）
POST /api/admin/moderation/enabled    开关边界（moderation:write）
POST /api/admin/moderation/reply      自定义边界回复（moderation:write）
```

## 业务接口

```text
POST /api/agent/chat            同步对话
POST /api/agent/chat/stream     SSE 流式对话
POST /api/agent/voice           录音转写 + 方言对话
POST /api/agent/dialect/eval    识别准确率比对
POST /api/agent/vision          拍照识物
GET  /api/agent/daily           每日养生推荐
GET  /api/agent/knowledge       知识库集合与条目数
GET  /api/agent/knowledge/search 语义检索
GET  /api/agent/memory/{user_id} 画像 + 短期/长期记忆
GET  /api/agent/mcp/tools       MCP 工具状态
```

## 验收

```bash
cd fulvshou/Agent
python selfcheck.py
```

## 与旧版关系

`cto_chain.py` 为旧固定六阶段实现，已被 `deepagent.py` 取代，保留作对照，不再被 server 引用。`ai-server/`、`agent-server/` 为更早期脚本，如需可整体删除。