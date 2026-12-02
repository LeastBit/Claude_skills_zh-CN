<a id="managed-agents---python"></a>

# Managed Agents - Python

> **此处未展示的绑定：** 本 README 介绍 Python 中最常见的 Managed Agents 工作流程。如果需要此处未展示的类、方法、命名空间、字段或行为，请从 `shared/live-sources.md` 获取 Python SDK 仓库**或相关文档页面**，不要猜测。不要根据 cURL 请求的结构或其他语言的 SDK 进行推断。

> **Agent 会持久保存，只需创建一次，之后通过 ID 引用。** 保存 `agents.create` 返回的 Agent ID，并在后续每次调用 `sessions.create` 时传入该 ID。不要在请求处理路径中调用 `agents.create`。**建议：** 在纳入版本控制的文件中定义 Agent 和环境，并使用 `ant apply` 同步这些文件。参见 `shared/anthropic-cli.md`（其在线文档的 URL 位于 `shared/live-sources.md`）。CLI 负责控制平面（创建和更新），你的代码负责数据平面（使用已保存的 ID 创建会话）。以下示例演示必须以编程方式预配时如何在代码中创建资源。生产环境中，请在初始化阶段执行创建调用，避免将其放在请求处理路径中。

<a id="installation"></a>

## 安装

```bash
pip install anthropic
```

<a id="client-initialization"></a>

## 客户端初始化

```python
import anthropic

# 默认方式，从环境中查找凭据：
# ANTHROPIC_API_KEY、ANTHROPIC_AUTH_TOKEN 或 `ant auth login` 配置档案。
# 本地开发时优先采用此方式，避免硬编码密钥。
client = anthropic.Anthropic()

# 显式指定 API 密钥（仅在必须注入特定密钥时使用）
client = anthropic.Anthropic(api_key="your-api-key")
```

---

<a id="create-an-environment"></a>

## 创建环境

```python
environment = client.beta.environments.create(
    name="my-dev-env",
    config={
        "type": "cloud",
        "networking": {"type": "limited", "allow_package_managers": True, "allow_mcp_servers": True},
    },
)
print(environment.id)  # env_...
```

---

<a id="create-an-agent-required-first-step"></a>

## 创建 Agent（必需的第一步）

> 警告：**会话要求 Agent 已经存在。** `model`/`system`/`tools` 在 Agent 对象上设置。会话可使用 `agent` 的 `agent_with_overrides` 形式覆盖这些设置，覆盖仅对当前会话生效（参见 `shared/managed-agents-core.md` § 覆盖会话的 Agent 配置）。务必先使用 `agents.create()`，会话接受 `agent=agent.id` 或 `agent={"type": "agent", "id": agent.id, "version": agent.version}`。

<a id="minimal"></a>

### 最简示例

本页示例均关闭这两个 Web 工具。仅当任务描述表明需要使用 Web 时，才将 `web_fetch` / `web_search` 上的 `enabled` 设为 true（通用任务或开放式任务应保持关闭，并告知用户如何开启）。参见 `shared/managed-agents-tools.md` § Agent 工具集。示例还设置了 `auto` 权限策略。在此策略下，调用可以暂停并等待你批准，由“流式接收事件”一节中的事件循环作出响应。无人监看运行时，请回复 `deny`。切勿对每个暂停的调用都回复 `allow`。

```python
# 1. 创建 Agent（可复用，具有版本）
agent = client.beta.agents.create(
    name="Coding Assistant",
    model="claude-opus-5-5",
    tools=[
        {
            "type": "agent_toolset_20260401",
            "default_config": {"enabled": True, "permission_policy": {"type": "auto"}},
            "configs": [
                {"name": "web_fetch", "enabled": False},
                {"name": "web_search", "enabled": False},
            ],
        },
    ],
)

# 2. 启动会话
session = client.beta.sessions.create(
    agent={"type": "agent", "id": agent.id, "version": agent.version},
    environment_id=environment.id,
)
print(session.id, session.status)
print(f"Trace: https://platform.claude.com/workspaces/default/sessions/{session.id}")  # 如果 API 密钥不在 Default 工作区，请将 'default' 替换为你的工作区 ID
```

