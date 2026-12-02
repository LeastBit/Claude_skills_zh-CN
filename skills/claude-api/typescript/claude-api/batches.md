<a id="message-batches-api---typescript"></a>

# Message Batches API - TypeScript

Batches API（`POST /v1/messages/batches`）以标准价格的 50% 异步处理 Messages API 请求。

<a id="key-facts"></a>

## 要点

- 每个批次最多包含 100,000 个请求，大小上限为 256 MB
- 大多数批次在 1 小时内完成，最长耗时为 24 小时
- 结果在批次创建后的 29 天内可获取
- 所有 token 的使用费用均降低 50%
- 支持大多数 Messages API 功能（视觉、工具、缓存等），但批处理请求中不能设置 `stream`、`speed`、`fallbacks` 或 `max_tokens: 0`

---

<a id="create-a-batch"></a>

## 创建批次

```typescript
import Anthropic from "@anthropic-ai/sdk";

const client = new Anthropic();

const messageBatch = await client.messages.batches.create({
  requests: [
    {
      custom_id: "request-1",
      params: {
        model: "claude-opus-5-5",
        max_tokens: 16000,
        messages: [
          { role: "user", content: "Summarize climate change impacts" },
        ],
      },
    },
    {
      custom_id: "request-2",
      params: {
        model: "claude-opus-5-5",
        max_tokens: 16000,
        messages: [
          { role: "user", content: "Explain quantum computing basics" },
        ],
      },
    },
  ],
});

console.log(`批次 ID: ${messageBatch.id}`);
console.log(`Status: ${messageBatch.processing_status}`);
```

---

<a id="poll-for-completion"></a>

## 轮询直到批次完成

```typescript
let batch;
while (true) {
  batch = await client.messages.batches.retrieve(messageBatch.id);
  if (batch.processing_status === "ended") break;
  console.log(
    `Status: ${batch.processing_status}, processing: ${batch.request_counts.processing}`,
  );
  await new Promise((resolve) => setTimeout(resolve, 60_000));
}

console.log("批次处理完成！");
console.log(`Succeeded: ${batch.request_counts.succeeded}`);
console.log(`Errored: ${batch.request_counts.errored}`);
```

---

<a id="retrieve-results"></a>

## 获取结果

```typescript
for await (const result of await client.messages.batches.results(
  messageBatch.id,
)) {
  switch (result.result.type) {
    case "succeeded":
      console.log(
        `[${result.custom_id}] ${result.result.message.content[0].text.slice(0, 100)}`,
      );
      break;
    case "errored":
      if (result.result.error.type === "invalid_request") {
        console.log(`[${result.custom_id}] 验证错误 - 修正后重试`);
      } else {
        console.log(`[${result.custom_id}] 服务端错误 - 可以安全重试`);
      }
      break;
    case "expired":
      console.log(`[${result.custom_id}] 已过期 - 请重新提交`);
      break;
  }
}
```

---

<a id="cancel-a-batch"></a>

## 取消批次

```typescript
const cancelled = await client.messages.batches.cancel(messageBatch.id);
console.log(`Status: ${cancelled.processing_status}`); // "canceling"
```

<!-- 本文件基于 Anthropic Skills 进行简体中文本地化。 -->
