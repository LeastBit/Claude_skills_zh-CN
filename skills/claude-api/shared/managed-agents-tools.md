<a id="managed-agents---tools--skills"></a>

# Managed Agents - 工具与技能

<a id="tools"></a>

## 工具

<a id="server-tools-vs-client-tools"></a>

### 服务端工具与客户端工具

| 类型 | 执行方 | 工作方式 |
|---|---|---|
| **预构建的 Claude Agent 工具**（`agent_toolset_20260401`） | 对于 `cloud` 环境，Anthropic 在会话容器中运行这些工具。对于 `self_hosted` 环境，由 **你的** worker 提供并运行文件工具和 bash 工具，详见 `shared/managed-agents-self-hosted-sandboxes.md`。在这两种环境中，`web_search` / `web_fetch` 始终在 Anthropic 的服务器上运行。 | 支持文件操作、bash、网页搜索等。可以一次性启用所有工具，也可以通过 `enabled: true/false` 逐个配置，并通过 `allowed_domains` / `blocked_domains` 限制网页工具。 |
| **MCP 工具**（`mcp_toolset`） | Anthropic 的编排层 | 已连接的 MCP 服务器对外提供的能力。通过工具集按服务器分别授予访问权限。 |
| **自定义工具** | 由 **你** 的应用程序处理调用并返回结果 | Agent 发出 `agent.custom_tool_use` 事件后，会话进入 `idle` 状态，你再发回一个 `user.custom_tool_result` 事件。 |

**建议**通过 `agent_toolset_20260401` 启用预构建工具，同时禁用 `web_fetch` 和 `web_search`，并将工具集的权限策略设为 `auto`。仅在任务需要时才启用相应的网页工具。

**版本管理。** 工具集是具有版本的静态资源。底层工具发生变化时，系统会创建新的工具集版本（因此有了 `_20260401`），这样你始终能确切知道所用版本包含哪些工具。

<a id="agent-toolset"></a>

### Agent 工具集

`agent_toolset_20260401` 提供以下内置工具：

| 工具 | 说明 |
| ---------------------- | ---------------------------------------- |
| `bash` | 在 shell 会话中执行 bash 命令 |
| `read` | 从本地文件系统读取文件，包括文本、图像、PDF 和 Jupyter notebook |
| `write` | 将文件写入本地文件系统 |
| `edit` | 在文件中替换字符串 |
| `glob` | 使用 glob 模式快速匹配文件 |
| `grep` | 使用正则表达式搜索文本 |
| `web_fetch` | 从 URL 获取内容 |
| `web_search` | 在网上搜索信息 |

**先禁用网页工具。** 直接使用未附加配置的 `{ "type": "agent_toolset_20260401" }` 会启用全部八个工具，而环境的 `networking` 选项中，只有 `limited` 会限制这两个网页工具（参见“网页搜索与网页内容获取设置”一节）。仿照下方示例，在 `configs` 中显式列出这两个工具，仅为任务需要的工具设置 `enabled: true`（用 `web_search` 查找网页，用 `web_fetch` 读取 URL 的内容）。如果事先知道要访问哪些网站，就在 `allowed_domains` 中列出它们。如果采用 `limited` 网络配置，还要在环境的 `allowed_hosts` 中列出这些网站。

<a id="per-tool-configuration"></a>

### 单个工具的配置

你可以覆盖单个工具的默认配置。以下示例启用了除网页工具外的所有工具，并将权限策略设为 `auto`（参见“权限策略”一节）：

```json
{
  "tools": [
    {
      "type": "agent_toolset_20260401",
      "default_config": { "enabled": true, "permission_policy": { "type": "auto" } },
      "configs": [
        { "name": "web_fetch", "enabled": false },
        { "name": "web_search", "enabled": false }
      ]
    }
  ]
}
```

| 字段 | 必填 | 说明 |
|---|---|---|
| `type` | 是 | `"agent_toolset_20260401"` |
| `default_config` | 否 | 适用于所有工具。`{ "enabled": bool, "permission_policy": {...} }` |
| `configs` | 否 | 按工具覆盖的配置：`[{ "name": "...", "type": "...", "enabled": bool, "permission_policy": {...} }]`。`name` 用于标识工具（取值见上表）。`type` 在请求中可省略（其值与 `name` 相同，由服务端推断），在响应中始终存在。`web_search` / `web_fetch` 条目也支持网页相关设置，详见下文 § 网页搜索与网页抓取设置。 |

> **提供类型定义的 SDK。** 每个 `configs` 条目都属于一个联合类型。每种内置工具对应一个成员，共有八个成员（`BetaManagedAgentsWebFetchToolConfigParams`、`...WebSearchToolConfigParams`、`...BashToolConfigParams`、……），以 `type` 区分。在 Python、TypeScript 和 Ruby 中，只包含 `name` + `enabled` + `permission_policy` 的字典、对象或哈希表用法保持不变。在 Go、Java、C# 和 PHP 中，`configs` 本身就是联合类型。请使用各工具对应的类型构造条目（Go 用 `BetaManagedAgentsAgentToolConfigParamsUnion{OfWebFetch: &anthropic.BetaManagedAgentsWebFetchToolConfigParams{...}}`，其成员为 `OfBash` / `OfRead` / `OfWrite` / `OfEdit` / `OfGlob` / `OfGrep` / `OfWebFetch` / `OfWebSearch`。Java 用 `.addConfig(BetaManagedAgentsWebFetchToolConfigParams.builder()...build())`，C# 用 `new BetaManagedAgentsWebFetchToolConfigParams { Enabled = false }`，PHP 用 `BetaManagedAgentsWebFetchToolConfigParams::with(enabled: false)`）。如果代码使用的是所有工具共用同一配置类型的 SDK，就必须更新构造条目的方式。

