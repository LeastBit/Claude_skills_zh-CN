<a id="claude-api---php"></a>

# Claude API - PHP

> **注意：**PHP SDK 是 Anthropic 官方的 PHP SDK。可通过 `$client->beta->messages->toolRunner()` 使用 Beta 版工具运行器。`StructuredOutputModel` 类提供结构化输出辅助功能。目前没有可用的 Agent SDK。支持 Bedrock、Vertex AI 和 Foundry 客户端。

<a id="installation"></a>

## 安装

```bash
composer require "anthropic-ai/sdk"
```

<a id="client-initialization"></a>

## 客户端初始化

```php
use Anthropic\Client;

// 从环境变量中读取 ANTHROPIC_API_KEY，或使用其他已配置的凭证，例如 `ant auth login` 配置文件
$client = new Client();
```

<a id="amazon-bedrock"></a>

### Amazon Bedrock

```php
use Anthropic\Bedrock\MantleClient;

// Bedrock 的 Messages API 端点。从环境变量中读取 AWS 凭证。
$client = new MantleClient(awsRegion: 'us-east-1');
```

Bedrock 上的模型 ID 带有 `anthropic.` 前缀，例如 `model: 'anthropic.claude-opus-5-5'`。此客户端不提供 Claude Fable 5.2 和 Claude Mythos 5.2（SKILL.md -> Amazon Bedrock）。

如果使用早于 Claude 4.7 的模型，请将 `anthropic-ai/sdk` 固定在 0.x（`composer require "anthropic-ai/sdk:^0.61"`）。1.0.0 及更高版本会发送 API 版本 `2026-10-21`，Bedrock 仅在使用 Claude 4.7 及更高版本时接受该 API 版本（SKILL.md -> Amazon Bedrock）。

<a id="google-vertex-ai"></a>

### Google Vertex AI

```php
use Anthropic\Vertex;

// 构造函数为私有。此处应使用参数 `location`，而非 `region`。
$client = Vertex\Client::fromEnvironment(
    location: 'us-east5',
    projectId: 'my-project-id',
);
```

<a id="anthropic-foundry"></a>

### Anthropic Foundry

```php
use Anthropic\Foundry;

// 构造函数为私有。必须提供 baseUrl 或 resource。
// 从 ANTHROPIC_FOUNDRY_API_KEY 中读取密钥。
$client = Foundry\Client::fromEnvironment(
    baseUrl: 'https://<resource>.services.ai.azure.com/anthropic/v1',
);
```

---

<a id="basic-message-request"></a>

## 基本消息请求

```php
$message = $client->messages->create(
    model: 'claude-opus-5-5',
    maxTokens: 16000,
    messages: [
        ['role' => 'user', 'content' => 'What is the capital of France?'],
    ],
);

// content 是一个由多态块组成的数组（TextBlock、ToolUseBlock、
// ThinkingBlock）。如果未经块类型检查就访问 content[0] 的 ->text，
// 那么当首个块不是 TextBlock 时就会抛出异常（例如启用扩展思考后，
// 首个块为 ThinkingBlock）。务必先检查块类型：
foreach ($message->content as $block) {
    if ($block->type === 'text') {
        echo $block->text;
    }
}
```

如果只需要第一个文本块：

```php
foreach ($message->content as $block) {
    if ($block->type === 'text') {
        echo $block->text;
        break;
    }
}
```

---

<a id="extended-thinking"></a>

## 扩展思考

**Claude 4.6 及更高版本的模型推荐使用自适应思考模式。** Claude 会动态决定何时思考以及思考的深度。

```php
use Anthropic\Messages\ThinkingBlock;

$message = $client->messages->create(
    model: 'claude-opus-5-5',
    maxTokens: 16000,
    thinking: ['type' => 'adaptive', 'display' => 'summarized'], // display opt-in: default is omitted (empty thinking text) on Fable 5/5.1/5.2, Mythos 5/5.1/5.2, Claude Opus 5.5, Claude Opus 5, Opus 4.8/4.7, Claude Sonnet 5.5, and Claude Sonnet 5
    messages: [
        ['role' => 'user', 'content' => 'Solve: 27 * 453'],
    ],
);

// 在 content 中，一个或多个 ThinkingBlock 位于 TextBlock 之前
foreach ($message->content as $block) {
    if ($block instanceof ThinkingBlock) {
        echo "Thinking:\n{$block->thinking}\n\n";
        // $block->signature 是一个不透明字符串。如果需要
        // 在多轮对话中传回思考块，请原样保留该字符串
    } elseif ($block->type === 'text') {
        echo "Answer: {$block->text}\n";
    }
}
```

