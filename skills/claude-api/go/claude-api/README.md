<a id="claude-api---go"></a>

# Claude API - Go

> **注意：**Go SDK 支持 Claude API，以及通过 `BetaToolRunner` 使用处于 Beta 阶段的工具调用功能。Agent SDK 尚未推出 Go 版本。

<a id="installation"></a>

## 安装

```bash
go get github.com/anthropics/anthropic-sdk-go/v2
```

<a id="client-initialization"></a>

## 客户端初始化

```go
import (
    "github.com/anthropics/anthropic-sdk-go/v2"
    "github.com/anthropics/anthropic-sdk-go/v2/option"
)

// 默认方式（使用 ANTHROPIC_API_KEY 环境变量）
client := anthropic.NewClient()

// 显式指定 API 密钥
client := anthropic.NewClient(
    option.WithAPIKey("your-api-key"),
)
```

---

<a id="model-ids"></a>

## 模型 ID

`anthropic.Model` 是 `string` 的别名，因此直接传入模型 ID `Model: "claude-opus-5-5"` 即可。除非用户另有指定，否则默认使用 Claude Opus 5.5。如果用户要求使用 Fable 或能力最强的模型，请使用 `"claude-fable-5-2"`。如果用户要求使用价格更低的档位，请使用当前一代的 `"claude-sonnet-5-5"` 或 `"claude-haiku-5-5"`（完整的模型解析表见 `shared/models.md`）。

SDK 也提供带类型的 `anthropic.ModelClaude*` 常量，但这些常量的更新滞后于模型发布，因此某个 SDK 版本可能只包含上一代模型的常量。不要仅因为某个模型有对应的带类型常量就选用它。每个模型的字符串 ID 都可在任何 SDK 版本中使用。请先查看 SDK 发布说明，确认当前模型是否有对应的带类型常量。

---

<a id="basic-message-request"></a>

## 基础消息请求

```go
response, err := client.Messages.New(context.Background(), anthropic.MessageNewParams{
    Model:     "claude-opus-5-5",
    MaxTokens: 16000,
    Messages: []anthropic.MessageParam{
        anthropic.NewUserMessage(anthropic.NewTextBlock("What is the capital of France?")),
    },
})
if err != nil {
    log.Fatal(err)
}
for _, block := range response.Content {
    switch variant := block.AsAny().(type) {
    case anthropic.TextBlock:
        fmt.Println(variant.Text)
    }
}
```

---

<a id="thinking"></a>

## 思考

在 `MessageNewParams` 中设置 `Thinking`，以启用 Claude 的内部推理。响应会在最终的 `TextBlock` 之前包含 `ThinkingBlock` 内容。

**对于 Claude 4.6 及以上版本的模型，推荐使用自适应思考模式。** Claude 会动态决定何时思考以及思考的程度。可结合 `effort` 参数调节成本与质量。

源自 `anthropic-sdk-go/message.go`（`ThinkingConfigParamUnion`、`ThinkingConfigAdaptiveParam`）。

```go
// 没有 ThinkingConfigParamOfAdaptive 辅助函数，请构造联合类型的
// 结构体字面量，并直接获取该变体的地址。
// 需显式启用 display。Fable 5/5.1/5.2、Mythos 5/5.1/5.2、Claude Opus 5.5、Claude Opus 5、Opus 4.8/4.7、Claude Sonnet 5.5 和 Claude Sonnet 5 默认省略显示（思考文本为空）。
adaptive := anthropic.ThinkingConfigAdaptiveParam{Display: anthropic.ThinkingConfigAdaptiveDisplaySummarized}
params := anthropic.MessageNewParams{
    Model:     "claude-opus-5-5",
    MaxTokens: 16000,
    Thinking:  anthropic.ThinkingConfigParamUnion{OfAdaptive: &adaptive},
    Messages: []anthropic.MessageParam{
        anthropic.NewUserMessage(anthropic.NewTextBlock("How many r's in strawberry?")),
    },
}

resp, err := client.Messages.New(context.Background(), params)
if err != nil {
    log.Fatal(err)
}

// 在 content 中，ThinkingBlock 块位于 TextBlock 之前
for _, block := range resp.Content {
    switch b := block.AsAny().(type) {
    case anthropic.ThinkingBlock:
        fmt.Println("[thinking]", b.Thinking)
    case anthropic.TextBlock:
        fmt.Println(b.Text)
    }
}
```

> **Fable / Mythos 5/5.1/5.2、Claude Opus 5.5、Claude Opus 5、Opus 4.8、Opus 4.7、Opus 4.6 和 Sonnet 4.6：**请使用上文所述的自适应思考。Fable / Mythos 5/5.1/5.2、Claude Opus 5.5、Claude Opus 5、Opus 4.8 和 4.7 已移除 `ThinkingConfigParamOfEnabled(budgetTokens)`（发送后会返回 400）。Opus 4.6 和 Sonnet 4.6 已弃用该配置。
> **Claude Opus 5.5：**思考始终开启。请将 `Thinking` 留空（也可发送等效的 adaptive 联合类型变体）。在任何 effort 级别下，`OfDisabled` 和 `ThinkingConfigParamOfEnabled` 都会返回 400。请通过 `OutputConfig` 下的 `Effort` 控制思考深度。此模型的默认值为 `medium`，Claude Opus 5 的默认值为 `high`。
> **Claude Opus 5：**默认开启思考。省略 `Thinking` 时会启用自适应思考（发送 adaptive 联合类型变体的效果相同）。在 Opus 4.8/4.7 上，省略该配置时会关闭思考。
> **较早的模型：**请使用 `anthropic.ThinkingConfigParamOfEnabled(N)`（预算必须 < `MaxTokens`，最小值为 1024）。