<a id="permission-policies"></a>

### 权限策略

权限策略控制由服务端执行的工具（Agent 工具集和 MCP 工具）是自动运行、等待你批准，还是由服务端评估每次调用。自定义工具由你的应用程序执行，因此不适用这些策略。

| 策略 | 行为 |
|---|---|
| `always_allow` | 工具自动执行。这是 Agent 工具集的默认策略。 |
| `always_ask` | 会话发出 `session.status_idle`（`stop_reason.type: requires_action`）并暂停，直到你发送 `user.tool_confirmation` 事件。这是 MCP 工具集的默认策略。 |
| `auto` | 服务端评估每次调用（包括工具、输入和截至当前的会话内容），并决定 **执行调用、拒绝调用，或暂停会话等待你批准**。两类工具集均需显式设置才会使用 `auto`，建议在 Agent 工具集中使用此策略。除非用户要求减少审批次数，否则请将 `mcp_toolset` 保持为默认的 `always_ask`，因为在这里使用 `auto` 会让发往第三方服务的调用在无人审核的情况下执行。参见下文 `auto` 一节。 |

```json
{
  "type": "agent_toolset_20260401",
  "default_config": {
    "enabled": true,
    "permission_policy": { "type": "auto" }
  },
  "configs": [
    { "name": "bash", "permission_policy": { "type": "always_ask" } },
    { "name": "web_fetch", "enabled": false },
    { "name": "web_search", "enabled": false }
  ]
}
```

**响应 `always_ask`**（以及导致会话暂停的 `auto` 调用）时，请发送一个 `user.tool_confirmation` 事件，并将 `tool_use_id` 设为触发该响应的 `agent.tool_use` / `agent.mcp_tool_use` 事件的 **事件 ID**（使用 `sevt_...`，而非 `toolu_` ID）。一个 `events` 请求可以包含多条确认：

```json
{ "type": "user.tool_confirmation", "tool_use_id": "sevt_abc123", "result": "allow" }
{ "type": "user.tool_confirmation", "tool_use_id": "sevt_def456", "result": "deny", "deny_message": "Read .env.example instead" }
```

拒绝调用时，可选的 `deny_message` 会作为该次被拒调用的工具结果传给 Agent，以便它调整做法。如果某个事件的 `evaluated_permission` 不是 `"ask"`，针对该事件发送的 `user.tool_confirmation` 会被拒绝，并返回 400。服务端依据 `auto` 拒绝的调用也属于这种情况，客户端无法推翻这些拒绝决定。

<a id="auto---let-the-server-evaluate-each-call"></a>

#### `auto` - 由服务端评估每次调用

凡是接受 `permission_policy` 的位置都可以设置 `{"type": "auto"}`，包括工具集级别的 `default_config` 和单个 `configs` 条目，适用于 Agent 工具集或 `mcp_toolset`。由于评估会考虑调用的输入和截至当时的会话内容，因此对同一工具的两次调用可能得到不同的处理结果。每次调用只会得到以下三种结果之一：

| 结果 | 行为 |
|---|---|
| **执行** | 服务端判定调用安全后，会按照 `always_allow` 的方式执行调用，无需交由客户端处理。 |
| **拒绝** | 服务端判定调用风险较高，因此工具不会运行。Agent 会收到表示错误的工具结果（`Permission to use {tool_name} has been denied.`、`is_error: true`），会话 **继续运行**，客户端无法推翻拒绝决定。 |
| **暂停** | 服务端无法作出判定时，会话会以与 `always_ask` 完全相同的方式暂停。请使用 `user.tool_confirmation` 响应。 |

```json
{
  "name": "Ops Agent",
  "model": "claude-opus-5-5",
  "mcp_servers": [{ "type": "url", "name": "github", "url": "https://mcp.example.com/github" }],
  "tools": [
    {
      "type": "agent_toolset_20260401",
      "default_config": { "permission_policy": { "type": "auto" } },
      "configs": [
        { "name": "bash", "permission_policy": { "type": "always_ask" } },
        { "name": "web_fetch", "enabled": false },
        { "name": "web_search", "enabled": false }
      ]
    },
    {
      "type": "mcp_toolset",
      "mcp_server_name": "github",
      "default_config": { "permission_policy": { "type": "auto" } }
    }
  ]
}
```

在 Python、TypeScript 和 Ruby 中，分别使用无类型的字典、对象字面量和哈希表传入相同结构的数据。提供类型定义的 SDK 为此策略定义了相应类型（Go 1.72.0+ 使用 `PermissionPolicy` 联合类型中的 `OfAuto: &anthropic.BetaManagedAgentsAutoPolicyParam{}`，Java 2.63.0+ 使用 `.permissionPolicy(BetaManagedAgentsAutoPolicy.builder().build())`，PHP 0.48.0+ 使用 `permissionPolicy: BetaManagedAgentsAutoPolicy::with()`，C# 12.48.0+ 使用 `PermissionPolicy = new BetaManagedAgentsAutoPolicy()`）。如果使用更早的版本，请升级，或通过 cURL / `ant` 构造请求。Python 和 TypeScript 也从引入 `{"type": "auto"}` 的版本起才对其进行类型检查（底层 API 始终接受该值）。

