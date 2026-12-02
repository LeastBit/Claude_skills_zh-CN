<a id="managed-agents---overview"></a>

# Managed Agents - 概览

Managed Agents 会为每个会话预置一个容器，作为智能体的工作区。智能体循环运行在 Anthropic 的编排层上；容器则是智能体的*工具*执行的地方——bash 命令、文件操作、代码。你先创建一个持久化的 **Agent** 配置（模型、系统提示词、工具、MCP 服务器、技能），然后启动引用该配置的 **Session**。会话会将事件流式返回给你；你再向其中发送用户消息和工具结果。

<a id="warning-the-mandatory-flow-agent-once---session-every-run"></a>

## 警告：强制流程：Agent（一次）-> Session（每次运行）

**为什么智能体是独立对象：版本控制。** 智能体是一个持久化、带版本的配置——每次会改变它的更新都会创建一个新的不可变版本，而会话在创建时会固定到某个版本。这样你就可以迭代智能体（调整提示词、添加工具）而不破坏已在运行的会话，在改动导致回归时回滚，并并排进行 A/B 测试。如果每次运行都重新 `agents.create()`，以上这些就都无从谈起。

每个会话都引用一个预先创建的 `/v1/agents` 对象。智能体只创建一次，保存其 ID，然后在多次运行中复用。

| 步骤 | 调用 | 频率 |
|---|---|---|
| 1 | `POST /v1/agents` —— `model`、`system`、`tools`、`mcp_servers`、`skills` 都在这里 | **一次。** 保存 `agent.id` **和** `agent.version`。 |
| 2 | `POST /v1/sessions` —— `agent: "agent_abc123"` 或 `{type: "agent", id, version}` | **每次运行。** 字符串简写使用最新版本。 |

如果你正准备把 `model`、`system` 或 `tools` 作为顶层字段传给 `sessions.create()` —— **打住**。它们是 `agents.create()` 的字段。要针对单个会话修改它们，请参见 `shared/managed-agents-core.md` § Override agent configuration for a session。

**生成代码时，要把初始化与运行时分开。** `agents.create()` 应放在初始化脚本中（或放在带条件保护的 `if agent_id is None:` 块中），而不是放在热路径的顶部。如果用户的代码在每次调用时都执行 `agents.create()`，他们就在不断堆积孤儿智能体，并白白付出创建延迟。正确的形态是：把智能体定义为一个受版本控制的文件，并用 `ant apply` 同步它，这会把 ID 记录在 `claude-lock.json` 中（见 `shared/anthropic-cli.md`）——或者使用带条件保护的初始化脚本持久化返回的 ID（配置文件、环境变量、密钥管理器）——然后让每次运行加载该 ID 并调用 `sessions.create()`。

**要改变智能体的行为，请使用 `POST /v1/agents/{id}`——不要新建一个。**（对于用 `ant apply` 管理的智能体，改为编辑它的文件再重新运行——在文件之外所做的更新会导致下一次 `ant apply` 拒绝运行。）改变智能体的更新会提升版本；正在运行的会话保持其固定的版本，新会话获得最新版本（或通过 `{type: "agent", id, version}` 显式固定）。参见 `shared/managed-agents-core.md` -> Agents -> Versioning。要在**某个正在运行的会话**上修改 `tools`/`mcp_servers` 而不触碰智能体对象，请使用 `sessions.update()`（`vault_ids` 仅在创建会话时附加）——参见 `shared/managed-agents-core.md` -> Updating the agent configuration mid-session。

<a id="beta-headers"></a>

## Beta Headers

Managed Agents 处于 beta 阶段。SDK 会自动设置所需的 beta 请求头：

| Beta 请求头 | 启用的功能 |
| ------------------------------ | ---------------------------------------------------- |
| `managed-agents-2026-04-01`    | Agents, Environments, Sessions, Events, Session Resources, Session Threads, Outcomes, Multiagent, Vaults, Credentials, Deployments |
| `agent-memory-2026-07-22` | Memory Stores（在 memory store 端点上取代 `managed-agents-2026-04-01`） |

