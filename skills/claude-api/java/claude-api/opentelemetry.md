<a id="opentelemetry-tracing---java"></a>

# OpenTelemetry 追踪 - Java

`shared/opentelemetry.md` 中各步骤对应的代码。请先阅读该文件，其中介绍了添加追踪前需要检查的事项、安装表、选项表、内容模式、API 追踪及其发送目标，以及 span 参考。

<a id="register-a-tracer-provider"></a>

## 注册 tracer provider

此示例将每个 span 输出到控制台。请在首次需要追踪的调用之前注册 tracer provider。

```java
var tracerProvider = SdkTracerProvider.builder()
    .addSpanProcessor(SimpleSpanProcessor.create(LoggingSpanExporter.create()))
    .build();
OpenTelemetrySdk.builder()
    .setTracerProvider(tracerProvider)
    // 通过代码构建的 OpenTelemetry for Java 也不会注册任何 propagator。
    .setPropagators(ContextPropagators.create(W3CTraceContextPropagator.getInstance()))
    .buildAndRegisterGlobal();

var client = AnthropicOkHttpClient.fromEnv();
// ... 发起调用 ...
tracerProvider.close();
```

<a id="configure-the-sdk"></a>

## 配置 SDK

```java
// 客户端仅在使用 fromEnv() 构建时才会读取环境变量。系统
// 属性 anthropic.openTelemetry、anthropic.openTelemetryTracesContentMode 和
// anthropic.openTelemetryTracesMaxContentBytes 的优先级高于环境变量。
// 从 OpenTelemetryOptions.fromEnv() 开始配置，以保留 fromEnv() 读取的选项。
var envOptions = OpenTelemetryOptions.fromEnv();
var client = AnthropicOkHttpClient.builder()
    .fromEnv()
    .openTelemetry(envOptions.toBuilder()
        .tracerProvider(tracerProvider)
        .traces(envOptions.traces().toBuilder()
            .contentMode(OpenTelemetryContentMode.CONTENT)
            .build())
        .build())
    .build();
var quietClient = AnthropicOkHttpClient.builder().fromEnv().openTelemetry(false).build();

// 单次调用的请求选项中指定的 Conversation ID。
var message = client.messages().create(params, RequestOptions.builder()
    .openTelemetry(OpenTelemetryRequestOptions.builder().conversationId("conv_42").build())
    .build());
```

<a id="connect-api-spans-to-your-own-traces"></a>

## 将 API span 接入你自己的追踪

在你自己的一个 span 内调用 SDK。这样，你的 span 会包含 SDK span，而 SDK span 又会包含 API span。

```java
Span span = tracer.spanBuilder("summarize_issues").startSpan();
try (Scope scope = span.makeCurrent()) {
    // ... 发送会话事件 ...
} finally {
    span.end();
}
```

如果未使用 SDK（直接发送 HTTP 请求或使用其他客户端），请将当前活动 span 的追踪上下文注入请求头：

`W3CTraceContextPropagator.getInstance().inject(Context.current(), requestBuilder, HttpRequest.Builder::header)`

完成 SDK 设置后，如果还未提出配置 Claude API 追踪的建议，请在 `shared/opentelemetry.md` -> SDK 追踪与 API 追踪一节所指明的位置提出该建议。

<!-- 本文件基于 Anthropic Skills 进行简体中文本地化。 -->
