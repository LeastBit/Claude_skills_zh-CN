<a id="opentelemetry-tracing---typescript"></a>

# OpenTelemetry 追踪 - TypeScript

以下是 `shared/opentelemetry.md` 中各步骤对应的代码。请先阅读该文件，其中介绍了添加追踪前需要检查的事项、安装表、选项表、内容模式、API 追踪及其数据发送目标，以及 span 参考资料。

<a id="register-a-tracer-provider"></a>

## 注册 tracer provider

此示例将每个 span 打印到控制台。请在首次需要追踪的调用之前注册 tracer provider。

```typescript
import Anthropic from "@anthropic-ai/sdk";
import {
  ConsoleSpanExporter,
  NodeTracerProvider,
  SimpleSpanProcessor,
} from "@opentelemetry/sdk-trace-node";

const provider = new NodeTracerProvider({
  spanProcessors: [new SimpleSpanProcessor(new ConsoleSpanExporter())],
});
// register() 还会安装 context manager，让 SDK span 可以嵌套在你自己的 span 中。
provider.register();

const client = new Anthropic();
const message = await client.messages.create({
  model: "claude-opus-5-5",
  max_tokens: 1024,
  messages: [{ role: "user", content: "Hello, Claude" }],
});
```

<a id="configure-the-sdk"></a>

## 配置 SDK

```typescript
const client = new Anthropic({
  openTelemetry: { tracerProvider: provider, traces: { contentMode: "content" } },
});
const quietClient = new Anthropic({ openTelemetry: false });

// 单次调用的请求选项中的会话 ID。
const message = await client.messages.create(
  { model: "claude-opus-5-5", max_tokens: 1024, messages: [{ role: "user", content: "Hello, Claude" }] },
  { openTelemetry: { conversationId: "conv_42" } },
);
```

<a id="connect-api-spans-to-your-own-traces"></a>

## 将 API span 接入你自己的 trace

在你自己的一个 span 内调用 SDK。这样，你的 span 会包含 SDK span，而 SDK span 会包含 API span。

```typescript
import { trace } from "@opentelemetry/api";

const tracer = trace.getTracer("my-service");

await tracer.startActiveSpan("summarize_issues", async (span) => {
  try {
    await client.beta.sessions.events.send(session.id, {
      events: [{ type: "user.message", content: [{ type: "text", text: "Summarize the open issues" }] }],
    });
  } finally {
    span.end();
  }
});
```

如果直接使用 HTTP 或使用其他客户端，请将当前活动 span 的追踪上下文注入请求头。

`new W3CTraceContextPropagator().inject(context.active(), headers, defaultTextMapSetter)` (`@opentelemetry/core`, `@opentelemetry/api`)

配置完 SDK 后，如果你还没有提出可以配置 Claude API 追踪，请在 `shared/opentelemetry.md` -> SDK 追踪与 API 追踪一节指定的位置提出。

<!-- 本文件基于 Anthropic Skills 进行简体中文本地化。 -->