**哪个 beta 请求头用在哪里：** SDK 在 `client.beta.{agents,environments,sessions,vaults,deployments,deployment_runs}.*` 调用上自动设置 `managed-agents-2026-04-01`，在 `client.beta.memory_stores.*` 调用上自动设置 `agent-memory-2026-07-22`。不要在 memory store 调用上添加 `managed-agents-2026-04-01`：在 memory store 请求上同时发送两个请求头会返回 400（把 memory store 附加到会话属于会话调用，仍然使用 `managed-agents-2026-04-01`）。Files 和 Skills API 已脱离 beta，无需 beta 请求头；仍然发送 `files-api-2025-04-14` 或 `skills-2025-10-02` 的请求可以继续工作，但会得到旧的 beta 响应结构。**例外——会话级文件列表：** 按 `scope_id` 过滤 `files.list` 需要 `managed-agents-2026-04-01`，而 `client.beta.files` 不会添加它，因此要在 `client.beta.files.list({scope_id: session.id})` 上显式传入 `betas: ["managed-agents-2026-04-01"]`（在原始 HTTP 中发送 `anthropic-beta: managed-agents-2026-04-01`；在 `ant` CLI 中，向 `ant beta:files list --scope-id` 添加 `--beta managed-agents-2026-04-01`）。参见 `shared/managed-agents-environments.md` -> Session outputs。


<a id="reading-guide"></a>

## 阅读指南

