<a id="http-error-codes-reference"></a>

# HTTP 错误代码参考

本文件记录 Claude API 返回的 HTTP 错误代码、其常见原因以及处理方式。特定语言的错误处理示例，请参见 `python/` 或 `typescript/` 文件夹。

<a id="error-code-summary"></a>

## 错误代码摘要

| 代码 | 错误类型 | 可重试 | 常见原因 |
| ---- | ----------------------- | --------- | ------------------------------------ |
| 400 | `invalid_request_error` | 否 | 请求格式或参数无效 |
| 401 | `authentication_error` | 否 | API 密钥无效或缺失 |
| 402 | `billing_error` | 否 | 计费或支付问题 |
| 403 | `permission_error` | 否 | 该凭证无权执行此操作 |
| 404 | `not_found_error` | 否 | 端点未知，或模型不存在、你的组织不可用 |
| 413 | `request_too_large` | 否 | 请求超出大小限制 |
| 429 | `rate_limit_error` | 是，支出上限导致的 429 除外 | 请求过多，或达到月度支出上限 |
| 500 | `api_error` | 是 | Anthropic 服务问题 |
| 529 | `overloaded_error` | 是 | API 暂时过载 |

<a id="detailed-error-information"></a>

## 详细错误信息

<a id="400-bad-request"></a>

### 400 Bad Request

**Causes:**

- 请求体中的 JSON 格式错误
- 缺少必需参数（`model`、`max_tokens`、`messages`）
- 参数类型无效（例如本应为整数却传入字符串）
- messages 数组为空
- messages 未按 user/assistant 交替
- `anthropic-beta` 值不存在，或未为你的组织启用。两种情况返回相同的消息：``Unexpected value(s) `<value>` for the `anthropic-beta` header.``

**示例错误：**

```json
{
  "type": "error",
  "error": {
    "type": "invalid_request_error",
    "message": "messages: roles must alternate between \"user\" and \"assistant\""
  },
  "request_id": "req_011CSHoEeqs5C35K2UUqR7Fy"
}
```

**修复：** 发送前校验请求结构。检查：

- `model` 是有效的模型 ID
- `max_tokens` 是正整数
- `messages` 数组非空且交替正确

---

<a id="401-unauthorized"></a>

### 401 Unauthorized

**Causes:**

- 缺少 `x-api-key` 头或 `Authorization` 头
- API 密钥格式无效
- API 密钥已被撤销或删除
- 通过 `x-api-key` 而非 `Authorization: Bearer` 发送了 OAuth bearer token
- 同时设置了 `ANTHROPIC_API_KEY` 和 `ANTHROPIC_AUTH_TOKEN` —— API 密钥优先于 token（部分较老的 SDK 主版本会同时发送两个头），因此即使 token 有效，过期的密钥也会导致失败；请取消设置你无意使用的那个

**修复：** 设置 `ANTHROPIC_API_KEY`，或运行 `ant auth login` 并保持客户端构造函数为空。使用 OAuth token 进行原始 HTTP 请求时，请使用 `Authorization: Bearer <token>`（而非 `x-api-key:`）；如果仍返回 401，请参见 `shared/anthropic-cli.md`。

---

<a id="403-forbidden"></a>

### 403 Forbidden

**Causes:**

- 该凭证所属的组织或工作区无权执行此操作。
- 该请求因访问要求（例如区域限制或身份验证）而被阻止，而你的组织原本可以使用该模型。消息中会说明该如何处理。
- 少数情况下，模型服务器会拒绝已通过 API 访问检查的请求。消息为 `Access to this model requires an access grant your request does not have.`

你的组织无法使用的模型通常返回 404，而不是 403（见下文）。你的组织未启用的 beta 头会返回 400。

**修复：** 在 Console 中检查你的组织的访问权限和工作区设置。

---

<a id="404-not-found"></a>

### 404 Not Found

**Causes:**

- 模型 ID 拼写错误（例如写成 `claude-sonnet-4.6` 而非 `claude-sonnet-4-6`）
- 使用了已退役的模型 ID（参见 `shared/models.md`）
- 模型 ID 存在，但你的组织不可用
- API 端点无效

不存在的模型与你的组织无法使用的模型返回相同的响应：`not_found_error`，消息以 `model: <id>` 开头。对于无法使用该模型的调用方，API 不会透露该模型是否存在。

