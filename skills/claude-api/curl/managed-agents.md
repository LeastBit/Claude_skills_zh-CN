<a id="managed-agents---curl--raw-http"></a>

# Managed Agents - cURL / Raw HTTP

当用户需要原始 HTTP 请求，或在不使用 SDK 的情况下工作时，使用这些示例。

<a id="setup"></a>

## 设置

```bash
export ANTHROPIC_API_KEY="your-api-key"

# 常用请求头
HEADERS=(
  -H "Content-Type: application/json"
  -H "x-api-key: $ANTHROPIC_API_KEY"
  -H "anthropic-version: 2026-10-21"
  -H "anthropic-beta: managed-agents-2026-04-01"
)
```

---

<a id="create-an-environment"></a>

## 创建环境

```bash
curl -X POST https://api.anthropic.com/v1/environments \
  "${HEADERS[@]}" \
  -d '{
    "name": "my-dev-env",
    "config": {
      "type": "cloud",
      "networking": { "type": "limited", "allow_package_managers": true, "allow_mcp_servers": true }
    }
  }'
```

<a id="allowing-specific-hosts"></a>

### 允许特定主机

```bash
curl -X POST https://api.anthropic.com/v1/environments \
  "${HEADERS[@]}" \
  -d '{
    "name": "restricted-env",
    "config": {
      "type": "cloud",
      "networking": {
        "type": "limited",
        "allow_package_managers": true,
        "allow_mcp_servers": true,
        "allowed_hosts": ["api.example.com"]
      }
    }
  }'
```

---

<a id="create-an-agent-required-first-step"></a>

## 创建 agent（必需的第一步）

> 警告：**session 需要一个已经存在的 agent。** 在 `managed-agents-2026-04-01` 下，`model`/`system`/`tools` 是 `POST /v1/agents` 上的顶层字段；session 可以仅针对该 session 覆盖这些字段，使用的是 `agent` 的 `agent_with_overrides` 形式（`shared/managed-agents-core.md` § Override agent configuration for a session）。务必先创建 agent —— session 接受的是 `"agent": "agent_abc123"` 或 `"agent": {"type": "agent", "id": "agent_abc123", "version": 1}`。

<a id="minimal"></a>

### 最小示例

本页的示例会将两个 web 工具都关闭。只有当所述任务确实需要 web 时，才在 `web_fetch` / `web_search` 上将 `enabled` 设为 true（通用型或开放式任务保持关闭；并告知用户如何开启）——参见 `shared/managed-agents-tools.md` § Agent Toolset。这些示例还设置了 `auto` 权限策略，在该策略下调用可能会暂停以等待你的批准——参见 Confirm a Paused Tool Call。无人值守运行过程时，回答 `deny`；绝不要对每个暂停的调用都回答 `allow`。

```bash
# 1. 创建 agent
curl -X POST https://api.anthropic.com/v1/agents \
  "${HEADERS[@]}" \
  -d '{
    "name": "Coding Assistant",
    "model": "claude-opus-5-5",
    "tools": [
      {
        "type": "agent_toolset_20260401",
        "default_config": { "permission_policy": { "type": "auto" } },
        "configs": [
          { "name": "web_fetch", "enabled": false },
          { "name": "web_search", "enabled": false }
        ]
      }
    ]
  }'
# -> { "id": "agent_abc123", ... }

# 2. 启动 session
curl -X POST https://api.anthropic.com/v1/sessions \
  "${HEADERS[@]}" \
  -d '{
    "agent": { "type": "agent", "id": "agent_abc123", "version": 1 },
    "environment_id": "env_abc123"
  }'
# -> { "id": "sesn_abc123", ... }
# Trace：https://platform.claude.com/workspaces/default/sessions/sesn_abc123（如果 API key 不在 Default workspace 中，请将 'default' 替换为你的 workspace ID）
```

<a id="with-system-prompt-custom-tools-and-github-repo"></a>

### 使用 system prompt、自定义工具和 GitHub 仓库