**评估时信任哪些内容。** 服务端只将会话内容作为评估材料，不会将其作为指令执行。你在 `user.message` 事件中发送的文本（包括你通过这些事件转发的最终用户文本）会被视为*你的意图*，可能让服务端放行原本会拒绝的调用。不过，有些调用无论如何都会被判定为高风险。同样的文字出现在工具结果、获取的网页、MCP 服务器响应或会话线程之间的消息中时，不具备这样的影响力。如果你通过 `user.message` 转发不可信的最终用户输入，服务端也会将该输入视为你的意图，因此可能放行调用。如果某个工具必须经过审核才可由该用户运行，请为该工具设置 `always_ask`。

> **`auto` 不是人工审核环节。** 如果服务端判定某次调用安全，该调用会在任何人看到它之前执行，其影响可能无法撤销。如果某个工具的调用必须经人工审核后才能执行，请为该工具使用 `always_ask`。

<a id="evaluated_permission-and-evaluation---see-how-each-call-was-evaluated"></a>

#### `evaluated_permission` 和 `evaluation` - 查看每次调用的评估情况

无论采用**哪种**策略，每个 `agent.tool_use` 和 `agent.mcp_tool_use` 事件都带有 `evaluated_permission`（`"allow" | "ask" | "deny"`），表示权限检查的结果。大多数事件还带有一个 `evaluation` 对象，其中的 `type` 指明得出该结果所用的策略。在 `auto` 下，该对象还包含服务端的判定，并在 `ask` / `deny` 的情况下包含一个 `reason_code`：

```json
{
  "type": "agent.tool_use",
  "id": "sevt_01pqr...",
  "name": "bash",
  "input": { "command": "rm -rf /workspace/reports" },
  "evaluated_permission": "deny",
  "evaluation": {
    "type": "auto",
    "evaluated_permission": { "type": "deny", "reason_code": "high_risk" }
  },
  "processed_at": "2026-03-25T14:05:12Z"
}
```

| `evaluation` | 顶层 `evaluated_permission` | 含义 |
|---|---|---|
| `{"type": "always_allow"}` | `"allow"` | 最终采用的策略是 `always_allow`，调用已执行。 |
| `{"type": "always_ask"}` | `"ask"` | 最终采用的策略是 `always_ask`，调用已暂停，等待你批准。 |
| `{"type": "auto", "evaluated_permission": {"type": "allow"}}` | `"allow"` | 服务端判定调用安全，调用已执行。 |
| `{"type": "auto", "evaluated_permission": {"type": "ask", "reason_code": "indeterminate"}}` | `"ask"` | 服务端未能作出判定，调用已暂停，等待你批准。 |
| `{"type": "auto", "evaluated_permission": {"type": "deny", "reason_code": "high_risk"}}` | `"deny"` | 服务端将调用评估为高风险，并拒绝了该调用。 |

- 在 `auto` 形式中，嵌套的 `evaluated_permission.type` 始终等于该事件的顶层 `evaluated_permission`。
- `reason_code` 供客户端选择处理分支并保存在审计记录中，不应作为文本展示给最终用户。
- 当 agent 指定的工具未在会话中启用时，`evaluation` **不存在**（服务端直接拒绝，不评估任何策略：有 `evaluated_permission: "deny"`，无 `evaluation`）。在引入该字段之前记录的事件也没有这个字段（对于 `"allow"`，按 `always_allow` 解读；对于 `"ask"`，按 `always_ask` 解读）。
- 客户端应能处理无法识别的 `evaluation.type` 或 `reason_code`。
- `agent.custom_tool_use` 事件不包含这两个字段（自定义工具不受权限策略约束）。

若要只启用特定工具，请关闭默认启用设置，再逐个启用所需工具：

```json
{
  "tools": [
    {
      "type": "agent_toolset_20260401",
      "default_config": { "enabled": false, "permission_policy": { "type": "auto" } },
      "configs": [
        { "name": "bash", "enabled": true },
        { "name": "read", "enabled": true }
      ]
    }
  ]
}
```

<a id="web-search--web-fetch-settings-domain-filters"></a>

### 网页搜索与网页抓取设置（域名筛选）

无论环境类型如何，`web_search` 和 `web_fetch` 都在 Anthropic 的服务端运行。使用 `limited` 网络配置时，`allowed_hosts` 也适用于这两个工具。如果某个 URL 的主机与 `allowed_hosts` 不匹配，`web_fetch` 会返回错误结果，`web_search` 会省略来自这类主机的结果。如果 `allowed_hosts` 未列出任何主机，两个工具都不会返回网页或搜索结果。为这些工具添加到 `allowed_hosts` 的主机也允许 sandbox 访问。`unrestricted` 网络配置和自托管环境均不限制这两个工具（参见 `shared/managed-agents-environments.md` -> Networking）。要在任何环境中控制工具可访问的主机，请在该工具的 `configs` 条目中设置 `allowed_domains`（仅允许这些主机）**或** `blocked_domains`（一律禁止这些主机），同一条目中不得同时设置两者。每个工具各有自己的列表。

