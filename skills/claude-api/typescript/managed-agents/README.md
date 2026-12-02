<a id="managed-agents---typescript"></a>

# Managed Agents - TypeScript

> **此处未展示的绑定：** 本 README 介绍 TypeScript 中最常见的 Managed Agents 工作流程。如果需要这里未展示的类、方法、命名空间、字段或行为，请从 `shared/live-sources.md` 获取 TypeScript SDK 仓库**或相关文档页面**来查证。不要根据 cURL 请求的结构或其他语言的 SDK 进行推断。

> **Agent 会持久保存，只需创建一次，之后通过 ID 引用。** 保存 `agents.create` 返回的 Agent ID，并在后续每次调用 `sessions.create` 时传入该 ID。不要在请求路径中调用 `agents.create`。**推荐做法：** 在受版本控制的文件中定义 Agent 和环境，并使用 `ant apply` 同步。参见 `shared/anthropic-cli.md`，其在线文档 URL 位于 `shared/live-sources.md`。CLI 负责控制平面（创建和更新），你的代码负责数据平面（使用已保存的 ID 创建会话）。下面的示例演示了必须以编程方式预配资源时如何在代码中创建 Agent。在生产环境中，应在初始化阶段执行创建调用，避免将其放入请求路径。

<a id="installation"></a>

## 安装

```bash
npm install @anthropic-ai/sdk
```

<a id="client-initialization"></a>

## 初始化客户端

```typescript
import Anthropic from "@anthropic-ai/sdk";

// 默认方式，从环境中解析凭据：
// ANTHROPIC_API_KEY、ANTHROPIC_AUTH_TOKEN 或 `ant auth login` 配置档案。
// 本地开发时优先使用此方式，避免硬编码密钥。
const client = new Anthropic();

// 显式提供 API 密钥（仅在必须注入特定密钥时使用）
const client = new Anthropic({ apiKey: "your-api-key" });
```

---

<a id="create-an-environment"></a>

## 创建环境

```typescript
const environment = await client.beta.environments.create(
  {
    name: "my-dev-env",
    config: {
      type: "cloud",
      networking: { type: "limited", allow_package_managers: true, allow_mcp_servers: true },
    },
  },
);
console.log(environment.id); // env_...
```

---

<a id="create-an-agent-required-first-step"></a>

## 创建 Agent（必需的第一步）

> 警告：**创建会话时，必须已有一个 Agent。** `model`/`system`/`tools` 在 Agent 对象上设置。会话可使用 `agent` 的 `agent_with_overrides` 形式覆盖这些设置，且覆盖仅对该会话有效（参见 `shared/managed-agents-core.md` § 为会话覆盖 Agent 配置）。始终先从 `agents.create()` 开始，会话接受 `agent: agent.id` 或 `agent: { type: "agent", id: agent.id, version: agent.version }`。

<a id="minimal"></a>

### 最简示例

本页示例均禁用了两个 Web 工具。仅当任务描述明确需要访问 Web 时，才在 `web_fetch` / `web_search` 上将 `enabled` 设为 true（对于通用或开放式任务，应保持禁用，并告知用户如何启用）。参见 `shared/managed-agents-tools.md` § Agent 工具集。示例还设置了 `auto` 权限策略。采用该策略时，调用可能会暂停并等待你审批，由“流式接收事件”一节中的事件循环作出响应。如果无人值守，请返回 `deny`。切勿对每个暂停的调用都返回 `allow`。

```typescript
// 1. 创建 Agent（可复用，有版本管理）
const agent = await client.beta.agents.create(
  {
    name: "Coding Assistant",
    model: "claude-opus-5-5",
    tools: [
      {
        type: "agent_toolset_20260401",
        default_config: { enabled: true, permission_policy: { type: "auto" } },
        configs: [
          { name: "web_fetch", enabled: false },
          { name: "web_search", enabled: false },
        ],
      },
    ],
  },
);

// 2. 启动会话
const session = await client.beta.sessions.create(
  {
    agent: { type: "agent", id: agent.id, version: agent.version },
    environment_id: environment.id,
  },
);
console.log(session.id, session.status);
console.log(`Trace: https://platform.claude.com/workspaces/default/sessions/${session.id}`); // swap 'default' for your workspace ID if the API key is not in the Default workspace
```

<a id="with-system-prompt-and-custom-tools"></a>

### 使用系统提示词和自定义工具

```typescript
const agent = await client.beta.agents.create(
  {
    name: "Code Reviewer",
    model: "claude-opus-5-5",
    system: "You are a senior code reviewer.",
    tools: [
      {
        type: "agent_toolset_20260401",
        default_config: { enabled: true, permission_policy: { type: "auto" } },
        configs: [
          { name: "web_fetch", enabled: false },
          { name: "web_search", enabled: false },
        ],
      },
      {
        type: "custom",
        name: "run_tests",
        description: "Run the test suite",
        input_schema: {
          type: "object",
          properties: {
            test_path: { type: "string", description: "Path to test file" },
          },
          required: ["test_path"],
        },
      },
    ],
  },
);

