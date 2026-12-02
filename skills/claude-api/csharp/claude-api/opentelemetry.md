<a id="opentelemetry-tracing---c"></a>

# OpenTelemetry 追踪 - C#

以下是 `shared/opentelemetry.md` 中各步骤对应的代码。请先阅读该文件，其中涵盖添加追踪前需要检查的事项、安装表、选项表、内容模式、API 追踪及其输出目标，以及 span 参考。

<a id="register-a-tracer-provider"></a>

## 注册 tracer provider

此示例将每个 span 打印到控制台。请在首次需要追踪的调用之前注册 tracer provider。

```csharp
using Anthropic;
using Anthropic.Core;                      // OpenTelemetryContentMode
using System.Diagnostics;                  // ActivitySource、Activity（在后续代码片段中使用）
using OpenTelemetry;
using OpenTelemetry.Context.Propagation;   // TraceContextPropagator、PropagationContext
using OpenTelemetry.Trace;

using var tracerProvider = Sdk.CreateTracerProviderBuilder()
    .AddSource("com.anthropic.sdk.csharp*")
    .AddConsoleExporter()
    .Build();

AnthropicClient client = new();
```

<a id="configure-the-sdk"></a>

## 配置 SDK

```csharp
// 记录内容。
AnthropicClient client = new()
{
    OpenTelemetry = new() { Traces = new() { ContentMode = OpenTelemetryContentMode.Content } },
};

// 为单个客户端禁用 span。
AnthropicClient quietClient = new() { OpenTelemetry = false };

// 为同一会话中的各次调用设置一个会话 ID。
var conversation = client.WithOptions(options => options with
{
    OpenTelemetryRequest = new() { ConversationId = "conv_42" },
});
var message = await conversation.Messages.Create(parameters);
```

C# 没有 tracer provider 选项。SDK 的 span 会发送到所有通过 `AddSource` 添加了 `com.anthropic.sdk.csharp*` 的 tracer provider。

<a id="connect-api-spans-to-your-own-traces"></a>

## 将 API span 接入你自己的追踪

在你自己的一个 span 中调用 SDK。这样，你的 span 会包含 SDK span，而 SDK span 又会包含 API span。

```csharp
var source = new ActivitySource("MyService");

using (source.StartActivity("summarize_issues"))
{
    // parameters 包含一个 user.message 事件。
    await client.Beta.Sessions.Events.Send(session.ID, parameters);
}
```

使用 `AddSource` 将 `"MyService"` 添加到 tracer provider 中，放在 `com.anthropic.sdk.csharp*` 旁边。

如果使用原始 HTTP 或其他客户端，且未使用 SDK，请将当前活动 span 的追踪上下文注入请求头：

`new TraceContextPropagator().Inject(new PropagationContext(Activity.Current?.Context ?? default, Baggage.Current), request, (carrier, key, value) => carrier.Headers.Add(key, value))`

配置好 SDK 后，如果你还没有提出过这个建议，请在 `shared/opentelemetry.md` -> SDK 追踪与 API 追踪一节所指明的情况下，建议设置 Claude API 追踪。

<!-- 本文件基于 Anthropic Skills 进行简体中文本地化。 -->
