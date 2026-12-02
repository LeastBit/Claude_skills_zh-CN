<a id="streaming---python"></a>

# 流式传输 - Python

<a id="quick-start"></a>

## 快速入门

```python
with client.messages.stream(
    model="claude-opus-5-5",
    max_tokens=64000,
    messages=[{"role": "user", "content": "Write a story"}]
) as stream:
    for text in stream.text_stream:
        print(text, end="", flush=True)
```

<a id="async"></a>

### 异步

```python
async with async_client.messages.stream(
    model="claude-opus-5-5",
    max_tokens=64000,
    messages=[{"role": "user", "content": "Write a story"}]
) as stream:
    async for text in stream.text_stream:
        print(text, end="", flush=True)
```

<a id="low-level-streamtrue"></a>

### 底层用法：`stream=True`

推荐使用上文的辅助方法 `messages.stream()`，它会累积状态，并提供 `text_stream` / `get_final_message()`。如果只需要原始事件迭代器，并希望降低内存占用，可以改为向 `messages.create()` 传入 `stream=True`：

```python
for event in client.messages.create(
    model="claude-opus-5-5",
    max_tokens=64000,
    messages=[{"role": "user", "content": "Write a story"}],
    stream=True,
):
    print(event.type)
```

这种用法不会自动累积最终消息。

---

<a id="handling-different-content-types"></a>

## 处理不同类型的内容

Claude 可能返回文本、思考块或工具调用。请分别按对应类型处理：

> **Fable / Mythos 5/5.1/5.2 / Claude Opus 5.5 / Claude Opus 5 / Opus 4.8 / Opus 4.7 / Opus 4.6：**使用 `thinking: {type: "adaptive"}`。在 Claude Opus 5.5 和 Claude Opus 5 上，完全省略 `thinking` 也会启用 adaptive（Claude Opus 5.5 只接受这一设置，`disabled` 和 `budget_tokens` 都会返回 400）。在较早的模型上，改用 `thinking: {type: "enabled", budget_tokens: N}`。

```python
with client.messages.stream(
    model="claude-opus-5-5",
    max_tokens=64000,
    thinking={"type": "adaptive", "display": "summarized"},  # 显示思考文本需显式启用：在 Fable 5/5.1/5.2、Mythos 5/5.1/5.2、Claude Opus 5.5、Claude Opus 5、Opus 4.8/4.7、Claude Sonnet 5.5 和 Claude Sonnet 5 上，默认省略思考文本（思考文本为空）
    messages=[{"role": "user", "content": "Analyze this problem"}]
) as stream:
    for event in stream:
        if event.type == "content_block_start":
            if event.content_block.type == "thinking":
                print("\n[Thinking...]")
            elif event.content_block.type == "text":
                print("\n[Response:]")

        elif event.type == "content_block_delta":
            if event.delta.type == "thinking_delta":
                print(event.delta.thinking, end="", flush=True)
            elif event.delta.type == "text_delta":
                print(event.delta.text, end="", flush=True)
```

---

<a id="streaming-with-tool-use"></a>

## 工具调用中的流式传输

Python tool runner 支持流式处理。向 `client.beta.messages.tool_runner(...)` 传入 `stream=True` 后，每次迭代都会产出一条流，可逐个消费事件，并通过 `get_final_message()` 取得当前轮次累积的完整消息。对比见 `shared/tool-use-concepts.md` 的 Tool Runner vs Manual Loop 一节。用 `@beta_tool(eager_input_streaming=True)` 声明交给 runner 的工具，使工具输入在生成时逐步传输。默认规则见 `shared/tool-use-concepts.md` 的 Eager input streaming。输入无法解析时，runner 会跳过你的函数。迭代当前轮次的流时会抛出 `ValueError`，因此应捕获 `for ... in runner` 循环中的异常，失败时用迭代时同步维护的历史记录创建新的 runner。对每条产出的流，先取 `message = stream.get_final_message()` 并把它作为 assistant 消息追加到历史，再检查它的 `stop_reason`。遇到带 `tool_use` 的 `max_tokens`，或遇到 `refusal`，应当立即结束这一轮，省去会执行工具的 `generate_tool_call_response()`。仅在轮次继续时，获取 `runner.generate_tool_call_response()`，如果返回值为非 `None`，将其作为对应的 `tool_result` user 消息追加到历史。暂挂的轮次没有这条消息。Python runner 不提供读取 `params` 的接口，已消耗的 runner 无法再次迭代，继续执行的轮次如果缺少对应的工具结果，API 会拒绝这份历史。自 `anthropic` 1.1.0 起，runner 会自行恢复 `pause_turn`。更早版本见 `tool-use.md` 的 Server tools with the tool runner 一节。截断的文本回答仍然是该轮的最终消息。

