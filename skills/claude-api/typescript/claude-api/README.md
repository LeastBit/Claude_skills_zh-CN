<a id="claude-api---typescript"></a>

# Claude API - TypeScript

| 功能 | 命名空间 | 主要类型 / 调用 |
|---|---|---|
| 用户档案 | beta | `client.beta.userProfiles.create(...)` / `.retrieve(id)` / `.list()`。在 `client.beta.messages.create` 中传入返回的档案 ID。需要 beta 请求头，请查阅 SDK 的 beta-headers 参考文档以获取当前的标志值。 |

<a id="installation"></a>

## 安装

```bash
npm install @anthropic-ai/sdk
```

> **读取本地文件（ESM）：** `__dirname` 和 `__filename` 在 ES 模块中均**未定义**，使用其中任意一个都会在运行时抛出 `ReferenceError: __dirname is not defined`。要相对于当前工作目录读取文件，直接传入相对路径（`fs.readFileSync("./sample.png")`）。要使用相对于脚本的路径，请根据 `import.meta.url` 得出目录，写法为 `const here = path.dirname(fileURLToPath(import.meta.url))`。切勿在 ESM 的 `.ts` 文件中写入 `path.join(__dirname, ...)`。

<a id="client-initialization"></a>

## 客户端初始化

```typescript
import Anthropic from "@anthropic-ai/sdk";

// 默认方式，从环境中解析凭据：
// ANTHROPIC_API_KEY、ANTHROPIC_AUTH_TOKEN 或 `ant auth login` 档案。
// 本地开发时优先使用此方式，切勿硬编码密钥。
const client = new Anthropic();

// 显式指定 API 密钥（仅在必须注入特定密钥时使用）
const client = new Anthropic({ apiKey: "your-api-key" });
```

---

<a id="basic-message-request"></a>

## 基本消息请求

```typescript
const response = await client.messages.create({
  model: "claude-opus-5-5",
  max_tokens: 16000,
  messages: [{ role: "user", content: "What is the capital of France?" }],
});
// response.content 的类型是 ContentBlock[]，其元素为可辨识联合类型。通过 .type 缩小类型范围
// 之后再访问 .text（若省略这一步，TypeScript 会在访问 content[0].text 时报错）。
for (const block of response.content) {
  if (block.type === "text") {
    console.log(block.text);
  }
}
```

---

<a id="system-prompts"></a>

## 系统提示词

```typescript
const response = await client.messages.create({
  model: "claude-opus-5-5",
  max_tokens: 16000,
  system:
    "You are a helpful coding assistant. Always provide examples in Python.",
  messages: [{ role: "user", content: "How do I read a JSON file?" }],
});
```

<a id="mid-conversation-system-messages-model-gated"></a>

### 对话中途的系统消息（仅部分模型支持）

对于在对话中途收到的操作者指令（如切换模式、注入状态），请将 `{role: "system", ...}` 追加到 `messages`，以保留已缓存的前缀，并让指令具有操作者权限。编辑顶层 `system` 会失去这些效果。该消息必须紧跟在一条用户消息之后，或紧跟在一条以调用服务端工具结束的 `assistant` 消息之后。它必须是 `messages` 中的最后一项，或者后面紧跟一个 `assistant` 轮次，且不能是 `messages[0]`。不支持此功能的模型会返回 400（`role 'system' is not supported on this model`）。有关何时使用此方式以及何时使用顶层 `system`，请参阅 `shared/prompt-caching.md`。

```typescript
// 直接使用常规的 client.messages.create 即可，无需 beta 请求头。
const response = await client.messages.create({
  model: MODEL_ID, // must support mid-conversation system messages
  max_tokens: 16000,
  system: [
    { type: "text", text: STABLE_SYSTEM, cache_control: { type: "ephemeral" } },
  ],
  messages: [
    ...history,
    { role: "user", content: userMessage },
    { role: "system", content: "Terse mode enabled - keep responses under 40 words." },
  ],
});
```

---

<a id="vision-images"></a>

## 视觉能力（图像）

<a id="url"></a>

### URL

```typescript
const response = await client.messages.create({
  model: "claude-opus-5-5",
  max_tokens: 16000,
  messages: [
    {
      role: "user",
      content: [
        {
          type: "image",
          source: { type: "url", url: "https://example.com/image.png" },
        },
        { type: "text", text: "Describe this image" },
      ],
    },
  ],
});
```

<a id="base64"></a>

### Base64