**修复：** 使用模型文档中的确切模型 ID。你可以使用别名（例如 `claude-opus-5-5`）。要查看你的组织可以使用哪些模型，请调用 `GET /v1/models`。

---

<a id="413-request-too-large"></a>

### 413 Request Too Large

**Causes:**

- 请求体超出最大大小
- 图像数据过大

**修复：** 减小输入大小 —— 截断对话历史、压缩或调整图像尺寸，或将大文档拆分成块。

输入超出模型的上下文窗口属于另一种错误：400 `invalid_request_error`（`prompt is too long`）。

---

<a id="400-validation-errors"></a>

### 400 校验错误

部分 400 错误专门与参数校验相关：

- `max_tokens` 超出模型限制
- 在 API 版本 `2023-06-01` 上：`temperature` 值无效（必须为 0.0-1.0）
- 在 API 版本 `2026-10-21` 上：任何 `temperature`、`top_p` 或 `top_k`（所有模型）、直接在 `assistant` 消息中使用 `document` 块，或在 `user` 消息中使用 `citations` 非空的 `text` 块 —— 参见 `shared/api-version-migration.md`
- 扩展思考中 `budget_tokens` >= `max_tokens`
- 工具定义 schema 无效

**Claude Opus 5.5 / Claude Opus 5 / Fable 5/5.1/5.2 / Opus 4.8 / 4.7 上的模型特定 400：**

