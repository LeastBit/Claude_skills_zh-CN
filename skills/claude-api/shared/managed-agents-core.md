<a id="managed-agents---core-concepts"></a>

# Managed Agents - 核心概念

<a id="architecture"></a>

## 架构

Managed Agents 围绕四个核心概念构建：

| 概念 | 端点 | 说明 |
|---|---|---|
| **Agent** | `/v1/agents` | 一个持久化、带版本的对象，定义 agent 的能力与人格：模型、系统提示词、工具、MCP 服务器、skills。**必须在启动会话之前创建。** 参见下文 Agents 章节。 |
| **Session** | `/v1/sessions` | 与 agent 的一次有状态交互。通过 ID 引用预先创建的 agent，外加一个环境和初始指令。产生一个事件流。 |
| **Environment** | `/v1/environments` | 一个模板，定义容器预配的配置。 |
| **Container** | N/A | 一个隔离的计算实例，agent 的**工具**在此执行（bash、文件操作、代码）。agent 循环不在这里运行——它运行在 Anthropic 的编排层，并通过工具调用作用于容器。 |

```
                       +-------------------------------------+
                       |  Anthropic orchestration layer      |
Agent (config) ------->|  (agent loop: Claude + tool calls)  |
                       +--------------+----------------------+
                                      | tool calls
                                      v
Environment (template) --> Container (tool execution workspace)
                                 |
                         Session -+
                                 +-- Resources (files, repos, memory stores - attached at startup)
                                 +-- Vault IDs (MCP credential references)
                                 +-- Conversation (event stream in/out)
```

> **创建 agent 是前提条件。** 会话通过 ID 引用预先创建的 agent——`model`/`system`/`tools` 设置在 agent 对象上；会话可以仅针对该会话覆盖它们（§ 为会话覆盖 agent 配置）。每个流程都从 `POST /v1/agents` 开始。

---

<a id="session-lifecycle"></a>

## 会话生命周期

```
rescheduling -> running <-> idle -> terminated
```

| 状态         | 描述                                                        |
| -------------- | ------------------------------------------------------------------ |
| `idle` | Agent 已完成当前任务，正在等待输入。它可能是在等待通过 `user.message` 提供输入以继续工作，也可能被阻塞、在等待 `user.custom_tool_result` 或 `user.tool_confirmation`，还可能是因达到会话预算上限而暂停。所附的 `stop_reason` 包含更多关于 Agent 为何停止工作的信息。 |
| `running` | 会话已开始运行，Agent 正在积极执行工作。 |
| `rescheduling` | 发生可重试错误后，会话正在（重新）调度，等待被编排系统接管。 |
| `terminated` | 会话已结束，处于不可逆、不可用的状态——**可能是正常完成，也可能是发生了不可恢复的错误**。Terminated 本身并不表示失败；需要获取会话以区分这两种情况。 |

- 会话处于 `running` 或 `idle` 时可以发送事件。消息会排队并按顺序处理。例外情况：正在等待你输入（`stop_reason: requires_action`）或因预算而暂停（`budget_reached`）的会话只接受 **settle 事件**——即解决已在进行中的工作的事件（`user.tool_confirmation`、`user.tool_result`、`user.custom_tool_result`、`user.interrupt`），而不是启动新工作的事件——参见 § 会话预算。
- agent 收到新事件时会转为 `idle -> running`，完成后又转回 `idle`。
- 错误以流中的 `session.error` 事件形式出现，而不是作为状态值。

每个会话在 Anthropic Console 中都有一个实时追踪视图，地址为 `https://platform.claude.com/workspaces/{workspace}/sessions/{session_id}`。创建会话后应立即打印此 URL，以便用户实时查看工具调用和消息流。**`{workspace}` 是 API 密钥所属的工作区**——仅当该工作区是组织的 Default 工作区时才使用 `default`。会话响应**不**包含工作区字段，且 Console 没有不区分工作区的会话路由，因此对于非默认工作区，请替换为该工作区的 ID（可在 Console 地址栏中看到，或将其作为配置值与 API 密钥放在一起）。指向位于另一工作区的会话的 `default` 链接会落到 **"Session not found"** 页面——页面上的 **Search workspaces** 按钮会定位到它，但这并非自动重定向。

