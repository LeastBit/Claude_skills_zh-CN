<a id="streaming---typescript"></a>

# 流式传输 - TypeScript

<a id="quick-start"></a>

## 快速入门

```typescript
const stream = client.messages.stream({
  model: "claude-opus-5-5",
  max_tokens: 64000,
  messages: [{ role: "user", content: "Write a story" }],
});

for await (const event of stream) {
  if (
    event.type === "content_block_delta" &&
    event.delta.type === "text_delta"
  ) {
    process.stdout.write(event.delta.text);
  }
}
```

---

<a id="handling-different-content-types"></a>

## 处理不同的内容类型

> **Fable / Mythos 5/5.1/5.2 / Claude Opus 5.5 / Claude Opus 5 / Opus 4.8 / Opus 4.7 / Opus 4.6：** 使用 `thinking: {type: "adaptive"}`。在 Claude Opus 5.5 和 Claude Opus 5 上，完全省略 `thinking` 也会使用 adaptive（Claude Opus 5.5 只接受这一设置，`disabled` 和 `budget_tokens` 都会返回 400）。在较旧的模型上，请改用 `thinking: {type: "enabled", budget_tokens: N}`。

```typescript
const stream = client.messages.stream({
  model: "claude-opus-5-5",
  max_tokens: 64000,
  thinking: { type: "adaptive", display: "summarized" }, // display opt-in: default is omitted (empty thinking text) on Fable 5/5.1/5.2, Mythos 5/5.1/5.2, Claude Opus 5.5, Claude Opus 5, Opus 4.8/4.7, Claude Sonnet 5.5, and Claude Sonnet 5
  messages: [{ role: "user", content: "Analyze this problem" }],
});

for await (const event of stream) {
  switch (event.type) {
    case "content_block_start":
      switch (event.content_block.type) {
        case "thinking":
          console.log("\n[Thinking...]");
          break;
        case "text":
          console.log("\n[Response:]");
          break;
      }
      break;
    case "content_block_delta":
      switch (event.delta.type) {
        case "thinking_delta":
          process.stdout.write(event.delta.thinking);
          break;
        case "text_delta":
          process.stdout.write(event.delta.text);
          break;
      }
      break;
  }
}
```

---

<a id="streaming-with-tool-use-tool-runner"></a>

## 使用工具时进行流式传输（Tool Runner）

将 tool runner 与 `stream: true` 搭配使用。外层循环遍历 tool runner 的各次迭代（消息），内层循环处理流式事件。在工具上设置 `eager_input_streaming: true`。如果未设置，API 会缓冲每个工具输入参数，`input_json_delta` 会在末尾一次性到达（默认规则：`shared/tool-use-concepts.md` -> 即时输入流式传输）。在 `@anthropic-ai/sdk` 0.136.0 之前的版本中，使用展开语法将该设置添加到返回的工具上：`{ ...betaZodTool({...}), eager_input_streaming: true }`。从 0.136.0 起，将该设置作为选项传入：

```typescript
import Anthropic from "@anthropic-ai/sdk";
import { betaZodTool } from "@anthropic-ai/sdk/helpers/beta/zod";
import { z } from "zod";

const client = new Anthropic();

const getWeather = betaZodTool({
  name: "get_weather",
  description: "Get current weather for a location",
  inputSchema: z.object({
    location: z.string().describe("City and state, e.g., San Francisco, CA"),
  }),
  run: async ({ location }) => `72°F and sunny in ${location}`,
  eager_input_streaming: true, // stream tool input as it is generated
});

let runner = client.beta.messages.toolRunner({
  model: "claude-opus-5-5",
  max_tokens: 64000,
  tools: [getWeather],
  messages: [
    { role: "user", content: "What's the weather in Paris and London?" },
  ],
  stream: true,
});

// 启用即时输入流式传输后，SDK 会在每个工具输入的内容块
// 结束时解析该输入。runner 会根据 Zod schema 验证输入，并且绝不会
// 对验证失败的输入调用 run()。如果 JSON 完全无法解析，
// 本次迭代就会失败。遇到这种情况或流式传输中途断开连接时，重新发起该轮请求。
// 连接中断也不属于 APIError，API 错误会被重新抛出。重试时应限制
// 连续失败的次数。已经迭代完毕的 runner 无法再次迭代，
// 因此重试时会根据 runner.params 创建新的 runner，其中保存了
// 截至当前的对话（失败的轮次从未追加进去），因此已经完成的
// 工具调用不会再次执行。
//
// 每轮结束后检查 stop_reason（包含 tool_use 时的 max_tokens，以及 refusal）。
// 0.121.0 之前的版本仍会执行该轮的工具。
class TruncatedToolInput extends Error {}

for (let attempt = 0; ; attempt++) {
  try {
    // 外层循环遍历 tool runner 的各次迭代
    for await (const messageStream of runner) {
      // 内层循环处理本次迭代的流式事件
      for await (const event of messageStream) {
        switch (event.type) {
          case "content_block_delta":
            switch (event.delta.type) {
              case "text_delta":
                process.stdout.write(event.delta.text);
                break;
              case "input_json_delta":
                // 启用即时流式传输后，工具输入片段会立即到达
                process.stdout.write(event.delta.partial_json);
                break;
            }
            break;
        }
      }
      const message = await messageStream.finalMessage();
      attempt = 0; // the turn completed; the cap is on consecutive failures
      // 被截断的工具输入仍可能通过 schema 验证，因此要在
      // runner 执行它之前停止。拒绝响应可能会在输入尚未传完时截断 tool_use，
      // 因此绝不能执行该轮的工具。从 0.121.0 起，runner
      // 会自行在 pause_turn 后继续运行，参见 tool-use.md -> 服务端工具。
      const hasToolUse = message.content.some((b) => b.type === "tool_use");
      if (message.stop_reason === "max_tokens" && hasToolUse) {
        throw new TruncatedToolInput("tool input truncated; retry with a higher max_tokens");
      }
      if (message.stop_reason === "refusal") break;
      // 如果纯文本回答因 max_tokens 停止，循环只会以
      // 截断后的文本结束，runner 会将其作为最终消息返回。
    }
    break;
  } catch (err) {
    if (err instanceof Anthropic.APIError || err instanceof TruncatedToolInput || attempt >= 2) {
      throw err;
    }
    console.error("工具输入无法解析或连接已断开，正在重新发起该轮请求");
    runner = client.beta.messages.toolRunner({ ...runner.params });
  }
}
```

