<a id="tool-use-concepts"></a>

# 工具使用概念

本文件介绍使用 Claude API 调用工具的基础概念。各语言的代码示例请参阅 `python/`、`typescript/` 或其他语言对应的文件夹。有关如何选择要开放给模型的工具、如何管理长时间运行的 Agent 的上下文，以及如何制定缓存策略，请参阅 `agent-design.md`。

<a id="user-defined-tools"></a>

## 用户自定义工具

<a id="tool-definition-structure"></a>

### 工具定义的结构

> **注意：** 使用 Tool Runner（beta）时，工具的 schema 会根据函数签名（Python）、Zod schema（TypeScript）、带注解的类（Java）、`jsonschema` struct tag（Go）或 `BaseTool` 子类（Ruby）自动生成。下文的原始 JSON Schema 格式适用于手动定义工具的场景，也适用于不支持 Tool Runner 的 SDK。PHP 的 `BetaRunnableTool` 也属于手动定义方式，它在手写的 schema 外封装一个运行闭包。

每个工具都需要名称、描述，以及定义其输入的 JSON Schema：

```json
{
  "name": "get_weather",
  "description": "Get current weather for a location",
  "input_schema": {
    "type": "object",
    "properties": {
      "location": {
        "type": "string",
        "description": "City and state, e.g., San Francisco, CA"
      },
      "unit": {
        "type": "string",
        "enum": ["celsius", "fahrenheit"],
        "description": "Temperature unit"
      }
    },
    "required": ["location"]
  }
}
```

**工具定义的最佳实践：**

- 使用清晰且能体现用途的名称（例如 `get_weather`、`search_database`、`send_email`）
- 编写详细的描述，Claude 会据此判断何时使用该工具。除了说明工具的用途，还要**明确规定*何时*调用该工具**（例如“当用户询问当前价格或近期事件时，调用此工具”）。较新的 Opus 模型调用工具时更为谨慎，在描述中写明触发条件，可以提高模型在应当调用工具时实际调用的比例，且这一提升可以量化。
- 为每个属性提供描述
- 对于取值范围固定的参数，使用 `enum`
- 在 `required` 中标记确实必填的参数，将其余参数设为可选并提供默认值

---

<a id="eager-input-streaming-default-for-streaming-requests-with-client-tools"></a>

### 即时输入流式传输（使用客户端工具的流式请求的默认做法）

默认情况下，API 会先**缓冲并验证每个工具输入参数**，再为该参数发出任何 `input_json_delta`。对于较小的 `{"location": "Paris"}`，这个延迟难以察觉。如果工具接收文件正文、代码块或文档，则必须等到整个参数生成完毕，客户端才会收到数据（一个包含 20K token 的参数会让流中断输出数分钟）。在工具上设置 `eager_input_streaming: true` 即可关闭该工具的缓冲机制：片段一生成就会通过流发送，第一个片段会立即到达，每个片段也会更长。事件序列保持一致（`content_block_start` -> `input_json_delta` × N -> `content_block_stop`），只有发送时机和验证保障会发生变化。

**默认规则：** 当请求采用流式传输（`client.messages.stream(...)`、`stream=True` 或启用了流式传输的 Tool Runner）并定义了用户自定义工具时，请为每个此类工具设置 `eager_input_streaming: true`。对于非流式请求（该设置会被忽略）、服务端工具（`web_search`、`code_execution`、`mcp_toolset` 等，这些工具不支持该字段）或客户端无法处理无效 JSON 的情况，请勿设置该字段。

```json
{
  "name": "write_file",
  "description": "Write text to a file",
  "eager_input_streaming": true,
  "input_schema": {
    "type": "object",
    "properties": {
      "path": {"type": "string"},
      "contents": {"type": "string", "description": "Full file contents"}
    },
    "required": ["path", "contents"]
  }
}
```

对于 Tool Runner，Python 的 `@beta_tool(eager_input_streaming=True)` 会透传该字段。TypeScript 的 `betaZodTool()` 和 `betaTool()` 在 `@anthropic-ai/sdk` 0.136.0 及更高版本中接受该选项，较早版本请使用 `const tool = { ...betaZodTool({...}), eager_input_streaming: true }`。在 Go、Java、Ruby、C# 和 PHP 中，该字段位于工具参数类型上（`EagerInputStreaming`、`.eagerInputStreaming(true)`、`eager_input_streaming:`）。

**关闭缓冲的影响及处理方式。** 关闭缓冲后，API 不会验证参数，也不会对参数执行强制类型转换。因此，累积得到的 `partial_json` 可能出现两种情况：（a）参数在 `max_tokens` 处被截断，或（b）模型输出了无效的 JSON。两个 SDK 都使用具备*容错能力*的部分 JSON 解析器来累积输入，因此遇到格式错误的输入时，往往会返回一个悄然截断的对象（例如字符串中未转义的引号会让字符串提前结束，末尾的无效内容会被丢弃），而不是抛出异常。不要依赖异常来发现这类问题。务必执行以下操作：

1. **运行工具前，按照工具的 schema 验证解析后的输入。** 支持类型验证的 Tool Runner 辅助功能会自动执行这项检查，验证失败时绝不会调用 `run`。这些功能包括 TypeScript 的 `betaZodTool`（Zod）、用于带类型注解参数的函数的 Python `@beta_tool`、Java 带注解的类、Go 的 struct tag，以及 Ruby 的 `BaseTool`。接受原始 JSON Schema 的辅助功能**不会**在运行时执行验证。TypeScript 的 `betaTool()` 和 PHP 的 `BetaRunnableTool` 会把解析得到的内容原样交给 `run`，因此使用它们时，请在 `run` 内进行验证（或不给该工具设置 `eager_input_streaming`）。如果手动编写循环，请自行验证（TypeScript 使用 `schema.safeParse(block.input)`，Python 使用 pydantic 模型或显式类型检查），并按无效 JSON 的方式处理验证失败。直接使用 SSE 或 cURL 的客户端应先对累积的片段执行严格的 `JSON.parse`，然后进行验证。
2. 如果存在 `tool_use` 块，请检查 `stop_reason == "max_tokens"`。截断的输入通常仍能被解析为有效的部分对象，因此需要通过这项检查发现截断。发现截断后，请调高 `max_tokens` 并重试，跳过本次工具执行。遇到 `stop_reason == "refusal"` 时也要停止，因为拒答可能在输入尚未生成完毕时截断 `tool_use`，因此绝不能执行该轮的任何工具。
3. 仍需捕获 SDK 在完全无法解析 JSON 时抛出的异常。**Python** 的流迭代器会抛出 `ValueError`（请将整个 `with client.messages.stream(...)` 代码块放在异常处理范围内）。**TypeScript** 在 `content_block_stop` 时构建出输入对象，因此错误会导致当时正在等待的操作失败。如果逐个迭代事件，失败的是 `for await (const event of stream)` 循环，否则失败的是 `await stream.finalMessage()`。因此，应将流的整个消费过程（迭代和最终读取）一并纳入异常处理范围，就像 Python 的处理方式会覆盖整个 `with` 代码块一样。**Tool Runner** 会在迭代时抛出同样的错误（请将整个循环放在异常处理范围内）。只捕获这一解析错误，重新抛出 SDK 中有明确类型的 API 错误（`RateLimitError`、`AuthenticationError`、…），以免将身份验证或限流错误误判为无效 JSON，并设置重试次数上限。
4. 如果验证失败时仍持有 `tool_use` 块（例如使用手动循环，且已完成 `finalMessage()` / `get_final_message()`，或直接使用 SSE），请跳过工具执行，将原始文本作为错误结果返回给 Claude，以便它重试：