<a id="built-in-session-features"></a>

### 内置的会话功能

- **上下文压缩**——当接近最大上下文时，API 会自动压缩会话历史，使交互得以继续
- **提示词缓存**——重复出现的历史 token 会被缓存，从而减少处理时间和成本
- **扩展思考**——默认开启；`agent.thinking` 事件表示思考进度，不携带思考内容

<a id="session-operations"></a>

### 会话操作

| 操作 | 说明 |
|---|---|
| 列出 / 获取 | 分页列表或按 ID 获取单个资源 |
| 更新 | `title`、`metadata` 以及会话局部的 `agent.tools`/`agent.mcp_servers` 可以覆盖（参见 § 在会话中途更新 agent 配置）。`budget` 只能更改或移除（参见 § 会话预算）。`vault_ids` 仅可在创建时设置——设置它的更新请求会被拒绝。 |
| 归档 | 会话变为**只读**。不可逆。 |
| 删除 | 永久删除会话、事件历史、容器和检查点。 |

这些是运维/检查类调用——通常从终端发起，而不是在应用代码中。在 shell 中（参见 `shared/anthropic-cli.md`）：

```sh
ant beta:sessions list --transform '{id,title,status,created_at}' --format jsonl
ant beta:sessions retrieve --session-id "$SID"
ant beta:sessions:events stream --session-id "$SID"   # 实时查看事件
ant beta:sessions archive  --session-id "$SID"
ant beta:sessions delete   --session-id "$SID"
```

---

<a id="sessions"></a>

## 会话

会话是运行在环境中的一个 agent 实例。

<a id="session-object"></a>

### 会话对象

API 返回的关键字段：

| 字段           | 类型     | 描述                                         |
| --------------- | -------- | --------------------------------------------------- |
| `type` | string | 始终为 `"session"` |
| `id` | string | 唯一的会话 ID |
| `title` | string | 人类可读的标题 |
| `status` | string | `idle`、`running`、`rescheduling`、`terminated` |
| `created_at` | string | ISO 8601 时间戳 |
| `updated_at` | string | ISO 8601 时间戳 |
| `archived_at` | string | ISO 8601 时间戳（可为空） |
| `environment_id` | string | 环境 ID |
| `agent` | object | Agent 配置 |
| `resources` | array | 附加的文件、仓库和记忆存储 |
| `metadata` | object | 用户提供的键值对（最多 8 个键） |
| `usage` | object | 累计用量：token 数量、`server_tool_use`（web search/fetch 请求次数）、`list_cost`（按公开目录价计价的消耗，形式为 `{amount, currency}`，金额为以最小货币单位——美分——表示的整数字符串），以及 `active_seconds`（至少有 1 个线程运行的时间；并发线程的重叠部分只计一次——不同于 `stats.active_seconds`，后者按线程累加时间） |
| `budget` | object | 会话的支出上限（若在创建时设置过）——参见 § 会话预算 |
| `stats` | object | 计时统计——与 `usage.active_seconds` 不同，`stats.active_seconds` 按线程累加时间 |

<a id="creating-a-session"></a>

### 创建会话

**没有 agent，会话毫无意义。** 会话通过 ID 引用预先创建的 agent。先通过 `agents.create()` 创建 agent，然后再引用它：

```ts
// 1. 创建 agent（可复用、带版本）
const agent = await client.beta.agents.create(
  {
    name: "Coding Assistant",
    model: "claude-opus-5-5",
    system: "You are a helpful coding agent.",
    tools: [
      {
        type: "agent_toolset_20260401",
        default_config: { permission_policy: { type: "auto" } },
        configs: [
          { name: "web_fetch", enabled: false },
          { name: "web_search", enabled: false },
        ],
      },
    ],
  },
);

// 2. 启动一个引用它的会话
const session = await client.beta.sessions.create(
  {
    agent: agent.id,  // 字符串简写 -> 最新版本。或者：{ type: "agent", id: agent.id, version: agent.version }
    environment_id: environmentId,
    title: "Hello World Session",
  },
);
```

