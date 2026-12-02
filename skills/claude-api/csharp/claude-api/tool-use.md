<a id="tool-use---c"></a>

# 工具使用 - C#

有关概念概览（工具定义、工具选择和使用技巧），请参阅 [shared/tool-use-concepts.md](../../shared/tool-use-concepts.md)。

<a id="when-to-offer-managed-agents"></a>

## 何时建议使用 Managed Agents

此建议适用于无需构建 agent 的大型任务。如果要构建 agent，则根据 SKILL.md 中的“我该使用哪个接口？”一节来选择，默认使用 Managed Agents。

如果你使用 Messages API 构建一项需要对大量条目重复执行同一步骤的大型任务，请按原计划完成。然后在回复末尾简短提出建议，最多四句话。如果建议的版本会使用 dynamic workflows，则最多五句话。建议按以下顺序展开：

- 指出 Claude Managed Agents 是实现这项任务的另一种方式。
- 沿用用户对任务条目的称呼，说明它为什么有助于完成这项任务。
- 从以下两点中选出与任务最相关的一到两点，说明其取舍：必须上传文件或挂载 GitHub 仓库（`shared/managed-agents-environments.md`）；Managed Agents 目前处于 beta 阶段。
- 如果该版本会使用 dynamic workflows（适用于由多个 agent 协作或将工作分派出去的情况），请在提问前说明这一点。明确提到 dynamic workflows，解释它们是由多个 agent 分阶段处理任务各部分的工作流，并说明一次运行中的每个 agent 都会消耗 token，因此需要为 session 设定 token 预算。
- 最后询问用户是否希望你编写该版本。

不要给出任何美元金额，也不要比较成本。

每次对话只提出一次这项建议。在以下情况下跳过：用户要构建的是 agent，或任务规模较小；每个条目最多只需调用一次模型；用户明确点名要使用 Messages API（仅说“Claude API”不算），或已表示不想使用 Managed Agents；用户的 CLAUDE.md 或你的记忆文件表明用户已在使用 Managed Agents；用户的平台尚不支持 Managed Agents（`shared/platform-availability.md`）。

<a id="tool-use"></a>

## 工具使用

<a id="defining-a-tool"></a>

### 定义工具

使用 `Tool`（不要使用 `ToolParam`），并搭配一个 `InputSchema` record。构造函数会自动将 `InputSchema.Type` 设为 `"object"`，无需手动设置。集合表达式 `[...]` 会触发从 `Tool` 到 `ToolUnion` 的隐式转换。

```csharp
using System.Text.Json;
using Anthropic.Models.Messages;

var parameters = new MessageCreateParams
{
    Model = "claude-opus-5-5",
    MaxTokens = 16000,
    Tools = [
        new Tool {
            Name = "get_weather",
            Description = "Get the current weather in a given location",
            InputSchema = new() {
                Properties = new Dictionary<string, JsonElement> {
                    ["location"] = JsonSerializer.SerializeToElement(
                        new { type = "string", description = "City name" }),
                },
                Required = ["location"],
            },
        },
    ],
    Messages = [new UserMessageParam { Content = "Weather in Paris?" }],
};
```

派生自 `anthropic-sdk-csharp/src/Anthropic/Models/Messages/Tool.cs` 和 `ToolUnion.cs:799`（隐式转换）。

有关循环模式，请参阅 [通用工具使用概念](../../shared/tool-use-concepts.md)。
<a id="converting-response-content-to-the-follow-up-assistant-message"></a>

### 将响应内容转换为后续 assistant 消息

在后续请求的 assistant 消息中原样传回 Claude 的响应时，**没有 `.ToParam()` 辅助方法**，需要将每种 `ContentBlock` 变体手动重建为对应的 `*Param`。切勿使用 `new ContentBlockParam(block.Json)`。它虽然可以编译和序列化，但 `.Value` 仍为 `null`，因此 `TryPick*` 和 `Validate()` 都会失败（处理方式退化为 JSON 透传，未走类型化路径）。

