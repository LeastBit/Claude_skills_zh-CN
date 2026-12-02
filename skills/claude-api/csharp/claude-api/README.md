<a id="claude-api---c"></a>

# Claude API - C#

> **注意：**C# SDK 是 Anthropic 官方的 C# SDK。Messages API 支持工具调用，并提供 beta 版 `BetaToolRunner`，用于自动循环执行工具。该 SDK 还支持集成 Microsoft.Extensions.AI 的 IChatClient（支持函数调用），以及 Managed Agents（beta）。

<a id="namespace-reference"></a>

## 命名空间参考

类型按命名空间组织。如果下方示例未展示你需要的类型，请先通过此表查找，无需等待从网络获取 SDK 源代码。

| `using` | 包含内容 |
|---|---|
| `Anthropic` | `AnthropicClient`、顶级选项 |
| `Anthropic.Models.Messages` | 非 beta 版请求和响应类型，包括 `MessageCreateParams`、`Model`、`UserMessageParam`、`AssistantMessageParam`、`ContentBlock`、`TextBlock`、`ToolUseBlock`、`ToolResultBlockParam`、`Speed`、`Tool*`（工具定义类） |
| `Anthropic.Models.Beta.Messages` | beta 端点的对应类型，包括 `MessageCreateParams`、`BetaMessage`、`BetaTool*`、`Speed`、`BetaRequestMcpServerUrlDefinition`，以及上下文编辑和压缩配置 |
| `Anthropic.Models.Beta` | 共用的 beta 常量 |
| `Anthropic.Models.Beta.Files` | Files API 类型 |
| `Anthropic.Models.Messages.Batches` | Batch API 类型 |
| `Anthropic.Helpers.Beta` | `BetaToolRunner`、beta 辅助实用程序 |
| `Anthropic.Exceptions` | `AnthropicApiException`、`AnthropicRateLimitException`、`Anthropic5xxException` 等，参见 `shared/error-codes.md` |
| `Anthropic.Bedrock` / `Anthropic.Vertex` / `Anthropic.Foundry` / `Anthropic.Aws` | 各平台的客户端（各自使用独立的 NuGet 包），包括 `AnthropicBedrockMantleClient`、`AnthropicFoundryClient`、`AnthropicAwsClient` |

`client.Messages.*` 使用非 beta 版类型，`client.Beta.Messages.*` 使用 `Anthropic.Models.Beta.Messages` 中的类型。两个命名空间都定义了 `MessageCreateParams`，请根据实际调用的客户端路径选择对应的类型。

<a id="key-types-per-feature"></a>

### 各功能的关键类型

编写代码时请查阅此表，无需对 SDK 程序集使用反射。根据“端点”列选择 `client.Messages.*` 或 `client.Beta.Messages.*`。

| 功能 | 端点 | 关键 C# 类型（命名空间见上表） |
|---|---|---|
| 用户资料 | beta | `client.Beta.UserProfiles.Create(...)` / `.Retrieve(id)` / `.List()`。调用 beta 版消息端点时，传入返回的用户资料 ID。此功能需要 beta 请求头，当前的标志值请查阅 SDK 的 beta 请求头参考文档。 |
| Agent Skills | beta | `BetaContainerParams`（与 `Skills = [new BetaSkillParams { ... }]` 搭配使用）、`BetaCodeExecutionTool20250825`。`Betas = ["code-execution-2025-08-25"]`（Skills 已结束 beta 测试，无需 `skills-2025-10-02`）。通过 `client.Beta.Files.Download(fileId)` 下载输出。 |
| Advisor tool | beta | `BetaAdvisorTool20260301`，目前可能仅在部分 SDK 版本中可用 |
| 缓存诊断 | beta | `Diagnostics = new() { PreviousMessageID = ... }`、`BetaCacheControlEphemeral`、`BetaContentBlockParam` |
| 上下文编辑 | beta | `ContextManagement = new BetaContextManagementConfig { Edits = [new BetaClearToolUses20250919Edit()] }`。使用 `Betas = ["context-management-2025-06-27"]`（`compact-2026-01-12` 用于 `BetaCompact20260112Edit`）。 |
| Memory tool | 非 beta | `Tools = [new ToolUnion(new MemoryTool20250818())]` |
| 程序化工具调用 | 非 beta | `CodeExecutionTool20260120`、`ToolResultBlockParam`、`ContentBlockParam` |
| 任务预算 | beta | `BetaOutputConfig` 与 `TaskBudget = new BetaTokenTaskBudget { ... }` 搭配使用 |
| Tool search | 非 beta | `new ToolUnion(new ToolSearchToolRegex20251119 { Type = ToolSearchToolRegex20251119Type.ToolSearchToolRegex20251119 })`，必须显式设置 `Type`。 |
| Web search | 非 beta | `new ToolUnion(new WebSearchTool20260209())` 是支持动态筛选的变体（适用于 Claude Fable 5.2 / Claude Mythos 5.2 + Claude Fable 5.1 / Claude Mythos 5.1 + Claude Opus 5.5 + Claude Opus 5 + Opus 4.8/4.7/4.6 + Claude Sonnet 5.5 + Claude Sonnet 5 + Sonnet 4.6）。对于较早的模型或 Vertex，请使用 `WebSearchTool20250305()` |