```json
{
  "type": "tool_result",
  "tool_use_id": "toolu_01...",
  "is_error": true,
  "content": "{\"INVALID_JSON\": \"<the unparseable input you received>\"}"
}
```

如果 SDK 在该块生成完毕前就抛出异常（例如使用 Python 流式接口或两种 Tool Runner 中的任一种），就没有可回复的 `tool_use_id`，此时请重新发出请求。

请使用 JSON 库构建该封装，避免直接拼接字符串，以确保无效输入中的引号得到转义。在默认缓冲模式下，服务端会将同一个有问题的参数作为单个字符串值发送。即时模式只是把已有问题的处理移到了客户端。

**可用性：** Claude API、Claude Platform on AWS、Claude Models on Google Cloud（由 Anthropic 管理）、Amazon Bedrock、Vertex AI 和 Microsoft Foundry 上的所有模型均支持此功能（`shared/platform-availability.md`）。较早的 Amazon Bedrock 部署（Opus 4.5 / 4.6、Sonnet 4.0 / 4.5、Haiku 4.5）曾因该字段返回 400。如果遇到这种情况，请去掉该字段。部署在 API 前面的任何代理或网关也可能拒绝该字段。如果用户的代码指向自定义的 `base_url`，请先省略该字段，除非用户确认上游是真正的 API。

---

<a id="tool-choice-options"></a>

### 工具选择选项

控制 Claude 何时使用工具：

| 值 | 行为 |
| --------------------------------- | --------------------------------------------- |
| `{"type": "auto"}` | 由 Claude 决定是否使用工具（默认） |
| `{"type": "any"}` | Claude 必须使用至少一个工具 |
| `{"type": "tool", "name": "..."}` | Claude 必须使用指定的工具 |
| `{"type": "none"}` | Claude 无法使用工具 |

任何 `tool_choice` 值都可以包含 `"disable_parallel_tool_use": true`，以强制 Claude 在每条响应中最多使用一个工具。默认情况下，Claude 可以在一条响应中发出多个工具调用请求。

**Claude Fable 5.2、Claude Mythos 5.2、Claude Fable 5.1、Claude Mythos 5.1、Claude Opus 5.5 和 Claude Sonnet 5.5 拒绝强制使用工具**。在这些模型上，`{"type": "any"}` 和 `{"type": "tool", "name": ...}` 会返回 400（`tool_choice: type "tool" and "any" are not supported for this model.`，在 `count_tokens` 和 Batches 中也是如此）。这是特定模型的限制（Claude Fable 5 和 Claude Opus 5 接受这两种设置）。由于 `auto` 无法保证发起调用，请检查是否实际发起了调用，若未发起则重试。可以使用 `{"type": "auto"}`，并在提示词中明确要求（“使用 get_weather 工具回答”）。在工具上设置 `strict: true`，可延续 `any` 提供的保证，确保参数符合 schema。如果强制调用的唯一目的是提取 JSON，可以使用结构化输出（`output_config.format`）。`auto` 和 `none` 不受影响。将 `disable_parallel_tool_use` 与 `auto` 搭配使用时，仍表示最多调用一次（与 `any`/`tool` 搭配以实现“恰好调用一次”的方式已不可用）。将 `tool_choice` `any` 与 `strict: true` 搭配使用，仅适用于支持强制使用工具的模型。请参阅 `shared/model-migration.md` 中的“从 Claude Fable 5 迁移到 Claude Fable 5.1”。

---

<a id="tool-runner-vs-manual-loop"></a>

### Tool Runner 与手动循环

**Tool Runner（建议优先于手动循环使用）**。SDK 的 Tool Runner 会自动处理智能体循环。它会调用 API、检测工具调用请求、执行你的工具函数、将结果传回 Claude，并重复这一过程，直到 Claude 停止调用工具。Python、TypeScript、Java、Go、Ruby、PHP 和 C# SDK 均提供此功能（beta）。Python SDK 还提供 MCP 转换辅助函数（`anthropic.lib.tools.mcp`），可转换 MCP 工具、提示词和资源，以便与 Tool Runner 一起使用。详情请参阅 `python/claude-api/tool-use.md`。通过 Messages API 构建使用自定义工具的任何智能体时，**默认使用 Tool Runner**。

**Tool Runner 并非黑盒，仅仅因为“我需要控制执行过程”，通常无需改用手动循环。** 每次迭代都会在工具运行*之前*产出助手消息，并允许你介入，因此无需手写循环即可满足大多数“细粒度控制”需求。

- **人工审批与执行控制**。可以在工具的 run 函数中控制是否执行，在用户拒绝时直接返回“用户已拒绝”的结果。也可以检查迭代产出的消息中的工具调用，并使用 `set_messages_params()` / `setMessagesParams()` / `append_messages()` / `pushMessages()` 覆盖待处理的请求，在工具执行*之前*允许或拒绝该调用。只有在你未介入时，Tool Runner 才会自动运行你的函数。
- **错误拦截**。在工具结果传回 Claude 前检查结果（`generate_tool_call_response()` / `generateToolResponse()`），然后提前停止或自行处理。
- **结果修改**。在工具结果传回前修改它，例如添加 `cache_control` 以启用提示词缓存，或转换输出。
- **逐轮重试与参数调整**。例如，提高 `max_tokens` 后重新运行被截断的轮次，并通过 `max_iterations` 为整个循环设置上限。
- 同时支持**流式传输和上下文压缩**。可以使用服务端上下文压缩（beta `compact-2026-01-12`，在 `context_management` 中使用 `compact_20260112` 编辑），也可以使用 `compact_before_next_turn()`（`anthropic` 1.7.0 及更高版本）或 `compactBeforeNextTurn()`（`@anthropic-ai/sdk` 0.127.0 及更高版本），自行决定何时压缩。后两种方式需要使用 beta `compact-2026-09-04`，支持的模型和平台列在 `https://platform.claude.com/docs/en/build-with-claude/compaction-on-demand` 的“可用性”一节中。Python 1.0.0 以及发送 API 版本 `2026-10-21` 的 TypeScript 和 Ruby 版本均已移除 Tool Runner 原有的客户端上下文压缩选项。

