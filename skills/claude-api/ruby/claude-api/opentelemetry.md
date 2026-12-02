<a id="opentelemetry-tracing---ruby"></a>

# OpenTelemetry 链路追踪 - Ruby

以下是 `shared/opentelemetry.md` 中各步骤对应的代码。请先阅读该文件，其中介绍了添加链路追踪前需要检查的事项、安装表、选项表、内容模式、API 链路追踪及其数据发送目标，以及 span 参考。

<a id="register-a-tracer-provider"></a>

## 注册 tracer provider

此示例会将每个 span 打印到控制台。请在首次执行需要追踪的调用之前注册 tracer provider。

```ruby
require "anthropic"
require "opentelemetry/sdk"

OpenTelemetry::SDK.configure do |config|
  config.add_span_processor(
    OpenTelemetry::SDK::Trace::Export::SimpleSpanProcessor.new(
      OpenTelemetry::SDK::Trace::Export::ConsoleSpanExporter.new
    )
  )
end

client = Anthropic::Client.new
```

<a id="configure-the-sdk"></a>

## 配置 SDK

```ruby
client = Anthropic::Client.new(open_telemetry: {tracer_provider: OpenTelemetry.tracer_provider, traces: {content_mode: :content}})
quiet_client = Anthropic::Client.new(open_telemetry: false)

message = client.messages.create(
  model: "claude-opus-5-5",
  max_tokens: 1024,
  messages: [{role: "user", content: "Hello, Claude"}],
  request_options: {open_telemetry: {conversation_id: "conv_42"}}
)
```

<a id="connect-api-spans-to-your-own-traces"></a>

## 将 API span 接入自己的追踪链路

在自己的一个 span 内调用 SDK。这样，你的 span 会包含 SDK span，而 SDK span 又会包含 API span。

```ruby
tracer.in_span("summarize_issues") do
  # ... 发送会话事件 ...
end
```

用于发送会话事件的 Ruby 方法是 `client.beta.sessions.events.send_`。

如果未使用 SDK（直接发送 HTTP 请求或使用其他客户端），请将当前活动 span 的追踪上下文注入请求标头：

`OpenTelemetry::Trace::Propagation::TraceContext.text_map_propagator.inject(headers)`

配置好 SDK 后，如果之前还没有提出配置 Claude API 链路追踪的建议，请在 `shared/opentelemetry.md` -> SDK 链路追踪与 API 链路追踪一节所述的情形下提出该建议。

<!-- 本文件基于 Anthropic Skills 进行简体中文本地化。 -->