> 提示：**在 Console 中实时查看。** 开发期间打印一个链接，你就可以直接点击进入会话 UI，而不必解析事件流：`https://platform.claude.com/workspaces/{workspace}/sessions/{session.id}`。只有当 API key 属于该组织的 Default workspace 时，才为 `{workspace}` 使用 `default`；否则替换为该 workspace 的 ID（会话响应中不包含该 ID——可从 Console 地址栏读取，或将其设为配置值）。在你为用户在本地迭代而生成的代码中，应包含这个 `print`/`console.log`。

**会话创建参数：**

| 字段 | 类型 | 必填 | 描述 |
| --------------- | -------- | -------- | ---------------------------------------------- |
| `agent` | string 或 object | **是** | 三种形式：字符串简写 `"agent_abc123"`（最新版本）；固定为 `{type: "agent", id, version}`；或使用 `{type: "agent_with_overrides", id, version?, ...}` 仅针对本次会话覆盖 `model`/`system`/`tools`/`mcp_servers`/`skills`——参见 § 为会话覆盖 agent 配置 |
| `environment_id`| string | **是** | Environment ID |
| `title` | string | 否 | 人类可读的名称（出现在日志/仪表盘中） |
| `resources` | array | 否 | 文件、GitHub 仓库或 memory store，在启动时挂载到容器。Memory store 只能在创建会话时指定（无法通过 `resources.add()` 添加）。 |
| `initial_events`| array | 否 | 创建时要发送的事件，按顺序处理——将创建与首次发送合并为一次调用。参见下文 § 使用 `initial_events` 为会话预置事件。 |
| `vault_ids` | array | 否 | Vault ID（`vlt_*`）——会自动刷新的 MCP 凭据，以及在出网时替换的 `environment_variable` 密钥。参见 `shared/managed-agents-tools.md` -> Vaults。 |
| `budget` | object | 否 | 会话花费的硬性金额上限：`{type: "limit", max_list_cost: {amount, currency}}`。**仅限创建时设置**——之后可以修改或移除，但不能再添加。参见 § 会话预算。 |
| `metadata` | object | 否 | 用户提供的键值对 |

<a id="seeding-a-session-with-initial_events"></a>

#### 使用 `initial_events` 为会话预置事件

创建会话时不传 `initial_events` 只会把会话注册到 `idle`，不会启动任何工作；sandbox 会在会话首次需要时才创建。传入**非空**的 `initial_events` 数组会在同一次调用中启动 agent 循环——会话会**直接在 `running` 中创建**，绝不会经过 `idle`。若客户端等待 `idle -> running` 状态转换来判断工作已开始，就会一直等下去；应改为检查创建响应中的 `status`。

```python
session = client.beta.sessions.create(
    agent=AGENT_ID,
    environment_id=ENVIRONMENT_ID,
    initial_events=[
        {"type": "user.message", "content": [{"type": "text", "text": "Review the auth module."}]},
    ],
)
```

- **只接受 `user.message` 和 `user.define_outcome`**，最多 **50** 个事件。工具结果类事件（`user.tool_confirmation`、`user.tool_result`、`user.custom_tool_result`）会被拒绝，因为此时还不存在 agent 轮次；`user.interrupt` 也会被拒绝，因为没有可停止的轮次。与定时部署的 `initial_events` 不同，会话的该字段**不**接受 `system.message`。
- 每个事件都会在创建响应返回之前按列表顺序完成校验并持久化，并由服务端分配 ID——完全等同于你在创建后立即把它 POST 到 send-events 端点。单个事件的内容规则与该端点相同。
- **创建响应不会回传这些事件。** 如果你需要服务端分配的 ID，可用 `sessions.events.list(session.id)` 读回它们。
- **校验是全有或全无的：** 只要任一事件校验失败，整个请求就会被拒绝，且不会创建会话。空列表等同于省略该字段。
- 拒绝情形：出现多个 `user.define_outcome` -> 400；有 `user.define_outcome` 但没有 `rubric` -> 400；整个列表中来自文件的 `document` 内容块超过 100 个 -> 400；请求体超过 32 MB -> 413。

因此，以结果为驱动的会话只需一次调用——在 `initial_events` 中传入一个 `user.define_outcome`，而不是先创建会话再发送事件（参见 `shared/managed-agents-outcomes.md`）。

**Agent 配置字段**（传给 `agents.create()`）：