<a id="with-system-prompt-and-custom-tools"></a>

### 使用系统提示词和自定义工具

```python
import os

agent = client.beta.agents.create(
    name="Code Reviewer",
    model="claude-opus-5-5",
    system="You are a senior code reviewer.",
    tools=[
        {
            "type": "agent_toolset_20260401",
            "default_config": {"permission_policy": {"type": "auto"}},
            "configs": [
                {"name": "web_fetch", "enabled": False},
                {"name": "web_search", "enabled": False},
            ],
        },
        {
            "type": "custom",
            "name": "run_tests",
            "description": "Run the test suite",
            "input_schema": {
                "type": "object",
                "properties": {
                    "test_path": {"type": "string", "description": "Path to test file"}
                },
                "required": ["test_path"],
            },
        },
    ],
)

session = client.beta.sessions.create(
    agent={"type": "agent", "id": agent.id, "version": agent.version},
    environment_id=environment.id,
    title="Code review session",
    resources=[
        {
            "type": "github_repository",
            "url": "https://github.com/owner/repo",
            "mount_path": "/workspace/repo",
            "authorization_token": os.environ["GITHUB_TOKEN"],
            "checkout": {"type": "branch", "name": "main"},
        }
    ],
)
```

---

<a id="send-a-user-message"></a>

## 发送用户消息

```python
client.beta.sessions.events.send(
    session_id=session.id,
    events=[
        {
            "type": "user.message",
            "content": [{"type": "text", "text": "Review the auth module"}],
        }
    ],
)
```