const session = await client.beta.sessions.create(
  {
    agent: { type: "agent", id: agent.id, version: agent.version },
    environment_id: environment.id,
    title: "Code review session",
    resources: [
      {
        type: "github_repository",
        url: "https://github.com/owner/repo",
        mount_path: "/workspace/repo",
        authorization_token: process.env.GITHUB_TOKEN,
        checkout: { type: "branch", name: "main" },
      },
    ],
  },
);
```

---

<a id="send-a-user-message"></a>

## 发送用户消息

```typescript
await client.beta.sessions.events.send(
  session.id,
  {
    events: [
      {
        type: "user.message",
        content: [{ type: "text", text: "Review the auth module" }],
      },
    ],
  },
);
```

> 提示：**优先打开流：** 在发送消息*之前*打开流，或同时打开流并发送消息。流只会传递在打开后发生的事件。如果先发送消息再打开流，早期事件会被缓冲并一次性送达。参见[引导模式](../../shared/managed-agents-events.md#steering-patterns)。

---

<a id="define-an-outcome-default-kickoff-for-one-deliverable"></a>

## 定义 Outcome（单一交付物的默认启动方式）

如果会话的任务是产出一项可验证的交付物，例如一份制品、一份报告或一个 PR，请使用 `user.define_outcome` 启动任务，省去 `user.message`。评测框架会依据你的评分标准评估每次迭代，Agent 会持续修订，直到通过。两者只能发送其一。有关事件参考和评分标准的编写指南，请参见 [Outcomes](../../shared/managed-agents-outcomes.md)。下面的任务需要读取实时价格，因此其 Agent 需要将 `web_search` 和 `web_fetch` 设为 `enabled: true`。在上文创建的 `limited` 网络配置下，这些工具只能访问 `allowed_hosts` 中列出的主机。如果列表为空，工具将无法返回任何页面或搜索结果，因此请在其中列出任务需要读取的网站（列出的主机也可由沙箱访问）。如果无法事先列出网站，可选用另一种模式 `unrestricted`。该模式会为整个沙箱开放全部出站网络访问权限，Web 工具也在其中。向用户提供这个选项时，应说明这一点，由用户自行决定。如果用户选用此模式，请将机密信息和敏感文件留在沙箱之外（参见[环境](../../shared/managed-agents-environments.md)）。

```typescript
const STARTER_RUBRIC = `# Report rubric - starter, tune the criteria
- Output is a single \`report.md\` in /mnt/session/outputs/
- Every claim cites a source URL
- Includes a summary table with one row per competitor
- Prices are current as of the run date and each row says where it was read from
- No placeholder text, TODOs, or empty sections remain
`;

await client.beta.sessions.events.send(
  session.id,
  {
    events: [
      {
        type: "user.define_outcome",
        description: "Write a competitor-pricing report as report.md",
        rubric: { type: "text", content: STARTER_RUBRIC },
        max_iterations: 5, // optional; default 3, max 20
      },
    ],
  },
);
```

---

<a id="stream-events-sse"></a>

## 流式接收事件（SSE）

```typescript
// 优先打开流，同时打开流并发送消息
const [events] = await Promise.all([
  collectStream(session.id),
  client.beta.sessions.events.send(
    session.id,
    { events: [{ type: "user.message", content: [{ type: "text", text: "..." }] }] },
  ),
]);

// 单独遍历事件流：
const stream = await client.beta.sessions.events.stream(
  session.id,
);

loop: for await (const event of stream) {
  switch (event.type) {
    case "agent.message":
      for (const block of event.content) {
        if (block.type === "text") {
          process.stdout.write(block.text);
        }
      }
      break;
    case "agent.custom_tool_use":
      // 调用了自定义工具，会话现已进入空闲状态
      console.log(`\nCustom tool call: ${event.name}`);
      console.log(`Input: ${JSON.stringify(event.input)}`);
      break;
    case "agent.tool_use":
    case "agent.mcp_tool_use":
      if (event.evaluated_permission === "ask") {
        // 已暂停，等待你作出决定（always_ask，或 auto 未能作出判定）
        await client.beta.sessions.events.send(session.id, {
          events: [
            {
              type: "user.tool_confirmation",
              tool_use_id: event.id,
              // 自行实现 approve()，可以询问相关人员或应用自定义规则。无人值守时应拒绝调用
              result: (await approve(event)) ? "allow" : "deny",
            },
          ],
        });
      }
      break;
    case "session.status_idle":
      console.log("\n--- Agent idle ---");
      if (event.stop_reason.type !== "requires_action") break loop; // requires_action: waiting on you, keep streaming
      break;
    case "session.status_terminated":
      console.log("\n--- Session terminated ---");
      break loop;
  }
}
```

---

<a id="provide-custom-tool-result"></a>

## 提供自定义工具结果

```typescript
await client.beta.sessions.events.send(
  session.id,
  {
    events: [
      {
        type: "user.custom_tool_result",
        custom_tool_use_id: "sevt_abc123",
        content: [{ type: "text", text: "All 42 tests passed." }],
      },
    ],
  },
);
```

---

<a id="poll-events"></a>

## 轮询事件

```typescript
const events = await client.beta.sessions.events.list(
  session.id,
);
for (const event of events.data) {
  console.log(`${event.type}: ${event.id}`);
}
```

---

<a id="full-streaming-loop-with-custom-tools"></a>

## 包含自定义工具的完整流式处理循环

```typescript
function runCustomTool(toolName: string, toolInput: unknown): string {
  if (toolName === "run_tests") {
    // 在此处实现你的工具
    return "All tests passed.";
  }
  return `Unknown tool: ${toolName}`;
}