- `temperature`、`top_p`、`top_k` 已被移除 —— 发送其中任何一个都会返回 400。请删除该参数；参见 `shared/model-migration.md` -> Per-SDK Syntax Reference。
- `thinking: {type: "enabled", budget_tokens: N}` 已被移除 —— 发送它会返回 400。请改用 `thinking: {type: "adaptive"}`。
- **Claude Opus 5：** 当 `effort` 为 `xhigh` 或 `max` 时，`thinking: {type: "disabled"}` 会返回 400 —— 在 `high` 或更低时会被接受。思考默认开启，因此省略该参数会运行自适应思考，而不是将其禁用。
- **Fable 5/5.1/5.2、Mythos 5/5.1/5.2：** 显式指定 `thinking: {type: "disabled"}` 在任何 effort 下都会返回 400（在 Opus 4.8/4.7 上会被接受）。请完全省略 `thinking` 参数。
- **Fable 5/5.1/5.2、Mythos 5/5.1/5.2：** 如果组织或工作区设置为零数据保留（ZDR）—— 或任何低于所需 30 天的保留期 —— 那么对这些模型的**所有**请求都会返回 `400 invalid_request_error`（"In order to access this model, your organization or workspace must have data retention enabled."），即使请求负载完全有效；只有在 Anthropic 明确授权时才可使用 ZDR。在调试请求体之前，请先检查保留配置。
- **Claude Opus 5.5：** 在所有 effort 级别下，`thinking: {type: "disabled"}` 或 `{type: "enabled", budget_tokens: N}` 都会返回 400 `"thinking.type.disabled" is not supported for this model. Use "thinking.type.adaptive" and "output_config.effort" to control thinking behavior.`（预算形式对应 `"thinking.type.enabled"`）。请省略 `thinking` 并调低 `output_config.effort`。在 Claude API 上，类型为 `computer_20251124` 的 `tools` 条目会返回 400 `'claude-opus-5-5' does not support tool types: computer_20251124.`，后面会列出 `Did you mean one of` 和接受的类型。请改为声明 `{type: "computer_toolset_20260801"}`（无需 beta 请求头，也无需 `name` / 显示尺寸）。参见 `shared/model-migration.md` -> 迁移到 Claude Opus 5.5。
- **Claude Haiku 5.5：** `thinking: {type: "enabled", budget_tokens: N}`、非默认的 `temperature` / `top_p`（以及任何 `top_k`；在 API 版本 `2026-10-21` 上，这三个参数中的任意一个只要设置了值）和 assistant 预填内容都会返回 400（Claude Haiku 4.5 在所有 API 版本上都接受 `budget_tokens` 和预填内容，仅在 `2023-06-01` 上接受采样参数）。`fallbacks` 列表会返回 400（无服务端回退）。当 `effort` 为 `xhigh` 或 `max` 时，`thinking: {type: "disabled"}` 会返回 400，只有在 `high` 或更低级别时才会被接受。关闭 thinking 时，按消息更改 effort 也会返回 400。在 Claude API 和 Google Cloud 上，类型为 `computer_20250124` 的 `tools` 条目会返回 400，请发送 `computer_toolset_20260801`。参见 `shared/model-migration.md` -> 迁移到 Claude Haiku 5.5。
- **Claude Fable 5.2 / Claude Mythos 5.2 / Claude Fable 5.1 / Claude Mythos 5.1 / Claude Opus 5.5 / Claude Sonnet 5.5：** `tool_choice: {type: "any"}` 或 `{type: "tool", name: ...}` 会返回 400 `tool_choice: type "tool" and "any" are not supported for this model.`，在 `count_tokens` 和 Batches 上也是如此。请使用 `{type: "auto"}` 并在提示词中加入指令（参数须符合 schema 时使用 `strict: true`），或使用结构化输出。
- **Claude Sonnet 5.5：** `thinking: {type: "disabled"}` 会返回 400 `To turn thinking off on this model, send "thinking": {"type": "between_tools"} instead of {"type": "disabled"}. The model does not think before responding. The short updates it writes between tool calls come back as thinking blocks.`。请发送 `{type: "between_tools"}` 关闭 thinking，或保持 thinking 开启并调低 effort。`between_tools` 在以下情况下也会返回 400：effort 为 `xhigh` / `max` 时（`output_config.effort 'xhigh' is not supported when thinking is disabled on this model. Use effort 'high' or below, or enable thinking.`），与 `display`、`budget_tokens` 或 `block_binding` 同时使用时，按消息更改 effort 时（`messages.N: output_config.effort 'low' differs from the 'high' in effect before it; ...`），以及在任何其他模型上使用时（`"thinking.type.between_tools" is not supported for this model.`）。在 Claude API 和 Google Cloud 上，`computer_20251124` 工具会返回 400 `'claude-sonnet-5-5' does not support tool types: computer_20251124.`，请声明 `{type: "computer_toolset_20260801"}`（Amazon Bedrock 仍接受旧版工具）。当执行模型为 Claude Sonnet 5.5 时，如果 advisor 工具的 `model` 为 Claude Opus 4.8、Claude Opus 4.7、Claude Opus 4.6、Claude Sonnet 5 或 Sonnet 4.6，就会返回 400。下一条中的历史记录编辑检查也适用于 Claude Sonnet 5.5 的 thinking 块，新账户默认强制执行这项检查。`block_binding` 仅在 thinking 开启时才会被接受。参见 `shared/model-migration.md` -> 迁移到 Claude Sonnet 5.5。
- **Claude Fable 5.2 / Claude Mythos 5.2 / Claude Fable 5.1 / Claude Mythos 5.1 / Claude Opus 5.5 的 thinking 保留和历史记录编辑检查（适用于 Claude Fable 5.2 和 Claude Mythos 5.2 的所有账户，也适用于 Claude API、Vertex 和 Foundry 上 Claude Mythos 5.1 的所有账户，但 Amazon Bedrock 上的 Claude Mythos 5.1 默认不执行此检查；其余情况下，各平台上于 2026-08-31 当日或之后创建的新账户，以及任何设置了 `prefix_mismatch_behavior` 的请求，均适用此检查）：** ``messages.N.content.M: Invalid `signature` in `thinking` block. The block is bound to a different conversation. Remove the block, or set `thinking.block_binding.prefix_mismatch_behavior` to "drop_block".``（如果未发送 beta 请求头，还会附带一句话指出该请求头，也可能再附带一句话指出第一条发生变化的消息）表示，自该 thinking 块生成以来，系统提示词、工具列表或某条较早的消息发生了变化。使用相同的请求体重试始终无法消除此错误，`count_tokens` 也会返回相同的 400。（在 Message Batches API 中，如果该设置*未设置*，默认会丢弃未通过检查的块，批处理条目仍可继续处理。只有设置了 `prefix_mismatch_behavior: "error"`，批处理条目才会以 `errored` 失败。）移除错误中指出的块及其后的所有 thinking 块，然后重试一次，或在 beta `thinking-binding-controls-2026-08-01` 下带上 `thinking.block_binding.prefix_mismatch_behavior: "drop_block"` 重新发送（此 beta 功能在 Claude API、Claude Platform on AWS、Bedrock 和 Vertex 上可用，Foundry 尚未确认，见 `shared/platform-availability.md`。如果未发送该请求头，使用此字段会返回以 `block_binding: Extra inputs are not permitted` 结尾的 400 错误）。随后修正运行框架，使其停止编辑历史记录（参见 `shared/model-migration.md` -> 从 Claude Fable 5 迁移到 Claude Fable 5.1）。如果错误以同样的子句开头，但*没有*包含“bound to a different conversation”的句子，就表示签名已被篡改，无论该设置为何值，都会返回 400。

