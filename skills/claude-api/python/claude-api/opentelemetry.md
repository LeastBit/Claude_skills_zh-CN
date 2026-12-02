<a id="opentelemetry-tracing---python"></a>

# OpenTelemetry 追踪 - Python

以下是 `shared/opentelemetry.md` 中各步骤的代码。请先阅读该文件，其中介绍了添加追踪前需要检查的事项，并提供了安装表、选项表、内容模式、API 追踪及其数据发送目标，以及 span 参考。

<a id="register-a-tracer-provider"></a>

## 注册 tracer provider

此示例将每个 span 打印到控制台。请在第一次需要追踪的调用之前注册 tracer provider。

```python
from anthropic import Anthropic
from opentelemetry import trace
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import ConsoleSpanExporter, SimpleSpanProcessor

provider = TracerProvider()
provider.add_span_processor(SimpleSpanProcessor(ConsoleSpanExporter()))
trace.set_tracer_provider(provider)

client = Anthropic()
message = client.messages.create(
    model="claude-opus-5-5",
    max_tokens=1024,
    messages=[{"role": "user", "content": "Hello, Claude"}],
)
```

<a id="configure-the-sdk"></a>

## 配置 SDK

```python
# 使用指定的 tracer provider 并记录内容。
client = Anthropic(
    open_telemetry={"tracer_provider": provider, "traces": {"content_mode": "content"}}
)

# 为单个客户端关闭 span。
quiet_client = Anthropic(open_telemetry=False)

# 为单次调用设置会话 ID。with_options() 返回客户端的副本，并且
# 会替换整个选项，因此请以 client.open_telemetry 为基础。
message = client.with_options(
    open_telemetry={**client.open_telemetry, "conversation_id": "conv_42"}
).messages.create(
    model="claude-opus-5-5",
    max_tokens=1024,
    messages=[{"role": "user", "content": "Hello, Claude"}],
)
```

<a id="connect-api-spans-to-your-own-traces"></a>

## 将 API span 接入你自己的追踪

在你自己的一个 span 内调用 SDK。这样，你的 span 会包含 SDK span，而 SDK span 又会包含 API span。

```python
from opentelemetry import trace

tracer = trace.get_tracer("my-service")

with tracer.start_as_current_span("summarize_issues"):
    client.beta.sessions.events.send(
        session.id,
        events=[{"type": "user.message", "content": [{"type": "text", "text": "Summarize the open issues"}]}],
    )
```

如果使用原始 HTTP 或其他客户端，请将当前活动 span 的追踪上下文注入请求头：

```python
import os

from opentelemetry.trace.propagation.tracecontext import TraceContextTextMapPropagator

headers = {
    "x-api-key": os.environ["ANTHROPIC_API_KEY"],
    "anthropic-version": "2026-10-21",
    "content-type": "application/json",
}
TraceContextTextMapPropagator().inject(headers)  # 为当前活动的 span 添加 traceparent
```

完成 SDK 配置后，如果之前还没有提出可配置 Claude API 追踪，请在 `shared/opentelemetry.md` -> SDK 追踪与 API 追踪一节所指明的情况下提出。

<!-- 本文件基于 Anthropic Skills 进行简体中文本地化。 -->
