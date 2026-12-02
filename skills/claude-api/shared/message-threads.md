<a id="message-threads-beta"></a>

# Message Threads（beta）

消息线程让 Messages API 在服务端短时间保留一段对话，这样之后每个请求只需发送新消息，而不必发送整段对话。它只是在普通 `POST /v1/messages` 上新增的一个请求字段 `thread`；响应就是通常的 message。Beta 请求头：`message-threads-2026-08-12`，线程的**每个**请求都要带上。可用性：`shared/platform-availability.md`。完整文档：`shared/live-sources.md` 中的 Message Threads 一行。

**不同于 Managed Agents 的会话线程。**`shared/managed-agents-*.md` 中的“Thread”指的是 Managed Agents 会话内部的会话线程——那是另一个功能，有自己的端点。消息线程只存在于 Messages API 上，而且没有可用于列出、读取或删除某个线程的 API。

<a id="when-to-use-it"></a>

## 何时使用

在长时间的多轮循环中使用线程——例如智能体的工具循环、长对话——否则每一轮都要重新上传、校验并对整段对话分词。使用线程后，请求保持小巧，并且随着对话增长，首 token 时间更低也更稳定（关于线程何时能缩短等待、何时不能，参见 `shared/latency-optimization/levers.md` 中的 Message threads 条目）。线程不会改变定价或限流，也**不会**为你缓存任何内容：缓存断点仍由你像没有线程时那样选择（不同之处和限制见下文“提示词缓存”）。

<a id="the-request-shapes"></a>

## 请求形态

- **创建**——第一个请求，与你不用线程时发送的一样（完整的 `messages`、`system`、`tools`），再加上 `"thread": {"type": "create"}`。API 会把这段对话（包括 Claude 的回复）保存在响应的 `id` 下。
- **继续**——只发送自上一个响应以来的消息，再加上 `"thread": {"type": "continue", "previous_message_id": "<previous response id>"}`。不要带 `system` 和 `tools`：发送其中任何一个，即使作为 `null`，都会返回 400。要从**最新**的响应 `id` 继续；每个 `id` 只能被继续一次，并且线程是仅追加的。
- **重放**——线程是尽力而为的。它在最后一次请求 5 分钟后过期，API 会在其最后一次使用后不超过 1 小时内将其删除。API 每存储一个响应，5 分钟计时就重新开始。当 API 无法继续该线程时，继续请求会返回 404 并带有 `error.details.error_code: "thread_not_found"`，且不说明原因。原因包括：
  - 线程已过期；
  - API 没有存储上一轮（例如上一轮由回退模型生成，或以被 `max_tokens` 截断的工具调用结束）；
  - 新消息加入了已存储对话无法接受的内容（例如在一段原本没有图片的对话中首次加入图片）；
  - 请求来自与创建该线程不同的组织、工作区、用户或服务账号。请全程使用同一个 API key 和工作区，在 Claude Platform on AWS 上则使用同一个 IAM 角色或用户。

  要恢复，请用**你自己保存的副本**在新的创建请求中发送完整对话，并带上 `system` 和 `tools`，然后从该响应的 `id` 继续。先检查 `error_code`：因未知模型返回的 404 不是线程错误。如果重放之后继续请求立刻又返回 `thread_not_found`，可能是 API 无法存储那段对话（例如对话非常大）：请在不带 `thread` 的情况下发送。

你的应用始终是事实来源：自己保留每一条消息，并从一开始就构建重放路径，因为没有任何响应会说明 API 是否存储了那一轮。继续请求中的新消息通常以一条 `user` 消息开头——即你的下一轮，或是回答上一个响应中 `tool_use` 的 `tool_result` 块。请把 Claude 的回复保存在你自己的副本中，但绝不要发送线程已经有的消息：以之前的响应开头的继续请求（无状态代码会那样发送）会返回错误。

| 字段 | 规则 |
| --- | --- |
| `system`、`tools` | 仅用于创建请求（可在其上带任意 `cache_control`）。 |
| `model`、`tool_choice`、`thinking`、`mcp_servers`（各服务端的授权令牌除外）、`context_management`、`output_config`、`container` 中的 `skills`、顶层 `cache_control`、`anthropic-beta` 值的集合 | 固定字段：每个请求中的值都相同；一旦改动就返回 400 `thread_fingerprint_mismatch` 并指出相关字段。要更改其中一项，请新建线程（用完整对话发起创建请求）。 |
| `max_tokens`、`stop_sequences`、`stream`、`metadata`、`service_tier` 以及此处未列出的其他字段（但请参见“边缘情况”下的 `fallbacks`） | 每轮都可以更改。 |

