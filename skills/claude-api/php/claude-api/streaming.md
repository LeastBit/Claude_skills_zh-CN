<a id="streaming---php"></a>

# 流式响应 - PHP

<a id="streaming"></a>

## 流式响应

> **需要 SDK v0.5.0 或更高版本。** v0.4.0 及更早版本使用单个 `$params` 数组，使用命名参数调用时会抛出 `Unknown named parameter $model`。升级命令为 `composer require "anthropic-ai/sdk"`

```php
use Anthropic\Messages\RawContentBlockDeltaEvent;
use Anthropic\Messages\TextDelta;

$stream = $client->messages->createStream(
    model: 'claude-opus-5-5',
    maxTokens: 64000,
    messages: [
        ['role' => 'user', 'content' => 'Write a haiku'],
    ],
);

foreach ($stream as $event) {
    if ($event instanceof RawContentBlockDeltaEvent && $event->delta instanceof TextDelta) {
        echo $event->delta->text;
    }
}
```

---

<!-- 本文件基于 Anthropic Skills 进行简体中文本地化。 -->