> 提示：**优先开启流：** 在发送消息*之前*（或同时）开启流。流仅传递开启后发生的事件。如果先发送消息再开启流，早期事件会先被缓冲，再一次性成批送达。参见 [引导模式](../../shared/managed-agents-events.md#steering-patterns)。

---

<a id="define-an-outcome-default-kickoff-for-one-deliverable"></a>

## 定义 Outcome（单个交付物的默认启动方式）

如果会话的任务是产出一个可核验的交付物，例如制品、报告或 PR，请使用 `user.define_outcome` 启动，避免使用 `user.message`。评估框架会按照你的评分标准评估每次迭代，Agent 会持续修订，直到通过评估。两者只能选其一发送。事件参考和评分标准编写指南见 [Outcomes](../../shared/managed-agents-outcomes.md)。下面的任务会读取实时报价，因此其 Agent 需要将 `web_search` 和 `web_fetch` 设为 `enabled: true`。在上面创建的 `limited` 网络配置下，这些工具只能访问 `allowed_hosts` 中列出的主机。如果未列出任何主机，工具将不会返回任何页面或搜索结果。请在其中列出任务需要读取的网站（沙箱也可以访问所列主机）。如果无法预先列出网站，可使用另一种模式 `unrestricted`。该模式允许整个沙箱不受限制地访问外部网络，Web 工具也在此范围内。向用户提供此选项时，请说明这一点，并由用户自行决定。如果用户选择了此模式，请确保沙箱中没有机密信息和敏感文件（参见 [环境](../../shared/managed-agents-environments.md)）。

```python
STARTER_RUBRIC = """# Report rubric - starter, tune the criteria
- Output is a single `report.md` in /mnt/session/outputs/
- Every claim cites a source URL
- Includes a summary table with one row per competitor
- Prices are current as of the run date and each row says where it was read from
- No placeholder text, TODOs, or empty sections remain
"""

client.beta.sessions.events.send(
    session_id=session.id,
    events=[
        {
            "type": "user.define_outcome",
            "description": "Write a competitor-pricing report as report.md",
            "rubric": {"type": "text", "content": STARTER_RUBRIC},
            "max_iterations": 5,  # 可选，默认值为 3，最大值为 20
        }
    ],
)
```

---

<a id="stream-events-sse"></a>

## 流式接收事件 (SSE)

```python
import json

# 优先开启流，随后在流保持开启时发送消息
with client.beta.sessions.events.stream(
    session_id=session.id,
) as stream:
    client.beta.sessions.events.send(
        session_id=session.id,
        events=[{"type": "user.message", "content": [{"type": "text", "text": "..."}]}],
    )
    for event in stream:
        ...  # 处理事件

# 单独迭代事件流：
with client.beta.sessions.events.stream(
    session_id=session.id,
) as stream:
    for event in stream:
        if event.type == "agent.message":
            for block in event.content:
                if block.type == "text":
                    print(block.text, end="", flush=True)
        elif event.type == "agent.custom_tool_use":
            # 调用自定义工具，会话现已空闲
            print(f"\nCustom tool call: {event.name}")
            print(f"Input: {json.dumps(event.input)}")
            # 发回结果（见下文）
        elif (event.type == "agent.tool_use" or event.type == "agent.mcp_tool_use") and event.evaluated_permission == "ask":
            # 已暂停，等待你作出决定（always_ask，或 auto 未能作出判断）
            client.beta.sessions.events.send(
                session_id=session.id,
                events=[{
                    "type": "user.tool_confirmation",
                    "tool_use_id": event.id,
                    # 自行实现 approve()，请人工决定或应用自己的规则，无人值守时拒绝
                    "result": "allow" if approve(event) else "deny",
                }],
            )
        elif event.type == "session.status_idle":
            print('\n--- Agent 空闲 ---')
            if event.stop_reason.type != "requires_action":  # requires_action 正在等待你处理，请继续接收事件流
                break
        elif event.type == "session.status_terminated":
            print('\n--- 会话已终止 ---')
            break
```

---

<a id="provide-custom-tool-result"></a>

## 提供自定义工具结果

```python
client.beta.sessions.events.send(
    session_id=session.id,
    events=[
        {
            "type": "user.custom_tool_result",
            "custom_tool_use_id": "sevt_abc123",
            "content": [{"type": "text", "text": "All 42 tests passed."}],
        }
    ],
)
```

---

<a id="poll-events"></a>

## 轮询事件

```python
events = client.beta.sessions.events.list(
    session_id=session.id,
)
for event in events.data:
    print(f"{event.type}: {event.id}")
```

> 警告：**优先使用 SDK，避免直接使用 `requests`/`httpx`。** 如果自行实现轮询循环，请勿假设 `timeout=(5, 60)` 或 `httpx.Timeout(120)` 会限制调用的总时长。两者都是**按数据块计算的**读取超时（每收到一个字节就会重置），因此，缓慢且持续发送数据的响应可能导致调用一直阻塞。要设定严格的实际时间截止点，请在循环层面跟踪 `time.monotonic()` 并在到期时显式退出，或使用 `asyncio.wait_for()` 封装。参见 [接收事件](../../shared/managed-agents-events.md#receiving-events)。

---

<a id="full-streaming-loop-with-custom-tools"></a>

## 处理自定义工具的完整流式循环

```python
import json


def run_custom_tool(tool_name: str, tool_input: dict) -> str:
    """执行自定义工具并返回结果。"""
    if tool_name == "run_tests":
        # 在此实现你的工具
        return "All tests passed."
    return f"Unknown tool: {tool_name}"


def run_session(client, session_id: str):
    """流式接收事件，并在收到自定义工具调用或暂停的调用时作出响应。"""
    with client.beta.sessions.events.stream(
        session_id=session_id,
    ) as stream:
        for event in stream:
            if event.type == "agent.message":
                for block in event.content:
                    if block.type == "text":
                        print(block.text, end="", flush=True)
            elif event.type == "agent.custom_tool_use":
                client.beta.sessions.events.send(
                    session_id=session_id,
                    events=[{
                        "type": "user.custom_tool_result",
                        "custom_tool_use_id": event.id,
                        "content": [{"type": "text", "text": run_custom_tool(event.name, event.input)}],
                    }],
                )
            elif (event.type == "agent.tool_use" or event.type == "agent.mcp_tool_use") and event.evaluated_permission == "ask":
                # 已暂停，等待你作出决定（always_ask，或 auto 未能作出判断）
                client.beta.sessions.events.send(
                    session_id=session_id,
                    events=[{
                        "type": "user.tool_confirmation",
                        "tool_use_id": event.id,
                        # 自行实现 approve()，请人工决定或应用自己的规则，无人值守时拒绝
                        "result": "allow" if approve(event) else "deny",
                    }],
                )
            elif event.type == "session.status_idle":
                if event.stop_reason.type != "requires_action":  # requires_action 正在等待你处理，请继续接收事件流
                    return
            elif event.type == "session.status_terminated":
                return
```

---

<a id="upload-a-file"></a>

## 上传文件

```python
with open("data.csv", "rb") as f:
    file = client.beta.files.upload(
        file=f,
    )

# 在会话中使用文件
session = client.beta.sessions.create(
    agent={"type": "agent", "id": agent.id, "version": agent.version},
    environment_id=environment.id,
    resources=[{"type": "file", "file_id": file.id, "mount_path": "/data.csv"}],
)
```

---

<a id="list-and-download-session-files"></a>

## 列出并下载会话文件

列出 Agent 在会话期间写入 `/mnt/session/outputs/` 的文件，然后下载这些文件。

```python
# 列出与会话关联的文件
files = client.beta.files.list(
    scope_id=session.id,
    betas=["managed-agents-2026-04-01"],
)
for f in files.data:
    print(f.filename, f.size_bytes)
    # 下载每个文件并保存到磁盘
    file_content = client.beta.files.download(f.id)
    file_content.write_to_file(f.filename)
```

> 提示：从 `session.status_idle` 到输出文件出现在 `files.list` 中，会有短暂的索引延迟（约 1-3 秒）。如果列表为空，请重试一两次。

---

<a id="session-management"></a>

## 会话管理

```python
# 获取会话详情
session = client.beta.sessions.retrieve(session_id="sesn_011CZxAbc123Def456")
print(session.status, session.usage)

# 列出会话
sessions = client.beta.sessions.list()

# 删除会话
client.beta.sessions.delete(session_id="sesn_011CZxAbc123Def456")

# 归档会话
client.beta.sessions.archive(session_id="sesn_011CZxAbc123Def456")
```

---

<a id="mcp-server-integration"></a>

## MCP 服务器集成

```python
# 由 Agent 声明 MCP 服务器（在 vault 中配置身份验证）
agent = client.beta.agents.create(
    name="MCP Agent",
    model="claude-opus-5-5",
    mcp_servers=[
        {"type": "url", "name": "my-tools", "url": "https://my-mcp-server.example.com/sse"},
    ],
    tools=[
        {
            "type": "agent_toolset_20260401",
            "default_config": {"enabled": True, "permission_policy": {"type": "auto"}},
            "configs": [
                {"name": "web_fetch", "enabled": False},
                {"name": "web_search", "enabled": False},
            ],
        },
        {"type": "mcp_toolset", "mcp_server_name": "my-tools"},
    ],
)

# 会话关联一个或多个 vault，其中存放这些 MCP 服务器 URL 所需的凭据
session = client.beta.sessions.create(
    agent=agent.id,
    environment_id=environment.id,
    vault_ids=[vault.id],
)
```

有关如何创建 vault 和添加凭据，请参见 `shared/managed-agents-tools.md` §Vaults。

<!-- 本文件基于 Anthropic Skills 进行简体中文本地化。 -->