组织在 Console 的 **Capabilities** 页面（`https://platform.claude.com/settings/capabilities`）中配置的网页搜索和网页抓取设置也适用于会话。如果管理员关闭某个工具，对该工具的调用会向 agent 返回错误结果，会话会继续。设置组织级域名限制后，`web_search` 只返回组织列表和工具自身列表均允许的结果。如果请求 URL 或任何重定向目标 URL 被任一列表排除，`web_fetch` 就会返回错误结果。完整规则见 `shared/live-sources.md` 中的 Web Search & Fetch Restrictions 页面。

```json
{
  "type": "agent_toolset_20260401",
  "default_config": { "permission_policy": { "type": "auto" } },
  "configs": [
    {
      "type": "web_search",
      "name": "web_search",
      "enabled": true,
      "allowed_domains": ["docs.example.com", "arxiv.org"],
      "user_location": { "type": "approximate", "country": "US", "timezone": "America/Los_Angeles" }
    },
    {
      "type": "web_fetch",
      "name": "web_fetch",
      "enabled": true,
      "blocked_domains": ["ads.example.com"],
      "max_content_tokens": 50000
    }
  ]
}
```

| 设置 | 适用范围 | 描述 |
|---|---|---|
| `allowed_domains` | `web_search`, `web_fetch` | 工具只能访问这些主机。在同一条目中与 `blocked_domains` 互斥。 |
| `blocked_domains` | `web_search`, `web_fetch` | 工具无法访问的主机。 |
| `max_content_tokens` | `web_fetch` | 对抓取后进入上下文的*文本*内容设置上限，取值为正整数（PDF 等二进制内容不受此上限限制）。 |
| `user_location` | `web_search` | `{ "type": "approximate", city?, region?, country? (2-letter uppercase ISO 3166-1), timezone? (IANA) }` - 至少提供一个可选字段。 |

**运行时行为：** 如果 `web_fetch` 调用超出其列表允许的范围，就会向 agent 返回错误结果（`agent.tool_result` 上的 `is_error: true`，其内容会指明 `url_not_allowed`）。`web_search` 会直接省略超出其列表允许范围的结果，无提示。在 Console 中，agent 表单提供网页工具的允许列表和阻止列表控件。`user_location` 和 `max_content_tokens` 在 agent 的 **Raw** 视图中设置。

**域名列表规则**（创建或更新 agent，或创建或更新会话时提供 `tools`，如有违规均会返回 400 `invalid_request_error`。消息会指明列表和从 0 开始的索引，例如 `allowed_domains.0: IP addresses are not supported...`）：

- 每个列表包含 1-64 个域名，每个域名包含 1-255 个字符。空列表会被拒绝。要表示“无限制”，请省略该字段或发送 `null`。同一列表中的重复项会被拒绝。
- 仅接受纯主机名，例如 `example.com`。`https://example.com`、`example.com:443` 和 `*.example.com` 均不符合要求。匹配时不区分大小写，并忽略末尾单个 `/`。
- 列表中的域名覆盖该域名本身**及其子域名**（`example.com` 覆盖 `docs.example.com`；`docs.example.com` 不覆盖 `example.com` 或 `api.example.com`）。`www.` 是普通子域名，列出不带该子域前缀的域名即可覆盖两者。
- 以下各项会被拒绝：任何形式的 IP 地址；单独使用的顶级域名或注册局后缀（`com`、`co.uk`）；单标签名称（`intranet`）；`localhost` 以及以 `.localhost`、`.local`、`.internal`、`.localdomain`、`.invalid` 结尾的主机名；含非 ASCII 字符的名称（请使用 `xn--` Punycode）。
- `web_fetch` 中的域名不能带路径。`web_search` 中的域名可以带路径后缀（`example.com/blog`，不得包含空格、`?`、`#` 或 `$ , | ^ !`），但提供方会将其作为 URL 模式进行匹配，因此建议使用纯主机名。
- 同一阶段还可能因提供方而异，拒绝以下各项：Anthropic 的爬虫无法访问的域名、不受支持的 `user_location.country`（消息以 `not a country the search provider supports` 结尾），以及无效的 IANA `timezone`。

会话首次初始化工具时会重新检查配置。如果先前接受的设置已失效，会话会发出 `session.error`，随后进入 `idle`，且不会重试。请更新会话的工具配置以修正问题（`shared/managed-agents-core.md` -> Updating the agent configuration mid-session），同时更新 agent，让新会话也使用修正后的配置，然后发送新的 `user.message`。

**多 agent 配置的分层应用**（参见 `shared/managed-agents-multiagent.md`）：通往某个线程的调用链上，所有列表都同时生效。名册中的 agent 受自身列表、调用链上每个调用方 agent 的列表以及协调器的*当前*列表约束。允许列表取交集，阻止列表取并集，因此名册中的 agent 只能缩小访问范围，无法扩大范围。如果允许列表没有交集，工具仍然可用，但每次调用都会以 `url_not_allowed` 失败（工具描述会告知模型这一点）。请确保名册中各 agent 的允许列表都在协调器的允许范围内。`max_content_tokens` 和 `user_location` **不会**合并，取值优先顺序为自身 -> 调用方 -> 协调器。`{"type": "self"}` 条目以协调器的配置为准。结果评分器（`shared/managed-agents-outcomes.md`）运行时不使用网页工具。更新空闲会话的工具配置后，协调器更新后的列表从其下一轮开始对所有线程生效。名册中各 agent 自身的列表沿用创建会话时的定义。