API 不存储 MCP 服务器 URL 或令牌，也不存储容器 `id`：每个用到它们的请求都要发送 `mcp_servers` 和 `container`。

要更改 `system` 或 `tools`，请新建线程：在新的创建请求中用新值发送完整对话。在 Claude Fable 5.2、Claude Mythos 5.2、Claude Fable 5.1、Claude Mythos 5.1、Claude Opus 5.5、Claude Sonnet 5.5 和 Claude Haiku 5.5 上，这一更改会使对话中已有的 `thinking` 和 `redacted_thinking` 块失效，创建请求可能返回 400。为避免这种情况，请把你发送的对话中所有 `thinking` 和 `redacted_thinking` 块都去掉。这样模型作答时就没有那段更早的推理。参见 Preserved thinking 页面：`https://platform.claude.com/docs/en/build-with-claude/preserved-thinking.md`。

<a id="use-the-sdk-thread-helper"></a>

## 使用 SDK 线程辅助工具

优先使用 SDK 辅助工具，而不是自己发送 `thread`。它会添加 beta 请求头，在首轮创建线程，在继续请求中不带 `system` 和 `tools`，把完整对话保存在内存中，并在遇到 `thread_not_found`、`thread_already_continued` 或 `thread_continue_in_flight` 时重放一次。它只在内存中保留对话；如果对话需要比进程存活更久，请自己保留副本。只有以下 SDK 版本及更高版本才提供该辅助工具、`thread` 请求参数以及工具运行器的 `thread` 选项：Python `anthropic` 2.2.0、TypeScript `@anthropic-ai/sdk` 1.2.0、Go `github.com/anthropics/anthropic-sdk-go/v2` v2.2.0、Java 3.2.0、C# `Anthropic` 13.2.0、PHP 1.2.0、Ruby 2.2.0。如果已安装的 SDK 没有线程辅助工具，请先询问用户再升级（跨主版本或升级到新 API 版本需通过本技能的 `upgrade` 或 `api-version` 子命令）。

```python
import anthropic

client = anthropic.Anthropic()

# 创建辅助工具不会发送请求。
thread = client.beta.messages.thread(
    model="claude-opus-5-5",
    max_tokens=16000,
    cache_control={"type": "ephemeral"},  # 可选：每轮缓存
    system="You are a support agent for Acme. Keep replies short.",
    unsupported_request_behavior="continue_unthreaded",  # 如果 API 拒绝线程（例如组织启用了 HIPAA readiness），则不带线程发送
)

thread.send({"role": "user", "content": "Hi! I have a question about an order."})  # 创建线程
reply = thread.send({"role": "user", "content": "How long does standard shipping take?"})  # 继续该线程

for block in reply.content:
    if block.type == "text":
        print(block.text)
```

```typescript
import Anthropic from "@anthropic-ai/sdk";

const client = new Anthropic();

const thread = client.beta.messages.thread({
  model: "claude-opus-5-5",
  max_tokens: 16000,
  cache_control: { type: "ephemeral" },
  system: "You are a support agent for Acme. Keep replies short.",
  unsupportedRequestBehavior: "continue_unthreaded",
});

await thread.send({ role: "user", content: "Hi! I have a question about an order." });
const reply = await thread.send({ role: "user", content: "How long does standard shipping take?" });
```

其他 SDK（行为相同）：C# 先 `client.Beta.Messages.Thread(new ThreadCreateParams { ..., Messages = [] })`（`Anthropic.Helpers.Beta` 中的扩展方法；`Messages` 为必需）再 `await thread.Send(...)`；Go 先 `client.Beta.Messages.NewThread(anthropic.BetaMessageThreadCreateParams{...})` 再 `thread.Send(ctx, anthropic.BetaMessageThreadSendParams{...})`；Java 先 `client.beta().messages().thread(ThreadCreateParams.builder()...build())` 再 `thread.send("...")`；PHP 先 `$client->beta->messages->thread(...)` 再 `$thread->send([...])`；Ruby 先 `client.beta.messages.thread(...)` 再 `thread.send_message({...})`。更多辅助方法（流式传输一轮、`append`、`update`、`fork`、`params`、在线程上运行工具运行器、结构化输出）见文档页面的“How the SDK helper behaves”一节。

