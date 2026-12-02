<a id="opentelemetry-tracing---php"></a>

# OpenTelemetry 追踪 - PHP

这是 `shared/opentelemetry.md` 中各步骤对应的代码。请先阅读该文件，其中介绍了添加追踪前需要检查的事项、安装表、选项表、内容模式、API 追踪及其数据去向，以及 span 参考。

<a id="register-a-tracer-provider"></a>

## 注册 tracer provider

此示例将每个 span 打印到控制台。请在首次需要追踪的调用之前注册 tracer provider。

```php
use Anthropic\Client;
use OpenTelemetry\API\Trace\Propagation\TraceContextPropagator;
use OpenTelemetry\SDK\Sdk;
use OpenTelemetry\SDK\Trace\SpanExporter\ConsoleSpanExporterFactory;
use OpenTelemetry\SDK\Trace\SpanProcessor\SimpleSpanProcessor;
use OpenTelemetry\SDK\Trace\TracerProvider;

$tracerProvider = new TracerProvider(
    new SimpleSpanProcessor((new ConsoleSpanExporterFactory())->create()),
);
Sdk::builder()
    ->setTracerProvider($tracerProvider)
    // 在代码中构建时，OpenTelemetry for PHP 也不会注册任何 propagator。
    ->setPropagator(TraceContextPropagator::getInstance())
    ->buildAndRegisterGlobal();

$client = new Client();
```

<a id="configure-the-sdk"></a>

## 配置 SDK

```php
// 使用指定的 tracer provider 并记录内容。
$client = new Client(
    openTelemetry: ['tracerProvider' => $tracerProvider, 'traces' => ['contentMode' => 'content']],
);

// 关闭某个客户端的 span。
$quietClient = new Client(openTelemetry: false);

// 在某次调用的请求选项中设置会话 ID。
$message = $client->messages->create(
    maxTokens: 1024,
    messages: [['role' => 'user', 'content' => 'Hello, Claude']],
    model: 'claude-opus-5-5',
    requestOptions: ['openTelemetry' => ['conversationId' => 'conv_42']],
);
```

<a id="connect-api-spans-to-your-own-traces"></a>

## 将 API span 接入你自己的 trace

在你自己的某个 span 内调用 SDK，这样你的 span 就会包含 SDK span，而 SDK span 又会包含 API span。

```php
use OpenTelemetry\API\Globals;

$tracer = Globals::tracerProvider()->getTracer('my-service');
$span = $tracer->spanBuilder('summarize_issues')->startSpan();
$scope = $span->activate();

try {
    $client->beta->sessions->events->send(
        $session->id,
        events: [
            [
                'type' => 'user.message',
                'content' => [['type' => 'text', 'text' => 'Summarize the open issues']],
            ],
        ],
    );
} finally {
    $scope->detach();
    $span->end();
}
```

如果未使用 SDK（直接发送 HTTP 请求或使用其他客户端），请将当前活动 span 的追踪上下文注入请求标头：

`TraceContextPropagator::getInstance()->inject($headers)`

完成 SDK 配置后，如果尚未提出配置 Claude API 追踪的建议，请在 `shared/opentelemetry.md` -> SDK 追踪与 API 追踪一节指定的位置提出这一建议。

<!-- 本文件基于 Anthropic Skills 进行简体中文本地化。 -->