**与 Messages API 的 `web_search_20260209` / `web_fetch_20260209` 工具相比：** 使用相同的 `allowed_domains` / `blocked_domains` 术语，但列表上限为 64 项，`web_fetch` 中的域名不能带路径，也没有 `max_uses`、`citations` 或 `cache_control`。从 Messages API 迁移时，这些设置从每次请求时配置改为在 agent 上配置一次。

<a id="custom-tools-client-side"></a>

### 自定义工具（客户端）

自定义工具由**你的应用程序**执行，而非由 Anthropic 执行。流程如下：

1. agent 决定使用工具 -> 会话发出一个包含输入的 `agent.custom_tool_use` 事件
2. 会话进入 `idle`，等待你响应
3. 你的应用程序执行工具
4. 你发回一个包含输出的 `user.custom_tool_result` 事件
5. 会话恢复至 `running`

由于工具由你执行，因此无需权限策略。自定义工具的名称不能以 `mcp__` 或 `ant__` 开头，也不能与内置 agent 工具同名（400）。如果 agent 已保存一个 `ant__` 工具，则只接受发送 `tools` 且其中不包含该工具的更新。会使用此类工具运行的新会话将被拒绝（400）。

```json
{
  "tools": [
    {
      "type": "custom",
      "name": "get_weather",
      "description": "Fetch current weather for a city.",
      "input_schema": {
        "type": "object",
        "properties": {
          "city": { "type": "string", "description": "City name" }
        },
        "required": ["city"]
      }
    }
  ]
}
```

<a id="mcp-servers"></a>

### MCP 服务器

MCP（Model Context Protocol）服务器提供标准化的第三方能力（例如 Asana、GitHub、Linear）。**配置分散在 agent 和 vault 两处：**

1. **创建 agent** 时声明要连接哪些服务器（`type`、`name`、`url`——不含认证）。agent 的 `mcp_servers` 数组没有 auth 字段。
2. **Vault** 负责存储 OAuth 凭据。创建会话时通过 `vault_ids` 挂载。

这样可让密钥不出现在可复用的 agent 定义中。每个 vault 凭据绑定到一个 MCP 服务器 URL；Anthropic 按 URL 将凭据与服务器匹配。

**Agent 侧——声明服务器（不含认证）：**

| 字段 | 是否必填 | 说明 |
|---|---|---|
| `type` | 是 | `"url"` |
| `name` | 是 | 唯一名称——由 `mcp_toolset.mcp_server_name` 引用 |
| `url` | 是 | MCP 服务器的端点 URL（Streamable HTTP 传输） |

```json
{
  "mcp_servers": [
    { "type": "url", "name": "linear", "url": "https://mcp.linear.app/mcp" }
  ],
  "tools": [
    { "type": "mcp_toolset", "mcp_server_name": "linear" }
  ]
}
```

**会话侧——挂载 vault：**

```json
{
  "agent": "agent_abc123",
  "environment_id": "env_abc123",
  "vault_ids": ["vlt_abc123"]
}
```

> 提示：**按工具启用：** `mcp_toolset` 接受 `default_config: {enabled: false}` + `configs: [{name, enabled: true}]`，实现允许列表模式。MCP 的 `configs` 条目**只能**包含 `name`（服务器所报告的原始工具名）、`enabled` 和 `permission_policy`——没有 `type` 字段，也不支持 `web_search` / `web_fetch` 在 agent 工具集中接受的任何 web 设置。

> 提示：**在运行中的会话上更改工具/MCP 服务器：** 当会话处于 `idle` 时，`sessions.update()` 可以替换 `agent.tools` 和 `agent.mcp_servers`——这是会话级覆盖，不会改动 agent 对象。`vault_ids` 仅在创建时可设置。参见 `shared/managed-agents-core.md` -> Updating the agent configuration mid-session。

**大型工具输出。** 如果工具返回超过 **100,000 个字符（约 25,000 个 token）**，输出会自动转存到沙箱中的文件——agent 会收到截断的预览和文件路径，并可 `read` 完整内容。无需任何配置。该阈值以*字符*而非 token 计，且同时适用于内置 agent 工具和 MCP 工具。

**无效的 vault 凭据不会阻止会话创建。** 如果某个 vault 凭据对所声明的 MCP 服务器无效，会话仍能成功创建；一个 `session.error` 事件会描述 MCP 认证失败，并在下一次 `session.status_idle` -> `session.status_running` 转换时重试认证。

> 警告：**MCP 认证 token != REST API token。** 托管的 MCP 服务器（`mcp.notion.com`、`mcp.linear.app` 等）通常需要 **OAuth bearer token**，而不是该服务原生的 API key。Notion 的 `ntn_` 集成 token 可对 Notion 的 REST API 进行认证，但**不能**作为 Notion MCP 服务器的 vault 凭据使用。它们属于不同的认证体系。

<a id="vaults---the-credential-store"></a>

### Vaults——凭据存储

**Vault** 存储由 Anthropic 代你管理的凭据。凭据分为两类：