使用 `betaZodTool` 时，runner 会在调用 `run` 之前根据 Zod schema 验证每个工具输入（`betaTool()` JSON-Schema 工具在运行时不会经过验证，请在 `run` 内验证）。这样可以检出宽容的解析器放行的格式有误的输入，例如字段缺失或类型错误。如果 JSON 完全无法解析，`for await` 循环就会失败，因此应捕获循环抛出的错误，重新抛出 API 错误，并使用根据 `runner.params` 创建的新 runner 重新发起该轮请求，同时限制连续失败的次数。由于 `tool_use` 块始终未完成，因此没有可用 `is_error` 结果回应的 `tool_use_id`。在 `finalMessage()` 之后检查每一轮的 `stop_reason`。如果停止原因为 `max_tokens` 且该轮包含 `tool_use`，就停止（被截断的输入仍可能通过 schema 验证，且 0.121.0 之前的版本仍会执行该轮的工具。被截断的文本回答则直接返回）。如果停止原因为 `refusal`，也要停止（`shared/tool-use-concepts.md` -> 即时输入流式传输）。从 0.121.0 起，runner 会自行在 `pause_turn` 后继续运行（`tool-use.md` -> 通过 tool runner 使用服务端工具）。

---

<a id="getting-the-final-message"></a>

## 获取最终消息

```typescript
const stream = client.messages.stream({
  model: "claude-opus-5-5",
  max_tokens: 64000,
  messages: [{ role: "user", content: "Hello" }],
});

for await (const event of stream) {
  // 处理事件……
}

const finalMessage = await stream.finalMessage();
console.log(`已用 token： ${finalMessage.usage.output_tokens}`);
```

---

<a id="stream-event-types"></a>

## 流式事件类型

| 事件类型 | 说明 | 触发时机 |
| --------------------- | --------------------------- | --------------------------------- |
| `message_start` | 包含消息元数据 | 在开始时触发一次 |
| `content_block_start` | 新内容块开始 | 在 text/tool_use 块开始时触发 |
| `content_block_delta` | 内容增量更新 | 每个 token 或数据块触发一次 |
| `content_block_stop` | 内容块结束 | 在内容块结束时触发 |
| `message_delta` | 消息级更新 | 包含 `stop_reason` 和 usage |
| `message_stop` | 消息结束 | 在末尾触发一次 |

<a id="best-practices"></a>

## 最佳实践

1. **始终刷新输出缓冲区**，使用 `process.stdout.write()` 立即显示输出。
2. **处理不完整的响应**，流式传输中断时，收到的内容可能不完整。
3. **跟踪 token 用量**，`message_delta` 事件包含用量信息。
4. **使用 `finalMessage()`**，即使采用流式传输，也能获得完整的 `Anthropic.Message` 对象。请勿用 `new Promise()` 包装 `.on()` 事件，`finalMessage()` 会在内部处理所有完成、出错和中止状态。
5. **为 Web 界面缓冲输出**，可考虑先缓冲几个 token 再渲染，以免过于频繁地更新 DOM。
6. **使用 `stream.on("text", ...)` 获取增量**，`text` 事件只提供增量字符串，比手动筛选 `content_block_delta` 事件更简单。
7. **在智能体循环中使用流式传输**，参见 tool-use.md 中的[流式传输的手动循环](./tool-use.md#streaming-manual-loop)一节，了解如何将 `stream()` 和 `finalMessage()` 与工具调用循环结合使用。

<a id="raw-sse-format"></a>

## 原始 SSE 格式

如果直接使用 HTTP（不通过 SDK），流会返回 Server-Sent Events：

```
event: message_start
data: {"type":"message_start","message":{"id":"msg_...","type":"message",...}}

event: content_block_start
data: {"type":"content_block_start","index":0,"content_block":{"type":"text","text":""}}

event: content_block_delta
data: {"type":"content_block_delta","index":0,"delta":{"type":"text_delta","text":"Hello"}}

event: content_block_stop
data: {"type":"content_block_stop","index":0}

event: message_delta
data: {"type":"message_delta","delta":{"stop_reason":"end_turn"},"usage":{"output_tokens":12}}

event: message_stop
data: {"type":"message_stop"}
```

<!-- 本文件基于 Anthropic Skills 进行简体中文本地化。 -->