| 用户想要…… | 阅读这些文件 |
| -------------------------------------- | ------------------------------------------------------- |
| **从零开始 /“帮我设置一个智能体”** | `shared/managed-agents-onboarding.md` —— 引导式访谈（WHERE->WHO->WHAT->WATCH），然后生成代码 |
| **按名称构建 Console 的某个快速入门模板** | `shared/managed-agents-onboarding-from-quickstart.md` —— `shared/managed-agents-quickstarts/` 中每个文件对应一个模板 |
| **按某个页面描述设置智能体 /“构建这个 URL 展示的内容”** | `shared/managed-agents-onboarding-from-url.md` —— 抓取该页面，写出 `agents/<agent-name>/` 文件，`ant apply` |
| 了解 API 的工作方式 | `shared/managed-agents-core.md` |
| 查看完整的端点参考 | `shared/managed-agents-api-reference.md` |
| **创建智能体**（必需的第一步） | `shared/managed-agents-core.md`（Agents 部分）+ 语言文件 |
| 更新/为智能体划分版本 | `shared/managed-agents-core.md`（Agents -> Versioning）—— 更新，而不是重新创建 |
| 创建会话 | `shared/managed-agents-core.md` + `{lang}/managed-agents/README.md`（cURL/C#：`curl/managed-agents.md`） |
| 配置工具和权限 | `shared/managed-agents-tools.md` |
| 开启或关闭 `web_search` / `web_fetch`；限制它们可访问的站点；本地化搜索；限制抓取内容的大小 | `shared/managed-agents-tools.md`（§ Agent Toolset、§ Web search & web fetch settings）—— 工具集 `configs` 条目上的 `enabled` / `allowed_domains` / `blocked_domains` / `user_location` / `max_content_tokens`；使用 `limited` 网络时，环境的 `allowed_hosts` 也会作用于它们（`shared/managed-agents-environments.md`） |
| 设置 MCP 服务器 | `shared/managed-agents-tools.md`（MCP Servers 部分） |
| 流式接收事件 / 处理 tool_use | `shared/managed-agents-events.md` + 语言文件 |
| 通过 webhook 获知会话状态变化（无需轮询） | `shared/managed-agents-webhooks.md` —— 在 Console 注册端点、HMAC 验证、精简载荷 + 拉取 |
| 定义 outcome / 按评分标准打分的迭代循环 | `shared/managed-agents-outcomes.md` —— `user.define_outcome` 事件、评分器、`span.outcome_evaluation_*` 事件 |
| 协调多个智能体 / 子智能体 / 线程 | `shared/managed-agents-multiagent.md` —— 在智能体上设置 `multiagent: {type: "multiagent_20261001", subagents: {...}, workflows: {type: "enabled"}}`，并配合用于运行的系统提示词行、会话线程、跨线程同步的工具确认 |
| 设置环境 | `shared/managed-agents-environments.md` + 语言文件 |
| 在你自己的基础设施 / VPC 中运行工具执行（自托管沙箱） | `shared/managed-agents-self-hosted-sandboxes.md` —— `config:{type:"self_hosted"}`、`ANTHROPIC_ENVIRONMENT_KEY`、`EnvironmentWorker.run()` / `ant beta:worker poll` |
| 上传文件 / 附加仓库 | `shared/managed-agents-environments.md`（Resources） |
| 让智能体跨会话拥有持久记忆 | `shared/managed-agents-memory.md` —— memory stores、`memory_store` 会话资源、前提条件、版本/脱敏。在自托管沙箱上：`shared/managed-agents-self-hosted-sandboxes.md` § Memory stores（SDK worker 会同步一份本地副本） |
| 无需写代码即可查看会话（转录、按工具统计、成本、线程） | `shared/managed-agents-events.md` —— Console 会话查看器说明；深层链接 `?event={event_id}` |
| 把 agents/environments/skills 保存为受版本控制的文件（`ant apply`）；从 shell 驱动 API | `shared/anthropic-cli.md` —— `ant apply`、`claude-lock.json`、`--transform`、`@file` 内联 |
| 存储凭据（MCP 认证、CLI/SDK 的 API 密钥） | `shared/managed-agents-tools.md`（Vaults 部分）—— `mcp_oauth` / `static_bearer` / `environment_variable` |
| 调用需要密钥的非 MCP API / CLI | `shared/managed-agents-tools.md`（Vaults 部分）—— `environment_variable` 凭据，在出口处替换。如果这不适用（例如自托管沙箱），`shared/managed-agents-client-patterns.md` 的 Pattern 9 会通过自定义工具把密钥保留在宿主侧 |
| 按 cron 计划定期运行智能体 | `shared/managed-agents-scheduled-deployments.md` —— deployments、deployment runs、暂停/自动暂停 |
| 用硬性美元预算限制会话支出 | `shared/managed-agents-core.md`（§ 会话预算）- 创建会话时 `budget`，`budget_reached` 暂停，更改/移除后恢复。部署：`shared/managed-agents-scheduled-deployments.md` § 部署预算 |
| 固定模型推理的运行位置（数据驻留） | `shared/managed-agents-core.md`（§ Pinning inference geography）- 在 agent 上设置 `model.inference_geo`、按会话覆盖、roster 一致性 |
| 从代码库加载技能，而不是上传 | `shared/managed-agents-tools.md`（§ Skills from a GitHub repository）- 会话启动时在根目录发现 `.claude/skills` |
| 让 agent 分阶段运行多个 agent（数百份文档、多个来源），作为后台 workflow run - 对所有团队开启 | `shared/managed-agents-multiagent.md`（§ Dynamic workflows）- `multiagent: {type: "multiagent_20261001", workflows: {type: "enabled"}}`（可与 roster 结合）、系统提示词中说明何时启动 run 的那一行、`workflow_run.*` 事件、判断工作何时完成、在仍有 run 打开时中断 |
| 让 workflow run 更便宜、更快或更好 | `shared/managed-agents-multiagent.md`（§ Dynamic workflows -> Reading the workflow the agent wrote）- 在改动任何内容之前，先阅读 agent 写出的 workflow |
| 为会话配置一个可在轮次中咨询的 advisor | `shared/managed-agents-multiagent.md`（§ Advisor）- 在 `multiagent` 中 `advisor: {type: "enabled", model}`、咨询线程、明文投递与脱敏投递 |

<a id="common-pitfalls"></a>

## 常见陷阱