```bash
# 1. 创建 agent
curl -X POST https://api.anthropic.com/v1/agents \
  "${HEADERS[@]}" \
  -d '{
    "name": "Code Reviewer",
    "model": "claude-opus-5-5",
    "system": "You are a senior code reviewer. Be thorough and constructive.",
    "tools": [
      {
        "type": "agent_toolset_20260401",
        "default_config": { "permission_policy": { "type": "auto" } },
        "configs": [
          { "name": "web_fetch", "enabled": false },
          { "name": "web_search", "enabled": false }
        ]
      },
      {
        "type": "custom",
        "name": "run_linter",
        "description": "Run the project linter on a file",
        "input_schema": {
          "type": "object",
          "properties": {
            "file_path": { "type": "string", "description": "Path to lint" }
          },
          "required": ["file_path"]
        }
      }
    ]
  }'

# 2. 启动 session 并挂载该仓库
curl -X POST https://api.anthropic.com/v1/sessions \
  "${HEADERS[@]}" \
  -d '{
    "agent": { "type": "agent", "id": "agent_abc123", "version": 1 },
    "environment_id": "env_abc123",
    "title": "Code review session",
    "resources": [
      {
        "type": "github_repository",
        "url": "https://github.com/owner/repo",
        "mount_path": "/workspace/repo",
        "authorization_token": "ghp_...",
        "checkout": { "type": "branch", "name": "feature-branch" }
      }
    ]
  }'
```

<a id="with-a-session-budget"></a>

### 使用 session 预算

```bash
# 创建一个 session，设置 $25.00 的硬性支出上限（按标价计算；仅限 USD；仅创建时设置）。
# amount 以最小货币单位（美分）表示，为整数字符串："2500" = $25.00
curl -X POST https://api.anthropic.com/v1/sessions \
  "${HEADERS[@]}" \
  -d '{
    "agent": { "type": "agent", "id": "agent_abc123" },
    "environment_id": "env_abc123",
    "budget": {
      "type": "limit",
      "max_list_cost": { "amount": "2500", "currency": "USD" }
    }
  }'

# 更改上限——可调高或调低，但必须超过已消耗的标价成本。
# 更新被接受后，将恢复在 budget_reached 处暂停的工作
curl -X POST https://api.anthropic.com/v1/sessions/$SESSION_ID \
  "${HEADERS[@]}" \
  -d '{ "budget": { "type": "limit", "max_list_cost": { "amount": "4000", "currency": "USD" } } }'

# 完全移除上限——单向操作；已移除的预算永远无法再添加
curl -X POST https://api.anthropic.com/v1/sessions/$SESSION_ID \
  "${HEADERS[@]}" \
  -d '{ "budget": null }'
```

关于标价成本的构成、达到上限时的结算事件允许列表以及 multiagent 语义，参见 `shared/managed-agents-core.md` § Session budgets。

---

<a id="send-a-user-message"></a>

## 发送用户消息

```bash
curl -X POST https://api.anthropic.com/v1/sessions/$SESSION_ID/events \
  "${HEADERS[@]}" \
  -d '{
    "events": [
      {
        "type": "user.message",
        "content": [{ "type": "text", "text": "Review the auth module for security issues" }]
      }
    ]
  }'
```

---

<a id="stream-events-sse"></a>

## 流式事件（SSE）

```bash
curl -N https://api.anthropic.com/v1/sessions/$SESSION_ID/events/stream \
  "${HEADERS[@]}"
```

响应格式：

```
event: session.status_running
data: {"type":"session.status_running","id":"sevt_...","processed_at":"..."}

event: agent.message
data: {"type":"agent.message","id":"sevt_...","content":[{"type":"text","text":"I'll review..."}],"processed_at":"..."}

event: session.status_idle
data: {"type":"session.status_idle","id":"sevt_...","stop_reason":{"type":"end_turn"},"processed_at":"..."}
```

出现 `requires_action` 时，agent 尚未完成：session 正在等待你处理——参见下文的 Confirm a Paused Tool Call 和 Provide Custom Tool Result。

---

<a id="poll-events"></a>

## 轮询事件

```bash
# 获取所有事件
curl https://api.anthropic.com/v1/sessions/$SESSION_ID/events \
  "${HEADERS[@]}"

# 分页——获取下一页事件
curl "https://api.anthropic.com/v1/sessions/$SESSION_ID/events?page=page_abc123" \
  "${HEADERS[@]}"
```

---

<a id="provide-custom-tool-result"></a>

## 提供自定义工具结果

当 agent 调用自定义工具时，将结果发回：

```bash
curl -X POST https://api.anthropic.com/v1/sessions/$SESSION_ID/events \
  "${HEADERS[@]}" \
  -d '{
    "events": [
      {
        "type": "user.custom_tool_result",
        "custom_tool_use_id": "sevt_abc123",
        "content": [{ "type": "text", "text": "No linting errors found." }]
      }
    ]
  }'
```

---

<a id="confirm-a-paused-tool-call"></a>

## 确认暂停的工具调用

带有 `"evaluated_permission": "ask"` 的 `agent.tool_use` / `agent.mcp_tool_use` 事件（`always_ask`，或在无法判定时为 `auto`）会一直等待，直到你作出应答。将该事件的 `id` 作为 `tool_use_id` 发送，并带上 `result` `allow` 或 `deny`。询问相关人员，或应用你自己的规则；无人值守时选择拒绝：