辅助工具留给你处理的事：它不会重试中断的流（调用其 send 方法时不传消息，即可重新发送被中断的那一轮）。当你以流式处理某一轮时，请把流读到结尾或将其关闭，以便线程可用于下一轮。默认情况下，`thread_fingerprint_mismatch` 和 `thread_unsupported_request` 错误会传到你的代码。若用 `continue_unthreaded` 创建（如上面的示例，各语言的拼写见文档页面），辅助工具在遇到 `thread_unsupported_request` 时，会把那一轮及之后每一轮都不带 `thread` 发送。当重放之后的继续请求再次返回 `thread_not_found`（API 无法存储的对话）时，它也做同样的处理；若没有该设置，这样的对话每一轮都会完整重放。一旦线程有了响应，辅助工具就拒绝改动 `system` 或 `tools` 的一轮：请用其参数新建线程，或 fork 它并在 fork 的第一轮之前更新 fork。两者都会在新的创建请求中发送完整对话，因此上面关于 thinking 块的说明同样适用：要省略这些块，请从已将其从 `messages` 中移除的参数开始，因为 fork 会保留它们。

**工具运行器。** 在随附 thread helper 的 SDK 版本中，beta 工具运行器在支持线程的平台上默认使用 thread。其 thread 使用 `continue_unthreaded`：在出现 `thread_unsupported_request` 错误后，它会重新发送该轮以及之后的每一轮，并且不带 `thread`。在 thread 上，`system` 和 `tools` 不能在各轮之间改变；如果你的代码在运行中途改变了它们，请为这一改动新建一个运行器（即新建 thread），或者在创建运行器时关闭 thread（Python `tool_runner(..., thread=False)`，TypeScript `toolRunner({ ..., thread: false })`；其他语言见文档页面）。如果对话被延续，上文关于 thinking 块的说明同样适用。

<a id="sending-thread-yourself"></a>

## 自行发送 `thread`

使用 SDK 的普通 `create` 时，把 beta 放进 `betas`（用 cURL 时，发送 `anthropic-beta` 请求头），并在每次请求中都发送 `thread`。你的代码负责保存历史并重放它：

```python
import anthropic
from anthropic.types.beta import BetaMessage, BetaMessageParam

client = anthropic.Anthropic()
SYSTEM = "You are a support agent for Acme. Keep replies short."
history: list[BetaMessageParam] = []  # 你自己保存的完整对话副本
previous_id: str | None = None
replayed = False  # 上一次回复来自重放
threaded = True  # 一旦此对话无法使用 thread，就设为 False


def error_code(e: anthropic.APIStatusError) -> object:
    body = e.body if isinstance(e.body, dict) else {}
    return ((body.get("error") or {}).get("details") or {}).get("error_code")


def send(new_messages: list[BetaMessageParam]) -> BetaMessage:
    global previous_id, replayed, threaded
    reply = None
    if threaded and previous_id is not None:
        try:
            reply = client.beta.messages.create(
                model="claude-opus-5-5", max_tokens=16000, cache_control={"type": "ephemeral"},  # 与创建请求相同的固定字段
                messages=new_messages,  # 只包含新消息；不含 system 或 tools
                thread={"type": "continue", "previous_message_id": previous_id},
                betas=["message-threads-2026-08-12"],
            )
            replayed = False
        except anthropic.APIStatusError as e:  # 该 thread 无法继续：按下文所述重放，或不用 thread
            code = error_code(e)
            if code == "thread_unsupported_request" or (code == "thread_not_found" and replayed):
                threaded = False
            elif code not in ("thread_not_found", "thread_already_continued", "thread_continue_in_flight"):
                raise
    if reply is None and threaded:  # 首轮，或重放：在新 thread 中发送完整对话
        try:
            reply = client.beta.messages.create(
                model="claude-opus-5-5", max_tokens=16000, cache_control={"type": "ephemeral"},
                system=SYSTEM,
                messages=history + new_messages,
                thread={"type": "create"},
                betas=["message-threads-2026-08-12"],
            )
            replayed = previous_id is not None
        except anthropic.APIStatusError as e:
            if error_code(e) != "thread_unsupported_request":
                raise
            threaded = False
    if reply is None:  # 此对话不使用 thread：每一轮都发送全部内容
        reply = client.beta.messages.create(
            model="claude-opus-5-5", max_tokens=16000, cache_control={"type": "ephemeral"},
            system=SYSTEM,
            messages=history + new_messages,
        )
    if reply.stop_reason == "refusal":  # 不要继续此 thread。下一轮省略 new_messages 或改写其内容
        # （待处理的 tool_use 仍需要 tool_result）
        previous_id = None
        return reply
    history.extend(new_messages)  # 仅在该轮成功后才记录
    history.append({"role": "assistant", "content": reply.content})
    previous_id = reply.id
    return reply


send([{"role": "user", "content": "Hi! I have a question about an order."}])
reply = send([{"role": "user", "content": "How long does standard shipping take?"}])
```