这些钩子由 SDK 辅助功能提供，无需使用独立的 API 参数。要查看确切的方法名称和完整示例，请获取 `shared/live-sources.md` 中 *Claude API SDK 代码仓库*一节所列的对应语言 SDK 仓库（Tool Runner 的辅助功能位于各仓库的 `tools.md` / `helpers.md` 中）。随附的 `python/claude-api/tool-use.md` 和 `typescript/claude-api/tool-use.md` 展示了 Tool Runner 的基本配置。

**不要因为以下误解而改用手动循环**。

- Tool Runner 无需 Zod/Pydantic。`betaTool()`（TS）和 `@beta_tool`（Python）接受原始 JSON Schema。其他 SDK 使用普通结构体、映射或类。
- Tool Runner 让最后一轮*更容易*识别。Claude 停止调用工具时，迭代即告结束，最后产出的消息就是最终响应。大多数 SDK 也提供一次性运行的方式（`runner.until_done()` / `runner.runUntilDone()` / `RunToCompletion()`）。
- Tool Runner 支持确认和审批机制（见下方“安全”一节）。

**手动智能体循环**。仅在需要掌控*整个*循环时使用，例如需要 Tool Runner 未提供的控制能力（如自定义传输方式、SDK 无法构造的请求结构，或在 Tool Runner 不支持逐 token 流式传输的 SDK 中使用这一功能）、希望避免引入 beta 依赖，或控制流程无法通过 Tool Runner 的逐轮钩子实现（例如在循环中穿插与循环无关的工作）。审批控制、日志记录、拦截、结果修改和条件执行均**无需**采用手动循环，上文所述的 Tool Runner 已支持这些功能。持续循环直到 `stop_reason == "end_turn"`，每次都追加完整的 `response.content` 以保留 tool_use 块，并确保每个 `tool_result` 都包含对应的 `tool_use_id`。

**服务端工具的停止原因**。使用服务端工具（如代码执行、网页搜索）时，API 会在服务端运行采样循环。如果循环达到默认上限 10 次迭代，响应中会包含 `stop_reason: "pause_turn"`。要继续，请重新发送用户消息和助手响应，发起一次新的 API 请求，服务器会从上次暂停的位置继续。切勿额外添加“继续。”之类的用户消息。API 会识别末尾的 `server_tool_use` 块并自动继续。

```python
# 在智能体循环中处理 pause_turn
if response.stop_reason == "pause_turn":
    messages = [
        {"role": "user", "content": user_query},
        {"role": "assistant", "content": response.content},
    ]
    # 再次发起 API 请求，服务器会自动继续
    response = client.messages.create(
        model="claude-opus-5-5", messages=messages, tools=tools
    )
```

**注意**。从 `anthropic` 1.1.0 和 `@anthropic-ai/sdk` 0.121.0 起，Python 和 TypeScript 的 Tool Runner 会自动处理 `pause_turn` 并继续运行，每次继续运行均计入 `max_iterations`。在早期版本中，轮次暂停时 Tool Runner 会结束运行，并将该轮次的消息作为最终消息返回，不会报错。使用这些版本时，请在手动循环中处理 `pause_turn`。请参阅对应语言的 `tool-use.md`。

为 `max_continuations` 设置上限（例如 5），以防止无限循环。完整指南见 `https://platform.claude.com/docs/en/build-with-claude/handling-stop-reasons`。

> **安全**。每当 Claude 请求调用工具时，Tool Runner 都会自动执行你的工具函数。对于会产生副作用的工具（如发送电子邮件、修改数据库、执行金融交易），请验证输入，并要求破坏性操作经人工批准后方可执行。Tool Runner 和手动循环**都**支持这一机制。使用 Tool Runner 时，可以在工具的 run 函数内控制是否执行，提示用户确认，并在用户拒绝时直接返回“用户已拒绝”的结果。也可以检查每条迭代产出的消息中的工具调用，并用 `set_messages_params()` / `setMessagesParams()` 接管消息历史记录，在工具运行*之前*允许或拒绝该调用（只有在你未介入时，Tool Runner 才会自动执行你的函数）。使用手动循环时，直接在调用函数前判断是否允许执行。

---

<a id="handling-tool-results"></a>

### 处理工具结果

Claude 使用工具时，响应会包含一个 `tool_use` 块。你必须执行以下操作。

1. 使用提供的输入执行工具
2. 通过 `tool_result` 消息传回结果
3. 继续对话

**工具结果中的错误处理**。工具执行失败时，请设置 `"is_error": true`，并提供能说明问题的错误消息。Claude 通常会确认发生了错误，然后尝试其他方法或请求澄清。

**多次工具调用**。Claude 可以在一次响应中请求调用多个工具。请先处理所有调用，再继续对话，并将所有结果放在同一条 `user` 消息中传回。

---

<a id="server-side-tools-code-execution"></a>

## 服务端工具：代码执行

代码执行工具允许 Claude 在安全的沙箱容器中运行代码。服务端工具与用户定义的工具不同，它们在 Anthropic 的基础设施上运行，客户端无需执行任何操作。只需提供工具定义，其余工作由 Claude 处理。

<a id="key-facts"></a>

### 关键信息

- 在隔离的容器中运行（1 CPU、5 GiB RAM、5 GiB 磁盘空间）
- 无法访问互联网（完全在沙箱中运行）
- 使用预装了数据科学库的 Python 3.11
- 容器保留 30 天，可跨请求复用
- 与 web search 或 web fetch 工具搭配使用时免费。其他情况下，每个组织每月享有 1,550 小时免费额度，超出后按 $0.05/小时收费

<a id="tool-definition"></a>

### 工具定义

该工具无需 schema，只需在 `tools` 数组中声明即可：

```json
{
  "type": "code_execution_20260120",
  "name": "code_execution"
}
```

Claude 会自动获得使用 `bash_code_execution`（运行 shell 命令）和 `text_editor_code_execution`（创建、查看和编辑文件）的权限。

<a id="pre-installed-python-libraries"></a>

### 预装的 Python 库

- **数据科学**：pandas, numpy, scipy, scikit-learn, statsmodels
- **可视化**：matplotlib, seaborn
- **文件处理**：openpyxl, xlsxwriter, pillow, pypdf, pdfplumber, python-docx, python-pptx
- **数学**：sympy, mpmath
- **实用工具**：tqdm, python-dateutil, pytz, sqlite3

可以在运行时通过 `pip install` 安装其他包。

<a id="supported-file-types-for-upload"></a>

### 支持上传的文件类型

| 类型 | 扩展名 |
| ------ | ---------------------------------- |
| 数据 | CSV, Excel (.xlsx/.xls), JSON, XML |
| 图像 | JPEG, PNG, GIF, WebP |
| 文本 | .txt, .md, .py, .js 等 |

<a id="container-reuse"></a>

### 容器复用

跨请求复用容器可以保留状态（文件、已安装的包和变量）。从第一次响应中提取 `container_id`，并在后续请求中传入。

<a id="response-structure"></a>