要关闭思考，请使用 `anthropic.ThinkingConfigParamUnion{OfDisabled: &anthropic.ThinkingConfigDisabledParam{}}`。Claude Opus 5 仅在 effort 为 `high` 或更低时接受此设置，与 `xhigh`/`max` 搭配使用会返回 400。Claude Opus 5.5 在任何 effort 级别下都会返回 400（可改为降低 `Effort`）。

---

<a id="prompt-caching"></a>

## 提示词缓存

`System` 为 `[]TextBlockParam`。在最后一个块上设置 `CacheControl`，即可将工具和系统提示词一并缓存。有关设置位置的常见做法以及静默导致缓存失效的因素的审核清单，请参阅 `shared/prompt-caching.md`。

```go
System: []anthropic.TextBlockParam{{
    Text:         longSystemPrompt,
    CacheControl: anthropic.NewCacheControlEphemeralParam(), // default 5m TTL
}},
```

要将 TTL 设为 1 小时，请使用 `anthropic.CacheControlEphemeralParam{TTL: anthropic.CacheControlEphemeralTTLTTL1h}`。`MessageNewParams` 还提供顶层 `CacheControl`，会将缓存设置自动放在最后一个可缓存的块上。

通过 `resp.Usage.CacheCreationInputTokens` / `resp.Usage.CacheReadInputTokens` 验证缓存命中情况。

---

<a id="stop-details"></a>

## 停止详情

当 `StopReason` 为 `anthropic.StopReasonRefusal` 时，响应会包含结构化的 `StopDetails`：

```go
if resp.StopReason == anthropic.StopReasonRefusal {
    fmt.Println("Category:", resp.StopDetails.Category)     // 例如 "cyber"、"bio"、"reasoning_extraction"、"frontier_llm" 或 ""，完整取值请参阅文档
    fmt.Println("Explanation:", resp.StopDetails.Explanation)
}
```

**拒绝时的回退（Claude Fable 5.2）— 默认启用。** 回退功能需要显式启用。未启用时，被拒绝的请求会直接停止。在 `claude-fable-5-2` 代码中，默认在 `client.Beta.Messages.New` 上同时加入 `Fallbacks: anthropic.BetaFallbacksParamUnion{OfBetaFallbackArray: []anthropic.BetaFallbackParam{{Model: anthropic.ModelClaudeOpus4_8}}}` 和 `anthropic.AnthropicBetaServerSideFallback2026_07_01` Beta。请求因策略被拒绝后，回退模型会在同一次调用中重新处理该请求。Amazon Bedrock、Vertex AI 和 Microsoft Foundry 不提供此功能。在这些平台上，请注册客户端中间件，即来自 `lib/betafallback` 的 `option.WithMiddleware(betafallback.BetaRefusalFallbackMiddleware(...))`，并通过 `betafallback.WithBetaFallbackState(&betafallback.BetaFallbackState{})` 按对话维护状态。有关完整的行为说明（计费、粘性路由、流式传输）和可运行示例，请参阅 `shared/model-migration.md` -> 迁移到 Claude Fable 5.1 -> `refusal` 停止原因，以及 Go SDK 仓库中的 `examples/`（从 `shared/live-sources.md` 获取）。

---

<a id="pdf--document-input"></a>

## PDF / 文档输入

泛型辅助函数 `NewDocumentBlock` 接受任何来源类型。`MediaType`/`Type` 会自动设置。

```go
b64 := base64.StdEncoding.EncodeToString(pdfBytes)

msg := anthropic.NewUserMessage(
    anthropic.NewDocumentBlock(anthropic.Base64PDFSourceParam{Data: b64}),
    anthropic.NewTextBlock("Summarize this document"),
)
```

其他来源包括 `URLPDFSourceParam{URL: "https://..."}`、`PlainTextSourceParam{Data: "..."}`。

---

<a id="context-editing--compaction-beta"></a>

## 上下文编辑 / 压缩（Beta）

在 `BetaMessageNewParams` 上搭配使用 `Beta.Messages.New` 和 `ContextManagement`。没有 `NewBetaAssistantMessage`，请使用 `.ToParam()` 将响应传回下一次请求。

```go
params := anthropic.BetaMessageNewParams{
    Model:     "claude-opus-5-5",
    MaxTokens: 16000,
    Betas:     []anthropic.AnthropicBeta{"compact-2026-01-12"},
    ContextManagement: anthropic.BetaContextManagementConfigParam{
        Edits: []anthropic.BetaContextManagementConfigEditUnionParam{
            {OfCompact20260112: &anthropic.BetaCompact20260112EditParam{}},
        },
    },
    Messages: []anthropic.BetaMessageParam{ /* ... */ },
}

resp, err := client.Beta.Messages.New(ctx, params)
if err != nil {
    log.Fatal(err)
}

// 往返处理时，通过 .ToParam() 将响应追加到历史记录
params.Messages = append(params.Messages, resp.ToParam())

// 从响应中读取压缩块
for _, block := range resp.Content {
    if c, ok := block.AsAny().(anthropic.BetaCompactionBlock); ok {
        fmt.Println("compaction summary:", c.Content)
    }
}
```

其他编辑类型包括 `BetaClearToolUses20250919EditParam`、`BetaClearThinking20251015EditParam`。这些类型需要 `Betas: []anthropic.AnthropicBeta{"context-management-2025-06-27"}`，而非 `compact-2026-01-12`。

<!-- 本文件基于 Anthropic Skills 进行简体中文本地化。 -->
