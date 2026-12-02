<a id="claude-api---java"></a>

# Claude API - Java

> **注意：** Java SDK 支持 Claude API，也支持通过带注解的类使用 beta tool use。Agent SDK 尚未支持 Java。

<a id="package-reference"></a>

## 包参考

类型按包组织。如果下方示例未列出所需的类，请先通过此表查找，无需等待从网络获取 SDK 源码。

| `import` 前缀 | 包含内容 |
|---|---|
| `com.anthropic.client` / `com.anthropic.client.okhttp` | `AnthropicClient`, `AnthropicOkHttpClient` |
| `com.anthropic.models.messages` | 非 beta 请求和响应类型，包括 `MessageCreateParams`、`Model`、`Message`、`TextBlockParam`、`ContentBlockParam`、`ToolUseBlockParam`、`ToolResultBlockParam`、`CacheControlEphemeral`、`Tool*`（例如 `ToolBash20250124`、`ToolTextEditor20250728`）、`StopReason`、`StructuredMessage*` |
| `com.anthropic.models.messages.batches` | Batch API，包括 `BatchResultsParams`、`MessageBatchIndividualResponse` |
| `com.anthropic.models.beta` | `AnthropicBeta`（beta 标志常量） |
| `com.anthropic.models.beta.messages` | beta 端点的类型，包括 `MessageCreateParams`、`BetaMessage`、`BetaStopReason`、`BetaContextManagementConfig`、`BetaMcpToolset`、`BetaRequestMcpServerUrlDefinition`、`BetaTool*` |
| `com.anthropic.core` | `JsonValue`, `JsonField`, `JsonSchemaLocalValidation`, `com.anthropic.core.http.StreamResponse` |
| `com.anthropic.errors` | 有明确类型的异常，包括 `AnthropicServiceException`、`RateLimitException`、`NotFoundException` 等（参见 `shared/error-codes.md`） |

`client.messages()` 使用 `com.anthropic.models.messages.*`，`client.beta().messages()` 使用 `com.anthropic.models.beta.messages.*`。两个包都定义了 `MessageCreateParams`，请导入与所调用的客户端路径匹配的类型。

<a id="key-types-per-feature"></a>

### 各功能的关键类型

直接参照此表编写代码，无需检查 `javap` 或 jar。端点列标明应使用 `client.messages()` 还是 `client.beta().messages()`。

| 功能 | 端点 | 关键 Java 类型 / builder 调用 |
|---|---|---|
| 用户档案 | beta | `client.beta().userProfiles().create(...)` / `.retrieve(id)` / `.list()`。在 beta `MessageCreateParams` 调用中传入返回的档案 ID。此调用需要 beta 标头，当前的标志请查阅 SDK 的 beta 标头参考。 |
| Agent Skills | beta | `BetaContainerParams`、`BetaSkillParams`、`BetaCodeExecutionTool20250825`。`.addBeta("code-execution-2025-08-25")`（Skills 已结束 beta 阶段，无需 `skills-2025-10-02`）。通过 `client.beta().files().download(fileId)` 下载输出。 |
| 缓存诊断 | beta | `BetaDiagnosticsParam`、`BetaCacheControlEphemeral` |
| 上下文编辑 | beta | `.contextManagement(BetaContextManagementConfig.builder()...)`。编辑策略使用 `BetaClearToolUses20250919Edit`（或 `BetaClearThinking20251015Edit`），其触发条件是单独构建并传给编辑策略 builder 的 `BetaInputTokensTrigger`。编辑策略的 builder 没有可直接调用的 `.inputTokensTrigger(N)` 快捷方法。对编辑策略和触发条件的类执行 `javap`，可查看确切的 setter 名称。 |
| Memory tool | 非 beta | `com.anthropic.models.messages` 中的 `.addTool(MemoryTool20250818.builder().build())` |
| Programmatic tool calling | 非 beta | `CodeExecutionTool20260120`、`Tool`、`ContentBlockParam` |
| Strict tool use | 非 beta | `Tool`、`Tool.InputSchema` |
| 任务预算 | beta | `.outputConfig(BetaOutputConfig.builder().taskBudget(BetaTokenTaskBudget.builder()...))` |
| Tool search | 非 beta | `com.anthropic.models.messages` 中的 `.addTool(ToolSearchToolRegex20251119.builder()...)` |
| Web search | 非 beta | `com.anthropic.models.messages` 中的 `WebSearchTool20260209`，这是支持动态筛选的变体（Claude Fable 5.2 / Claude Mythos 5.2 + Claude Fable 5.1 / Claude Mythos 5.1 + Claude Opus 5.5 + Claude Opus 5 + Opus 4.8/4.7/4.6 + Claude Sonnet 5.5 + Claude Sonnet 5 + Sonnet 4.6）。对于较早的模型或 Vertex，请使用 `WebSearchTool20250305`。 |

<a id="discovering-type-and-member-names"></a>

### 查找类型和成员名称

