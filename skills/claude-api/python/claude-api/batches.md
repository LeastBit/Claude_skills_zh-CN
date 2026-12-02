<a id="message-batches-api---python"></a>

# Message Batches API - Python

Batches API (`POST /v1/messages/batches`) 以标准价格的 50% 异步处理 Messages API 请求。

<a id="key-facts"></a>

## 要点

- 每个批次最多包含 100,000 个请求，大小上限为 256 MB
- 大多数批次在 1 小时内完成，最长耗时为 24 小时
- 批次创建后，结果可在 29 天内获取
- 所有 token 用量的费用均降低 50%
- 支持 Messages API 的大多数功能（视觉、工具、缓存等），但批次中的请求无法设置 `stream`、`speed`、`fallbacks` 或 `max_tokens: 0`

---

<a id="create-a-batch"></a>

## 创建批次

```python
import anthropic
from anthropic.types.message_create_params import MessageCreateParamsNonStreaming
from anthropic.types.messages.batch_create_params import Request

client = anthropic.Anthropic()

message_batch = client.messages.batches.create(
    requests=[
        Request(
            custom_id="request-1",
            params=MessageCreateParamsNonStreaming(
                model="claude-opus-5-5",
                max_tokens=16000,
                messages=[{"role": "user", "content": "Summarize climate change impacts"}]
            )
        ),
        Request(
            custom_id="request-2",
            params=MessageCreateParamsNonStreaming(
                model="claude-opus-5-5",
                max_tokens=16000,
                messages=[{"role": "user", "content": "Explain quantum computing basics"}]
            )
        ),
    ]
)

print(f"批次 ID: {message_batch.id}")
print(f"Status: {message_batch.processing_status}")
```

---

<a id="poll-for-completion"></a>

## 轮询直至批次完成

```python
import time

while True:
    batch = client.messages.batches.retrieve(message_batch.id)
    if batch.processing_status == "ended":
        break
    print(f"Status: {batch.processing_status}, processing: {batch.request_counts.processing}")
    time.sleep(60)

print('批次处理完成！')
print(f"Succeeded: {batch.request_counts.succeeded}")
print(f"Errored: {batch.request_counts.errored}")
```

---

<a id="retrieve-results"></a>

## 获取结果

> **注意：**以下示例使用 `match/case` 语法，需要 Python 3.10+。对于较早版本，请改用链式 `if/elif`。

```python
for result in client.messages.batches.results(message_batch.id):
    match result.result.type:
        case "succeeded":
            msg = result.result.message
            text = next((b.text for b in msg.content if b.type == "text"), "")
            print(f"[{result.custom_id}] {text[:100]}")
        case "errored":
            if result.result.error.type == "invalid_request":
                print(f"[{result.custom_id}] 验证错误 - 请修正请求后重试")
            else:
                print(f"[{result.custom_id}] 服务端错误 - 可以安全重试")
        case "canceled":
            print(f"[{result.custom_id}] Canceled")
        case "expired":
            print(f"[{result.custom_id}] 已过期 - 请重新提交")
```

---

<a id="cancel-a-batch"></a>

## 取消批次

```python
cancelled = client.messages.batches.cancel(message_batch.id)
print(f"Status: {cancelled.processing_status}")  # "canceling"
```

---

<a id="list-batches-auto-pagination"></a>

## 列出批次（自动分页）

遍历任何 `list()` 调用的返回值时，都会自动遍历所有页面。若要获取完整结果集，请勿通过索引访问 `.data`：

```python
for batch in client.messages.batches.list(limit=20):
    print(batch.id, batch.processing_status)
```

如需手动控制分页，请使用 `first_page.has_next_page()` / `first_page.get_next_page()` / `first_page.next_page_info()`。`first_page.data` 包含当前页的条目，`first_page.last_id` 是游标。

---

<a id="batch-with-prompt-caching"></a>

## 在批次中使用提示词缓存

```python
shared_system = [
    {"type": "text", "text": "You are a literary analyst."},
    {
        "type": "text",
        "text": large_document_text,  # 由所有请求共享
        "cache_control": {"type": "ephemeral"}
    }
]

message_batch = client.messages.batches.create(
    requests=[
        Request(
            custom_id=f"analysis-{i}",
            params=MessageCreateParamsNonStreaming(
                model="claude-opus-5-5",
                max_tokens=16000,
                system=shared_system,
                messages=[{"role": "user", "content": question}]
            )
        )
        for i, question in enumerate(questions)
    ]
)
```

---

<a id="full-end-to-end-example"></a>

## 完整的端到端示例

```python
import anthropic
import time
from anthropic.types.message_create_params import MessageCreateParamsNonStreaming
from anthropic.types.messages.batch_create_params import Request

client = anthropic.Anthropic()

# 1. 准备请求
items_to_classify = [
    "The product quality is excellent!",
    "Terrible customer service, never again.",
    "It's okay, nothing special.",
]

requests = [
    Request(
        custom_id=f"classify-{i}",
        params=MessageCreateParamsNonStreaming(
            model="claude-haiku-5-5",
            # Claude Haiku 5.5 默认启用思考，思考所用的 token 计入 max_tokens
            max_tokens=1024,
            output_config={"effort": "low"},
            messages=[{
                "role": "user",
                "content": f"Classify as positive/negative/neutral (one word): {text}"
            }]
        )
    )
    for i, text in enumerate(items_to_classify)
]

# 2. 创建批次
batch = client.messages.batches.create(requests=requests)
print(f"已创建批次: {batch.id}")

# 3. 等待批次完成
while True:
    batch = client.messages.batches.retrieve(batch.id)
    if batch.processing_status == "ended":
        break
    time.sleep(10)

# 4. 收集结果
results = {}
for result in client.messages.batches.results(batch.id):
    if result.result.type == "succeeded":
        msg = result.result.message
        results[result.custom_id] = next((b.text for b in msg.content if b.type == "text"), "")

for custom_id, classification in sorted(results.items()):
    print(f"{custom_id}: {classification}")
```

<!-- 本文件基于 Anthropic Skills 进行简体中文本地化。 -->
