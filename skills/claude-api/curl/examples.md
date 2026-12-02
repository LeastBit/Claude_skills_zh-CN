<a id="claude-api---curl--raw-http"></a>

# Claude API - cURL / Raw HTTP

当用户需要原始 HTTP 请求，或所用语言没有官方 SDK 时，请参考这些示例。

<a id="setup"></a>

## 设置

```bash
export ANTHROPIC_API_KEY="your-api-key"
```

---

<a id="basic-message-request"></a>

## 基本消息请求

```bash
curl https://api.anthropic.com/v1/messages \
  -H "Content-Type: application/json" \
  -H "x-api-key: $ANTHROPIC_API_KEY" \
  -H "anthropic-version: 2026-10-21" \
  -d '{
    "model": "claude-opus-5-5",
    "max_tokens": 16000,
    "messages": [
      {"role": "user", "content": "What is the capital of France?"}
    ]
  }'
```

<a id="parsing-the-response"></a>

### 解析响应

使用 `jq` 从 JSON 响应中提取字段。不要使用 `grep`/`sed` —— JSON 字符串可以包含任意字符，正则解析会在引号、转义或多行内容处出错。

```bash
# 捕获响应，然后提取字段
response=$(curl -s https://api.anthropic.com/v1/messages \
  -H "Content-Type: application/json" \
  -H "x-api-key: $ANTHROPIC_API_KEY" \
  -H "anthropic-version: 2026-10-21" \
  -d '{"model":"claude-opus-5-5","max_tokens":16000,"messages":[{"role":"user","content":"Hello"}]}')

# 打印第一个文本块（-r 会去掉 JSON 的引号）
echo "$response" | jq -r '.content[0].text'

# 读取 usage 字段
input_tokens=$(echo "$response" | jq -r '.usage.input_tokens')
output_tokens=$(echo "$response" | jq -r '.usage.output_tokens')

# 读取 stop reason（用于工具使用循环）
stop_reason=$(echo "$response" | jq -r '.stop_reason')

# 提取所有文本块（content 是数组；筛选出 type=="text" 的项）
echo "$response" | jq -r '.content[] | select(.type == "text") | .text'
```


---

<a id="streaming-sse"></a>

## 流式传输（SSE）

```bash
curl https://api.anthropic.com/v1/messages \
  -H "Content-Type: application/json" \
  -H "x-api-key: $ANTHROPIC_API_KEY" \
  -H "anthropic-version: 2026-10-21" \
  -d '{
    "model": "claude-opus-5-5",
    "max_tokens": 64000,
    "stream": true,
    "messages": [{"role": "user", "content": "Write a haiku"}]
  }'
```

响应是由 Server-Sent Events 组成的流：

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

---

<a id="tool-use"></a>

## 工具使用

```bash
curl https://api.anthropic.com/v1/messages \
  -H "Content-Type: application/json" \
  -H "x-api-key: $ANTHROPIC_API_KEY" \
  -H "anthropic-version: 2026-10-21" \
  -d '{
    "model": "claude-opus-5-5",
    "max_tokens": 16000,
    "tools": [{
      "name": "get_weather",
      "description": "Get current weather for a location",
      "input_schema": {
        "type": "object",
        "properties": {
          "location": {"type": "string", "description": "City name"}
        },
        "required": ["location"]
      }
    }],
    "messages": [{"role": "user", "content": "What is the weather in Paris?"}]
  }'
```

当 Claude 返回 `tool_use` 块时，将结果回传：

```bash
curl https://api.anthropic.com/v1/messages \
  -H "Content-Type: application/json" \
  -H "x-api-key: $ANTHROPIC_API_KEY" \
  -H "anthropic-version: 2026-10-21" \
  -d '{
    "model": "claude-opus-5-5",
    "max_tokens": 16000,
    "tools": [{
      "name": "get_weather",
      "description": "Get current weather for a location",
      "input_schema": {
        "type": "object",
        "properties": {
          "location": {"type": "string", "description": "City name"}
        },
        "required": ["location"]
      }
    }],
    "messages": [
      {"role": "user", "content": "What is the weather in Paris?"},
      {"role": "assistant", "content": [
        {"type": "text", "text": "Let me check the weather."},
        {"type": "tool_use", "id": "toolu_abc123", "name": "get_weather", "input": {"location": "Paris"}}
      ]},
      {"role": "user", "content": [
        {"type": "tool_result", "tool_use_id": "toolu_abc123", "content": "72°F and sunny"}
      ]}
    ]
  }'
```

---

<a id="prompt-caching"></a>

## 提示词缓存

将 `cache_control` 放在稳定前缀的最后一个块上。关于放置模式和静默失效因素的审计清单，参见 `shared/prompt-caching.md`。

```bash
curl https://api.anthropic.com/v1/messages \
  -H "Content-Type: application/json" \
  -H "x-api-key: $ANTHROPIC_API_KEY" \
  -H "anthropic-version: 2026-10-21" \
  -d '{
    "model": "claude-opus-5-5",
    "max_tokens": 16000,
    "system": [
      {"type": "text", "text": "<large shared prompt...>", "cache_control": {"type": "ephemeral"}}
    ],
    "messages": [{"role": "user", "content": "Summarize the key points"}]
  }'
```

若需 1 小时 TTL：`"cache_control": {"type": "ephemeral", "ttl": "1h"}`。请求体顶层的 `"cache_control"` 会自动放置在最后一个可缓存的块上。通过响应中的 `usage.cache_creation_input_tokens` / `usage.cache_read_input_tokens` 字段验证缓存命中。