```typescript
import fs from "fs";

const imageData = fs.readFileSync("image.png").toString("base64");

const response = await client.messages.create({
  model: "claude-opus-5-5",
  max_tokens: 16000,
  messages: [
    {
      role: "user",
      content: [
        {
          type: "image",
          source: { type: "base64", media_type: "image/png", data: imageData },
        },
        { type: "text", text: "What's in this image?" },
      ],
    },
  ],
});
```

---

<a id="prompt-caching"></a>

## 提示词缓存

**缓存按前缀匹配**。前缀中任意位置的任何字节发生变化，都会使该位置之后的缓存全部失效。有关缓存位置的常用做法、架构建议（固定系统提示词、确保工具顺序一致、选择易变内容的放置位置）以及排查无提示缓存失效的核查清单，请参阅 `shared/prompt-caching.md`。

<a id="automatic-caching-recommended"></a>

### 自动缓存（推荐）

使用顶层 `cache_control` 可自动缓存请求中最后一个可缓存的内容块：

```typescript
const response = await client.messages.create({
  model: "claude-opus-5-5",
  max_tokens: 16000,
  cache_control: { type: "ephemeral" }, // auto-caches the last cacheable block
  system: "You are an expert on this large document...",
  messages: [{ role: "user", content: "Summarize the key points" }],
});
```

<a id="manual-cache-control"></a>

### 手动控制缓存

如需更细粒度的控制，请将 `cache_control` 添加到指定的内容块：

```typescript
const response = await client.messages.create({
  model: "claude-opus-5-5",
  max_tokens: 16000,
  system: [
    {
      type: "text",
      text: "You are an expert on this large document...",
      cache_control: { type: "ephemeral" }, // default TTL is 5 minutes
    },
  ],
  messages: [{ role: "user", content: "Summarize the key points" }],
});

// 显式指定 TTL（生存时间）
const response2 = await client.messages.create({
  model: "claude-opus-5-5",
  max_tokens: 16000,
  system: [
    {
      type: "text",
      text: "You are an expert on this large document...",
      cache_control: { type: "ephemeral", ttl: "1h" }, // 1 hour TTL
    },
  ],
  messages: [{ role: "user", content: "Summarize the key points" }],
});
```

<a id="verifying-cache-hits"></a>

### 验证缓存命中

```typescript
console.log(response.usage.cache_creation_input_tokens); // tokens written to cache (~1.25x cost)
console.log(response.usage.cache_read_input_tokens);     // 从缓存提供的 token（费用约为 0.1x）
console.log(response.usage.input_tokens);                // 未缓存的 token（按全价计费）
```

如果使用相同前缀反复发送请求时，`cache_read_input_tokens` 始终为零，则有因素在无提示的情况下使缓存失效，例如系统提示词中的 `Date.now()` 或 UUID、不确定的键顺序，或发生变化的工具集合。完整的排查表见 `shared/prompt-caching.md`。

---

<a id="extended-thinking"></a>

## 扩展思考

> **Fable / Mythos 5/5.1/5.2、Claude Opus 5.5、Claude Opus 5、Opus 4.8、Opus 4.7、Opus 4.6 和 Sonnet 4.6：**使用自适应思考。Fable / Mythos 5/5.1/5.2、Claude Opus 5.5、Claude Opus 5、Opus 4.8 和 4.7 已移除 `budget_tokens`（传入时会返回 400）。在 Opus 4.6 和 Sonnet 4.6 上，该用法已弃用。
> **Claude Opus 5.5：**思考始终开启。省略 `thinking` 即可（传入 `{ type: "adaptive" }` 效果相同）。无论 effort 取何值，传入 `{ type: "disabled" }` 或指定思考预算都会返回 400。通过 `output_config.effort` 控制思考深度。此模型的默认值为 `medium`，Claude Opus 5 的默认值为 `high`。
> **Claude Opus 5：**默认开启思考。省略 `thinking` 会启用自适应思考（传入 `{ type: "adaptive" }` 效果相同），而在 Opus 4.8/4.7 上，省略该参数会关闭思考。仅当 effort 为 `high` 或更低时才接受 `{ type: "disabled" }`，与 `xhigh`/`max` 搭配使用会返回 400。
> **Claude Haiku 5.5：**仅支持自适应思考，默认开启。传入 `budget_tokens` 会返回 400。
> **较早的模型：**使用 `thinking: {type: "enabled", budget_tokens: N}`（必须 < `max_tokens`，最小值为 1024）。