<a id="discovering-type-and-member-names"></a>

### 查找类型和成员名称

如果上表没有列出你需要的类型或成员，使用 `strings ~/.nuget/packages/anthropic/*/lib/*/Anthropic.dll | grep -i <term>` 就能快速找到类名和属性名。**不要改用 `dotnet run` 反射探查**来精确列出成员。首次编译耗时较长，在许多环境中会被转入后台执行，导致你反复轮询。使用 `strings | grep` 找到的名称编写 `Program.cs` 即可。如果成员名称有误，编译器会在几秒内通过错误（`error CS1061: 'X' does not contain a definition for 'Y'`）指出问题，比任何反射探查都快。

请注意，`strings` 无法查出传输格式中采用 snake_case 的字段名（`output_tokens`、`stop_reason`），因为这些名称在 DLL 中的存储方式不同。**C# 属性名是传输字段名对应的 PascalCase 形式**（`response.Usage.OutputTokens`、`response.StopReason`）。如果已从文档获知传输字段名，请写出对应的 PascalCase 属性并编译，无需探查 snake_case 字符串。

<a id="minimal-working-skeleton"></a>

### 最简可运行代码框架

**编写普通的 `Program.cs` 文件正文**，如下所示，先写 `using` 语句，再写顶级语句。**不要**添加 `#!/usr/bin/env dotnet` shebang 或 `#:package Anthropic@*` 指令。这些是 .NET 基于文件的应用语法，通过现有的 `.csproj` 编译该文件时会报错 `CS1024: Preprocessor directive expected`。标准项目设置（参见 [C# 快速入门](https://platform.claude.com/docs/en/get-started)，依次执行 `dotnet new console` -> `dotnet add package Anthropic` -> 编辑 `Program.cs` -> `dotnet run`）会提供 `.csproj` 和包引用。

从这段代码开始，它可以直接编译。填入相应功能所需的字段，无需先花多个轮次运行反射或检查 XML 文档来查找类型名。

```csharp
using System;
using Anthropic;
using Anthropic.Models.Messages;       // beta 端点也可使用 Anthropic.Models.Beta.Messages

AnthropicClient client = new();

var message = await client.Messages.Create(new MessageCreateParams
{
    Model = "claude-opus-5-5",
    MaxTokens = 1024,
    Messages = [ new UserMessageParam { Content = "Hello, Claude" } ],
});

Console.WriteLine(message);
```

对于 beta 功能（任何需要 `anthropic-beta` 请求头的功能），请使用 beta 客户端路径和命名空间，整体写法相同：

```csharp
using System;
using Anthropic;
using Anthropic.Models.Beta.Messages;

AnthropicClient client = new();

var response = await client.Beta.Messages.Create(new MessageCreateParams
{
    Model = "claude-opus-5-5",
    MaxTokens = 4096,
    Betas = ["<beta-flag>"],
    Messages = [ new BetaUserMessageParam { Content = "..." } ],
    // Tools = new BetaToolUnion[] { new BetaSomeTool { ... } },   // 用于工具功能
});

Console.WriteLine(response);
```

如果此文件未列出功能所需的类型名，请按上方“命名空间参考”中的命名规律编写，再根据编译器输出修正。先写出 `Program.cs` 再迭代，比先查资料更快。

<a id="common-c-compile-errors"></a>

### 常见 C# 编译错误

- **CS8803（顶级语句必须位于类型声明之前）：**将所有 `record`/`class`/`struct` 定义放在最后一条顶级语句**之后**，也就是文件末尾。在 `var client = new AnthropicClient()` 上方定义的 record 无法通过编译。
- **对 `Task<...Page>` 使用 `await foreach`：**`client.Models.List()` 返回 `Task<ModelListPage>`，无法直接异步枚举。请先用 await 等待结果，再进行迭代，如 `var page = await client.Models.List(); foreach (var m in page.Items) {...}` 所示。如需自动分页，请先检查页面类型是否提供 `AutoPagingEachAsync()` 或类似成员，再考虑使用 `await foreach`。

<a id="installation"></a>

## 安装

```bash
dotnet add package Anthropic
```

<a id="client-initialization"></a>

## 客户端初始化

```csharp
using Anthropic;

// 默认方式（使用 ANTHROPIC_API_KEY 环境变量）
AnthropicClient client = new();

// 显式传入 API key（请使用环境变量，切勿硬编码密钥）
AnthropicClient client = new() {
    ApiKey = Environment.GetEnvironmentVariable("ANTHROPIC_API_KEY")
};
```

---

<a id="basic-message-request"></a>

## 基本消息请求

```csharp
using Anthropic.Models.Messages;

var parameters = new MessageCreateParams
{
    Model = "claude-opus-5-5",
    MaxTokens = 16000,
    Messages = [new UserMessageParam { Content = "What is the capital of France?" }]
};
var response = await client.Messages.Create(parameters);

// ContentBlock 是联合类型的包装器。通过 .Value 可取出实际的变体对象，
// 然后用 OfType<T> 筛出所需类型。也可以使用 TryPick* 写法，
// 示例见下方“思考”一节。
foreach (var text in response.Content.Select(b => b.Value).OfType<TextBlock>())
{
    Console.WriteLine(text.Text);
}
```

---

<a id="thinking"></a>

## 思考

**Claude 4.6+ 模型推荐使用自适应思考模式。**Claude 会动态决定何时思考以及思考的程度。

> **Fable / Mythos 5/5.1/5.2、Claude Opus 5.5、Claude Opus 5、Opus 4.8、Opus 4.7、Opus 4.6 和 Sonnet 4.6：**请使用自适应思考（见下文）。Fable / Mythos 5/5.1/5.2、Claude Opus 5.5、Claude Opus 5、Opus 4.8 和 4.7 已移除 `new ThinkingConfigEnabled { BudgetTokens = N }`（传入会返回 400）。Opus 4.6 和 Sonnet 4.6 已弃用该设置。
> **Claude Opus 5.5：**思考始终开启。请省略 `Thinking`（也可传入 `ThinkingConfigAdaptive`，效果相同）。传入 `ThinkingConfigDisabled` 或思考预算时，无论 effort 为何值，都会返回 400。请用 `OutputConfig.Effort` 控制思考深度。此模型的默认值为 `medium`，Claude Opus 5 的默认值为 `high`。
> **Claude Opus 5：**默认开启思考。省略 `Thinking` 时会启用自适应思考（传入 `ThinkingConfigAdaptive` 的效果相同），而在 Opus 4.8/4.7 上省略该设置会关闭思考。仅当 effort 为 `high` 或更低时才接受 `ThinkingConfigDisabled`。将其与 `xhigh`/`max` 搭配使用会返回 400。
> **较早的模型**使用 `new ThinkingConfigEnabled { BudgetTokens = N }`（预算必须 < `MaxTokens`，最小值为 1024）。

```csharp
using Anthropic.Models.Messages;

var response = await client.Messages.Create(new MessageCreateParams
{
    Model = "claude-opus-5-5",
    MaxTokens = 16000,
    // 具体的变体类可隐式转换为 ThinkingConfigParam?，
    // 无需包装。
    // 显示思考文本需要显式启用。在 Fable 5/5.1/5.2、Mythos 5/5.1/5.2、Claude Opus 5.5、Claude Opus 5、Opus 4.8/4.7、Claude Sonnet 5.5 和 Claude Sonnet 5 上，默认值为 omitted（思考文本为空）。
    Thinking = new ThinkingConfigAdaptive { Display = Display.Summarized },
    Messages =
    [
        new UserMessageParam { Content = "Solve: 27 * 453" },
    ],
});

// 在 Content 中，ThinkingBlock 位于 TextBlock 之前。TryPick* 可将联合类型缩小到具体变体。
foreach (var block in response.Content)
{
    if (block.TryPickThinking(out ThinkingBlock? t))
    {
        Console.WriteLine($"[thinking] {t.Thinking}");
    }
    else if (block.TryPickText(out TextBlock? text))
    {
        Console.WriteLine(text.Text);
    }
}
```

也可以用 `.Select(b => b.Value).OfType<ThinkingBlock>()` 代替 `TryPick*`（采用与 Basic Message 示例相同的 LINQ 写法）。

---

<a id="context-editing--compaction-beta"></a>

## 上下文编辑 / 压缩（Beta）

**Beta 命名空间中的类型前缀不统一**（Anthropic 13.1.0）。`MessageCreateParams`、`MessageCountTokensParams`、`Speed`、`Display`、`Effort` 以及 `Tool` 和 `ContentBlock` 等辅助联合类型都没有前缀（Beta 响应中的块为 `BetaContentBlock`）。消息类型和块类型带有前缀，包括 `BetaUserMessageParam`、`BetaMessage`、`BetaToolUseBlock` 以及所有块参数类型。同时导入两个命名空间会使无前缀的名称产生歧义（CS0104）。最稳妥的做法是只导入 Beta 命名空间。如果需要混用，请为非 Beta 命名空间设置别名。

```csharp
using Anthropic.Models.Beta.Messages;
using NonBeta = Anthropic.Models.Messages;  // 仅在还需要非 Beta 类型时使用
// 现在可使用 MessageCreateParams（Beta 版本）和 NonBeta.MessageCreateParams（按需使用）。
```


`BetaMessage.Content` 的类型是 `IReadOnlyList<BetaContentBlock>`，这是一个包含 15 个变体的可辨识联合类型。使用 `TryPick*` 将其缩小到具体变体。**无法将响应中的 `BetaContentBlock` 赋给参数 `BetaContentBlockParam`**，因为 C# 中没有 `.ToParam()`。要将响应传回请求中，请逐块转换。

```csharp
using Anthropic.Models.Beta.Messages;

var betaParams = new MessageCreateParams   // 无 Beta 前缀，参见上面的无前缀类型列表
{
    Model = "claude-opus-5-5",
    MaxTokens = 16000,
    Betas = ["compact-2026-01-12"],
    ContextManagement = new BetaContextManagementConfig
    {
        Edits = [new BetaCompact20260112Edit()],
    },
    Messages = messages,
};
BetaMessage resp = await client.Beta.Messages.Create(betaParams);

foreach (BetaContentBlock block in resp.Content)
{
    if (block.TryPickCompaction(out BetaCompactionBlock? compaction))
    {
        // Content 可为 null，因为压缩可能在服务端失败
        Console.WriteLine($"compaction summary: {compaction.Content}");
    }
}

// 上下文编辑的元数据存放在一个独立的可空字段中
if (resp.ContextManagement is { } ctx)
{
    foreach (var edit in ctx.AppliedEdits)
        Console.WriteLine($"cleared {edit.ClearedInputTokens} tokens");
}

// 将响应传回请求时，BetaAssistantMessageParam.Content 的类型是 BetaMessageContentParam（string|list
// 联合类型）。该类型支持从 List<BetaContentBlockParam> 隐式转换，但不支持从
// 响应的 IReadOnlyList<BetaContentBlock> 隐式转换。请逐块转换。
List<BetaContentBlockParam> paramBlocks = [];
foreach (var b in resp.Content)
{
    if (b.TryPickText(out var t)) paramBlocks.Add(new BetaTextBlockParam { Text = t.Text });
    else if (b.TryPickCompaction(out var c)) paramBlocks.Add(new BetaCompactionBlockParam { Content = c.Content });
    // ... 按需处理其他变体
}
messages.Add(new BetaAssistantMessageParam { Content = paramBlocks });
```

`BetaContentBlock.TryPick*` 的全部 15 个变体包括 `Text`、`Thinking`、`RedactedThinking`、`ToolUse`、`ServerToolUse`、`WebSearchToolResult`、`WebFetchToolResult`、`CodeExecutionToolResult`、`BashCodeExecutionToolResult`、`TextEditorCodeExecutionToolResult`、`ToolSearchToolResult`、`McpToolUse`、`McpToolResult`、`ContainerUpload`、`Compaction`。

**`BetaToolUseBlock.Input` 的类型是 `IReadOnlyDictionary<string, JsonElement>`**。先按键索引，再调用 `JsonElement` 提取方法。

```csharp
if (block.TryPickToolUse(out BetaToolUseBlock? tu))
{
    int a = tu.Input["a"].GetInt32();
    string s = tu.Input["name"].GetString()!;
}
```

---

<a id="effort-parameter"></a>

## Effort 参数

Effort 是 `OutputConfig` 下的嵌套属性，并非顶层属性。`ApiEnum<string, Effort>` 支持从枚举隐式转换，因此可以直接赋值 `Effort.High`。

```csharp
OutputConfig = new OutputConfig { Effort = Effort.High },
```

可取值为 `Effort.Low`、`Effort.Medium`、`Effort.High`、`Effort.Max`。与 `Thinking = new ThinkingConfigAdaptive()` 结合使用，可控制成本与质量之间的权衡。

---

<a id="prompt-caching"></a>

## 提示词缓存

`System` 接受 `MessageCreateParamsSystem?`，这是由 `string` 和 `List<TextBlockParam>` 组成的联合类型。由于没有 `SystemTextBlockParam`，请直接使用 `TextBlockParam`。隐式转换要求使用具体的 `List<TextBlockParam>` 类型（数组字面量无法转换）。有关放置方式和静默导致缓存失效的因素检查清单，请参见 `shared/prompt-caching.md`。

```csharp
System = new List<TextBlockParam> {
    new() {
        Text = longSystemPrompt,
        CacheControl = new CacheControlEphemeral(),  // 自动设置 Type = "ephemeral"
    },
},
```

可在 `CacheControlEphemeral` 上设置可选的 `Ttl`，取值为 `new() { Ttl = Ttl.Ttl1h }` 或 `Ttl.Ttl5m`。`Tool.CacheControl` 和顶层的 `MessageCreateParams.CacheControl` 也有 `CacheControl`。

通过 `response.Usage.CacheCreationInputTokens` / `response.Usage.CacheReadInputTokens` 验证缓存命中情况。

---

<a id="token-counting"></a>

## Token 计数

```csharp
MessageTokensCount result = await client.Messages.CountTokens(new MessageCountTokensParams {
    Model = "claude-opus-5-5",
    Messages = [new UserMessageParam { Content = "Hello" }],
});
long tokens = result.InputTokens;
```

`MessageCountTokensParams.Tools` 使用的联合类型是 `MessageCountTokensTool`，与 `MessageCreateParams.Tools` 使用的 `ToolUnion` 不同。如果传入工具，编译器会在这一区别产生影响时给出提示。

---

<a id="pdf--document-input"></a>

## PDF / 文档输入

`DocumentBlockParam` 接受 `DocumentBlockParamSource` 联合类型，其变体为 `Base64PdfSource` / `UrlPdfSource` / `PlainTextSource` / `ContentBlockSource`。`Base64PdfSource` 会自动设置 `MediaType = "application/pdf"` 和 `Type = "base64"`。

```csharp
new UserMessageParam {
    Content = new List<ContentBlockParam> {
        new DocumentBlockParam { Source = new Base64PdfSource { Data = base64String } },
        new TextBlockParam { Text = "Summarize this PDF" },
    },
}
```

---

<a id="fast-mode"></a>

## Fast Mode

```csharp
var response = await client.Messages.Create(new MessageCreateParams {
    Model = "claude-opus-5-5", MaxTokens = 4096,
    Speed = Speed.Fast,
    Messages = [...],
});
```

<a id="models-api"></a>

## Models API

```csharp
var page = await client.Models.List();
foreach (var m in page.Items) { Console.WriteLine(m.ID); }
var one = await client.Models.Retrieve("claude-opus-5-5");
```

<a id="long-output-128k--prefill"></a>

## 长输出（128k）和预填充

在 `client.Messages` 上设置 `MaxTokens = 128000`，并使用流式调用方式（参见 `streaming.md`）。Claude 4+ 模型原生支持 128k 输出，因此无需使用 `output-128k-*` Beta 请求头或 Beta 命名空间。

Fable 5/5.1/5.2、Mythos 5/5.1/5.2、Claude Opus 5.5、Claude Opus 5、Opus 4.8、Opus 4.7、Opus 4.6、Claude Sonnet 5.5、Claude Sonnet 5、Sonnet 4.6 和 Claude Haiku 5.5 **不支持****预填充 assistant 消息**（在输入末尾添加一个 `AssistantMessageParam`）。此类请求会返回 400。请改用 `OutputConfig.Format`（结构化输出）。

<a id="stop-details"></a>

## 停止详情

当 `StopReason` 为 `"refusal"` 时，响应会包含结构化的 `StopDetails`。

```csharp
if (response.StopReason == "refusal" && response.StopDetails is { } details)
{
    Console.WriteLine($"Category: {details.Category}");
    Console.WriteLine($"Explanation: {details.Explanation}");
}
```

**拒绝时的回退机制（Claude Fable 5.2）建议默认显式启用。** 回退机制需要显式启用。若未启用，请求被拒绝后便会停止。在 `claude-fable-5-2` 代码中，默认在 Beta Messages API 调用中同时加入 `Fallbacks = new([new("claude-opus-4-8")])` 和 `AnthropicBeta.ServerSideFallback2026_07_01` Beta 功能（命名空间为 `Anthropic.Models.Beta`）。如果请求因策略而被拒绝，回退模型会在同一次调用中重新处理该请求。Amazon Bedrock、Vertex AI 和 Microsoft Foundry 上不提供此功能。在这些平台上请使用客户端处理程序 `new AnthropicClient { Handlers = [new BetaRefusalFallbackHandler { Fallbacks = [new("claude-opus-4-8")] }] }`（命名空间为 `Anthropic.Helpers`），通过 `BetaFallbackState.Create()` 保存各会话的状态，并用 `using (fallbackState.Use()) { ... }` 限定其作用域。有关完整行为（计费、粘性路由和流式处理）以及可运行的示例，请参阅 `shared/model-migration.md` -> 迁移到 Claude Fable 5.1 -> `refusal` 停止原因，以及 C# SDK 仓库中的 `examples/`（从 `shared/live-sources.md` 获取）。

---

<a id="managed-agents-beta"></a>

## Managed Agents（Beta）

C# SDK 通过 `client.Beta.Agents`、`client.Beta.Sessions`、`client.Beta.Environments` 及相关命名空间支持 Managed Agents。有关架构，请参见 `shared/managed-agents-overview.md`。有关传输层参考，请参见 `curl/managed-agents.md`。

<!-- 本文件基于 Anthropic Skills 进行简体中文本地化。 -->