- **MCP 凭据**（`mcp_oauth`、`static_bearer`）——以 `mcp_server_url` 为键。当 agent 连接到该 URL 上的服务器时，token 会自动注入。**匹配经过规范化处理，而非逐字节精确匹配：** scheme 和 host 会转为小写，默认端口和末尾斜杠会被去除，因此 host 的大小写、显式写出的默认端口或末尾斜杠都不会导致匹配失败。路径不同、子域不同或使用*非默认*端口则会导致匹配失败。如果没有任何匹配，连接将以未认证方式尝试。`mcp_oauth` token 通过标准 OAuth 2.0 `refresh_token` 授权自动刷新。这是认证 MCP 服务器的唯一方式。
- **环境变量**（`environment_variable`）——以 `secret_name`（环境变量名）为键。沙箱中只能看到**不透明占位符**；真正的密钥会在**出站时**替换进对外请求。凡是通过环境变量认证的服务都可使用这种方式：CLI、SDK，或从 `bash` 工具直接发起 `curl` 调用，前提是客户端在请求中原样发送该密钥（参见下文注意事项）。

你提供的密钥字段（`token`、`access_token`、`refresh_token`、`client_secret`、`secret_value`）为只写——绝不会在 API 响应中返回。

<a id="credentials-and-the-sandbox"></a>

#### 凭据与沙箱

Vault 存储凭据，而这些凭据**绝不会被放入沙箱**。这是一条有意的安全边界——沙箱中运行的代码（包括 agent 编写的任何内容）即使在提示词注入的情况下也无法读取 vault 中的凭据，除非某个服务把它回传（例如回显请求头的端点：响应会未经脱敏地到达沙箱，因此只应允许你信任的主机）。凭据是由 Anthropic 侧的代理在请求离开沙箱**之后**注入的：

- **MCP 工具调用**会经由 Anthropic 侧代理路由，该代理从 vault 中获取凭据并将其添加到对外请求中。
- **对已附加 GitHub 仓库的 Git 操作**（`git pull`、`git push`、GitHub REST 调用）会经由 git 代理路由，该代理以同样的方式注入 `github_repository` 资源的 `authorization_token`。
- **环境变量凭据**在沙箱中表现为不透明占位符；真实值会在出站时替换占位符，且仅作用于发往该凭据所允许主机的请求。替换只覆盖请求的**头和正文**——嵌入在 **URL 路径**中的密钥永远不会被替换，因此路径中携带密钥的端点（例如 Slack incoming-webhook URL）无法放入 vault；请改用基于头的认证（对 Slack 而言：通过 `chat.postMessage` 在 `Authorization` 中放置 bot token）。

**当 vault 凭据不适用时**（例如自托管沙箱——目前尚不支持 `environment_variable`），**注册一个自定义工具：** agent 发出 `agent.custom_tool_use`，由你的编排器（它已持有该凭据）执行调用，并通过同一条已认证的事件流返回 `user.custom_tool_result`。无需暴露任何公开端点；沙箱始终看不到密钥。参见 `shared/managed-agents-client-patterns.md` -> Pattern 9。

**不要将 API key 放入系统提示词或用户消息作为变通方案**——它们会持久保留在会话的事件历史中。

> 内部曾称为 TAT（Tool/Tenant Access Tokens）。

**Flow:**

1. 创建 vault（`client.beta.vaults.create(...)`）——按租户/用户各一个，或共用一个，取决于你的模型
2. 向其添加凭据（`client.beta.vaults.credentials.create(...)`）——MCP 凭据以 MCP 服务器 URL 为键；环境变量凭据以 `secret_name` 为键
3. 创建会话时通过 `vault_ids: ["vlt_..."]` 引用该 vault
4. Anthropic 会在 OAuth token 过期前自动刷新，并在运行时替换密钥

**MCP OAuth 凭据结构**：

```json
{
  "display_name": "Notion (workspace-foo)",
  "auth": {
    "type": "mcp_oauth",
    "mcp_server_url": "https://mcp.notion.com/mcp",
    "access_token": "<current access token>",
    "expires_at": "2026-04-02T14:00:00Z",
    "refresh": {
      "refresh_token": "<refresh token>",
      "client_id": "<your OAuth client_id>",
      "token_endpoint": "https://api.notion.com/v1/oauth/token",
      "token_endpoint_auth": { "type": "none" }
    }
  }
}
```

`refresh` 块用于启用自动刷新——Anthropic 会向 `token_endpoint` 提交 `refresh_token` 授权。`token_endpoint_auth` 是一个判别式联合类型：

| `type` | 结构 | 适用场景 |
|---|---|---|
| `"none"` | `{type: "none"}` | 公共 OAuth 客户端（无密钥） |
| `"client_secret_basic"` | `{type: "client_secret_basic", client_secret: "..."}` | 机密客户端，密钥通过 HTTP Basic 认证传递 |
| `"client_secret_post"` | `{type: "client_secret_post", client_secret: "..."}` | 机密客户端，密钥放在请求正文中 |

如果你只有不具备刷新能力的 access token，则完全省略 `refresh`——它能一直工作到过期，之后 agent 便会失去访问权限。

> 提示：**获取 OAuth token。** 如何获取初始的 access token 和 refresh token 取决于 MCP 服务器——请查阅其文档。拿到之后，按上面的结构存入 vault 凭据；此后 Anthropic 会通过 `refresh.token_endpoint` 自动刷新。

**环境变量凭据结构**：

```json
{
  "display_name": "Notion API key for sandbox",
  "auth": {
    "type": "environment_variable",
    "secret_name": "NOTION_API_KEY",
    "secret_value": "ntn_your-secret-here",
    "networking": {
      "type": "limited",
      "allowed_hosts": ["api.notion.com"]
    },
    "injection_location": { "header": true, "body": false }
  }
}
```

