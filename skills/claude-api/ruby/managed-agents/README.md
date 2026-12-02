<a id="managed-agents---ruby"></a>

# Managed Agents - Ruby

> **此处未列出的绑定**：本 README 介绍 Ruby 中最常见的 Managed Agents 工作流程。如果需要此处未展示的类、方法、命名空间、字段或行为，请从 `shared/live-sources.md` 获取 Ruby SDK 仓库**或相关文档页面**来确认，避免猜测。请勿根据 cURL 请求结构或其他语言的 SDK 推断 Ruby SDK 的用法。

> **Agent 会持久保存，创建一次后即可通过 ID 引用。** 保存 `client.beta.agents.create` 返回的 Agent ID，并将其传给后续每次 `client.beta.sessions.create` 调用。请勿在请求处理路径中调用 `agents.create`。**建议**：将 Agent 和环境定义为纳入版本控制的文件，并使用 `ant apply` 同步。参见 `shared/anthropic-cli.md`，其在线文档 URL 位于 `shared/live-sources.md`。CLI 负责控制平面（创建和更新），你的代码负责数据平面（使用已保存的 ID 创建会话）。下面的示例演示了必须以编程方式预配时如何在代码中创建 Agent。在生产环境中，应在初始化阶段执行创建调用，避免将其放进请求处理路径。

<a id="installation"></a>

## 安装

```bash
gem install anthropic
```

<a id="client-initialization"></a>

## 初始化客户端

```ruby
require "anthropic"

# 默认方式（使用 ANTHROPIC_API_KEY 环境变量）
client = Anthropic::Client.new

# 显式指定 API 密钥
client = Anthropic::Client.new(api_key: "your-api-key")
```

> 警告：**末尾的下划线**。Ruby SDK 使用带末尾下划线的 `system_:` 和 `send_(`，以免遮蔽 `Kernel#system` 和 `Kernel#send`。在所有 Managed Agents 代码中均应使用这两种形式。

---

<a id="create-an-environment"></a>

## 创建环境

```ruby
environment = client.beta.environments.create(
  name: "my-dev-env",
  config: {
    type: "cloud",
    networking: {type: "limited", allow_package_managers: true, allow_mcp_servers: true}
  }
)
puts "Environment ID: #{environment.id}" # env_...
```

---

<a id="create-an-agent-required-first-step"></a>

## 创建 Agent（必需的第一步）

> 警告：**会话需要一个已存在的 Agent。** `model`/`system_`/`tools` 在 Agent 对象上设置。可以使用 `agent` 的 `agent_with_overrides` 形式覆盖这些设置，覆盖仅对当前会话生效（参见 `shared/managed-agents-core.md` 中的「覆盖会话的 Agent 配置」一节）。始终从 `client.beta.agents.create()` 开始。会话接受 `agent: agent.id` 或带类型的 Hash 形式 `agent: {type: "agent", id: agent.id, version: agent.version}`。

<a id="minimal"></a>

### 最简示例

本页示例关闭了两个 Web 工具。仅当任务描述明确需要使用 Web 时，才将 `web_fetch` / `web_search` 上的 `enabled` 设为 true（对于通用或开放式任务，保持关闭，并告知用户如何启用）。参见 `shared/managed-agents-tools.md` 中的「Agent 工具集」一节。这些示例还设置了 `auto` 权限策略。采用该策略时，调用可能会暂停以等待你的批准，由「流式接收事件」一节中的事件循环作出响应。无人监看运行时，回复 `deny`。切勿对每个暂停的调用都回复 `allow`。

```ruby
# 1. 创建 Agent（可复用，且有版本记录）
agent = client.beta.agents.create(
  name: "Coding Assistant",
  model: :"claude-opus-5-5",
  system_: "You are a helpful coding assistant.",
  tools: [
    {
      type: "agent_toolset_20260401",
      default_config: {permission_policy: {type: "auto"}},
      configs: [
        {name: "web_fetch", enabled: false},
        {name: "web_search", enabled: false}
      ]
    }
  ]
)

# 2. 启动会话
session = client.beta.sessions.create(
  agent: {type: "agent", id: agent.id, version: agent.version},
  environment_id: environment.id,
  title: "Quickstart session"
)
puts "Session ID: #{session.id}"
puts "Trace: https://platform.claude.com/workspaces/default/sessions/#{session.id}"  # 如果 API 密钥不属于 Default 工作区，请将 'default' 替换为你的工作区 ID
```

<a id="updating-an-agent"></a>

### 更新 Agent

如果更新改变了 Agent，就会创建新版本。每个版本的 Agent 对象均不可变。