仅在未使用 tool runner，且需要在调用工具时逐 token 流式传输的情况下，使用下面的手动循环模式。为每个用户自定义工具设置 `eager_input_streaming: True`。启用即时流式传输后，服务端不再验证输入。输入被截断时，Python SDK 的宽容解析器会返回一个不完整的对象（请检查 `stop_reason == "max_tokens"`）。JSON 格式有误时，解析器也可能返回被截断的对象而不报错（请在执行工具前验证解析后的输入）。只有完全无法解析的 JSON 才会**从流迭代器中**抛出 `ValueError`，因此应在流迭代处捕获该异常。schema 验证无法验证路径。模型提供的 `path` 属于不可信输出，因此写入前须确保路径位于项目根目录内（参见 `shared/tool-use-concepts.md` -> 文本编辑器安全说明）：

```python
import json
from pathlib import Path

ROOT = Path.cwd().resolve()

tools = [
    {
        "name": "write_file",
        "description": "Write text to a file at the given path",
        "eager_input_streaming": True,  # 较大的输入在生成时即开始流式传输
        "input_schema": {
            "type": "object",
            "properties": {
                "path": {"type": "string"},
                "contents": {"type": "string"},
            },
            "required": ["path", "contents"],
        },
    }
]

messages = [{"role": "user", "content": task}]
json_retries = 0

while True:
    try:
        with client.messages.stream(
            model="claude-opus-5-5",
            max_tokens=64000,
            tools=tools,
            messages=messages,
        ) as stream:
            for event in stream:
                if event.type == "text":
                    print(event.text, end="", flush=True)
                elif event.type == "input_json":
                    # 工具输入片段，在即时流式传输时立即送达
                    print(event.partial_json, end="", flush=True)
            response = stream.get_final_message()
        json_retries = 0  # 此上限适用于同一轮连续失败的次数
    except ValueError:
        # SDK 完全无法解析的 JSON。SDK 抛出异常时，tool_use
        # 块尚未完成，因此没有可用于回复的 tool_use_id。重新发起
        # 该轮请求（有次数上限）。API 错误不属于 ValueError，会继续向外传播。
        json_retries += 1
        if json_retries > 2:
            raise
        continue

    # 服务端工具已达到迭代上限：追加该轮消息并重新发送
    if response.stop_reason == "pause_turn":
        messages.append({"role": "assistant", "content": response.content})
        continue

    tool_uses = [b for b in response.content if b.type == "tool_use"]
    if response.stop_reason == "refusal" or not tool_uses:
        # end_turn、纯文本回答或拒绝（拒绝可能在
        # tool_use 的输入还未传完时将其截断）：无需执行工具
        break
    if response.stop_reason == "max_tokens":
        # 被截断的工具输入会解析为一个有效但不完整的对象，切勿执行该工具。
        raise RuntimeError("tool input truncated; retry with a higher max_tokens")

    # SDK 的宽容解析器可能在不报错的情况下返回被截断或类型错误的
    # 输入（例如遇到内部未转义的引号时），因此请先验证。
    tool_results = []
    for block in tool_uses:
        args = block.input
        if not (isinstance(args, dict) and isinstance(args.get("path"), str)
                and isinstance(args.get("contents"), str)):
            tool_results.append({"type": "tool_result", "tool_use_id": block.id, "is_error": True,
                                 "content": json.dumps({"INVALID_JSON": json.dumps(args)})})
            continue
        # `path` 是不可信的模型输出：解析该路径，并拒绝任何
        # 指向项目根目录之外的路径（`..`、绝对路径、符号链接），然后再
        # 写入。仅靠 schema 验证无法检查这一点。
        target = (ROOT / args["path"]).resolve()
        if not target.is_relative_to(ROOT):
            tool_results.append({"type": "tool_result", "tool_use_id": block.id, "is_error": True,
                                 "content": "path escapes the project root"})
            continue
        tool_results.append({"type": "tool_result", "tool_use_id": block.id,
                             "content": run_tool(block.name, {**args, "path": str(target)})})
    messages.append({"role": "assistant", "content": response.content})
    messages.append({"role": "user", "content": tool_results})
```