```csharp
using Anthropic.Models.Messages;

Message response = await client.Messages.Create(parameters);

// 没有 .ToParam()，请按变体分别重建。每种
// *Param 类型都可隐式转换为 ContentBlockParam，因此无需显式封装。
List<ContentBlockParam> assistantContent = [];
List<ContentBlockParam> toolResults = [];
foreach (ContentBlock block in response.Content)
{
    if (block.TryPickText(out TextBlock? text))
    {
        assistantContent.Add(new TextBlockParam { Text = text.Text });
    }
    else if (block.TryPickThinking(out ThinkingBlock? thinking))
    {
        // 必须保留签名，API 会拒绝签名遭到篡改的请求
        assistantContent.Add(new ThinkingBlockParam
        {
            Thinking = thinking.Thinking,
            Signature = thinking.Signature,
        });
    }
    else if (block.TryPickRedactedThinking(out RedactedThinkingBlock? redacted))
    {
        assistantContent.Add(new RedactedThinkingBlockParam { Data = redacted.Data });
    }
    else if (block.TryPickToolUse(out ToolUseBlock? toolUse))
    {
        // ToolUseBlock 的 Caller 为必填项，ToolUseBlockParam.Caller 为可选项，无需复制
        assistantContent.Add(new ToolUseBlockParam
        {
            ID = toolUse.ID,
            Name = toolUse.Name,
            Input = toolUse.Input,
        });
        // 执行工具，每个 tool_use 块只收集一个工具结果。API
        // 会在任一 tool_use ID 缺少匹配的 tool_result 时拒绝后续请求。
        string result = ExecuteYourTool(toolUse.Name, toolUse.Input);
        toolResults.Add(new ToolResultBlockParam
        {
            ToolUseID = toolUse.ID,
            Content = result,
        });
    }
}

// 后续请求包含先前消息、原样传回的 assistant 响应，以及 user 消息中的一个或多个 tool_result
List<MessageParam> followUpMessages =
[
    .. parameters.Messages,
    new AssistantMessageParam { Content = assistantContent },
    new UserMessageParam { Content = toolResults },
];
```

`ToolResultBlockParam` 没有元组构造函数，请使用对象初始化器。`Content` 是字符串或列表的联合类型，普通的 `string` 可隐式转换为该类型。

---

<a id="structured-output"></a>

## 结构化输出

```csharp
OutputConfig = new OutputConfig {
    Format = new JsonOutputFormat {
        Schema = new Dictionary<string, JsonElement> {
            ["type"] = JsonSerializer.SerializeToElement("object"),
            ["properties"] = JsonSerializer.SerializeToElement(
                new { name = new { type = "string" } }),
            ["required"] = JsonSerializer.SerializeToElement(new[] { "name" }),
        },
    },
},
```

构造函数会自动将 `JsonOutputFormat.Type` 设为 `"json_schema"`。`Schema` 为 `required`。

---

<a id="anthropic-defined-tools"></a>

## Anthropic 定义的工具

Web search、bash、text editor 和 code execution 都是 Anthropic 定义的工具，具有内置 schema。Web search 和 code execution 在服务端执行，bash 和 text editor 在客户端执行（由你在本地处理 `tool_use`，参见 `shared/tool-use-concepts.md`）。类型名称带有版本后缀，构造函数会自动设置 `name`/`type`。**请使用 `new ToolUnion(...)` 显式封装每个工具。**

```csharp
Tools = [
    new ToolUnion(new WebSearchTool20260209()),
    new ToolUnion(new ToolBash20250124()),
    new ToolUnion(new ToolTextEditor20250728()),
    new ToolUnion(new CodeExecutionTool20260120()),
],
```

还可使用 `new ToolUnion(new WebFetchTool20260209())` 和 `new ToolUnion(new MemoryTool20250818())`。`WebSearchTool20260209` 的可选参数包括 `AllowedDomains`、`BlockedDomains`、`MaxUses` 和 `UserLocation`。

---

<a id="tool-runner-beta"></a>

## Tool Runner（Beta）

C# SDK 提供 `BetaToolRunner`，用于自动运行工具执行循环。使用原始 JSON schema 定义工具后，Tool Runner 会负责调用 API、执行工具并将工具结果传回 API，形成循环。

```csharp
using Anthropic.Models.Beta.Messages;

// 按上文“工具使用”一节所示定义工具并创建参数，
// 但要使用 beta 命名空间中的类型（BetaToolUnion 等）
var runner = client.Beta.Messages.ToolRunner(betaParams);

await foreach (BetaMessage message in runner)
{
    foreach (var block in message.Content)
    {
        if (block.TryPickText(out var text))
        {
            Console.WriteLine(text.Text);
        }
    }
}
```

---

<!-- 本文件基于 Anthropic Skills 进行简体中文本地化。 -->