```bash
curl -X POST https://api.anthropic.com/v1/sessions/$SESSION_ID/events \
  "${HEADERS[@]}" \
  -d '{
    "events": [
      {
        "type": "user.tool_confirmation",
        "tool_use_id": "sevt_abc123",
        "result": "deny"
      }
    ]
  }'
```

---

<a id="interrupt-a-running-session"></a>

## 中断正在运行的 session

```bash
curl -X POST https://api.anthropic.com/v1/sessions/$SESSION_ID/events \
  "${HEADERS[@]}" \
  -d '{
    "events": [
      {
        "type": "user.interrupt"
      }
    ]
  }'
```

---

<a id="get-session-details"></a>

## 获取 session 详情

```bash
curl https://api.anthropic.com/v1/sessions/$SESSION_ID \
  "${HEADERS[@]}"
```

---

<a id="list-sessions"></a>

## 列出 session

```bash
curl https://api.anthropic.com/v1/sessions \
  "${HEADERS[@]}"
```

---

<a id="delete-a-session"></a>

## 删除 session

```bash
curl -X DELETE https://api.anthropic.com/v1/sessions/$SESSION_ID \
  "${HEADERS[@]}"
```

---

<a id="upload-a-file"></a>

## 上传文件

```bash
curl -X POST https://api.anthropic.com/v1/files \
  -H "x-api-key: $ANTHROPIC_API_KEY" \
  -H "anthropic-version: 2026-10-21" \
  -F "file=@path/to/file.txt"
```

---

<a id="list-and-download-session-files"></a>

## 列出并下载 session 文件

列出 agent 在 session 期间写入 `/mnt/session/outputs/` 的文件，然后下载它们。

```bash
# 列出与某个 session 关联的文件
curl "https://api.anthropic.com/v1/files?scope_id=$SESSION_ID" \
  -H "x-api-key: $ANTHROPIC_API_KEY" \
  -H "anthropic-version: 2026-10-21" \
  -H "anthropic-beta: managed-agents-2026-04-01"

# 下载指定文件
curl "https://api.anthropic.com/v1/files/$FILE_ID/content" \
  -H "x-api-key: $ANTHROPIC_API_KEY" \
  -H "anthropic-version: 2026-10-21" \
  -o downloaded_file.txt
```

---

<a id="list-agents"></a>

## 列出 agent

```bash
curl https://api.anthropic.com/v1/agents \
  "${HEADERS[@]}"
```

---

<a id="mcp-server-integration"></a>

## MCP 服务器集成

```bash
# 1. Agent 声明 MCP 服务器（此处不涉及认证——认证放在 vault 中）
curl -X POST https://api.anthropic.com/v1/agents \
  "${HEADERS[@]}" \
  -d '{
    "name": "MCP Agent",
    "model": "claude-opus-5-5",
    "mcp_servers": [
      { "type": "url", "name": "my-tools", "url": "https://my-mcp-server.example.com/sse" }
    ],
    "tools": [
      {
        "type": "agent_toolset_20260401",
        "default_config": { "permission_policy": { "type": "auto" } },
        "configs": [
          { "name": "web_fetch", "enabled": false },
          { "name": "web_search", "enabled": false }
        ]
      },
      { "type": "mcp_toolset", "mcp_server_name": "my-tools" }
    ]
  }'

# 2. Session 挂载包含该 MCP 服务器 URL 凭据的 vault
curl -X POST https://api.anthropic.com/v1/sessions \
  "${HEADERS[@]}" \
  -d '{
    "agent": "agent_abc123",
    "environment_id": "env_abc123",
    "vault_ids": ["vlt_abc123"]
  }'
```

关于创建 vault 和添加凭据，参见 `shared/managed-agents-tools.md` §Vaults。

---

<a id="tool-configuration"></a>

## 工具配置

```bash
curl -X POST https://api.anthropic.com/v1/agents \
  "${HEADERS[@]}" \
  -d '{
    "name": "Restricted Agent",
    "model": "claude-opus-5-5",
    "tools": [
      {
        "type": "agent_toolset_20260401",
        "default_config": { "enabled": true, "permission_policy": { "type": "auto" } },
        "configs": [
          { "name": "bash", "enabled": false },
          { "name": "web_fetch", "enabled": false },
          { "name": "web_search", "enabled": false }
        ]
      }
    ]
  }'
```

<!-- 本文件基于 Anthropic Skills 进行简体中文本地化。 -->