- **先创建 Agent，再创建会话 - 没有例外** - 会话需要已存在 agent 的 ID。`model`、`system`、`tools`、`mcp_servers`、`skills` 都是 **`POST /v1/agents` 上的顶层字段**。如果用户还没有创建 agent，那就是每个示例的第零步。
- **Agent 只创建一次，而不是每次运行都创建** - `agents.create()` 是初始化步骤。保存返回的 `agent_id` 并复用它；不要在热路径的顶部调用 `agents.create()`。如果 agent 的配置需要变更，请 `POST /v1/agents/{id}` - 会改动 agent 的更新会创建新版本，会话可以固定到特定版本以保证可复现性。
- **MCP 认证通过 vault 进行** - agent 的 `mcp_servers` 数组只声明 `{type, name, url}`（不含认证信息）。凭证存放在 vault（`client.beta.vaults.credentials.create`）中，并通过 `vault_ids` 附加到会话。Anthropic 使用存储的 refresh token 自动刷新 OAuth token。Vault 还保存非 MCP 服务（CLI、SDK、直接 API 调用）的 `environment_variable` 凭证 - 在出口处替换，因此除非某个服务把密钥回传，否则沙箱只能看到占位符。
- **在首次运行前核对资源** - 如果会话的需求很明确，但缺少工具、凭证、数据挂载或上下文，它会在运行中途才发现缺口，然后反复挣扎并放弃。在创建会话之前，请检查任务中的每个操作都对应已配置的工具/MCP server，每个 MCP server 都有 vault 凭证，并且每个引用的文件/主机都已挂载/可访问。在帮助用户搭建时，按 `shared/managed-agents-onboarding.md` -> §4 silent viability gate 执行核对。
- **通过流式传输获取事件** - `GET /v1/sessions/{id}/events/stream` 是实时接收 agent 输出的主要方式。
- **SSE 流无法重放 - 重连时需做合并** - 如果在 `agent.tool_use`、`agent.mcp_tool_use` 或 `agent.custom_tool_use` 等待处理期间流中断（前两者用 `user.tool_confirmation`，最后一个用 `user.custom_tool_result`），会话就会死锁（客户端断开 -> 会话空闲 -> 重连发生 -> 客户端始终没有给出处理结果）。每次（重新）连接时：用 `GET /v1/sessions/{id}/events/stream` 打开流，获取 `GET /v1/sessions/{id}/events`，按事件 ID 去重，然后继续。参见 `shared/managed-agents-events.md` -> Reconnecting after a dropped stream。
- **不要把 HTTP 库的超时当作实际耗时上限** - `requests` `timeout=(c, r)` 和 `httpx.Timeout(n)` 是*按块*的读取超时；每收到一个字节就会重置，因此缓慢滴流的连接可能无限期阻塞。如果要对原生 HTTP 轮询设置硬性截止时间，请在循环层面跟踪 `time.monotonic()` 并显式退出。优先使用 SDK 的 `sessions.events.stream()` / `sessions.events.list()`，而不是手写 HTTP。参见 `shared/managed-agents-events.md` -> Receiving Events。
- **消息会排队** - 你可以在会话处于 `running` 或 `idle` 时发送事件；它们会按顺序处理。无需等到响应后再发送下一条消息。有两个例外只接受 settle 事件：正在等待你响应的会话（`stop_reason: requires_action`），此时发送 `user.message` 会返回 400；以及因预算而暂停的会话（`budget_reached`）- 更改或移除预算即可恢复（`shared/managed-agents-core.md` § Session budgets）。
- **环境的 `config.type` 为 `"cloud"` 或 `"self_hosted"`** - `cloud` 在 Anthropic 的基础设施上运行容器；`self_hosted` 将工具执行迁移到你自己的环境（参见 `shared/managed-agents-self-hosted-sandboxes.md`）。
- **所有资源上的归档都是永久性的** - 没有取消归档。归档 agent、环境、会话、vault 或凭证会使其变为只读，归档 memory store 会阻止写入（`shared/managed-agents-memory.md` 说明了哪些操作仍可用）。新会话无法引用已归档的 agent、环境或 memory store；现有会话会继续运行，但其写入不会到达已归档的 memory store。不要为了清理而对会话或生产环境的 agent、环境、vault 或 memory store 调用 `.archive()` - **仅在用户明确要求时才归档或删除**。

<!-- 本文件基于 Anthropic Skills 进行简体中文本地化。 -->