### 响应结构

响应中的文本块与工具结果块交错排列：

- `text` - Claude 的说明
- `server_tool_use` - Claude 正在执行的操作
- `bash_code_execution_tool_result` - 代码执行输出（查看 `return_code` 确认执行成功或失败）
- `text_editor_code_execution_tool_result` - 文件操作结果

> **安全：** 将下载的文件写入磁盘前，务必使用 `os.path.basename()` / `path.basename()` 清理文件名，以防止路径遍历攻击。请将文件写入专用输出目录。

---

<a id="server-side-tools-web-search-and-web-fetch"></a>

## 服务端工具：Web Search 和 Web Fetch

Web Search 和 Web Fetch 让 Claude 能够搜索网页并获取页面内容。它们在服务端运行，只需加入工具定义，Claude 就会自动查询、获取页面并处理结果。

<a id="tool-definitions"></a>

### 工具定义

```json
[
  { "type": "web_search_20260209", "name": "web_search" },
  { "type": "web_fetch_20260209", "name": "web_fetch" }
]
```

<a id="dynamic-filtering-claude-opus-55--claude-opus-5--fable-55152--mythos-55152--opus-48--opus-47--opus-46--claude-sonnet-55--sonnet-5--sonnet-46"></a>

### 动态筛选（Claude Opus 5.5 / Claude Opus 5 / Fable 5/5.1/5.2 / Mythos 5/5.1/5.2 / Opus 4.8 / Opus 4.7 / Opus 4.6 / Claude Sonnet 5.5 / Sonnet 5 / Sonnet 4.6）

`web_search_20260209` 和 `web_fetch_20260209` 版本支持**动态筛选**。Claude 会编写并执行代码，在搜索结果进入上下文窗口之前进行筛选，从而提高准确性和 token 使用效率。动态筛选内置于这些工具版本中，会自动启用，无需单独声明 `code_execution` 工具或传入任何 beta 请求头。

```json
{
  "tools": [
    { "type": "web_search_20260209", "name": "web_search" },
    { "type": "web_fetch_20260209", "name": "web_fetch" }
  ]
}
```

也可以使用不带动态筛选功能的旧版 `web_search_20250305`。

> **注意：** 只有当应用需要独立于 Web Search 执行代码来完成自身任务（数据分析、文件处理、可视化）时，才应加入独立的 `code_execution` 工具。将它与 `_20260209` 版网页工具一并加入会创建第二个执行环境，可能使模型产生混淆。

---

<a id="server-side-tools-programmatic-tool-calling"></a>

## 服务端工具：程序化工具调用

在标准工具使用方式中，每次工具调用都需要一次往返。Claude 发起调用，结果进入 Claude 的上下文，Claude 进行推理，然后调用下一个工具。连续调用会增加延迟和 token 用量，而其中大部分中间数据之后都不会再用到。

程序化工具调用允许 Claude 将这些调用组合成一个脚本。脚本在代码执行容器中运行。脚本调用工具时，容器会暂停，待工具调用执行完毕后，结果会传回正在运行的代码，不会进入 Claude 的上下文。脚本通过常规控制流处理结果，只有最终输出会返回给 Claude。当需要连续调用许多工具，或中间结果较大、应在进入上下文窗口前进行筛选时，可以使用这种方式。

要获取完整文档，请抓取：

- URL: `https://platform.claude.com/docs/en/agents-and-tools/tool-use/programmatic-tool-calling`

---

<a id="server-side-tools-tool-search"></a>

## 服务端工具：Tool Search

Tool Search 工具让 Claude 能够从大型工具库中动态发现工具，无需将所有定义加载到上下文窗口中。如果工具很多，但每次请求只涉及少数工具，可以使用它。发现的工具 schema 会追加到请求中，这样可以保留提示词缓存。现有 schema 不会被替换（参见 `agent-design.md` § Agent 的缓存）。

要获取完整文档，请抓取：

- URL: `https://platform.claude.com/docs/en/agents-and-tools/tool-use/tool-search-tool`

---

<a id="mid-conversation-tool-changes-beta"></a>

## 在对话中更改工具（Beta）

**Beta 请求头为 `inline-tools-2026-09-15`（按值或按引用）或 `mid-conversation-tool-changes-2026-07-01`（按引用，Bedrock Mantle 和 Vertex 仅支持这一项）。支持 Claude Opus 5、Claude Opus 5.5、Claude Opus 4.8、Claude Fable 5、Claude Fable 5.1、Claude Fable 5.2、Claude Mythos 5、Claude Mythos 5.1、Claude Mythos 5.2、Claude Sonnet 5.5 和 Claude Haiku 5.5。Claude Sonnet 5 不受支持，Microsoft Foundry 上也不可用（可用性见 `shared/platform-availability.md`）。** 通常，`tools` 在整个对话期间保持固定。编辑它会改动提示词前缀的最开头，导致整个缓存失效（参见 `prompt-caching.md` § 失效层级）。此功能允许你在对话轮次之间添加和移除工具，同时保留已缓存的前缀。

这两种操作都以内容块的形式放在一条追加到 `messages[]` 的 `{"role": "system", ...}` 消息中。在 Claude API、Claude Platform on AWS 和 Claude Models on Google Cloud（由 Anthropic 管理）上，`inline-tools-2026-09-15` 也适用于这些更改，并且可以改用 `tool_addition` 携带完整定义（见下文）。这些示例使用 `tool_reference` 指定工具名称：

```python
# 移除操作必须紧邻一条 assistant 消息之前，或位于 messages 的末尾。
{"role": "system", "content": [
    {"type": "tool_removal", "tool": {"type": "tool_reference", "name": "get_weather"}},
]}

# 添加操作会启用一个在开始时通过 defer_loading 声明的工具。
{"role": "system", "content": [
    {"type": "tool_addition", "tool": {"type": "tool_reference", "name": "get_forecast"}},
]}
```

**按引用添加的工具必须已在 `tools[]` 中声明。如果工具起初处于隐藏状态，声明时还必须使用 `"defer_loading": True`。** 请求中已声明延迟加载的工具，但只有在 `tool_addition` 将其启用后，才会将其加载到模型的上下文中：

```python
tools = [
    {"name": "get_weather", "description": "Get weather",
     "input_schema": {"type": "object", "properties": {"city": {"type": "string"}}}},
    {"name": "get_forecast", "description": "Get 5-day forecast",
     "input_schema": {"type": "object", "properties": {"city": {"type": "string"}}},
     "defer_loading": True},
]
```