```typescript
// Fable / Mythos 5/5.1/5.2 / Claude Opus 5.5 / Claude Opus 5 / Opus 4.8 / 4.7 / 4.6：自适应思考（推荐）
const response = await client.messages.create({
  model: "claude-opus-5-5",
  max_tokens: 16000,
  thinking: { type: "adaptive", display: "summarized" }, // display opt-in: default is omitted (empty thinking text) on Fable 5/5.1/5.2, Mythos 5/5.1/5.2, Claude Opus 5.5, Claude Opus 5, Opus 4.8/4.7, Claude Sonnet 5.5, and Claude Sonnet 5
  output_config: { effort: "high" }, // low | medium | high | xhigh | max
  messages: [
    { role: "user", content: "Solve this math problem step by step..." },
  ],
});

for (const block of response.content) {
  if (block.type === "thinking") {
    console.log("Thinking:", block.thinking);
  } else if (block.type === "text") {
    console.log("Response:", block.text);
  }
}
```

---

<a id="error-handling"></a>

## 错误处理

请使用 SDK 中有类型定义的异常类，切勿通过字符串匹配来判断错误消息：

```typescript
import Anthropic from "@anthropic-ai/sdk";

try {
  const response = await client.messages.create({...});
} catch (error) {
  if (error instanceof Anthropic.BadRequestError) {
    console.error("Bad request:", error.message);
  } else if (error instanceof Anthropic.AuthenticationError) {
    console.error("API 密钥无效");
  } else if (error instanceof Anthropic.RateLimitError) {
    console.error("已触发限流，请稍后重试");
  } else if (error instanceof Anthropic.APIError) {
    console.error(`API error ${error.status}:`, error.message);
  }
}
```

所有类都继承自 `Anthropic.APIError`，并带有类型明确的 `status` 字段。检查时，从最具体的异常类开始，逐步检查更通用的异常类。完整的错误代码参考见 [shared/error-codes.md](../../shared/error-codes.md)。

---

<a id="multi-turn-conversations"></a>

## 多轮对话

API 是无状态的，因此每次都要发送完整的对话历史（使用消息线程 `shared/message-threads.md` 时除外）。使用 `Anthropic.MessageParam[]` 指定消息数组的类型：

```typescript
const messages: Anthropic.MessageParam[] = [
  { role: "user", content: "My name is Alice." },
  { role: "assistant", content: "Hello Alice! Nice to meet you." },
  { role: "user", content: "What's my name?" },
];

const response = await client.messages.create({
  model: "claude-opus-5-5",
  max_tokens: 16000,
  messages: messages,
});
```

**Rules:**

- 允许连续发送相同角色的消息，API 会将这些消息合并为一个轮次
- 第一条消息必须是 `user`
- 所有 API 数据结构都应使用 SDK 类型（`Anthropic.MessageParam`、`Anthropic.Message`、`Anthropic.Tool` 等），切勿重新定义等效接口

---

<a id="compaction-long-conversations"></a>

### 上下文压缩（长对话）

> **Beta，适用于 Fable / Mythos 5/5.1/5.2、Claude Opus 5.5、Claude Opus 5、Opus 4.8、Opus 4.7、Opus 4.6 和 Sonnet 4.6。** 当输入 token 数达到压缩触发阈值（默认为 150K）时，服务端会自动对较早的上下文生成摘要。API 会返回一个 `compaction` 块，后续请求必须将其传回。请追加完整的 `response.content`，仅追加文本不够。

```typescript
import Anthropic from "@anthropic-ai/sdk";

const client = new Anthropic();
const messages: Anthropic.Beta.BetaMessageParam[] = [];

async function chat(userMessage: string): Promise<string> {
  messages.push({ role: "user", content: userMessage });

  const response = await client.beta.messages.create({
    betas: ["compact-2026-01-12"],
    model: "claude-opus-5-5",
    max_tokens: 16000,
    messages,
    context_management: {
      edits: [{ type: "compact_20260112" }],
    },
  });

  // 追加完整内容，必须保留上下文压缩块
  messages.push({ role: "assistant", content: response.content });

  const textBlock = response.content.find(
    (b): b is Anthropic.Beta.BetaTextBlock => b.type === "text",
  );
  return textBlock?.text ?? "";
}

// 上下文增大到阈值时会自动触发压缩
console.log(await chat("Help me build a Python web scraper"));
console.log(await chat("Add support for JavaScript-rendered pages"));
console.log(await chat("Now add rate limiting and error handling"));
```

---

<a id="stop-reasons"></a>

## 停止原因

响应中的 `stop_reason` 字段表明模型停止生成的原因：