| 字段 | 类型 | 必填 | 描述 |
| ------------- | -------- | -------- | ---------------------------------------------- |
| `name` | string | **是** | 人类可读的名称（1-256 个字符） |
| `model` | string 或 object | **是** | Claude 模型 ID（可直接用字符串，或使用接受 `id`、`speed`、`effort` 和 `inference_geo` 的对象）。参见 § Agent 模型的 effort 与下文 § 固定推理地理位置。 |
| `system` | string | 否 | 系统提示词——定义 agent 的行为（最多 100K 个字符） |
| `tools` | array | 否 | 涵盖三类：(1) 预置的 Claude Agent 工具（`agent_toolset_20260401`），(2) MCP 工具（`mcp_toolset`），(3) 自定义的客户端工具。最多 256 个。 |
| `mcp_servers` | array | 否 | MCP 服务器连接——标准化的第三方能力（例如 GitHub、Asana）。最多 20 个，名称需唯一。参见 `shared/managed-agents-tools.md` -> MCP Servers。 |
| `skills` | array | 否 | 可定制的“最佳实践”上下文，支持渐进式披露。最多 500 个。参见 `shared/managed-agents-tools.md` -> Skills。 |
| `description` | string | 否 | Agent 的描述（最多 2048 个字符） |
| `multiagent` | object | 否 | `{type: "multiagent_20261001", subagents: {type: "enabled", predefined_agents: [...]}, workflows: {type: "enabled"}}`——该 agent 可以委派的 agent 名单，以及动态工作流（除非禁用否则开启；对于运行需添加相应的系统提示词行）。参见 `shared/managed-agents-multiagent.md`。 |
| `metadata` | object | 否 | 任意键值对（最多 16 个，键 <=64 个字符，值 <=512 个字符） |

<a id="session-budgets"></a>

### 会话预算

**会话预算**是在创建会话时设置的可选硬性支出上限。平台会持续按**公开标价**为会话消耗的一切计价（即会话的**标价成本**），一旦该总额达到上限，就不再发出新的模型请求。达到预算的会话会**暂停并进入 `idle`，同时带有 `stop_reason: budget_reached`**——它不会被终止；历史和 sandbox 都会保留，修改或移除预算即可自动恢复被暂停的工作。

```python
session = client.beta.sessions.create(
    agent=AGENT_ID,
    environment_id=ENVIRONMENT_ID,
    budget={
        "type": "limit",
        "max_list_cost": {"amount": "2500", "currency": "USD"},  # 最小货币单位："2500" = $25.00
    },
)
```