**在较早的模型（Opus 4.6 及更早版本）上使用扩展思考时的常见错误：**

```
# 错误：budget_tokens 必须 < max_tokens
thinking: budget_tokens=10000, max_tokens=1000  -> Error!

# Correct
thinking: budget_tokens=10000, max_tokens=16000
```

---

<a id="429-rate-limited"></a>

### 429 请求受限

**Causes:**

- 超出每分钟请求数（RPM）限制
- 超出每分钟输入 token 数（ITPM）或每分钟输出 token 数（OTPM）限制
- 已达到当前用量层级的月度支出上限（没有 `retry-after` 响应头，恢复访问前重试都会失败。在 Messages API 上，`error.details.error_code` 为 `enforced_spend_limit_reached`）

**需要检查的响应头：**

- `retry-after` 表示重试前需等待的秒数
- `x-ratelimit-limit-*` 表示你的限额
- `x-ratelimit-remaining-*` 表示剩余配额

**修复方法：** Anthropic SDK 会使用指数退避自动重试返回 429 和 5xx 错误的请求（默认值为 `max_retries=2`）。如需自定义重试行为，请参阅相应编程语言的错误处理示例。

---

<a id="500-internal-server-error"></a>

### 500 服务器内部错误

**Causes:**

- Anthropic 服务暂时出现问题
- API 处理过程中的程序错误