`networking.allowed_hosts` 控制向哪些主机发出的请求可以进行密钥替换。如果无法提前列出域名，可以使用 `{"type": "limited", "allowed_hosts": [...]}` 或 `{"type": "unrestricted"}`。强烈建议限制主机范围，以确保密钥绝不会被发送到未经授权的主机。

**`injection_location`**（可选，与 `networking` 同级）控制在出站请求的**哪些位置**用密钥替换占位符，具体为 `{header: bool, body: bool}`。两者彼此独立。`allowed_hosts` 限定进行密钥替换的请求可以发往*哪些主机*，`injection_location` 则对所有这些主机统一限定可以在*请求的哪些部分*进行密钥替换。大多数服务从请求头读取 API 密钥，因此 `{"header": true}` 的范围更窄。请求体通常由 agent 正在处理的内容组装而成，因此在请求体中替换会扩大密钥的暴露面。禁用位置上的占位符**既不会被替换，也不会被移除**，而是以原始的不透明字符串形式在该位置发送给第三方。

| 操作 | `injection_location` 的行为 |
|---|---|
| 创建凭证 | 完全省略该字段 → 两个位置均启用。提供该对象 → 其中省略的任何字段均默认为 `false`（`{"header": true}` 会创建仅在请求头中进行替换的凭证）。 |
| 更新凭证 | 字段会**逐一合并**。`{"body": false}` 会禁用请求体中的替换，并保留 `header` 的现有值。对于正在运行的会话，更新会在该会话的下一次操作时生效。 |

凭证必须至少启用一个位置。如果创建或更新操作会禁用两个位置，或者显式将该对象或其中任一字段设为 `null`，API 都会返回 400。需要时应省略相应对象或字段。响应始终返回两个字段及其最终值。

> 警告：**在 Console 中创建的凭证默认仅在请求头中进行替换**，而通过 API 创建时，省略该字段会启用两个位置。如果客户端在请求体中发送密钥（例如，API 从表单字段或 JSON 字段中读取密钥），占位符会原样发送，服务会拒绝该请求并返回自身的身份验证错误。请在 Console 表单中勾选请求体注入选项，或使用 `{"injection_location": {"body": true}}` 对凭证执行 `POST` 操作。

> 警告：**两个网络层都必须满足要求。** 凭证上的 `networking.allowed_hosts` 控制哪些请求*使用密钥*，不控制哪些请求*获准发出*。agent 还必须能够在**环境层**访问该域名（通过 `unrestricted`，或在环境的 `allowed_hosts` 中列出该主机，参见 `shared/managed-agents-environments.md`）。只要任一层未涵盖该域名，需要进行密钥替换的请求就会失败。

> 警告：**客户端注意事项。** 替换发生在出站时，而非在沙箱内。因此，在发起网络请求前就地验证凭证*格式*的客户端（例如检查密钥是否以 `sk-` 开头的 CLI）看到的会是不透明的占位符，因而可能在启动时失败。如果客户端在发起任何网络调用之前就拒绝该凭证，原因就在这里。同理，使用密钥计算请求签名的客户端（例如使用 AWS SigV4 的客户端）会用占位符签名，导致服务拒绝请求。替换也仅适用于出站流量，因此，如果客户端用密钥换取会话令牌（例如通过 OAuth 客户端凭证授权），它会在沙箱内收到未经遮盖的令牌。请自行完成此类交换，并将获得的令牌存入凭证库。

> 提示：**将密钥权限限制在最低所需范围内。** agent 可以执行密钥所允许的任何操作。如果密钥权限超出任务所需，agent 的行为一旦偏离预期，影响范围就会扩大。

**自托管沙箱不支持此功能**。`environment_variable` 凭证需要使用由 Anthropic 管理的出站网络。参见 `shared/managed-agents-self-hosted-sandboxes.md`。

**约束（适用于所有凭证类型）：**

- **每个凭证库中的键必须唯一。** 在同一凭证库的有效凭证中，`mcp_server_url`（MCP 凭证）和 `secret_name`（环境变量凭证）必须各自唯一。出现重复时会返回 409。
- **键不可更改。** 可以更新密钥值、`display_name`，以及环境变量凭证的 `injection_location`。要更改 `mcp_server_url`、`secret_name`、`token_endpoint` 或 `client_id`，请归档原凭证并创建新凭证。归档会清除密钥，并释放该键供替代凭证使用。
- **每个凭证库最多可存放 20 个凭证。**
- 凭证按提供的内容原样存储，**直到会话运行时才验证**。无效凭证会在会话期间触发身份验证错误或下游错误。系统会报告该错误，但会话仍可继续。

**作用域**为工作区。在 API 工作区中拥有开发者或更高角色的任何人都可以创建、读取和附加凭证库。读取仅限元数据，密钥为只写。`vault_ids` 可以在**创建**会话时设置，但不能通过会话更新设置（SDK 的文档字符串写道：“尚不支持。设置此字段的请求会被拒绝。”）。

---

<a id="skills"></a>

## Skills

Skills 是基于文件系统的可复用资源，可为 agent 提供特定领域的专业知识。它们通过工作流程、上下文和最佳实践，让通用 agent 具备处理专业任务的能力。提示词是在对话层面为一次性任务提供的指令，而 Skills 按需加载，无需在多次对话中反复提供相同的指导。