- `type` 始终为 `"limit"`。`max_list_cost.amount` 是以**货币最小单位（分）表示的整数金额字符串**，无前导零，且 > 0——`"2500"` 表示 $25.00，`"50"` 表示五十分。之所以用字符串而非数字，是为了永不施加浮点舍入；`"25.00"` 这类小数形式会被拒绝。`max_list_cost.currency` 为大写 ISO-4217 代码；**`USD` 是唯一支持的货币。**
- **计入标价成本的项目：** 按所服务的各模型标价计算的模型 token、每 1,000 次 $10 的网页搜索，以及每小时 $0.08 的会话运行时间。标价成本*并非*你的合同价格——若有协商折扣，会话是在标价总额达到上限时触及上限的，实际计费支出可能更低。
- **执行方式是请求前闸门：** 每次模型请求之前，平台都会检查已消耗的标价成本是否达到上限，若已达到则暂停该线程；越过上限的那次请求仍会完成，因此最终数字最多可能超出上限一个模型请求（每个运行中的线程）。请把预算视为对新工作的约束，而非精确的停止点。
- 上报的 `list_cost` 会**四舍五入到分**，而执行时比较的是精确金额——舍入可能使上报数字相对精确金额上下浮动最多半分，因此上报的 `list_cost` 等于上限的会话可能尚未被暂停。判断是否达到上限，应以 `stop_reason: budget_reached`（或对 `user.message` 返回的 400）为准，而不是上报的数字。
- **仅创建时可设置。** 给创建时未设置预算的会话添加预算会返回 400。更新只接受两种改动：**更改上限**（新值可以高于或低于原上限，但必须严格大于已消耗的列表价成本，否则返回 400：`budget.max_list_cost must be greater than the session's consumed list cost`）或**移除**（`budget: null` - `session.updated` 事件携带 `budget: null`，而不是单独的标志位）。由于会话暂停时已消耗的成本通常会略微超过原上限，新值应基于会话报告的 `usage.list_cost`，而不是旧的 `max_list_cost`。**移除是单向的**：移除后的预算永远无法重新添加；若想保留上限，应改为更改上限。
- **达到上限时，只接受 settle 事件**——即解决已在进行中的工作、而非启动新工作的事件：`user.tool_confirmation`、`user.tool_result`、`user.custom_tool_result`、`user.interrupt`。在会话因预算而暂停时（所有线程都暂停在上限处）发送 `user.interrupt` 会被接受但被忽略：它不会出现在事件列表中，也不会改变任何东西。要提高或移除预算才能继续。任何启动新工作的内容（例如 `user.message`）都会返回 400，并指出该列表。没有任何事件能恢复会话——只有更改或移除预算才行。
- **多智能体：** 所有线程共享一个预算，没有每线程上限。各线程独立暂停；每个线程的消耗按其自身实际服务的模型计价。待处理的工具请求优先级高于上限：一个线程处于 `requires_action`、另一个线程处于 `budget_reached` 的会话，会在会话层级报告 `requires_action`——照常回答即可（settle 事件不会被阻塞）。
- **没有列表价格的模型无法设置预算：** 带预算的创建请求中，如果其 agent（或名册中的任何 agent，包括 advisor 的模型）使用了无定价模型，则返回 400。如果运行中的带预算会话的用量包含了此类模型，更改预算会被拒绝——请移除预算以继续。
- 达到上限时的流式行为以及 `session.usage` 事件：`shared/managed-agents-events.md` § 达到会话预算。
- 定时部署也可以携带预算——预算会被复制到每个触发的会话上，但更新语义不同（可清除、可重新添加）：`shared/managed-agents-scheduled-deployments.md` § 部署预算。

> **与 Messages API 的任务预算不是一回事。** 会话预算是针对单个会话的、以美元计价的硬性上限，由平台强制执行。Messages API 上的 `task_budget` 则是一种建议性的、以 token 计价的预算，模型用它在一个 agentic 循环内自行控制节奏。

---

<a id="agents"></a>

## Agents

**每个 Managed Agents 流程都从这里开始。** agent 对象是一份持久化、带版本的配置——你只需创建一次，之后每次启动会话时通过 ID 引用它。没有 agent 就没有会话。

<a id="agent-object"></a>

### Agent 对象

该 API 是**扁平**的——`model`、`system`、`tools` 等是顶层字段，不会包裹在 `agent:{}` 子对象中。

| 字段 | 类型 | 必填 | 说明 |
| ------------------ | -------- | -------- | -------------------------------------------------- |
| `name` | string | 是 | 人类可读的名称 |
| `model` | string 或 object | 是 | Claude 模型 ID——裸字符串，或 `{id, speed?, effort?, inference_geo?}` |
| `system` | string | 否 | 系统提示词 |
| `tools` | array | 否 | Agent 工具集 / MCP 工具集 / 自定义工具 |
| `mcp_servers` | array | 否 | MCP 服务器连接 |
| `skills` | array | 否 | Skill 引用（最多 500 个） |
| `description`      | string   | 否       | agent 的说明                           |
| `multiagent`       | object   | 否       | 子 agent、动态工作流、advisor - 见 `shared/managed-agents-multiagent.md` |
| `metadata`         | object   | 否       | 任意键值对                          |

<a id="lifecycle-create-once-run-many-update-in-place"></a>

### 生命周期：一次创建，多次运行，就地更新

agent 是**持久化资源**，而不是每次运行传入的参数。预期模式如下：

```
+- setup (once) ---------+     +- runtime (every invocation) -+
| agents.create()        |     | sessions.create(             |
|   -> store agent_id    | ---> |   agent={type:..., id: ID}   |
|     in config/env/db   |     | )                            |
+------------------------+     +------------------------------+
```