**要更改工具的定义**，使用 `inline-tools-2026-09-15` 时（适用于 Claude API、Claude Platform on AWS、Claude Models on Google Cloud（由 Anthropic 管理）），发送一条 `tool_addition`，其 `tool` 为 `{"type": "tool_definition", "definition": {...}}`。从该处开始，新定义会替换此前的同名定义，而 `tools[]` 保持首次发送时的内容（`shared/preserved-thinking-migration/causes.md`）。在 Beta 期间，computer use 和 browser use 工具无法用这种方式定义。请在 `tools` 中声明这些工具，再按引用添加。未启用该 Beta 功能时，任何内容块都无法更改同名工具的定义。请在整个对话期间保持每个工具的定义文本固定，并在新对话中使用更新后的文本。编辑 `tools[]` 中的条目会重置缓存，并使此前的 thinking 块失效。重新发送这些块时，Claude Fable 5.2 和 Claude Mythos 5.2 会对所有账号返回 400。其他执行该检查的模型是否返回 400 取决于账号（`shared/error-codes.md`）。

> 警告：早期预览版使用了不同的 beta header 和 block 结构，二者均已弃用。请将 `inline-tools-2026-09-15` 或 `mid-conversation-tool-changes-2026-07-01` 与 `tool_addition` / `tool_removal` 搭配使用。

SDK 的类型定义尚未涵盖这些 block。在 Python 中，请将它们作为普通 dict 传入；在 TypeScript 中，请添加 `@ts-expect-error`。

**如何在此功能与 tool search 之间选择：**tool search 用于*发现*，Claude 会自行从大型工具库中找到所需工具。对话中途更改工具用于*控制*，由应用决定工具集是否发生变化，例如切换模式、某项资源变得可用，或需要撤销某项能力，并明确告知 Claude。

---

<a id="agent-skills-messages-api"></a>

## Agent Skills (Messages API)

Agent Skills 将特定任务所需的指令和文件打包，Claude 会在相关时加载它们，例如 Anthropic 预构建的 `pptx`、`xlsx`、`pdf`、`docx` Skills。在 **Messages API** 中，通过 `container` 参数配合代码执行工具来启用 Skills。这用的**不是** Managed Agents 接口，也**不**使用 `client.beta.agents` / `sessions` / `environments`。可用性请参阅 `shared/platform-availability.md`。

每个请求都必须包含以下内容：

1. `client.beta.messages.create(...)`，并带上 `code-execution-2025-08-25` beta 标志（Skills 已结束 beta 阶段，无需 `skills-2025-10-02` header）。
2. `container={"skills": [{"type": "anthropic", "skill_id": "<id>", "version": "latest"}]}` — Skills 列表指定执行容器中可用的 Skills。
3. `tools=[{"type": "code_execution_20260521", "name": "code_execution"}]` — Skills 通过容器内的代码执行功能运行。

```python
response = client.beta.messages.create(
    model="claude-opus-5-5", max_tokens=16000,
    betas=["code-execution-2025-08-25"],
    container={"skills": [{"type": "anthropic", "skill_id": "pptx", "version": "latest"}]},
    tools=[{"type": "code_execution_20260521", "name": "code_execution"}],
    messages=[{"role": "user", "content": "Create a 3-slide presentation on X"}],
)
```

生成的文件（`.pptx`、`.xlsx`，……）会写入容器，响应会为每个文件提供一个文件 ID。将该 ID 传给 Files API（`client.files.download(file_id)` / `GET /v1/files/{id}/content`）即可下载文件。

通过 `GET /v1/skills` 列出可用的 Skills（无需 beta header）。

---

<a id="mcp-connector-beta"></a>

## MCP Connector（Beta）

MCP Connector 允许 Claude 直接通过 Messages API 调用托管在远程 MCP 服务器上的工具，MCP 连接由 Anthropic 在服务端建立。必须在 `client.beta.messages.create(...)` 中设置 beta 标志 `mcp-client-2025-11-20`。可用性请参阅 `shared/platform-availability.md`。

**必须同时提供两个参数：**

- `mcp_servers` — 服务器连接定义的数组：`[{"type": "url", "url": "<server URL>", "name": "<server-name>", "authorization_token": "<optional>"}]`
- `tools` — 必须包含一个按名称引用服务器的 `mcp_toolset` 条目：`[{"type": "mcp_toolset", "mcp_server_name": "<server-name>"}]`

toolset 中的 `mcp_server_name` 必须与 `mcp_servers` 中的某个 `name` 匹配。省略 `mcp_toolset` 条目会导致请求因验证错误而被拒绝。`mcp_servers` 中的每台服务器都必须恰好由一个 toolset 引用。

```python
client.beta.messages.create(
    model="claude-opus-5-5", max_tokens=1024,
    betas=["mcp-client-2025-11-20"],
    mcp_servers=[{"type": "url", "url": "https://example/sse", "name": "example-mcp"}],
    tools=[{"type": "mcp_toolset", "mcp_server_name": "example-mcp"}],
    messages=[...],
)
```

Go 使用带类型的常量 `anthropic.AnthropicBetaMCPClient2025_11_20`，旧常量 `...2025_04_04` 已弃用。

toolset 的可选字段包括 `default_config`（为所有工具设置默认值，例如用 `{"enabled": false}` 启用允许列表模式）和 `configs`（以工具名称为键，为各工具单独覆盖默认值）。

---

<a id="tool-use-examples"></a>

## 工具使用示例

你可以直接在工具定义中提供工具调用示例，展示典型用法并减少参数错误。这有助于 Claude 正确组织工具输入的格式，尤其是在工具的 schema 较复杂时。

要获取完整文档，请获取以下内容：

- URL: `https://platform.claude.com/docs/en/agents-and-tools/tool-use/implement-tool-use`

---

<a id="client-side-tools-computer-use"></a>

## 客户端工具：Computer Use

Computer Use 允许 Claude 与桌面环境交互，包括获取屏幕截图、操作鼠标和键盘。这是一个客户端工具，由你的应用提供环境并执行 Claude 请求的操作。Anthropic 会实时处理屏幕截图和操作请求，但不会托管该环境或保留数据。

Computer Use 需要沙盒计算环境，例如仅授予最低权限的专用虚拟机或容器（`https://platform.claude.com/docs/en/agents-and-tools/tool-use/computer-use-tool#security-considerations`）。