---

<a id="getting-the-final-message"></a>

## 获取最终消息

```python
with client.messages.stream(
    model="claude-opus-5-5",
    max_tokens=64000,
    messages=[{"role": "user", "content": "Hello"}]
) as stream:
    for text in stream.text_stream:
        print(text, end="", flush=True)

    # 流式传输结束后获取完整消息
    final_message = stream.get_final_message()
    print(f"\n\nTokens used: {final_message.usage.output_tokens}")
```

---

<a id="streaming-with-progress-updates"></a>

## 带进度更新的流式传输

```python
def stream_with_progress(client, **kwargs):
    """流式传输响应，同时更新进度。"""
    total_tokens = 0
    content_parts = []

    with client.messages.stream(**kwargs) as stream:
        for event in stream:
            if event.type == "content_block_delta":
                if event.delta.type == "text_delta":
                    text = event.delta.text
                    content_parts.append(text)
                    print(text, end="", flush=True)

            elif event.type == "message_delta":
                if event.usage and event.usage.output_tokens is not None:
                    total_tokens = event.usage.output_tokens

        final_message = stream.get_final_message()

    print(f"\n\n[Tokens used: {total_tokens}]")
    return "".join(content_parts)
```

---

<a id="error-handling-in-streams"></a>

## 流中的错误处理

```python
try:
    with client.messages.stream(
        model="claude-opus-5-5",
        max_tokens=64000,
        messages=[{"role": "user", "content": "Write a story"}]
    ) as stream:
        for text in stream.text_stream:
            print(text, end="", flush=True)
except anthropic.APIConnectionError:
    print('\n连接已断开，请重试。')
except anthropic.RateLimitError:
    print('\n已触发限流，请稍候重试。')
except anthropic.APIStatusError as e:
    print(f"\nAPI error: {e.status_code}")
```

---

<a id="stream-event-types"></a>

## 流事件类型

| 事件类型 | 说明 | 触发时机 |
| --------------------- | --------------------------- | --------------------------------- |
| `message_start` | 包含消息元数据 | 开始时触发一次 |
| `content_block_start` | 新内容块开始 | 文本块或 tool_use 块开始时 |
| `content_block_delta` | 内容的增量更新 | 每个 token 或数据块触发一次 |
| `content_block_stop` | 内容块完成 | 内容块结束时 |
| `message_delta` | 消息级更新 | 包含 `stop_reason` 和 usage |
| `message_stop` | 消息完成 | 结束时触发一次 |

<a id="best-practices"></a>

## 最佳实践

1. **始终刷新输出缓冲区**：使用 `flush=True` 立即显示 token
2. **处理不完整的响应**：如果流中断，收到的内容可能不完整
3. **跟踪 token 用量**：`message_delta` 事件包含用量信息
4. **使用超时设置**：为应用设置合适的超时时间
5. **默认使用流式传输**：使用 `.get_final_message()`，即使采用流式传输也能获取完整响应，既能防止超时，又无需逐个处理事件
6. **`max_tokens` 较大时，使用非流式传输会抛出 `ValueError`**：如果 SDK 估计非流式请求将耗时超过约 10 分钟，就会拒绝该请求（空闲连接会断开）。传入 `stream=True`、使用 `messages.stream()`，或显式覆盖 `timeout`，即可绕过这项检查。

<!-- 本文件基于 Anthropic Skills 进行简体中文本地化。 -->
