<a id="opentelemetry-tracing---go"></a>

# OpenTelemetry 追踪 - Go

以下是 `shared/opentelemetry.md` 中各步骤对应的代码。请先阅读该文件，其中介绍了添加追踪前需要检查的事项、安装表、选项表、内容模式、API 追踪及其数据发送目的地，以及 span 参考。

<a id="register-a-tracer-provider"></a>

## 注册 tracer provider

此示例将每个 span 输出到控制台。请在首次需要追踪的调用之前注册 tracer provider。

```go
exporter, err := stdouttrace.New(stdouttrace.WithPrettyPrint())
if err != nil {
    panic(err)
}
provider := sdktrace.NewTracerProvider(sdktrace.WithSyncer(exporter))
defer provider.Shutdown(ctx)
otel.SetTracerProvider(provider)
// Go 版 OpenTelemetry 默认不注册 propagator；如果省略这一步，
// SDK 就不会发送 traceparent 请求头，API span 也就无法加入该追踪。
otel.SetTextMapPropagator(propagation.TraceContext{})

client := anthropic.NewClient()
```

Go 导入项：`go.opentelemetry.io/otel`、`go.opentelemetry.io/otel/exporters/stdout/stdouttrace`、`go.opentelemetry.io/otel/propagation` 和 `sdktrace "go.opentelemetry.io/otel/sdk/trace"`。

<a id="configure-the-sdk"></a>

## 配置 SDK

```go
client := anthropic.NewClient(
    option.WithTracerProvider(provider),
    option.WithOpenTelemetryTracesContentMode(option.OpenTelemetryContentModeContent),
)
quietClient := anthropic.NewClient(option.WithoutOpenTelemetry())

// 将会话 ID 作为单次调用的请求选项。
message, err := client.Messages.New(ctx, params, option.WithOpenTelemetryConversationID("conv_42"))
```

<a id="connect-api-spans-to-your-own-traces"></a>

## 将 API span 接入你自己的追踪

在你自己的一个 span 内调用 SDK，这样你的 span 就会包含 SDK span，而 SDK span 又会包含 API span。

```go
ctx, span := otel.Tracer("my-service").Start(ctx, "summarize_issues")
defer span.End()
// ... 将此 ctx 传给 SDK 调用 ...
```

如果不使用 SDK（直接发送 HTTP 请求或使用其他客户端），请将当前活动 span 的追踪上下文注入请求头：

`propagation.TraceContext{}.Inject(ctx, propagation.HeaderCarrier(req.Header))`

配置完 SDK 后，如果尚未提出配置 Claude API 追踪的建议，请在 `shared/opentelemetry.md` -> SDK 追踪与 API 追踪一节指定的地方提出该建议。

<!-- 本文件基于 Anthropic Skills 进行简体中文本地化。 -->