**有两种请求结构。** 目前的形式是 **computer toolset**，已正式发布，无需 beta header（支持的模型和平台见 `shared/live-sources.md` 中的 Computer Use 一行）。提供一个 `tools` 条目 `{"type": "computer_toolset_20260801"}`，**无需 `name`**，也无需提供显示尺寸。还可提供可选的 `configs` 映射来禁用成员工具（`{"zoom": {"enabled": false}}`。默认启用全部 17 个成员，包括 `zoom`）。Claude 的调用以 `tool_use` block 表示，其中 `name` 指明所调用的成员（`screenshot`、`left_click`、`type`、`zoom`，……），调用携带 `"toolset_name": "computer"`，且每轮通常有多个调用。请在下一条 `user` 消息中为每次调用返回一个 `tool_result`，**每个都要原样带回 `"toolset_name": "computer"`**（只有 `screenshot` / `zoom` 需要图像，其余用 `OK` 即可）。坐标以你返回的完整屏幕截图的像素空间为准，执行 `zoom` 后也是如此。屏幕截图在返回时必须已经符合模型的图像限制。早期的 `computer_20251124` 工具仍可在提供它的模型和平台上使用（beta `computer-use-2025-11-24`，使用带 `display_width_px` / `display_height_px` 的 `name: "computer"` 条目，操作放在 `input.action` 中）。两种形式不能用于同一个请求。**Claude Opus 5.5 在 Claude API 和 Google Cloud 上仅接受 toolset**。在这两个平台上，`computer_20251124` 会返回 400，Amazon Bedrock 仍接受该形式（`shared/model-migration.md` → 迁移到 Claude Opus 5.5 → 破坏性变更 4，其中说明了请求和智能体循环的变更。可在同时接受两种形式的 Claude Opus 5 上测试这些变更）。**Claude Sonnet 5.5 在 Claude API 和 Google Cloud 上仅接受 toolset**（在这两个平台上，`computer_20251124` 会返回 400，Amazon Bedrock 仍接受该形式，所有平台均不接受 `computer_20250124`）。请参阅 `shared/model-migration.md` → 迁移到 Claude Sonnet 5.5 → 破坏性变更 4。

**Claude Fable 5.2 和 Claude Mythos 5.2 在 Amazon Bedrock 以外的所有平台上均拒绝 `computer_20251124`，并在所有平台上均拒绝 `computer_20250124`。** 在提供 Computer Use 的平台上，这两个模型接受 toolset，其中包括为 Claude Fable 5.2 提供 Computer Use 的 Claude Platform on AWS。

要获取完整文档（包括成员工具参考、批量操作、缩放和 `computer_20251124` 迁移步骤），请获取以下内容：

- URL: `https://platform.claude.com/docs/en/agents-and-tools/tool-use/computer-use-tool.md`

---

<a id="context-editing"></a>

## 上下文编辑

随着长期运行的智能体不断累积对话轮次，上下文编辑会清除对话记录中已过时的工具结果和思考 block。上下文压缩会生成摘要，而上下文编辑会直接删减记录，被清除的内容会移除，也不会有替代内容。旧的工具输出已不再相关，且你希望精简记录并保留对话结构时，可以使用此功能。

**Beta。** 使用 `client.beta.messages.*` 时需启用 beta 标志 `context-management-2025-06-27`。通过 `context_management.edits` 配置策略类型，可选 `clear_tool_uses_20250919`（清除旧的工具结果，可选的 `clear_tool_inputs: true` 还会清除 tool_use 参数）或 `clear_thinking_20251015`（清除思考 block）。这些**不是**上下文压缩的策略类型。使用 beta 标志 `compact-2026-01-12` 的 `compact_20260112` 是单独的上下文压缩功能。

要获取完整文档，请获取以下内容：

- URL: `https://platform.claude.com/docs/en/build-with-claude/context-editing`

---

<a id="server-side-tools-advisor-beta"></a>

## 服务端工具：Advisor（Beta）

Advisor 工具将速度更快、成本更低的**执行模型**（请求顶层的 `model`）与能力更强的**顾问模型**（工具定义中的 `model` 字段）配合使用，由顾问模型在生成过程中提供策略指导。执行模型负责生成大部分 token，并向顾问模型征询规划建议。可用性请参阅 `shared/platform-availability.md`。

<a id="tool-definition-1"></a>

### 工具定义

```json
{
  "type": "advisor_20260301",
  "name": "advisor",
  "model": "claude-opus-4-8"
}
```

工具定义中的可选字段如下：

- `max_uses` — 单次请求可征询顾问模型的次数上限。超过上限时，`advisor_tool_result` block 的 `content` 将变为错误对象 `{"type": "advisor_tool_result_error", "error_code": "max_uses_exceeded"}`，即下方 payload 结构表中内容联合类型的第三个成员。
- `max_tokens` — 限制顾问模型单次调用的总输出量（思考内容和文本）。达到上限时，结果 block 会包含 `stop_reason: "max_tokens"`，执行模型看到的建议末尾会附上一条截断说明。服务端还会在顾问模型的提示词中加入一个标明剩余 token 预算的 block，以便顾问模型自行调整输出，控制在上限以内。
- `caching` — 控制顾问模型自身提示词的缓存，结构与缓存断点相同：`"caching": {"type": "ephemeral", "ttl": "5m"}`（`ttl` 可为 `"5m"` 或 `"1h"`，默认为 `"5m"`）。每次调用都会写入一个采用该 TTL 的缓存条目，以便同一对话中的后续调用读取保持不变的前缀。省略此字段时，顾问模型的提示词不会被缓存。

**顾问模型的能力必须至少与执行模型相当。** 无效的搭配会返回 `400 invalid_request_error`。有效搭配如下：

| 执行模型（请求中的 `model`） | 可用的 advisor 模型（工具中的 `model`） |
|---|---|
| `claude-haiku-4-5` / `claude-sonnet-4-6` | `claude-mythos-5-2`、`claude-fable-5-2`、`claude-mythos-5-1`、`claude-fable-5-1`、`claude-mythos-5`、`claude-fable-5`、`claude-opus-5-5`、`claude-opus-5`、`claude-opus-4-8`、`claude-opus-4-7`、`claude-opus-4-6`、`claude-sonnet-5-5`、`claude-sonnet-5`、`claude-haiku-5-5` 或 `claude-sonnet-4-6` |
| `claude-sonnet-5` / `claude-haiku-5-5` | `claude-mythos-5-2`、`claude-fable-5-2`、`claude-mythos-5-1`、`claude-fable-5-1`、`claude-mythos-5`、`claude-fable-5`、`claude-opus-5-5`、`claude-opus-5`、`claude-opus-4-8`、`claude-opus-4-7`、`claude-sonnet-5-5`、`claude-sonnet-5` 或 `claude-haiku-5-5` |
| `claude-opus-4-6` | `claude-mythos-5-2`、`claude-fable-5-2`、`claude-mythos-5-1`、`claude-fable-5-1`、`claude-mythos-5`、`claude-fable-5`、`claude-opus-5-5`、`claude-opus-5`、`claude-opus-4-8`、`claude-opus-4-7`、`claude-opus-4-6`、`claude-sonnet-5-5`、`claude-sonnet-5` 或 `claude-haiku-5-5` |
| `claude-opus-4-7` / `claude-opus-4-8` | `claude-mythos-5-2`、`claude-fable-5-2`、`claude-mythos-5-1`、`claude-fable-5-1`、`claude-mythos-5`、`claude-fable-5`、`claude-opus-5-5`、`claude-opus-5`、`claude-opus-4-8`、`claude-opus-4-7` 或 `claude-sonnet-5-5` |
| `claude-opus-5-5` / `claude-opus-5` / `claude-fable-5` / `claude-mythos-5` | `claude-mythos-5-2`、`claude-fable-5-2`、`claude-mythos-5-1`、`claude-fable-5-1`、`claude-mythos-5`、`claude-fable-5`、`claude-opus-5-5` 或 `claude-opus-5` |
| `claude-fable-5-1` / `claude-mythos-5-1` | `claude-mythos-5-2`、`claude-fable-5-2`、`claude-mythos-5-1` 或 `claude-fable-5-1`。这些执行模型（例如 `claude-opus-5-5`）会拒绝强制使用 `tool_choice`，因此请在提示词中引导模型调用 advisor |
| `claude-fable-5-2` / `claude-mythos-5-2` | 仅限 `claude-mythos-5-2` 或 `claude-fable-5-2`。使用任何其他 advisor 模型（包括 `claude-fable-5-1` 和 `claude-mythos-5-1`）都会返回 400。这些执行模型也会拒绝强制使用 `tool_choice` |
| `claude-sonnet-5-5` | `claude-mythos-5-2`、`claude-fable-5-2`、`claude-mythos-5-1`、`claude-fable-5-1`、`claude-mythos-5`、`claude-fable-5`、`claude-opus-5-5`、`claude-opus-5` 或 `claude-sonnet-5-5`。使用 Claude Opus 4.8 / 4.7 / 4.6、Claude Sonnet 5 或 Sonnet 4.6 作为 advisor 模型时会返回 400。所有受支持的 advisor 模型都会返回加密的 `advisor_redacted_result`。此执行模型会拒绝强制使用 `tool_choice`，因此请在提示词中引导模型调用 advisor |