**反模式：**在每次脚本运行的开头调用 `agents.create()`。这会累积孤立的 agent 对象，每次调用都要承担创建延迟，并且破坏了版本化模型。如果你在按请求或按 cron 周期调用的函数中看到 `agents.create()`，那就是错误的 - 应将其提升到一次性设置中，并持久保存该 ID。

> **推荐做法 - 将 agent 和 environment 定义为文件，并用 `ant apply` 同步它们。**分工是 **CLI 负责控制面，SDK 负责数据面**：agent 和 environment 是相对静态的资源，用 `ant` 管理（受版本控制的文件，手动或从 CI 同步）；session 是动态的，由你的应用通过 SDK 驱动。文件布局、`claude-lock.json` 和 CI 流程见 `shared/anthropic-cli.md` -> *受版本控制的 Managed Agents 资源*。本文其他位置展示的 SDK `agents.create()` 调用是代码内的等价方式 - 当你需要以编程方式预置时使用它，但对于任何由人维护的内容，优先使用文件 + `ant apply`。

<a id="effort-on-the-agent-model"></a>

### agent 模型上的 effort

传入 `model` 对象来设置 effort 级别：`{"id": "claude-opus-5-5", "effort": "high"}`。`effort` 接受级别字符串（`low`、`medium`、`high`、`xhigh`、`max`）或诸如 `{"type": "high"}` 的对象。创建/更新响应会以对象形式回显它，并为省略的 `model` 字段填入其默认值。

> 警告：**按 session 的 `model` 覆盖会完整替换 agent 的 `model` 对象，因此 agent 自身的 `effort` 不会被继承。**要让 session 以特定 effort 级别运行，请在覆盖的 `model` 对象中设置 `effort`。模型不支持的级别会返回 400 错误，而缺少 `effort` 的 `model` 覆盖会以该模型的默认 effort 级别运行。

同样的对象形式还可携带用于快速模式的 `speed`：`{"id": "claude-opus-5-5", "speed": "fast"}`。

<a id="pinning-inference-geography-inference_geo"></a>

### 固定推理地理区域（`inference_geo`）

`model` 对象还接受 `inference_geo`，用于固定为 agent 的模型请求提供服务的地理区域：`{"id": "claude-opus-5-5", "inference_geo": "us"}`。接受 `"us"` 或 `"global"` - 与 Messages API 中 `inference_geo` 是顶层请求参数不同，这里它始终嵌套在 `model` 内部，绝不在顶层。未设置时，每个模型请求在服务时遵循工作区当时的默认推理地理区域。

- **在每个阶段都会校验：**保存 agent 时、基于它创建 session 时，以及 session 服务的每一轮，都会对照工作区的 `allowed_inference_geos` 检查该固定值。如果工作区允许列表之后收窄，使该固定值不再被允许，就无法从该 agent 创建新 session，并且**正在运行的 session 会拒绝后续轮次** - 固定值从不做旧有豁免（工作区依赖它们来满足合规要求）。
- 在不支持推理地理区域固定的模型上设置 `inference_geo` 会返回 400。
- **在 session 生命周期内固定** - 固定值无法在 session 中途更改。可以在 agent 上设置，或在创建 session 时用 `model` 覆盖为某个 session 设置/清除它（参见 § 为 session 覆盖 agent 配置）。
- **多 agent 名册必须地理一致：**协调者的固定值和每个名册成员的固定值必须全部相同，或全部未设置 - 见 `shared/managed-agents-multiagent.md`。
- 与 `effort` 类似，按 session 的 `model` 覆盖中的 `inference_geo` **会被应用** - 并且由于覆盖会完整替换 `model` 对象，*省略* `inference_geo` 的覆盖会为该 session 清除 agent 的固定值。

<a id="versioning"></a>

### 版本管理

每次改变 agent 的 `POST /v1/agents/{id}`（更新）都会创建一个新的不可变版本——一个顺序整数，从 1 开始，每次此类更新递增；不产生任何改变的更新会返回当前版本。agent 的历史是仅追加的——你无法编辑过去的版本。

**更新时的 `version` 是可选的。** 提供它以启用乐观并发控制，或省略它以无条件应用更新：