> **Fable / Mythos 5/5.1/5.2、Claude Opus 5.5、Claude Opus 5、Opus 4.8、Opus 4.7、Opus 4.6 和 Sonnet 4.6：**使用自适应思考模式（见上文）。Fable / Mythos 5/5.1/5.2、Claude Opus 5.5、Claude Opus 5、Opus 4.8 和 4.7 已移除 `['type' => 'enabled', 'budgetTokens' => N]`（发送时会返回 400）。Opus 4.6 和 Sonnet 4.6 已弃用该设置。
> **Claude Opus 5.5：**思考始终开启。省略 `thinking:` 即可（发送 `['type' => 'adaptive']` 的效果相同）。无论 effort 取何值，发送 `['type' => 'disabled']` 或设置思考预算都会返回 400。请通过 `outputConfig:` effort 控制思考深度。此模型的默认值为 `medium`，Claude Opus 5 的默认值为 `high`。
> **Claude Opus 5：**思考默认开启。省略 `thinking:` 时会使用自适应思考模式（发送 `['type' => 'adaptive']` 的效果相同），而在 Opus 4.8/4.7 中，省略该参数会关闭思考。仅当 effort 为 `high` 或更低时才接受 `['type' => 'disabled']`。将其与 `xhigh`/`max` 搭配使用会返回 400。
> **较早的模型：**使用 `thinking: ['type' => 'enabled', 'budgetTokens' => N]`（预算必须 < `maxTokens`，最小值为 1024）。

也可以用 `$block->type === 'thinking'` 进行检查。`instanceof` 可帮助 PHPStan 缩小类型范围。

---

<a id="prompt-caching"></a>

## 提示词缓存

`system:` 接受一个文本块数组。在最后一个块上设置 `cacheControl`。通常采用数组形状语法（键使用 camelCase）。有关设置位置的常见用法和静默导致缓存失效的因素的核查清单，请参阅 `shared/prompt-caching.md`。

```php
$message = $client->messages->create(
    model: 'claude-opus-5-5',
    maxTokens: 16000,
    system: [
        ['type' => 'text', 'text' => $longSystemPrompt, 'cacheControl' => ['type' => 'ephemeral']],
    ],
    messages: [['role' => 'user', 'content' => 'Summarize the key points']],
);
```

如需将 TTL 设为 1 小时，请使用 `'cacheControl' => ['type' => 'ephemeral', 'ttl' => '1h']`。`messages->create(...)` 还提供顶层 `cacheControl:`，会自动应用于最后一个可缓存的块。

通过 `$message->usage->cacheCreationInputTokens` / `$message->usage->cacheReadInputTokens` 确认是否命中缓存。

---

<a id="stop-details"></a>

## 停止详情

当 `stopReason` 为 `'refusal'` 时，响应会包含结构化的 `stopDetails`：

```php
if ($message->stopReason === 'refusal' && $message->stopDetails !== null) {
    echo "Category: " . $message->stopDetails->category . "\n";     // 例如 "cyber"、"bio"、"reasoning_extraction"、"frontier_llm" 或 null，完整取值列表请参阅文档
    echo "Explanation: " . $message->stopDetails->explanation . "\n";
}
```

**拒绝时的回退机制（Claude Fable 5.2）：默认显式启用。**回退机制需要显式启用。未启用时，被拒绝的请求会直接停止。新的 `claude-fable-5-2` 代码应默认在 Beta 消息调用中加入服务端参数 `fallbacks`（Beta 请求头为 `server-side-fallback-2026-07-01`，回退模型为 `claude-opus-4-8`）。具体的 PHP 绑定，以及服务提供商缺少服务端支持时使用的客户端中间件，均未在此处说明。请从 `shared/live-sources.md` 获取 PHP SDK 仓库中的 `examples/`。完整的行为说明见 `shared/model-migration.md` -> 迁移到 Claude Fable 5.1 -> `refusal` 停止原因。

---

<a id="error-type"></a>

## 错误类型

`APIStatusException` 提供 `->type` 属性，可用于在程序中对错误进行分类：

```php
try {
    $client->messages->create(...);
} catch (\Anthropic\Core\Exceptions\APIStatusException $e) {
    echo $e->type?->value;  // "rate_limit_error"、"overloaded_error" 等。
}
```

<!-- 本文件基于 Anthropic Skills 进行简体中文本地化。 -->