> 警告：**advisor 的载荷结构因 advisor 模型而异。** 响应块始终是 `advisor_tool_result`，变化的是其中的 **`content`**，它是一个可辨识联合类型：
>
> | `content` 类型 | 字段 | 适用情形 |
> |---|---|---|
> | `advisor_result` | `text`、`stop_reason` | advisor 返回明文（例如 Opus 4.8） |
> | `advisor_redacted_result` | `encrypted_content`、`stop_reason` | advisor 返回加密输出，适用于 Claude Opus 5.5、Claude Opus 5、Claude Fable 5.2、Claude Mythos 5.2、Claude Fable 5.1、Claude Mythos 5.1、Claude Fable 5、Claude Mythos 5、Claude Sonnet 5.5、Claude Haiku 5.5 |
> | `advisor_tool_result_error` | `error_code` | 咨询失败，错误为 `max_uses_exceeded`、`prompt_too_long`、`too_many_requests`、`overloaded`、`unavailable`、`execution_time_exceeded` 或 `model_not_found` |
>
> 因此，请按 `advisor_tool_result.content` 的类型分支处理，响应块的类型始终相同。如果代码始终读取 `.text`，就无法从 Claude Opus 5.5 或 Claude Opus 5 的 advisor 响应中取得载荷，因为载荷位于 `encrypted_content` 下，只能原样回传，无法读取。

通过 `client.beta.messages.create(...)` 调用，并指定 `betas=["advisor-tool-2026-03-01"]`（或使用 `anthropic-beta: advisor-tool-2026-03-01` 请求头）。在多轮对话中，下一轮应将完整的 `response.content` 追加回 `messages`，其中包括所有 `advisor_tool_result` 块。即使历史记录中仍有 `advisor_tool_result` 块，也可以在后续轮次从 `tools` 中移除 advisor 工具。只要继续发送 `advisor-tool-2026-03-01` beta 请求头，这些块就会被接受且不会引发错误，而模型在该轮无法调用 advisor。仍有两种情况可能返回 400。第一，如果 advisor 调用尚未完成（在 `pause_turn` 之后，或在同一轮的 `tool_use` 之后），未包含该工具的请求会返回 400。第二，移除该工具或更改其 `model` 或 `caching` 会修改 `tools`，使历史记录中已有的思考块失效。在强制检查历史记录编辑的情况下（Claude Fable 5.2 和 Claude Mythos 5.2 的所有账户均适用），除非在当前请求和之后的每个请求中都将 `thinking.block_binding.prefix_mismatch_behavior` 设为 `"drop_block"`（beta `thinking-binding-controls-2026-08-01`），否则该请求会返回 400。因此，请只设置一次 `caching`，并且只在新对话中更改或移除 advisor。

> **Managed Agents 中的 advisor：** CMA 会话也支持 advisor。它通过代理的 `multiagent` 块（`{"type": "enabled", "model": ...}`）中的 `advisor` 成员配置，无需提供工具定义，也没有 `max_uses`/`max_tokens`/`caching` 选项。建议以线程事件的形式通过会话的事件流传递，因此不会生成 `advisor_tool_result` 块。请参阅 `shared/managed-agents-multiagent.md` -> Advisor。

---

<a id="client-side-tools-memory"></a>

## 客户端工具：Memory

Memory 工具让 Claude 能够通过一个记忆文件目录跨对话存储和检索信息。Claude 可以创建、读取、更新和删除在会话之间保留的文件。

<a id="key-facts-1"></a>

### 要点

- 该工具在客户端运行，由你的实现控制存储方式。
- 支持以下命令：`view`、`create`、`str_replace`、`insert`、`delete`、`rename`
- 对 `/memories` 目录中的文件执行操作。
- Python、TypeScript 和 Java SDK 提供用于实现记忆存储后端的辅助类和函数。

> **安全性：** 切勿在记忆文件中存储 API 密钥、密码、令牌或其他机密信息。请谨慎处理个人身份信息（PII），持久化存储用户数据前应查阅数据隐私法规（GDPR、CCPA）。参考实现未内置访问控制。在多用户系统中，请在工具处理程序中为每个用户实现独立的记忆目录，并实施身份验证。

如需完整的实现示例，请获取以下内容：

- Docs: `https://platform.claude.com/docs/en/agents-and-tools/tool-use/memory-tool.md`

---

<a id="client-side-tools-bash-and-text-editor"></a>

## 客户端工具：Bash 和文本编辑器

Bash 和文本编辑器是 **由 Anthropic 定义且无需提供 schema 的**工具。声明时只需指定 `type` 和 `name`，因为输入 schema 已内置于模型中，无法修改。**请勿传入 `input_schema`**，也不要定义名为 `"bash"` 的自定义工具，因为这样创建的用户定义工具不具备内置行为。

两者均**在客户端执行**：Claude 返回一个 `tool_use` 块，你的代码在本地执行操作，然后回传一个 `tool_result`。API 是无状态的，由你的应用在各轮之间维持 shell 会话或文件系统状态。

Anthropic 不为客户端工具托管沙箱。如需沙箱，请自行托管，例如为 Bash 工具（`https://platform.claude.com/docs/en/agents-and-tools/tool-use/bash-tool#security`）提供容器或虚拟机。

<a id="bash-tool-declaration"></a>

### Bash 工具声明

```json
{"type": "bash_20250124", "name": "bash"}
```