| `version` | 行为 | 适用场景 |
|---|---|---|
| 提供（必须 >= 1） | 如果与 agent 的当前版本不匹配则返回 409——**即使你发送的字段已经等于存储的值**。重新读取并重试。 | 交互式调用方；推荐的默认做法 |
| 省略 | 无条件应用。最近的更新会静默替换任何并发更新，且不会向任何调用方报错。 | 自行实现的同步循环——例如用 `agents.update()` 推送已签入的 agent 定义的 CI 脚本，其中循环独占该 agent |

**更新语义。** 省略的字段会被保留。标量字段（`model`、`system`、`name`、`description`）会被替换；`system` 和 `description` 可以用 `null` 清除，而 `model` 和 `name` 不能。数组字段（`tools`、`mcp_servers`、`skills`）会被整体替换——`null` 或 `[]` 会清空它们。**`effort` 是你提供的 `model` 对象中唯一的例外：** 如果模型 `id` 未变，省略 `effort` 会保留已存储的级别；如果你更改了 `id`，省略 `effort` 会重置为新模型的默认值。其他 `model` 字段会随对象一起被替换——**提供 `model` 而不提供 `inference_geo` 会清除 agent 的 inference geo 固定设置。**

**为什么要使用版本：**
- **可复现性**——将会话固定到已知良好的配置：`{type: "agent", id, version: 3}`
- **安全迭代**——更新 agent 而不会破坏已在旧版本上运行的会话
- **回滚**——如果新的系统提示词导致效果退步，在调试期间将新会话固定回先前的版本

**`version` 是可选的。** 省略它（或使用字符串简写 `agent="agent_abc123"`）即可在创建会话时获取最新版本。显式传入（`{type: "agent", id, version: N}`）以固定版本，确保可复现。

**获取要固定的版本：** `agents.create()` 和 `agents.update()` 都会在响应中返回 `version`。将其与 `agent_id` 一起存储。要获取现有 agent 的当前最新版本：`GET /v1/agents/{id}` -> `.version`。

**何时更新、何时新建：** 当概念上仍是同一个 agent、只是调整了行为（更好的提示词、额外工具）时，使用更新（`POST /v1/agents/{id}`）。当它是不同的人设/用途时，创建新 agent。经验法则：如果你会给它取相同的 `name`，就更新。

<a id="agent-endpoints"></a>

### Agent 端点

| 操作        | 方法   | 路径                                  |
| ---------------- | -------- | ------------------------------------- |
| 创建           | `POST`   | `/v1/agents`                          |
| 列出             | `GET`    | `/v1/agents`                          |
| 获取              | `GET`    | `/v1/agents/{id}`                     |
| 更新           | `POST`   | `/v1/agents/{id}`                     |
| 归档          | `POST`   | `/v1/agents/{id}/archive`             |

> 警告：**归档是永久性的。** 归档会使 agent 变为只读：现有会话继续运行，但**新会话无法引用它**，且没有取消归档操作。由于 agent 没有 `delete`，这是生命周期的终态。切勿将归档生产 agent 作为常规清理手段。

<a id="using-an-agent-in-a-session"></a>

### 在会话中使用 Agent

通过字符串 ID（最新版本）引用 agent，或通过带显式版本的对象引用：

```python
# 字符串简写——使用 agent 的最新版本
session = client.beta.sessions.create(
    agent=agent.id,
    environment_id=environment_id,
)

# 或固定到特定版本（int）
session = client.beta.sessions.create(
    agent={"type": "agent", "id": agent.id, "version": agent.version},
    environment_id=environment_id,
)
```

<a id="override-agent-configuration-for-a-session"></a>

### 为会话覆盖 agent 配置

第三种 `agent` 形式 `agent_with_overrides` 会为**单个会话**替换 agent 配置的部分内容——无需为 agent 创建新版本，即可尝试不同的模型或授予额外工具。传入 `id`（以及可选的 `version`；省略 = 最新版本，与其他两种形式的默认值相同），再加上 `model`、`system`、`tools`、`mcp_servers`、`skills` 中的任意项：

```python
session = client.beta.sessions.create(
    agent={
        "type": "agent_with_overrides",
        "id": agent.id,
        "model": "claude-opus-5-5",   # 为本会话替换 agent 的模型
        "system": None,           # 清除本会话的系统提示词
    },
    environment_id=environment_id,
)
```