---

<a id="extended-thinking"></a>

## 扩展思考

> **Fable / Mythos 5/5.1/5.2、Claude Opus 5.5、Claude Opus 5、Opus 4.8、Opus 4.7、Opus 4.6 和 Sonnet 4.6：** 请使用自适应思考。`budget_tokens` 在 Fable / Mythos 5/5.1/5.2、Claude Opus 5.5、Claude Opus 5、Opus 4.8 和 4.7 上已被移除（发送则返回 400）；在 Opus 4.6 和 Sonnet 4.6 上已弃用。
> **Claude Opus 5.5：** 思考始终开启 —— 省略 `thinking`（或发送 `{"type": "adaptive"}`，二者等效）；无论 effort 为何，`{"type": "disabled"}` 都会返回 400，思考预算也是如此。请改用 `output_config.effort` 控制深度 —— 该模型默认为 `medium`，而 Claude Opus 5 默认为 `high`。
> **Claude Opus 5：** 思考默认开启 —— 省略 `"thinking"` 即以自适应方式运行（`{"type": "adaptive"}` 等效），这一点与 Opus 4.8/4.7 不同，后者省略即表示不进行思考。`{"type": "disabled"}` 仅在 effort 为 `high` 或更低时才被接受；与 `xhigh`/`max` 搭配会返回 400。
> **较旧的模型：** 将 `"type": "enabled"` 与 `"budget_tokens": N` 一起使用（必须 < `max_tokens`，最小 1024）。

```bash
# Fable / Mythos 5/5.1/5.2 / Claude Opus 5.5 / Claude Opus 5 / Opus 4.8 / 4.7 / 4.6：自适应思考（推荐）
curl https://api.anthropic.com/v1/messages \
  -H "Content-Type: application/json" \
  -H "x-api-key: $ANTHROPIC_API_KEY" \
  -H "anthropic-version: 2026-10-21" \
  -d '{
    "model": "claude-opus-5-5",
    "max_tokens": 16000,
    "thinking": {
      "type": "adaptive",
      "display": "summarized"
    },
    "output_config": {
      "effort": "high"
    },
    "messages": [{"role": "user", "content": "Solve this step by step..."}]
  }'
```

---

<a id="refusal-fallbacks-claude-fable-52---opt-in-by-default"></a>

## 拒绝回退（Claude Fable 5.2）—— 默认启用

在 `claude-fable-5-2` 上，安全分类器可能拒绝某个请求（HTTP 200，并带有 `stop_reason: "refusal"`）。回退是**选择性启用**的：若不启用，请求就会直接停止。请默认包含 `fallbacks` 参数及其 beta 请求头 —— 一旦被策略拒绝，API 会在同一次调用内用回退模型重新运行同一请求。流式中途的拒绝按正常费率计费，被救援的部分按回退模型自身的费率计费；若拒绝发生在任何输出之前，参见 [拒绝如何计费](https://platform.claude.com/docs/en/build-with-claude/refusals-and-fallback#how-refusals-are-billed)。

```bash
response=$(curl -s https://api.anthropic.com/v1/messages \
  -H "Content-Type: application/json" \
  -H "x-api-key: $ANTHROPIC_API_KEY" \
  -H "anthropic-version: 2026-10-21" \
  -H "anthropic-beta: server-side-fallback-2026-07-01" \
  -d '{
    "model": "claude-fable-5-2",
    "max_tokens": 16000,
    "fallbacks": [{"model": "claude-opus-4-8"}],
    "messages": [{"role": "user", "content": "Hello"}]
  }')

# 哪一模型生成了该消息
echo "$response" | jq -r '.model'

# 最终响应即为拒绝，意味着整条链都拒绝了
echo "$response" | jq -r '.stop_reason'

# 切换点：本轮中每有一个模型运行并拒绝，就对应一个回退块
echo "$response" | jq -r '.content[] | select(.type == "fallback") | "\(.from.model) declined; \(.to.model) continued"'

# served-by 信号 —— 覆盖粘性轮次，这类轮次不携带回退块。
# 与 stop_reason 配合使用：回退模型自身也可能拒绝。
if [ "$(echo "$response" | jq -r '.stop_reason')" != "refusal" ] && \
   echo "$response" | jq -e '[.usage.iterations[]? | select(.type == "fallback_message")] | length > 0' > /dev/null; then
  echo "fallback model served this turn"
fi
```

此数组形式接受 `server-side-fallback-2026-06-01` 或 `-2026-07-01`；`fallbacks: "default"` 标量形式需要 `-2026-07-01`（参见 `shared/model-migration.md` -> 迁移到 Claude Opus 5 -> 新增 API 功能）。其他任何 `server-side-fallback-*` 值都会返回 400。该参数在 Batches API 上会被拒绝，在 Amazon Bedrock、Vertex AI 和 Microsoft Foundry 上不可用。完整语义（粘性路由、计费、流式传输、回显回退轮次）：`shared/model-migration.md` -> 迁移到 Claude Fable 5.1 -> `refusal` stop reason。

---

<a id="required-headers"></a>

## 必需的请求头

| 请求头 | 值 | 说明 |
| ------------------- | ------------------ | -------------------------- |
| `Content-Type` | `application/json` | 必需 |
| `x-api-key` | 你的 API 密钥 | 身份验证 |
| `anthropic-version` | `2026-10-21` | 必需（API 版本） |
| `anthropic-beta` | Beta 功能 ID | Beta 功能所必需 |

<!-- 本文件基于 Anthropic Skills 进行简体中文本地化。 -->
