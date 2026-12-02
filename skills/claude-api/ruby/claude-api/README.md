<a id="claude-api---ruby"></a>

# Claude API - Ruby

> **注意：**Ruby SDK 支持 Claude API。可通过 `client.beta.messages.tool_runner()` 使用处于 beta 阶段的工具运行器。Agent SDK 目前尚不支持 Ruby。

<a id="installation"></a>

## 安装

```bash
gem install anthropic
```

<a id="client-initialization"></a>

## 初始化客户端

```ruby
require "anthropic"

# 默认方式（使用 ANTHROPIC_API_KEY 环境变量）
client = Anthropic::Client.new

# 显式指定 API 密钥
client = Anthropic::Client.new(api_key: "your-api-key")
```

---

<a id="basic-message-request"></a>

## 基本消息请求

```ruby
message = client.messages.create(
  model: :"claude-opus-5-5",
  max_tokens: 16000,
  messages: [
    { role: "user", content: "What is the capital of France?" }
  ]
)
# content 是由多态块对象（TextBlock、ThinkingBlock、
# ToolUseBlock 等）组成的数组。.type 是 Symbol，应与 :text 比较，而非 "text"。
# 对非 TextBlock 条目调用 .text 会引发 NoMethodError。
message.content.each do |block|
  puts block.text if block.type == :text
end
```

---

<a id="extended-thinking"></a>

## 扩展思考

> **Fable / Mythos 5/5.1/5.2、Claude Opus 5.5、Claude Opus 5、Opus 4.8、Opus 4.7 和 Sonnet 4.6：**使用自适应思考。Fable / Mythos 5/5.1/5.2、Claude Opus 5.5、Claude Opus 5、Opus 4.8 和 4.7 已移除 `budget_tokens`（发送该参数会返回 400）。Opus 4.6 和 Sonnet 4.6 已弃用该参数。
> **Claude Opus 5.5：**思考始终开启。省略 `thinking`（也可以发送效果等同的 `{ type: "adaptive" }`）。无论 effort 设为何值，发送 `{ type: "disabled" }` 或指定思考预算都会返回 400。请改用 `output_config.effort` 控制思考深度。此模型的默认值为 `medium`，Claude Opus 5 的默认值则为 `high`。
> **Claude Opus 5：**默认开启思考。省略 `thinking:` 时会使用自适应思考（发送 `{ type: "adaptive" }` 的效果相同）。在 Opus 4.8/4.7 中，省略该参数则不会启用思考。只有当 effort 为 `high` 或更低时才接受 `{ type: "disabled" }`，与 `xhigh`/`max` 一起使用会返回 400。
> **较早的模型：**使用 `thinking: { type: "enabled", budget_tokens: N }`（必须小于 `max_tokens`，最小值为 1024）。

```ruby
message = client.messages.create(
  model: :"claude-opus-5-5",
  max_tokens: 16000,
  thinking: { type: "adaptive" },
  messages: [{ role: "user", content: "Solve: 27 * 453" }]
)

message.content.each do |block|
  case block.type
  when :thinking then puts "Thinking: #{block.thinking}"
  when :text then puts "Response: #{block.text}"
  end
end
```

---

<a id="prompt-caching"></a>

## 提示词缓存

`system_:`（末尾的下划线用于避免遮蔽 `Kernel#system`）接收文本块数组。在最后一个块上设置 `cache_control`。通过 `OrHash` 类型别名可以使用普通 Hash。有关设置位置的常见做法和排查缓存静默失效的核查清单，请参阅 `shared/prompt-caching.md`。

```ruby
message = client.messages.create(
  model: :"claude-opus-5-5",
  max_tokens: 16000,
  system_: [
    { type: "text", text: long_system_prompt, cache_control: { type: "ephemeral" } }
  ],
  messages: [{ role: "user", content: "Summarize the key points" }]
)
```

若要将 TTL 设为 1 小时，请使用 `cache_control: { type: "ephemeral", ttl: "1h" }`。`messages.create` 还提供顶层的 `cache_control:`，会自动将缓存设置应用到最后一个可缓存块。

通过 `message.usage.cache_creation_input_tokens` / `message.usage.cache_read_input_tokens` 验证缓存命中情况。

---

<a id="stop-details"></a>

## 停止详情

当 `stop_reason` 为 `:refusal` 时，响应中会包含结构化的 `stop_details`：

```ruby
if message.stop_reason == :refusal && message.stop_details
  puts "Category: #{message.stop_details.category}"     # 例如 :cyber、:bio、:reasoning_extraction、:frontier_llm 或 nil。完整取值列表请参阅文档。
  puts "Explanation: #{message.stop_details.explanation}"
end
```

**拒绝时的回退机制（Claude Fable 5.2）：默认主动启用。**回退机制需要显式启用。未启用时，请求一旦被拒绝就会直接停止。新编写的 `claude-fable-5-2` 代码应默认包含服务端参数 `fallbacks`（在 beta messages 调用中使用 beta 请求头 `server-side-fallback-2026-07-01`、`fallbacks: [{model: "claude-opus-4-8"}]`）。本文未记录具体的 Ruby 绑定，也未介绍服务提供商不支持服务端回退时使用的客户端中间件。请从 `shared/live-sources.md` 获取 Ruby SDK 仓库中的 `examples/`。完整语义见 `shared/model-migration.md` -> 迁移到 Claude Fable 5.1 -> `refusal` 停止原因。

---

<a id="beta-features"></a>

## Beta 功能

`betas:` 仅在 `client.beta.messages.create` 上有效，在非 beta 路径上无效。

<a id="task-budgets"></a>

### 任务预算

```ruby
response = client.beta.messages.create(
  model: :"claude-opus-5-5",
  max_tokens: 16000,
  output_config: { task_budget: { type: :tokens, total: 64_000 } },
  tools: [...],
  messages: [...],
  betas: ["task-budgets-2026-03-13"]
)
```

---

<a id="error-type"></a>

## 错误类型

`APIStatusError` 提供 `.type` 字段，可用代码对错误进行分类：

```ruby
begin
  client.messages.create(...)
rescue Anthropic::Errors::APIStatusError => e
  puts e.type  # :rate_limit_error、:overloaded_error 等。
end
```

<!-- 本文件基于 Anthropic Skills 进行简体中文本地化。 -->