**修复方法：** 使用指数退避重试。如果问题持续存在，请查看 [status.anthropic.com](https://status.anthropic.com)。

---

<a id="529-overloaded"></a>

### 529 服务过载

**Causes:**

- API 请求量过大
- 已达到服务容量上限

**修复方法：** 使用指数退避重试。可以考虑换用其他模型（Haiku 的负载通常较低）、将请求分散到不同时间发送，或实现请求排队。

---

<a id="common-mistakes-and-fixes"></a>

## 常见错误及修复方法

| 常见错误 | 返回的错误 | 修复方法 |
| ------------------------------- | ---------------- | ------------------------------------------------------- |
| 在 Claude Opus 5.5 / Claude Opus 5 / Fable 5/5.1/5.2 / Opus 4.8 / 4.7 上使用 `temperature`/`top_p`/`top_k` | 400 | 移除该参数（参见 `shared/model-migration.md`） |
| 在 Claude Opus 5.5 / Claude Opus 5 / Fable 5/5.1/5.2 / Opus 4.8 / 4.7 上使用 `budget_tokens` | 400 | 使用 `thinking: {type: "adaptive"}` |
| 在 Fable 5/5.1/5.2 上使用 `thinking: {type: "disabled"}` | 400 | 完全省略 `thinking` 参数（Opus 4.8/4.7 接受该参数） |
| 组织设置为 ZDR 或数据保留期不足 30 天（Fable 5/5.1/5.2、Mythos 5/5.1/5.2） | 每个请求都返回 400 | 修正组织的数据保留配置，请求载荷本身没有问题 |
| 在 Claude Opus 5.5 上使用 `thinking: {type: "disabled"}` 或 `budget_tokens` | 400 `"thinking.type.disabled" is not supported for this model` | 省略 `thinking`，用 `output_config.effort` 控制思考深度（默认为 `medium`） |
| 在 Claude API 上为 Claude Opus 5.5 使用 `computer_20251124` 工具 | 400 `does not support tool types: computer_20251124` | 使用 `{type: "computer_toolset_20260801"}`（无需 beta 请求头，也无需 `name` / 显示尺寸），并更新 agent 循环以处理成员工具调用 |
| 在 Amazon Bedrock 之外的任何平台上为 Claude Fable 5.2 / Claude Mythos 5.2 使用 `computer_20251124` 工具 | 400 `does not support tool types: computer_20251124` | 使用 `{type: "computer_toolset_20260801"}`（无需 beta 请求头，也无需 `name` / 显示尺寸），并更新 agent 循环以处理成员工具调用 |
| 在 Claude Sonnet 5.5 上使用 `thinking: {type: "disabled"}` | 400 `To turn thinking off on this model, send "thinking": {"type": "between_tools"} ...` | 在 effort 为 `high` 或更低时使用 `{type: "between_tools"}`（不得包含其他 `thinking` 字段，也不得按消息更改 effort），或保持 thinking 开启并调低 effort |
| 在 Claude Haiku 5.5 上使用 `budget_tokens`、非默认的采样参数或 assistant 预填内容（沿用 Haiku 4.5 的代码） | 400 | 使用 `thinking: {type: "adaptive"}` + `output_config.effort`，移除采样参数，让 `messages` 以用户轮次结尾，并使用结构化输出 |
| 在任何其他模型上或在 effort 为 `xhigh` / `max` 时使用 `thinking: {type: "between_tools"}` | 400 | 仅在 effort 为 `high` 或更低时向 Claude Sonnet 5.5 发送该设置，其余情况下省略 `thinking` |
| 在 Claude Fable 5.2 / Claude Mythos 5.2 / Claude Fable 5.1 / Claude Mythos 5.1 / Claude Opus 5.5 / Claude Sonnet 5.5 上使用 `tool_choice` `any` / `tool` | 400 | 使用 `{type: "auto"}` 并在提示词中指定工具名称（参数须符合 schema 时使用 `strict: true`），或使用结构化输出 |
| 重放经过编辑且含有 thinking 块的历史记录（Claude Fable 5.2 / Claude Mythos 5.2 的所有账户；Claude Fable 5.1 / Claude Mythos 5.1 / Claude Opus 5.5 / Claude Sonnet 5.5 / Claude Haiku 5.5 保留 thinking 的情况） | 400 `Invalid signature in thinking block ... bound to a different conversation` | 停止编辑历史记录，保持对话记录只能追加，并通过对话中途发送的 `role: "system"` / 工具变更消息、限定在单轮且始终保留的 `clear_at` 提醒、服务端上下文编辑和仅生成摘要的压缩来处理变更。可尝试恢复一次，移除错误中指出的块及其后的所有 thinking 块（保留文本和工具调用），或使用 `prefix_mismatch_behavior: "drop_block"`（仅在 thinking 开启时可用，且不能与 Claude Sonnet 5.5 的 `between_tools` 同时使用） |
| `thinking.block_binding` 但缺少 `thinking-binding-controls-2026-08-01` | 400 `block_binding: Extra inputs are not permitted` | 在提供 controls beta 的地方发送 beta 头（`shared/platform-availability.md`）；其他情况下移除 `block_binding`并使用 strip-and-retry |
| `budget_tokens` >= `max_tokens`（较旧的模型） | 400 | 确保 `budget_tokens` < `max_tokens` |
| 模型 ID 拼写错误 | 404 | 使用有效的模型 ID，例如 `claude-opus-5-5` |
| 第一条消息为 `assistant` | 400 | 第一条消息必须为 `user` |
| 连续出现相同角色的消息 | 400 | 交替使用 `user` 和 `assistant` |
| 在代码中写入 API key | 401（密钥泄露） | 使用环境变量 |
| 需要自定义重试 | 429/5xx | SDK 会自动重试；可用 `max_retries` 自定义 |

<a id="typed-exceptions-in-sdks"></a>

## SDK 中的类型化异常

**始终使用 SDK 提供的类型化异常类**，而不要通过字符串匹配来检查错误消息。每个 HTTP 状态码在各 SDK 中都对应一个特定的异常类。

<a id="exception-class-names-by-language"></a>

### 各语言的异常类名

| HTTP | Python (`anthropic.*`) / TypeScript (`Anthropic.*`) | Ruby (`Anthropic::Errors::*`) | Java (`com.anthropic.errors.*`) | C# | PHP (`Anthropic\Core\Exceptions\*`) |
|---|---|---|---|---|---|
| 400 | `BadRequestError` | `BadRequestError` | `BadRequestException` | `AnthropicBadRequestException` | `BadRequestException` |
| 401 | `AuthenticationError` | `AuthenticationError` | `UnauthorizedException` | `AnthropicUnauthorizedException` | `AuthenticationException` |
| 403 | `PermissionDeniedError` | `PermissionDeniedError` | `PermissionDeniedException` | `AnthropicForbiddenException` | `PermissionDeniedException` |
| 404 | `NotFoundError` | `NotFoundError` | `NotFoundException` | `AnthropicNotFoundException` | `NotFoundException` |
| 422 | `UnprocessableEntityError` | `UnprocessableEntityError` | `UnprocessableEntityException` | `AnthropicUnprocessableEntityException` | `UnprocessableEntityException` |
| 429 | `RateLimitError` | `RateLimitError` | `RateLimitException` | `AnthropicRateLimitException` | `RateLimitException` |
| >=500 | `InternalServerError` | `InternalServerError` | `InternalServerException` | `Anthropic5xxException` | `InternalServerException` |
| net | `APIConnectionError` | `APIConnectionError` | `AnthropicIoException` | `AnthropicIOException` | `APIConnectionException` |
| base | `APIError`（两者均有）；`APIStatusError`（仅 Python） | `APIStatusError` / `APIError` | `AnthropicServiceException` | `AnthropicApiException` | `APIStatusException` / `APIException` |

Ruby 和 PHP 的类位于专门的 errors 命名空间中——请写 `Anthropic::Errors::RateLimitError` 和 `Anthropic\Core\Exceptions\RateLimitException`（而不是裸写 `Anthropic::RateLimitError`）。C# 中所有 4xx 异常也都继承自 `Anthropic4xxException`。

<a id="catch-most-specific-first-in-a-chain"></a>

### 按链式结构，先捕获最具体的异常

将 `catch`/`except`/`rescue` 子句按从最具体的子类到基类的顺序排列，并为每个需要区别处理的类别单独写一个子句——可重试（429、>=500、网络错误）与不可重试（4xx）。SDK 正是为此为每个状态定义一个独立的类；只用一个宽泛的 catch-all 会丢弃这些信息。

```python
try:
    msg = client.messages.create(...)
except anthropic.NotFoundError as e:          # 404 — 例如模型 ID 错误
    ...
except anthropic.RateLimitError as e:         # 429 — 退避并重试
    ...
except anthropic.APIStatusError as e:         # 其他任何非 2xx 的 HTTP 响应
    print(e.status_code, e.message)
except anthropic.APIConnectionError as e:     # 在收到响应之前发生网络故障
    ...
```

每个 SDK 都采用相同的链式结构：TypeScript `instanceof Anthropic.NotFoundError` -> `RateLimitError` -> `APIConnectionError` -> `APIError`（先检查 `APIConnectionError`，再检查 `APIError`——在 TypeScript SDK 中它是 `APIError` 的子类，而在 Python 中则是同级）；Ruby `rescue Anthropic::Errors::NotFoundError` -> `...::RateLimitError` -> `...::APIStatusError`；Java `catch (NotFoundException) ... catch (RateLimitException) ... catch (AnthropicServiceException)`；C# `catch (AnthropicNotFoundException) ... catch (AnthropicRateLimitException) ... catch (AnthropicApiException)`；PHP `catch (NotFoundException) ... catch (RateLimitException) ... catch (APIStatusException)`。

<a id="go---errorsas-then-branch-on-status"></a>

### Go — 先用 `errors.As`，再按状态分支

Go SDK 对所有非 2xx 响应都返回单一的 `*anthropic.Error`。用 `errors.As` 解包它，然后根据 `StatusCode` 分支：

```go
_, err := client.Messages.New(ctx, params)
if err != nil {
    var apierr *anthropic.Error
    if errors.As(err, &apierr) {
        switch apierr.StatusCode {
        case 404:
            // 模型 ID / 资源错误
        case 429:
            // 退避并重试
        default:
            // 其他 API 错误 — apierr.StatusCode、apierr.RequestID
        }
    } else {
        // 传输层错误（*url.Error 包装 *net.OpError 等）
    }
}
```

<a id="error-type-field"></a>

### 错误 `.type` 字段

所有 `APIStatusError` 子类现在都提供 `.type` 属性（Python：`.type`，TypeScript：`.type`，Java：`.errorType()`，Go：`.Type()`，Ruby：`.type`，PHP：`.type`），返回 API 错误类型字符串（例如 `"invalid_request_error"`、`"authentication_error"`、`"rate_limit_error"`、`"overloaded_error"`）。用它按类型名而不是状态码对错误分类。`"billing_error"` 是 402，`"permission_error"` 是 403。

```python
except anthropic.APIStatusError as e:
    if e.type == "rate_limit_error":
        # 处理限流
    elif e.type == "overloaded_error":
        # 处理过载
```

<!-- 本文件基于 Anthropic Skills 进行简体中文本地化。 -->