// 流式接收事件，在收到自定义工具调用和暂停的调用时作出响应
async function runSession(client: Anthropic, sessionId: string) {
  const stream = await client.beta.sessions.events.stream(
    sessionId,
  );

  for await (const event of stream) {
    if (event.type === "agent.message") {
      for (const block of event.content) {
        if (block.type === "text") {
          process.stdout.write(block.text);
        }
      }
    } else if (event.type === "agent.custom_tool_use") {
      await client.beta.sessions.events.send(sessionId, {
        events: [
          {
            type: "user.custom_tool_result",
            custom_tool_use_id: event.id,
            content: [{ type: "text", text: runCustomTool(event.name, event.input) }],
          },
        ],
      });
    } else if (
      (event.type === "agent.tool_use" || event.type === "agent.mcp_tool_use") &&
      event.evaluated_permission === "ask"
    ) {
      // 已暂停，等待你作出决定（always_ask，或 auto 未能作出判定）
      await client.beta.sessions.events.send(sessionId, {
        events: [
          {
            type: "user.tool_confirmation",
            tool_use_id: event.id,
            // 自行实现 approve()，可以询问相关人员或应用自定义规则。无人值守时应拒绝调用
            result: (await approve(event)) ? "allow" : "deny",
          },
        ],
      });
    } else if (event.type === "session.status_idle") {
      if (event.stop_reason.type !== "requires_action") return; // requires_action: waiting on you, keep streaming
    } else if (event.type === "session.status_terminated") {
      return;
    }
  }
}
```

---

<a id="upload-a-file"></a>

## 上传文件

```typescript
import fs from "fs";

const file = await client.beta.files.upload({
  file: fs.createReadStream("data.csv"),
});

// 在会话中使用
const session = await client.beta.sessions.create(
  {
    agent: { type: "agent", id: agent.id, version: agent.version },
    environment_id: environment.id,
    resources: [{ type: "file", file_id: file.id, mount_path: "/data.csv" }],
  },
);
```

---

<a id="list-and-download-session-files"></a>

## 列出并下载会话文件

列出 Agent 在会话期间写入 `/mnt/session/outputs/` 的文件，然后下载这些文件。

```typescript
import fs from "fs";

// 列出与会话关联的文件
const files = await client.beta.files.list({
  scope_id: session.id,
  betas: ["managed-agents-2026-04-01"],
});
for (const f of files.data) {
  console.log(f.filename, f.size_bytes);

  // 下载并保存到磁盘
  const resp = await client.beta.files.download(f.id);
  const buffer = Buffer.from(await resp.arrayBuffer());
  fs.writeFileSync(f.filename, buffer);
}
```

> 提示：从 `session.status_idle` 到输出文件出现在 `files.list` 中，索引会有短暂延迟（~1-3s）。如果列表为空，请重试一两次。

---

<a id="session-management"></a>

## 会话管理

```typescript
// 获取会话详情
const session = await client.beta.sessions.retrieve("sesn_011CZxAbc123Def456");
console.log(session.status, session.usage);

// 列出会话
const sessions = await client.beta.sessions.list();

// 删除会话
await client.beta.sessions.delete("sesn_011CZxAbc123Def456");

// 归档会话
await client.beta.sessions.archive("sesn_011CZxAbc123Def456");
```

---

<a id="mcp-server-integration"></a>

## 集成 MCP 服务器

```typescript
// Agent 声明 MCP 服务器（身份验证在 Vault 中配置）
const agent = await client.beta.agents.create({
  name: "MCP Agent",
  model: "claude-opus-5-5",
  mcp_servers: [
    { type: "url", name: "my-tools", url: "https://my-mcp-server.example.com/sse" },
  ],
  tools: [
    {
      type: "agent_toolset_20260401",
      default_config: { enabled: true, permission_policy: { type: "auto" } },
      configs: [
        { name: "web_fetch", enabled: false },
        { name: "web_search", enabled: false },
      ],
    },
    { type: "mcp_toolset", mcp_server_name: "my-tools" },
  ],
});

// 会话关联一个或多个 Vault，其中存有这些 MCP 服务器 URL 对应的凭据
const session = await client.beta.sessions.create({
  agent: agent.id,
  environment_id: environment.id,
  vault_ids: [vault.id],
});
```

有关如何创建 Vault 和添加凭据，请参见 `shared/managed-agents-tools.md` §Vaults。

<!-- 本文件基于 Anthropic Skills 进行简体中文本地化。 -->