如果上表未列出所需的类或 builder 方法，用 `jar tf <anthropic-java-core jar> | grep -i <term>` 或 `javap -classpath <jar> com.anthropic.models....` 即可快速查到名称。**请勿为枚举成员而单独编译并运行反射程序**，因为首次构建耗时较长，在许多环境中会转入后台运行，导致你陷入反复轮询。用查到的名称编写脚本，如果成员名称有误，编译器报错（`cannot find symbol`）会指出具体位置。

<a id="installation"></a>

## 安装

Maven:

```xml
<dependency>
    <groupId>com.anthropic</groupId>
    <artifactId>anthropic-java</artifactId>
    <version>3.3.0</version>
</dependency>
```

Gradle:

```groovy
implementation("com.anthropic:anthropic-java:3.3.0")
```

<a id="client-initialization"></a>

## 客户端初始化

```java
import com.anthropic.client.AnthropicClient;
import com.anthropic.client.okhttp.AnthropicOkHttpClient;

// 默认方式（从环境变量读取 ANTHROPIC_API_KEY）
AnthropicClient client = AnthropicOkHttpClient.fromEnv();

// 显式提供 API 密钥
AnthropicClient client = AnthropicOkHttpClient.builder()
    .apiKey("your-api-key")
    .build();
```

---

<a id="basic-message-request"></a>

## 基本消息请求

```java
import com.anthropic.models.messages.MessageCreateParams;
import com.anthropic.models.messages.Message;

MessageCreateParams params = MessageCreateParams.builder()
    .model("claude-opus-5-5")  // .model(String) 重载适用于所有模型 ID。带类型的 Model.* 常量更新滞后于模型发布。
    .maxTokens(16000L)
    .addUserMessage("What is the capital of France?")
    .build();

Message response = client.messages().create(params);
response.content().stream()
    .flatMap(block -> block.text().stream())
    .forEach(textBlock -> System.out.println(textBlock.text()));
```

---

<a id="thinking"></a>

## 思考

**Claude 4.6+ 模型推荐使用自适应思考模式。** Claude 会动态决定何时思考以及思考多少。builder 提供可直接调用的 `.thinking(ThinkingConfigAdaptive)` 重载，无需手动封装为联合类型。

> **Fable / Mythos 5/5.1/5.2、Claude Opus 5.5、Claude Opus 5、Opus 4.8、Opus 4.7、Opus 4.6 和 Sonnet 4.6：** 请使用自适应思考（见下文）。Fable / Mythos 5/5.1/5.2、Claude Opus 5.5、Claude Opus 5、Opus 4.8 和 4.7 已移除 `ThinkingConfigEnabled.builder().budgetTokens(N)`（发送时会返回 400）。Opus 4.6 和 Sonnet 4.6 已弃用该参数。
> **Claude Opus 5.5：** 思考始终开启。请省略 `.thinking(...)`（或发送等效的 `ThinkingConfigAdaptive`）。发送 `ThinkingConfigDisabled` 或设置思考预算时，无论 effort 设为何值，都会返回 400。请使用 `.outputConfig(OutputConfig.builder().effort(...))` 控制思考深度。此模型的默认值为 `medium`，Claude Opus 5 的默认值为 `high`。
> **Claude Opus 5：** 默认开启思考。省略 `.thinking(...)` 时会使用自适应思考（等效于 `ThinkingConfigAdaptive`），而 Opus 4.8/4.7 在省略该参数时会关闭思考。仅当 effort 为 `HIGH` 或更低时才接受 `ThinkingConfigDisabled`，与 `XHIGH`/`MAX` 搭配使用会返回 400。
> **较早的模型：** 请使用 `.thinking(ThinkingConfigEnabled.builder().budgetTokens(N).build())`（预算必须 < `maxTokens`，最小值为 1024）。

```java
import com.anthropic.models.messages.ContentBlock;
import com.anthropic.models.messages.MessageCreateParams;
import com.anthropic.models.messages.ThinkingConfigAdaptive;

MessageCreateParams params = MessageCreateParams.builder()
    .model("claude-opus-5-5")
    .maxTokens(16000L)
    // 需显式设置 display 才会显示思考文本。Fable 5/5.1/5.2、Mythos 5/5.1/5.2、Claude Opus 5.5、Claude Opus 5、Opus 4.8/4.7、Claude Sonnet 5.5 和 Claude Sonnet 5 默认省略思考内容（思考文本为空）。
    .thinking(ThinkingConfigAdaptive.builder().display(ThinkingConfigAdaptive.Display.SUMMARIZED).build())
    .addUserMessage("Solve this step by step: 27 * 453")
    .build();

for (ContentBlock block : client.messages().create(params).content()) {
    block.thinking().ifPresent(t -> System.out.println("[thinking] " + t.thinking()));
    block.text().ifPresent(t -> System.out.println(t.text()));
}
```