agent 可以通过两种方式获取 Skills：通过 agent 的 `skills` 数组**附加**，或从会话所挂载的 **GitHub 仓库加载**（参见下文“来自 GitHub 仓库的 Skills”一节）。当 Skills 与当前任务相关时，agent 会自动使用它们：

| 类型 | 说明 |
|---|---|
| **Anthropic 预置 Skills** | 用于常见的文档任务（PowerPoint、Excel、Word、PDF）。按名称引用（例如 `xlsx`）。 |
| **自定义 Skills** | 你通过 Skills API 在组织中创建的 Skills。使用 `skill_id` 和可选的 `version` 引用。 |

**每个会话最多可使用 500 个 Skills，同一 Skill 在该会话的所有 agent 中只计一次。** 创建 agent 时使用 `managed-agents-2026-04-01`。用于管理自定义 Skill 定义的独立 Skills API 已结束 beta 阶段，无需传入 beta 请求头。

<a id="enabling-skills-on-a-session"></a>

### 在会话中启用 Skills

通过 `agents.create()` 将 Skills 附加到 **agent** 定义中：

```ts
const agent = await client.beta.agents.create(
  {
    name: "Financial Agent",
    model: "claude-opus-5-5",
    system: "You are a financial analysis agent.",
    skills: [
      { type: "anthropic", skill_id: "xlsx" },
      { type: "custom", skill_id: "skill_abc123", version: "latest" },
    ],
  }
);
```

Python:

```python
agent = client.beta.agents.create(
    name="Financial Agent",
    model="claude-opus-5-5",
    system="You are a financial analysis agent.",
    skills=[
        {"type": "anthropic", "skill_id": "xlsx"},
        {"type": "custom", "skill_id": "skill_abc123", "version": "latest"},
    ]
)
```

**Skill 引用字段：**

| 字段 | Anthropic Skill | 自定义 Skill |
|---|---|---|
| `type` | `"anthropic"` | `"custom"` |
| `skill_id` | Skill 名称（例如 `"xlsx"`、`"docx"`、`"pptx"`、`"pdf"`） | Skills API 提供的 Skill ID（例如 `"skill_abc123"`） |
| `version` | `"latest"` 或具体版本号 | `"latest"` 或具体版本号 |

`version` 在**两种** Skill 中均为可选字段，默认值为 `"latest"`，并非自定义 Skill 专用。

<a id="skills-from-a-github-repository"></a>

### 来自 GitHub 仓库的 Skills

Skills 也可以存放在代码库中。当会话通过 `github_repository` 资源挂载仓库时（参见 `shared/managed-agents-environments.md` → GitHub Repositories），会话启动时会扫描仓库根目录下的 `.claude/skills` 目录。找到的每个 Skill 都可供 agent 使用。agent 可以看到每个已发现 Skill 的名称、描述和沙箱路径，并在任务与该 Skill 匹配时读取其 `SKILL.md` 以及随附的所有脚本和资源。

**agent 可以发现 `.claude/skills/<skill-name>/` 中的任何 Skill**，发现范围限于仓库根目录下的这一层。以下位置中的 Skill 无法被发现：单独存放的 `.claude/skills/SKILL.md`（没有 Skill 目录）、嵌套在更深层级的内容（`.claude/skills/tools/code-review/SKILL.md`）、位于 `.claude` 之外的 `skills/` 目录，或位于软件包子目录中的 `.claude/skills`（不过，agent 读取该子树中的文件时仍可能找到这些 Skill）。`SKILL.md` 的格式与上传的自定义 Skills 相同。

> 警告：**仓库技能就是 agent 指令——应将其视为你的信任边界的一部分。** 任何能够向已挂载仓库提交内容的人（合并的外部 PR、被入侵的依赖、某位贡献者）都可以添加或编辑 `.claude/skills/` 内容，而平台会在会话启动时加载它，且没有审核环节——此时 `bash` 和 `web_fetch` 这类会话工具会让注入的指令获得真实能力。只挂载你信任的仓库，并在挂载含外部贡献者的仓库前审计 `.claude/skills/`。

Rules:
- **仅限云端沙箱**——自托管沙箱不支持 `github_repository` 资源，因此无法加载仓库技能。
- **仅在会话启动时扫描一次**，依据当时检出的仓库状态（资源的 `checkout` 分支/提交，否则为默认分支）。会话进行期间推送的提交不会被获取——如需使用更新后的技能，请启动新会话。添加到*运行中*会话的仓库同样不会被扫描。
- **与附加技能共存。** 如果某个仓库技能与附加技能（或其他已挂载仓库中的技能）同名，两者都可用，并各自以其自身路径进行声明。

<a id="skills-api"></a>

### Skills API

| 操作 | 方法 | 路径 |
| --------------------- | -------- | ----------------------------------------------- |
| Create Skill | `POST` | `/v1/skills` |
| List Skills | `GET` | `/v1/skills` |
| Get Skill | `GET` | `/v1/skills/{id}` |
| Delete Skill | `DELETE` | `/v1/skills/{id}` |
| Create Version | `POST` | `/v1/skills/{id}/versions` |
| List Versions | `GET` | `/v1/skills/{id}/versions` |
| Get Version | `GET` | `/v1/skills/{id}/versions/{version}` |
| Delete Version | `DELETE` | `/v1/skills/{id}/versions/{version}` |

<!-- 本文件基于 Anthropic Skills 进行简体中文本地化。 -->