| 语言 | 声明 |
|---|---|
| Python / TypeScript / Ruby / cURL | 普通对象 `{"type": "bash_20250124", "name": "bash"}` |
| Go | `anthropic.ToolUnionParam{OfBashTool20250124: &anthropic.ToolBash20250124Param{}}` |
| Java | 来自 `com.anthropic.models.messages` 的 `.addTool(ToolBash20250124.builder().build())` |
| C# | 来自 `Anthropic.Models.Messages` 的 `Tools = [new ToolBash20250124()]` |
| PHP | `tools: [new \Anthropic\Messages\ToolBash20250124()]` |

Claude 的 `tool_use.input` 中包含 `{"command": "<string>"}` 或 `{"restart": true}`。请先检查是否有 `restart`，如果有，就重置会话并返回确认字符串。否则，运行 `command`，并返回合并后的 stdout 和 stderr。

> **安全性：命令是模型生成的不可信输出。** 请在隔离环境中运行命令，例如使用容器、虚拟机或受限用户账号。使用**允许列表**限定可执行程序，并拒绝 shell 运算符（`&&`、`|`、`;`、`` ` ``、`$()`）。请设置超时和资源限制，并记录每条命令。仅使用阻止列表不足以确保安全。

<a id="text-editor-tool-declaration"></a>

### 文本编辑器工具声明

```json
{"type": "text_editor_20250728", "name": "str_replace_based_edit_tool"}
```

可选字段 `max_characters` 用于限制 `view` 的输出。Java 提供带类型的 `ToolTextEditor20250728` 构建器（`com.anthropic.models.messages`）。其他静态类型语言的 SDK 遵循相同的命名模式。确切的类名请参阅 `{lang}/claude-api/tool-use.md` 中的 Anthropic-Defined Tools 一节。

> **安全性：`path` 是模型生成的不可信输出。请将所有文件操作限制在固定的项目根目录内。** 执行任何命令前，先将模型提供的 `path` 解析为规范路径，再确认它仍位于项目根目录内。如果路径越出根目录，请拒绝请求，例如通过 `..`、符号链接、根目录之外的绝对路径或 `%2e%2e%2f` 这类经过 URL 编码的路径遍历实现越界时。请使用语言内置的路径工具，例如在 Python 中先使用 `pathlib.Path.resolve()`，再检查 `.is_relative_to(root)`。切勿直接对原始 `path` 值调用 `open()` / `writeFile` / `unlink`。

`tool_use.input.command` 是以下选项之一：

| `command` | 其他输入 | 操作 |
|---|---|---|
| `view` | `path`，可选的 `view_range` | 返回文件内容或目录列表 |
| `create` | `path`、`file_text` | 使用 `file_text` 创建或覆盖文件。如果文件已存在，请先创建备份。 |
| `str_replace` | `path`, `old_str`, `new_str` | 仅替换一处匹配项，匹配数为 0 或 >1 时返回错误 |
| `insert` | `path`, `insert_line`, `insert_text` | 在第 `insert_line` 行之后插入 `insert_text`（0 表示文件开头） |

这两个工具在发生错误时都应返回 `{"type": "tool_result", "tool_use_id": "...", "content": "<error text>", "is_error": true}`，以便 Claude 恢复。

---

<a id="structured-outputs"></a>

## 结构化输出

结构化输出要求 Claude 的响应遵循指定的 JSON schema，确保输出有效且可解析。它并不是一个独立的工具，而是增强了 Messages API 的响应格式、工具参数验证，或两者兼有。

提供以下两项功能。

- **JSON 输出**（`output_config.format`）用于控制 Claude 的响应格式
- **严格工具使用**（`strict: true`）用于确保工具参数符合 schema

**支持的模型**包括 Claude Fable 5、Claude Mythos 5、Claude Fable 5.1、Claude Mythos 5.1、Claude Fable 5.2、Claude Mythos 5.2、Claude Opus 5.5、Claude Opus 5、Claude Opus 4.8、Claude Sonnet 5.5、Claude Sonnet 5、Claude Haiku 5.5 和 Claude Haiku 4.5。较早的模型（Claude Opus 4.7、Claude Opus 4.6、Claude Sonnet 4.6 和 Claude Opus 4.5）也支持结构化输出。在 CMEK 组织中，Claude Fable 或 Claude Mythos 模型无法使用结构化输出（严格工具使用和 JSON 输出）。在这种情况下，请省略 `strict` 和 `output_config.format`，并在代码中验证输出。

> **建议**使用 `client.messages.parse()`，它会自动根据你的 schema 验证响应。直接使用 `messages.create()` 时，请使用 `output_config: {format: {...}}`。部分 SDK 方法（例如 `.parse()`）也接受便捷参数 `output_format`，但 API 层面的标准参数是 `output_config.format`。

<a id="json-schema-limitations"></a>

### JSON Schema 限制

**Supported:**

- 基本类型包括 object、array、string、integer、number、boolean 和 null
- `enum`, `const`, `anyOf`, `allOf`, `$ref`/`$def`
- 字符串格式包括 `date-time`、`time`、`date`、`duration`、`email`、`hostname`、`uri`、`ipv4`、`ipv6` 和 `uuid`
- `additionalProperties: false`（所有对象均必需）

**不支持以下内容**

- 递归 schema
- 数值约束（`minimum`、`maximum`、`multipleOf`）
- 字符串约束（`minLength`、`maxLength`）
- 复杂的数组约束
- 将 `additionalProperties` 设为 `false` 以外的任何值

Python 和 TypeScript SDK 会自动处理不受支持的约束，从发送给 API 的 schema 中移除这些约束，并在客户端验证这些约束。

<a id="important-notes"></a>

### 重要说明

- **首次请求延迟**。新 schema 需要进行一次编译，产生一次性开销。后续使用同一 schema 的请求会使用有效期为 24 小时的缓存。
- **拒绝响应**。如果 Claude 出于安全原因拒绝请求（`stop_reason: "refusal"`），输出可能不符合你的 schema。
- **Token 限制**。如果 `stop_reason: "max_tokens"`，输出可能不完整。请增大 `max_tokens`。
- **不兼容的功能**包括 Citations（会返回 400 错误）和消息预填充。
- **兼容的功能**包括 Batches API、流式传输、token 计数和扩展思考。

---

<a id="tips-for-effective-tool-use"></a>

## 有效使用工具的建议

1. **提供详细描述**。Claude 很大程度上依靠描述来理解何时以及如何使用工具。
2. **使用具体的工具名称**。`get_current_weather` 优于 `weather`。
3. **验证输入**。执行工具前务必验证工具输入。
4. **妥善处理错误**。返回包含有用信息的错误消息，以便 Claude 作出调整。
5. **限制工具数量**。工具过多可能让模型难以选择，因此应让工具集聚焦于所需任务。
6. **测试工具交互**。验证 Claude 能否在各种场景中正确使用工具。

要查看详细的工具使用文档，请获取以下内容。

- URL: `https://platform.claude.com/docs/en/agents-and-tools/tool-use/overview`

<!-- 本文件基于 Anthropic Skills 进行简体中文本地化。 -->