缩小 `ContentBlock` 的类型范围时，`.thinking()` / `.text()` 返回 `Optional<T>`，请使用 `.ifPresent(...)` 或 `.stream().flatMap(...)`。也可以使用由布尔判断和解包组成的 `isThinking()` / `asThinking()` 方法对（对错误的变体解包会抛出异常）。

---

<a id="effort-parameter"></a>

## effort 参数

effort 嵌套在 `OutputConfig` 中，`MessageCreateParams.Builder` 上没有可直接调用的 `.effort()`。

```java
import com.anthropic.models.messages.OutputConfig;

.outputConfig(OutputConfig.builder()
    .effort(OutputConfig.Effort.HIGH)  // 也可以使用 LOW、MEDIUM、XHIGH、MAX
    .build())
```

结合 `Thinking = ThinkingConfigAdaptive` 使用，以平衡成本和质量。

---

<a id="prompt-caching"></a>

## 提示词缓存

将系统消息表示为由带有 `CacheControlEphemeral` 的 `TextBlockParam` 组成的列表。请使用 `.systemOfTextBlockParams(...)`，因为普通的 `.system(String)` 重载无法携带缓存控制信息。有关缓存控制的放置方式，以及排查无提示缓存失效因素的核对清单，请参见 `shared/prompt-caching.md`。

```java
import com.anthropic.models.messages.TextBlockParam;
import com.anthropic.models.messages.CacheControlEphemeral;

.systemOfTextBlockParams(List.of(
    TextBlockParam.builder()
        .text(longSystemPrompt)
        .cacheControl(CacheControlEphemeral.builder()
            .ttl(CacheControlEphemeral.Ttl.TTL_1H)  // 可选，也可使用 TTL_5M
            .build())
        .build()))
```

`MessageCreateParams.Builder` 和 `Tool.builder()` 上也都有顶层 `.cacheControl(CacheControlEphemeral)`。

通过 `response.usage().cacheCreationInputTokens()` / `response.usage().cacheReadInputTokens()` 验证缓存命中。

---

<a id="token-counting"></a>

## Token 计数

```java
import com.anthropic.models.messages.MessageCountTokensParams;

long tokens = client.messages().countTokens(
    MessageCountTokensParams.builder()
        .model("claude-opus-5-5")
        .addUserMessage("Hello")
        .build()
).inputTokens();
```

---

<a id="pdf--document-input"></a>

## PDF / 文档输入

`DocumentBlockParam` 的 builder 提供用于设置来源的快捷方法。用 `ContentBlockParam.ofDocument()` 封装后，通过 `.addUserMessageOfContentBlockParams()` 传入。

```java
import com.anthropic.models.messages.DocumentBlockParam;
import com.anthropic.models.messages.ContentBlockParam;
import com.anthropic.models.messages.TextBlockParam;

DocumentBlockParam doc = DocumentBlockParam.builder()
    .source(Base64PdfSource.builder().data(base64String).build())
    // 或者使用 .source(UrlPdfSource.builder().url("https://...").build())
    .title("My Document")        // optional
    .build();
```

通过 **Files API** 引用文档时，请使用 beta 路径和 beta 类型。参见 `files-api.md` 中的 `BetaRequestDocumentBlock.builder().source(BetaFileDocumentSource.builder().fileId(id).build())`。

```java
.addUserMessageOfContentBlockParams(List.of(
    ContentBlockParam.ofDocument(doc),
    ContentBlockParam.ofText(TextBlockParam.builder().text("Summarize this").build())))
```

---

<a id="stop-details"></a>

## 停止详情

当 `stopReason()` 为 `"refusal"` 时，响应会包含结构化的 `stopDetails()`：

```java
response.stopDetails().ifPresent(details -> {
    System.out.println("Category: " + details.category());
    System.out.println("Explanation: " + details.explanation());
});
```

**拒绝时的回退机制（Claude Fable 5.2）：默认显式启用。** 回退机制需要显式启用。如果未启用，被拒绝的请求会直接停止。新的 `claude-fable-5-2` 代码默认应在 beta 消息调用中包含服务端参数 `fallbacks`（beta 标头为 `server-side-fallback-2026-07-01`，回退模型为 `claude-opus-4-8`）。此处未记录确切的 Java builder 方法，也未记录适用于不提供服务端支持的供应商的客户端中间件。请从 `shared/live-sources.md` 获取 Java SDK 仓库中的 `examples/`。完整语义见 `shared/model-migration.md` -> 迁移到 Claude Fable 5.1 -> `refusal` 停止原因。

---

<a id="error-type"></a>

## 错误类型

`AnthropicServiceException` 提供 `.errorType()`，该方法返回 `Optional<ErrorType>`，可用于以编程方式对错误进行分类：

```java
try {
    client.messages().create(params);
} catch (AnthropicServiceException e) {
    e.errorType().ifPresent(type ->
        System.out.println("Error type: " + type)  // RATE_LIMIT_ERROR、OVERLOADED_ERROR 等
    );
}
```

---

<!-- 本文件基于 Anthropic Skills 进行简体中文本地化。 -->