每个可覆盖字段都遵循三态规则：
- **省略** -> 会话继承所引用 agent 版本中的值。
- **`null`（列表字段则为 `[]`）** -> 会话在该字段被清除的状态下运行。完全适用于 `system` 和 `skills`。有三个例外：`model` 永远不可清除（`model: null` -> 400 `agent_model_required`）；当会话生效的 `skills` 非空时，清除 `tools` 会返回 400（skills 需要 `read` 工具）；而当生效的 `tools` 仍包含引用该 agent 某个服务器的 `mcp_toolset` 时，清除 `mcp_servers` 会返回 400——在同一请求中覆盖 `tools` 以删除这些条目，然后再清除 `mcp_servers`。
- **一个值** -> **完整地**替换 agent 的值。覆盖从不合并——`tools` 覆盖必须列出会话应具有的每一个工具。`model` 覆盖也会完整替换 agent 的 `model` 对象：agent 自身的 `effort` 不会被保留，因此要在覆盖的 `model` 对象内设置 `effort`，以让会话以特定的 effort 级别运行（模型不支持的级别会返回 400 错误，而不带 `effort` 的 `model` 覆盖会以该模型的默认 effort 级别运行）。`model` 覆盖中的 `inference_geo` **会**被应用——并且由于该对象是被完整替换，省略它的覆盖会清除 agent 的固定设置，因此会话将遵循工作区的默认 inference geo。覆盖后的值会在创建会话时根据工作区的 `allowed_inference_geos` 进行校验。

覆盖是会话局部的：它们**不会**修改 agent 资源，也不会创建新的 agent 版本。响应中的 `agent` 对象反映覆盖后的配置，而其 `id` 和 `version` 仍标识基础 agent——因此你可以将会话追溯回其基础 agent。在多 agent 会话中，覆盖应用于协调者及其 `{type: "self"}` 副本；通过 ID 引用的 roster agent 始终使用其创建时的配置（见 `shared/managed-agents-multiagent.md`）。

<a id="updating-the-agent-configuration-mid-session"></a>

### 在会话中途更新 agent 配置

`sessions.update()` 可以在**现有**会话上更改 `agent.tools` 和 `agent.mcp_servers`（包括权限策略和按工具的网络设置——`allowed_domains` / `blocked_domains` 等，见 `shared/managed-agents-tools.md` § Web search & web fetch settings）。更新后的域名列表会应用于该会话的剩余部分。这是**会话局部覆盖**——不会创建新的 agent 版本，也不会回传到 agent 对象。提供的数组是**完整替换**（保留工具集的 `default_config` 和 `configs`，否则策略会恢复为 `always_allow`，网络工具会重新开启）；要追加一个工具，先 `GET` 该会话，修改后再 `POST` 回去。会话必须处于 `idle`——如果正在运行，请先中断。`vault_ids` 是**仅创建时可用**：该更新参数存在于 SDK 中，但会被 API 拒绝（"Not yet supported"）——请在创建会话时挂载 vault。

在 agent 配置字段中，只有 `tools` 和 `mcp_servers` 能在会话创建后更改——要以不同于 agent 值的 `model`、`system` 或 `skills` 运行，请在创建时使用 `agent_with_overrides`（见上文）。（`title`、`metadata` 和 `budget` 有各自的会话更新路径——见 § Session operations / § Session budgets。）agent 的模型配置——包括其 `inference_geo` 固定设置——及其配置的 `system` 字段在会话生命周期内固定不变；你仍然可以通过发送 `system.message` 事件**在轮次之间追加系统级上下文**（见 `shared/managed-agents-events.md` § Adding system context mid-session）。

```python
client.beta.sessions.update(
    session.id,
    agent={
        "tools": [
            {
                "type": "agent_toolset_20260401",
                "default_config": {"permission_policy": {"type": "auto"}},
                "configs": [
                    {"name": "web_fetch", "enabled": False},
                    {"name": "web_search", "enabled": False},
                ],
            },
            {"type": "mcp_toolset", "mcp_server_name": "linear"},
        ],
        "mcp_servers": [{"type": "url", "name": "linear", "url": "https://mcp.linear.app/sse"}],
    },
)
```

<!-- 本文件基于 Anthropic Skills 进行简体中文本地化。 -->