<a id="edge-cases"></a>

## 边界情况

- **流式** - 响应 `id` 通过 `message_start` 到达，但只有在 `message_stop` 之后才能从它继续（过早发送的 continue 请求可能返回 404）。如果 continue 流在 `message_stop` 之前中断，请重新发送同一个 continue 请求；在 `thread_already_continued` 或 `thread_continue_in_flight` 时，请重放。
- **`pause_turn`** - 用 continue 请求从该响应的 `id` 和 `"messages": []` 恢复；遇到 404 时，重放并包含被暂停的响应。暂停期间不要发送新的 `user` 消息。
- **拒绝**（`stop_reason: "refusal"`）- 不要继续该线程；新建一个线程，省略或改写导致拒绝的那一轮。helper 会这样做，上面的循环也会这样做。
- **服务端 `fallbacks`** - 在 Claude API 上，请在线程的每个请求上都发送 `fallbacks`，或都不发送（其值可能变化；添加或去掉它会返回 400 `thread_fingerprint_mismatch`）。一个线程只保留一个模型，因此若某个响应的 `usage.iterations` 中包含 `fallback_message` 条目，该响应不会被存储：请在新的 create 请求中发送完整对话（该响应和你下一条消息），并保留服务端 fallback 的 beta header。helper 会这样做。若要改为留在 fallback 模型上，请新建线程，将 `model` 设为该 `fallback_message` 条目中的模型，并且不发送 `fallbacks`。
- **提示词缓存** - 要缓存每一轮，请在每个请求上发送顶层的 `cache_control`；它是固定字段。API 会将其应用于每个请求 `messages` 中最后一个可缓存块，并且在完整对话连同 `system` 和 `tools` 达到最小可缓存长度之前，不会缓存任何内容。带有 `thread` 的请求最多可携带 4 个 `cache_control` 断点：顶层那个计入其中，而 create 请求中的 `system` 和 `tools` 断点在每个 continue 请求上都会再次计入（第五个会返回 400 `thread_unsupported_request`）。断点一旦发送，就无法移动或移除。如果你自己在消息块上设置断点，重放时请从较早的消息中移除它们，并在最后一个块上保留一个。
- **压缩对话** - 线程是只追加的，因此你无法用摘要替换其较早的轮次。要压缩对话，请从摘要新建线程：在你的代码中写好摘要，并把它作为普通消息在新的 create 请求中发送，同时带上 `system` 和 `tools`。

<a id="errors-and-unsupported-features"></a>

## 错误与不支持的功能

| 状态 | `error_code` | 处理方式 |
| --- | --- | --- |
| 404 | `thread_not_found` | 在新的 create 请求中重放完整对话。 |
| 400 | `thread_fingerprint_mismatch` | 保持固定字段不变，或新建线程。 |
| 400 | `thread_already_continued` | 从最新响应的 `id` 继续；如果从未收到该响应，请重放。 |
| 400 | `thread_continue_in_flight` | 等待另一个请求并从其 `id` 继续，或重放。 |
| 400 | `thread_unsupported_request` | 存在时 `error.details.unsupported` 会指出该功能；请移除它，或不带 `thread` 发送。 |

这些错误发生在模型运行之前：不消耗 token，线程也保持不变。有些线程 400 不携带 `error_code`，例如不带 `previous_message_id` 的 continue 请求，或带有 `system` 或 `tools` 的 continue 请求。线程不支持 Message Batches、token 计数（改为用 `system` 和 `tools` 计算完整对话）、压缩、上下文编辑（使用 `keep: "all"` 的 `clear_thinking_20251015` 除外），也不支持启用了 HIPAA readiness 或 Inference hooks 的组织。线程无法按需压缩：带有 `thread` 的请求如果设置了 `compaction` 参数，或携带 `compact-2026-09-04` beta header 发送 `compaction` 块，都会返回 400。要压缩，请参阅"边界情况"下的"压缩对话"。遇到无法识别的 `unsupported` 值时，视为"不带 `thread` 发送"。

Message threads 不具备 ZDR 资格。使用此功能不会影响你使用其他具备 ZDR 资格的功能。API 将线程保存在内存中，使用服务端管理的密钥加密，绝不写入持久存储，并在其最后一次使用后不超过 1 小时内删除。线程以引用方式保存文件，因此请保持对话使用的每个文件都可用。

<!-- 本文件基于 Anthropic Skills 进行简体中文本地化。 -->