```ruby
updated_agent = client.beta.agents.update(
  agent.id,
  version: agent.version,
  system_: "You are a helpful coding agent. Always write tests."
)
puts "New version: #{updated_agent.version}"

# 列出所有版本
client.beta.agents.versions.list(agent.id).auto_paging_each do |version|
  puts "Version #{version.version}: #{version.updated_at.iso8601}"
end

# 归档 Agent
archived = client.beta.agents.archive(agent.id)
puts "Archived at: #{archived.archived_at.iso8601}"
```

---

<a id="send-a-user-message"></a>

## 发送用户消息

```ruby
client.beta.sessions.events.send_(
  session.id,
  events: [{
    type: "user.message",
    content: [{type: "text", text: "Review the auth module"}]
  }]
)
```

> 提示：**先打开流**。在发送消息*之前*或同时打开流。流只会传递打开后发生的事件。如果先发送消息再打开流，早期事件会先被缓冲，然后作为一批到达。参见[引导模式](../../shared/managed-agents-events.md#steering-patterns)。

---

<a id="stream-events-sse"></a>

## 流式接收事件（SSE）

```ruby
# 先打开流，再发送用户消息
stream = client.beta.sessions.events.stream_events(session.id)

client.beta.sessions.events.send_(
  session.id,
  events: [{
    type: "user.message",
    content: [{type: "text", text: "Summarize the repo README"}]
  }]
)

stream.each do |event|
  case event.type
  in :"agent.message"
    event.content.each { |block| print block.text }
  in :"agent.tool_use" | :"agent.mcp_tool_use"
    puts "\n[Using tool: #{event.name}]"
    if event.evaluated_permission == :ask
      # 已暂停，等待你作出决定（always_ask，或 auto 未能作出判断）
      client.beta.sessions.events.send_(
        session.id,
        events: [{
          type: "user.tool_confirmation",
          tool_use_id: event.id,
          # 由你实现 approve 逻辑：征询人工意见或应用你自己的规则。无人值守时回复 deny
          result: approve(event) ? "allow" : "deny"
        }]
      )
    end
  in :"session.status_idle"
    break unless event.stop_reason.type == :requires_action # waiting on you, keep streaming
  in :"session.error"
    puts "\n[Error: #{event.error&.message || "unknown"}]"
    break
  else
    # 忽略其他事件类型
  end
end
```

> 注意：事件的 `.type` 是 Symbol（应使用 `:"agent.message"` 进行比较，避免使用 `"agent.message"`）。

<a id="reconnecting-and-tailing"></a>

### 重新连接和持续接收事件

在会话进行期间重新连接时，先列出历史事件以便去重，再持续接收实时事件。按照上面的事件循环处理暂停的调用，包括历史记录中出现 `ask` 且后续没有对应 `user.tool_confirmation` 的情况。

```ruby
require "set"

stream = client.beta.sessions.events.stream_events(session.id)

# 流已打开，正在缓冲事件。先列出历史事件，再持续接收实时事件。
seen_event_ids = Set.new
client.beta.sessions.events.list(session.id).auto_paging_each { |past| seen_event_ids << past.id }

# 持续接收实时事件，跳过已处理过的事件
stream.each do |event|
  next if seen_event_ids.include?(event.id)
  seen_event_ids << event.id
  case event.type
  in :"agent.message"
    event.content.each { |block| print block.text }
  in :"session.status_idle"
    # requires_action：按「流式接收事件」一节的方式响应暂停的调用，然后继续接收事件流
    break unless event.stop_reason.type == :requires_action
  else
    # 忽略其他事件类型
  end
end
```

---

<a id="provide-custom-tool-result"></a>

## 提供自定义工具结果

> 注意：本 Agent Skill 和应用源码示例目前均未记录 `user.custom_tool_result` 的 Ruby Managed Agents 绑定。传输格式参见 `shared/managed-agents-events.md`，对应参数参见 `anthropic` Ruby gem 仓库。

---

<a id="poll-events"></a>

## 轮询事件

```ruby
client.beta.sessions.events.list(session.id).auto_paging_each do |event|
  puts "#{event.type}: #{event.id}"
end
```

---

<a id="upload-a-file"></a>

## 上传文件

```ruby
require "pathname"

file = client.beta.files.upload(file: Pathname("data.csv"))
puts "File ID: #{file.id}"

# 挂载到会话中
session = client.beta.sessions.create(
  agent: agent.id,
  environment_id: environment.id,
  resources: [
    {
      type: "file",
      file_id: file.id,
      mount_path: "/data.csv"
    }
  ]
)
```

<a id="add-and-manage-resources-on-an-existing-session"></a>

### 在现有会话中添加和管理资源

```ruby
# 向已打开的会话附加另一个文件
resource = client.beta.sessions.resources.add(
  session.id,
  type: "file",
  file_id: file.id
)
puts resource.id # "sesrsc_01ABC..."

# 列出会话中的资源
listed = client.beta.sessions.resources.list(session.id)
listed.data.each { |entry| puts "#{entry.id} #{entry.type}" }

# 解除资源关联
client.beta.sessions.resources.delete(resource.id, session_id: session.id)
```

---

<a id="list-and-download-session-files"></a>

## 列出并下载会话文件

```ruby
files = client.beta.files.list(scope_id: "sesn_abc123", betas: ["managed-agents-2026-04-01"])
content = client.beta.files.download(files.data[0].id)
File.binwrite("output.txt", content.read)
```

---

<a id="session-management"></a>

## 会话管理

```ruby
# 列出环境
environments = client.beta.environments.list

# 获取指定环境
env = client.beta.environments.retrieve(environment.id)

# 归档环境（环境变为只读，现有会话继续运行）
client.beta.environments.archive(environment.id)

# 删除环境（仅在没有会话引用该环境时才可删除）
client.beta.environments.delete(environment.id)

# 删除会话
client.beta.sessions.delete(session.id)
```

---

<a id="mcp-server-integration"></a>

## 集成 MCP 服务器

```ruby
# Agent 声明 MCP 服务器（此处无需配置身份验证，身份验证信息存放在 Vault 中）
agent = client.beta.agents.create(
  name: "GitHub Assistant",
  model: :"claude-opus-5-5",
  mcp_servers: [
    {
      type: "url",
      name: "github",
      url: "https://api.githubcopilot.com/mcp/"
    }
  ],
  tools: [
    {
      type: "agent_toolset_20260401",
      default_config: {permission_policy: {type: "auto"}},
      configs: [
        {name: "web_fetch", enabled: false},
        {name: "web_search", enabled: false}
      ]
    },
    {type: "mcp_toolset", mcp_server_name: "github"}
  ]
)

# 为会话附加一个或多个 Vault，其中存有这些 MCP 服务器 URL 对应的凭据
session = client.beta.sessions.create(
  agent: {type: "agent", id: agent.id, version: agent.version},
  environment_id: environment.id,
  vault_ids: [vault.id]
)
```

有关创建 Vault 和添加凭据的方法，请参见 `shared/managed-agents-tools.md` 中的「Vault」一节。

---

<a id="vaults"></a>

## Vault

```ruby
# 创建 Vault
vault = client.beta.vaults.create(
  display_name: "Alice",
  metadata: {external_user_id: "usr_abc123"}
)
puts vault.id # "vlt_01ABC..."

# 添加 OAuth 凭据
credential = client.beta.vaults.credentials.create(
  vault.id,
  display_name: "Alice's Slack",
  auth: {
    type: "mcp_oauth",
    mcp_server_url: "https://mcp.slack.com/mcp",
    access_token: "xoxp-...",
    expires_at: "2026-04-15T00:00:00Z",
    refresh: {
      token_endpoint: "https://slack.com/api/oauth.v2.access",
      client_id: "1234567890.0987654321",
      scope: "channels:read chat:write",
      refresh_token: "xoxe-1-...",
      token_endpoint_auth: {
        type: "client_secret_post",
        client_secret: "abc123..."
      }
    }
  }
)

# 轮换凭据（例如在刷新令牌之后）
client.beta.vaults.credentials.update(
  credential.id,
  vault_id: vault.id,
  auth: {
    type: "mcp_oauth",
    access_token: "xoxp-new-...",
    expires_at: "2026-05-15T00:00:00Z",
    refresh: {refresh_token: "xoxe-1-new-..."}
  }
)

# 归档 Vault
client.beta.vaults.archive(vault.id)
```

---

<a id="github-repository-integration"></a>

## 集成 GitHub 仓库

将 GitHub 仓库作为会话资源挂载（GitHub MCP 凭据存放在 Vault 中）：

```ruby
session = client.beta.sessions.create(
  agent: agent.id,
  environment_id: environment.id,
  vault_ids: [vault.id],
  resources: [
    {
      type: "github_repository",
      url: "https://github.com/org/repo",
      mount_path: "/workspace/repo",
      authorization_token: "ghp_your_github_token"
    }
  ]
)
```

在同一个会话中挂载多个仓库：

```ruby
resources = [
  {
    type: "github_repository",
    url: "https://github.com/org/frontend",
    mount_path: "/workspace/frontend",
    authorization_token: "ghp_your_github_token"
  },
  {
    type: "github_repository",
    url: "https://github.com/org/backend",
    mount_path: "/workspace/backend",
    authorization_token: "ghp_your_github_token"
  }
]
```

轮换仓库的授权令牌：

```ruby
listed = client.beta.sessions.resources.list(session.id)
repo_resource_id = listed.data.first.id

client.beta.sessions.resources.update(
  repo_resource_id,
  session_id: session.id,
  authorization_token: "ghp_your_new_github_token"
)
```

<!-- 本文件基于 Anthropic Skills 进行简体中文本地化。 -->