| 值 | 含义 |
| --------------- | --------------------------------------------------------------- |
| `end_turn` | Claude 正常完成了响应 |
| `max_tokens` | 达到 `max_tokens` 上限，请提高该上限或使用流式传输 |
| `stop_sequence` | 遇到了自定义停止序列 |
| `tool_use` | Claude 请求调用工具，请执行该工具后继续 |
| `pause_turn` | 模型已暂停，可以恢复运行（智能体工作流） |
| `refusal` | Claude 出于安全原因拒绝响应，请检查 `stop_details` |

<a id="structured-stop-details"></a>

### 结构化停止详情

当 `stop_reason` 为 `"refusal"` 时，响应会包含一个 `stop_details` 对象，其中提供有关此次拒绝的结构化信息：

```typescript
if (response.stop_reason === "refusal" && response.stop_details) {
  console.log(`Category: ${response.stop_details.category}`); // e.g. "cyber", "bio", "reasoning_extraction", "frontier_llm", or null - see docs for the full set
  console.log(`Explanation: ${response.stop_details.explanation}`);
}
```

<a id="refusal-fallbacks-claude-fable-52---opt-in-by-default"></a>

### 拒绝时的回退（Claude Fable 5.2）— 默认在代码中启用

回退功能**需要主动启用**。未启用时，请求一旦被拒绝便会停止。默认在 `claude-fable-5-2` 代码中加入服务端参数 `fallbacks`。如果请求因政策被拒绝，API 会在同一次调用中使用回退模型重新运行同一请求。流式输出中途发生的拒绝按正常费率计费，回退执行按回退模型自身的费率计费，缓存价格会自动重新计算。如果在产生任何输出之前就发生拒绝，请参阅[拒绝如何计费](https://platform.claude.com/docs/en/build-with-claude/refusals-and-fallback#how-refusals-are-billed)。

```typescript
const response = await client.beta.messages.create({
  model: "claude-fable-5-2",
  max_tokens: 16000,
  betas: ["server-side-fallback-2026-07-01"],
  fallbacks: [{ model: "claude-opus-4-8" }],
  messages: [{ role: "user", content: "..." }],
});

// 切换点：本轮中每个运行过并拒绝请求的模型都对应一个回退块
for (const block of response.content) {
  if (block.type === "fallback") {
    console.log(`${block.from.model} declined; ${block.to.model} continued`);
  }
}

// 响应模型标识也适用于沿用已选模型的轮次，这些轮次不包含回退块。
// 结合 stop_reason 判断，因为回退模型本身也可能拒绝请求。
const fallbackRan = (response.usage.iterations ?? []).some(
  (entry) => entry.type === "fallback_message",
);
if (fallbackRan && response.stop_reason !== "refusal") {
  console.log(`提供服务的是 ${response.model}`);
}
```

最终响应中的 `stop_reason: "refusal"` 表示整条模型链都拒绝了请求。此数组形式接受 `server-side-fallback-2026-06-01` 或 `-2026-07-01`，而 `fallbacks: "default"` 标量形式需要 `-2026-07-01`（请参阅 `shared/model-migration.md` -> 迁移到 Claude Opus 5 -> 新增 API 功能）。`server-side-fallback-*` 取任何其他值都会返回 400。Batches API 会拒绝此参数，Amazon Bedrock、Vertex AI 和 Microsoft Foundry 也不提供此参数。在这些平台上，请改为在客户端注册客户端侧的 `betaRefusalFallbackMiddleware`。完整的行为说明涵盖粘性路由、计费、流式传输和在后续请求中回传回退轮次，请参阅 `shared/model-migration.md` -> 迁移到 Claude Fable 5.1 -> `refusal` 停止原因。

---

<a id="cost-optimization-strategies"></a>

## 成本优化策略

<a id="1-use-prompt-caching-for-repeated-context"></a>

### 1. 对重复使用的上下文启用提示词缓存

```typescript
// 自动缓存（最简单的方式，会缓存最后一个可缓存的块）
const response = await client.messages.create({
  model: "claude-opus-5-5",
  max_tokens: 16000,
  cache_control: { type: "ephemeral" },
  system: largeDocumentText, // e.g., 50KB of context
  messages: [{ role: "user", content: "Summarize the key points" }],
});

// 首次请求按全价计费
// 后续请求中，缓存部分的费用降低约 90%
```

<a id="2-use-token-counting-before-requests"></a>

### 2. 发送请求前统计 token 数量

```typescript
const countResponse = await client.messages.countTokens({
  model: "claude-opus-5-5",
  messages: messages,
  system: system,
});

const estimatedInputCost = countResponse.input_tokens * 0.000004; // $4/1M tokens
console.log(`预计输入费用：$${estimatedInputCost.toFixed(4)}`);
```

<!-- 本文件基于 Anthropic Skills 进行简体中文本地化。 -->
