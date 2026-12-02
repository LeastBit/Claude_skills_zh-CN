<a id="managed-agents---events--steering"></a>

# Managed Agents - 事件与引导

<a id="events"></a>

## 事件

<a id="sending-events"></a>

### 发送事件

通过 `POST /v1/sessions/{id}/events` 向会话发送事件。

| 事件类型                | 发送时机                                        |
| ------------------------- | --------------------------------------------------- |
| `user.message`            | 发送用户消息 |
| `user.interrupt`          | 在 Agent 运行期间中断它 |
| `user.tool_confirmation`  | 批准/拒绝因等待审批而暂停的工具调用（`always_ask`，或在服务端未作出判定时为 `auto`） |
| `user.custom_tool_result` | 为自定义工具调用提供结果 |
| `user.define_outcome`     | 启动由评分标准打分的迭代循环 - 参见 `shared/managed-agents-outcomes.md` |
| `system.message`          | 为本轮及其后的每一轮追加特权系统级上下文；参见 § 在会话中途添加系统上下文 |

<a id="adding-system-context-mid-session-systemmessage"></a>

#### 在会话中途添加系统上下文（`system.message`）

Agent 定义中的 `system` 字段设置顶层系统提示词，并在会话的整个生命周期内固定不变。`system.message` 事件以 `role: "system"` 轮次的形式**追加**到会话的系统上下文中 - 它不会替换该提示词。内容适用于随附的那一轮以及之后的所有轮次。可用于切换不同人设、修订约束条件，或注入应在后续持续塑造行为的运行时获取上下文：

```python
client.beta.sessions.events.send(
    session.id,
    events=[
        {
            "type": "system.message",
            "content": [
                {"type": "text", "text": "The user's current timezone is America/New_York."},
            ],
        },
    ],
)
```

Constraints:

- **受模型限制：Claude Fable 5.2、Claude Mythos 5.2、Claude Fable 5.1、Claude Mythos 5.1、Claude Fable 5、Claude Mythos 5、Claude Opus 5.5、Claude Opus 5、Claude Opus 4.8、Claude Sonnet 5.5 和 Claude Haiku 5.5（不含 Claude Sonnet 5）。** 仅检查 Agent 的**主**模型 - `system.message` 只会落在主线程上，因此不考虑子 Agent 的模型。若主模型不受支持，该事件将被拒绝并返回 `model_does_not_support_mid_conversation_system` 校验错误。
- **当会话因 `stop_reason: requires_action` 处于空闲状态时**（阻塞在 `user.custom_tool_result` / `user.tool_confirmation` 上），`system.message` **只有在同一请求中跟在某个工具结果事件之后**才会被接受。若单独发送 - 或与 `user.message` 一同发送 - 则会被拒绝，直到待处理的工具事件得到解决。
- `content` 接受 1-1000 个文本项。

<a id="receiving-events"></a>

### 接收事件

三种方式：

1. **流式（SSE）**：`GET /v1/sessions/{id}/events/stream` - 实时 Server-Sent Events。**长连接** - 服务端会定期发送心跳以保持连接存活。
2. **轮询**：`GET /v1/sessions/{id}/events` - 分页的事件列表（查询参数：`limit` 默认为 1000，`page`）。**立即返回** - 这是普通的分页 GET，而非长轮询。
3. **Webhook**：Anthropic 会将会话状态变更 POST 到你的 HTTPS 端点 - 载荷精简（仅含 ID）、经 HMAC 签名、在 Console 中注册。参见 `shared/managed-agents-webhooks.md`。

**无需写代码的查看方式 - Console 会话查看器**（Console 侧边栏 -> **Managed Agents** -> **Sessions**；仅限 Developer 和 Admin）。在用户自行解析事件流之前，可先指引他们到这里调试：会话列表（ID、名称、状态、Agent、输入/输出 token 数、成本；可按状态/创建时间筛选，按 ID 搜索）；**时间线小地图**，在多 Agent 会话中每个线程一条泳道；按模型请求分组的**对话记录**（thinking、带输入/结果的工具调用、流式文本），配有 **Filter events** 输入框（匹配 ID、类型、工具名或文本；按 Enter 在匹配项之间跳转）以及复制/下载为 JSON（有筛选条件时导出筛选后的内容）；还有 **Inspector** 侧边面板（用 `d` 切换），含五个标签页 - **Session**（详情、元数据、累计成本与预算对比图）、**Events**（按服务端顺序排列的原始事件、每个事件的 JSON，另有 **Deltas** 视图用于查看页面打开期间流式传输的消息）、**Tools**（所有已配置的工具及其调用次数、失败次数、中位耗时；可跳转到任意调用）、**Resources**（挂载的文件、仓库、记忆存储及各会话的记忆变更、`/mnt/session/outputs` 文件、`/workspace/skills` 下的 skills）、**Threads**（每个线程的状态、上下文大小、成本；当前线程的上下文大小图；切换线程）。在会话 URL 上用 `?event={event_id}` 生成深链 - 便于和 `shared/managed-agents-core.md` 给出的 Console 链接一起放进错误报告。

所有**已持久化**的事件都带有 `id`、`type` 和 `processed_at`（ISO 8601），在事件处理完成时设置。对于你发送的事件，当事件仍排在更早的事件之后处于队列中时，`processed_at` 为 `null` - **但** `user.define_outcome`、`user.custom_tool_result` 和 `user.tool_result` 除外，它们在收到时即被处理，回传时 `processed_at` 已被填充。仅存在于事件流中的 `event_start` / `event_delta` 预览事件（参见 § 实时预览）只携带其所预览事件的 `id`。

> 警告：**稳健的轮询（原生 HTTP）。** 如果你绕过 SDK 自己实现轮询循环，不要依赖 `requests` 或 `httpx` 超时作为实际耗时上限 - 它们是**按块**的读取超时，每收到一个字节就会重置。缓慢滴漏的响应（心跳、卡住的 chunked 编码响应体、行为异常的代理）都可能让调用无限期阻塞，即便设置了 `timeout=(5, 60)` 或 `httpx.Timeout(120)` 也一样。这两个库都没有内置“总实际耗时”超时。如果需要硬性截止时间：在循环层面跟踪 `time.monotonic()`，一旦单个请求超出你的预算就中断或取消（例如通过看门狗线程，或在 async httpx 外层使用 `asyncio.wait_for()`）。**优先使用 SDK** - `client.beta.sessions.events.stream()` 和 `client.beta.sessions.events.list()` 会稳妥地处理超时 + 重试。
>
> 如果 `GET /v1/sessions/{id}/events`（分页）在收到响应头后挂起，很可能是误用了 `GET /v1/sessions/{id}/events/stream`，或遇到服务端停滞 - 请上报该问题；不要把它当作客户端配置问题处理。

<a id="event-types-received"></a>

### 事件类型（接收）

事件类型使用点号表示法，按命名空间分组：

| 事件类型 | 描述 |
| --- | --- |
| `agent.message` | Agent 的文本输出 |
| `agent.thinking` | 表示 Agent 正在思考的进度信号 - 它**不**携带思考内容 |
| `agent.tool_use` | Agent 使用了内置工具（`agent_toolset_20260401`）。携带 `evaluated_permission`（`allow`/`ask`/`deny`），通常还携带 `evaluation` - 参见 `shared/managed-agents-tools.md` § `evaluated_permission` 和 `evaluation` |
| `agent.tool_result` | 内置工具返回的结果 |
| `agent.mcp_tool_use` | Agent 使用了 MCP 工具。携带 `evaluated_permission`，通常还携带 `evaluation`，与 `agent.tool_use` 相同 |
| `agent.mcp_tool_result` | MCP 工具返回的结果 |
| `agent.custom_tool_use` | Agent 调用了自定义工具 - 会话进入空闲状态，你需用 `user.custom_tool_result` 响应 |
| `agent.thread_context_compacted` | 对话上下文已被压缩 |
| `session.status_idle` | Agent 已完成当前任务，正在等待输入。它可能是在等待输入以便通过 `user.message` 继续工作，也可能阻塞在等待 `user.custom_tool_result` 或 `user.tool_confirmation`，或因达到会话预算上限而暂停。所附的 `stop_reason` 包含有关 Agent 停止工作原因的更多信息。 |
| `session.status_running` | 会话已开始运行，Agent 正在积极工作。 |
| `session.status_rescheduled` | 发生可重试错误后，会话正在（重新）调度，等待被编排系统接手。 |
| `session.status_terminated` | 会话已结束且不可恢复地无法再使用 - **无论是正常完成还是出错**，不仅限于出错。 |
| `session.updated` | 某次会话更新至少更改了一个字段 - 仅携带发生变更的字段（移除预算时携带 `budget: null`） |
| `session.usage` | 会话累计用量及所追踪的列表价成本快照 - 参见下文 § 达到会话预算 |
| `session.error` | 处理过程中发生错误 |
| `span.model_request_start` | 模型推理开始 |
| `span.model_request_end` | 模型推理完成 |
| `span.outcome_evaluation_start` / `_ongoing` / `_end` | 面向结果型会话的 Grader 进度 - 见 `shared/managed-agents-outcomes.md` |
| `session.thread_created` | 派生了子代理线程（多代理）、启动了顾问咨询（线程名为 `anthropic.advisor`），或某个工作流运行创建了线程（`workflow_run_id` 是该运行的 id，而在其他任何线程上则为 `null`）- 见 `shared/managed-agents-multiagent.md` |
| `session.thread_status_running` / `_idle` / `_rescheduled` / `_terminated` | 线程状态转换 - 主要出现在多代理会话中，但单代理会话的主线程在因会话预算而暂停时也会发出 `_idle`（§ 达到会话预算）。`_idle` 携带 `stop_reason`。 |
| `agent.thread_message_sent` / `_received` | 跨线程消息，携带 `to_session_thread_id` / `from_session_thread_id`（多代理） |
| `workflow_run.created` / `.status_running` / `.status_idle` / `.status_ended` / `.phase_started` / `.phase_ended` / `.error` | 工作流运行被创建、正在运行或处于空闲状态，或已结束（带有 `result`），或其某个阶段开始或结束，或服务端报告了某次运行的错误或它拒绝的某次启动 - 见 `shared/managed-agents-multiagent.md` § Dynamic workflows |

流还会回显用户发送的事件（`user.message`、`user.interrupt`、`user.tool_confirmation`、`user.tool_result`、`user.custom_tool_result`、`user.define_outcome`）- 但在会话因预算而暂停期间发送的 `user.interrupt` 除外，它会被接受并忽略，永远不会出现（§ 达到会话预算）。

仅存在于流中的增量预览事件（`event_start`、`event_delta`）是 `{domain}.{action}` 命名约定的唯一例外 - 见下文 § 实时预览；它们永远不会出现在 `GET /v1/sessions/{id}/events` 中。

---

<a id="live-previews"></a>

## 实时预览

默认情况下，助手文本以缓冲的 `agent.message` 事件形式到达流中 - 只有在产生这些文本的模型请求结束后才会发出。**实时预览**让你可以在模型仍在生成时增量渲染该文本。缓冲的 `agent.message` 始终是权威记录；忽略预览的客户端仍会收到完整、正确的流。线上格式**不是** Messages API 流式格式：增量类型是 `content_delta`，而非 `content_block_delta`，因此 Messages API 的累加器代码不能原样沿用。

**按流连接逐个选择启用**：添加 `event_deltas[]` 查询参数，每预览一种事件类型就重复一次。接受的值：`agent.message`、`agent.thinking` - 任何其他值都会返回 400，包含超过 100 个值的请求也是如此。**两个流端点都接受它：**会话级流（`GET /v1/sessions/{id}/events/stream`）和每个会话线程自己的流（`GET /v1/sessions/{sid}/threads/{tid}/stream`）。在 shell 中，请给 URL 加引号，或将方括号百分号编码为 `%5B%5D` - 裸写的 `[]` 是 glob 模式。

**预览以线程为范围。**一个连接只预览它正在读取的线程。子线程的预览在该子线程的流上送达，*绝不会*交叉发布到会话级流，会话级流的预览仍限于主线程。若要查看子代理在模型生成过程中的文本，请打开该子代理的线程流 - 见 `shared/managed-agents-multiagent.md`。每个连接运行一个累加器实例。

```python
stream = client.beta.sessions.events.stream(
    session_id=session.id,
    event_deltas=["agent.message"],
)
```

当被预览的事件开始时，流会发出一个 `event_start`，携带即将发生的事件的 `type` 和 `id`；对于 `agent.message`，随后是携带增量文本的 `event_delta` 事件：

```json
{"type": "event_start", "event": {"type": "agent.message", "id": "sevt_01abc..."}}
{"type": "event_delta", "event_id": "sevt_01abc...", "delta": {"type": "content_delta", "index": 0, "content": {"type": "text", "text": "Here is the summary"}}}
```

`event_start` 和 `event_delta` 自身没有 `id` 或 `processed_at` - 它们携带的唯一标识符是其预览的事件的 `id`。对于 `agent.thinking`，**只**发出 `event_start`（一个“思考已开始”的信号）- 之后不会跟随任何增量，而结束该预览的缓冲 `agent.thinking` 也不携带任何思考内容。它是进度信号，不是内容载体；其中没有任何可供读取的内容。

**累加并对账模式。**将预览视为以 `(event_id, index)` 为键的暂存缓冲区。收到 `event_start` 时，为所宣告的 `id` 创建一个空条目。每收到一个 `event_delta`，就把 `delta.content.text` 追加到 `(event_id, delta.index)`，并渲染当前已累积的文本。当缓冲的 `agent.message` 到达时，按 `id` 进行匹配，**丢弃已累积的预览**，改为渲染该消息的内容。标识符始终一致：`event_start.event.id`、每个 `event_delta.event_id` 以及缓冲事件的 `id` 都是同一个值。正常的一轮中顺序是固定的：`session.status_running` -> `span.model_request_start` -> `event_start` -> `event_delta`* -> 缓冲的 `agent.message` -> `span.model_request_end`。如果该轮出错或被中断，缓冲事件可能永远不到达，但 `span.model_request_end` 仍会到达 - 看到它就关闭任何未对账的预览。Python/TypeScript/Go SDK 附带一个实现此模式的累加器辅助工具；在其他 SDK 中，请对生成的事件类型手动应用该模式。

**该模式依赖的两项保证：**按到达顺序拼接某个预览的增量（以 `(event_id, index)` 为键），得到的是缓冲事件中 `content[index].text` 的一个*前缀*（是前缀，不一定是全文 - 高负载时可能丢弃增量）；以及一个连接对每个 `event_id` 最多发出一个 `event_start`，并且缓冲事件是该连接为该 `id` 送达的最后一项内容。

**Limitations:**
- **尽力而为** - 高负载时服务端可能会丢弃某个事件的增量；你会收到一段连续的前缀，之后该事件不再有任何增量。缓冲的 `agent.message` 仍会完整到达。切勿将累积的预览视为最终结果。
- **重连时不重放** - 增量只会送达已选择启用的连接，且仅在该连接打开期间；会话级流和每个线程流均是如此。在模型请求开始后才打开的连接，不会收到该进行中事件的任何增量。连接断开后，请遵循 § 流断开后重连 中的合并模式 - 历史查询会返回间隙期间发出的任何缓冲事件；错过的增量无法重新请求。
- **仅限单个线程、仅限文本** - 预览只涵盖该连接正在读取的线程上的助手文本。工具使用、工具结果、MCP 结果以及任何*其他*线程上的活动，都不会在该连接上被预览。
- **永不持久化** - `event_start` / `event_delta` 仅存在于实时 SSE 流上，永远不会出现在 `GET /v1/sessions/{id}/events` 或任何线程的事件历史中。

**Troubleshooting:**

| 你看到的现象 | 含义 |
| --- | --- |
| 收到缓冲事件但没有 `event_start` / `event_delta` | 该连接未选择启用（`event_deltas[]` 是按连接而非按会话生效），或该轮运行在另一个线程上。列出 `GET /v1/sessions/{sid}/threads` 以找出实际运行的那个线程。 |
| 流 URL 返回 404 | 路径或 ID 错误，或请求未携带 managed-agents beta 头 - 线程端点受 beta 门控，没有该头它们就不存在。线程路径是 `/threads/{tid}/stream`，**不是** `/threads/{tid}/events/stream`（该路径不存在），也不是 `/events/stream`（仅限会话级）。 |
| 400 且指名 `event_deltas` | 只接受 `agent.message` 和 `agent.thinking`，最多 100 个值。 |

---

<a id="steering-patterns"></a>

## 引导模式

通过事件接口驱动会话的实用模式。

<a id="stream-first-ordering"></a>

### 流优先顺序

**先打开流，再发送事件。**流只会送达在它打开*之后*发生的事件 - 它不会重放当前状态或历史事件。如果你先发送消息、后打开流，早期事件（包括快速的状态转换）会以单个批次缓冲到达，你就失去了实时响应它们的能力。

```ts
// # 正确 - 并发地开流和发送
const [response] = await Promise.all([
  streamEvents(sessionId),   // # 打开 SSE 连接
  sendMessage(sessionId, text),
]);

// # 错误 - 流打开之前的事件会以单个缓冲批次到达
await sendMessage(sessionId, text);
const response = await streamEvents(sessionId);
```

**要获取完整历史，**请使用 `GET /v1/sessions/{id}/events`（分页列表）- 流只提供从连接那一刻起的实时事件。

<a id="reconnecting-after-a-dropped-stream"></a>

### 流断开后重连

**SSE 流没有重放。**如果你的连接断开（httpx 读超时、网络短暂中断）后重新连接，你只能得到*重连之后*发出的事件。间隙期间发出的任何事件都会从流中丢失。

**合并模式：**每次（重新）连接时，将流与历史查询重叠进行，并按事件 ID 去重：

```python
def connect_with_consolidation(client, session_id):
    # # 1. 先打开 SSE 流
    stream = client.beta.sessions.events.stream(session_id=session_id)

    # # 2. 查询历史以覆盖任何间隙
    history = client.beta.sessions.events.list(
        session_id=session_id,
    )

    # 3. 先产出历史事件，再流式传输后续事件，并按 event.id 去重
    seen = set()
    for ev in history.data:
        seen.add(ev.id)
        yield ev
    for ev in stream:
        if ev.id not in seen:
            seen.add(ev.id)
            yield ev
```

<a id="message-queuing"></a>

### 消息排队

**你可以直接发送下一条消息，无需等待响应。** 用户事件会在服务端排队，并按顺序处理。这适用于用户接连发送后续消息的聊天桥接场景：

```ts
// 三条消息都进入同一个 session，agent 会按顺序处理
await sendMessage(sessionId, "Summarize the README");
await sendMessage(sessionId, "Actually also check the CONTRIBUTING guide");
await sendMessage(sessionId, "And compare the two");
// 只需建立一次流式连接，agent 会在同一轮中连贯地回应这三条消息
```

可以随时向 Session 发送事件。通过 `client.beta.sessions.events.send()` 将新事件加入队列时，无需等待 session 进入特定状态。有两种例外：调用正在等待你响应（`stop_reason: requires_action`），或 session 因达到预算上限而暂停（`budget_reached`）。这两种情况下只接受 settle 事件，发送 `user.message` 会返回 400。请参阅 § 达到 session 预算上限。

<a id="interrupt"></a>

### 中断

`user.interrupt` 事件会**插到队首**（排在所有待处理的用户消息之前），并强制 session 进入 `idle`。例外情况是 session 因达到预算上限而暂停时，中断事件会被接受并忽略，既不会被持久化，也不会引起任何变化（§ 达到 session 预算上限）。可用它处理“停止”、“算了”或“取消”等命令：

```ts
await client.beta.sessions.events.send(sessionId, {
  events: [{ type: 'user.interrupt' }],
});
```

agent 会在任务执行过程中停止。agent 不会看到作为消息的中断事件，只会停止执行。请再发送一个 `user` 事件，说明接下来要做什么。如果有处于活跃状态的 outcome，中断还会标记 `span.outcome_evaluation_end.result: "interrupted"`（参见 `shared/managed-agents-outcomes.md`）。如果 session 因达到预算上限而暂停，中断会被接受并忽略（参见 § 达到 session 预算上限）。

**被中断的轮次以 `stop_reason: end_turn` 结束**，与自行完成的轮次使用相同的值。由于没有中断专用的停止原因，持续读取事件的循环仅凭 `stop_reason` 无法区分这两种情况，因此需要记录自己已发送中断事件。

**对已处于 `idle` 状态的 session 发送中断通常不会产生任何效果。** 例外情况是，自托管 environment 中的 worker 在处理已领取的工作项时失败，例如挂载 memory store 时出错。此时 session 会停留在 `idle` 状态，带有 `stop_reason: requires_action`，且没有错误事件。`user.interrupt` 会将工作重新加入队列，等待下一次由 worker 领取（`shared/managed-agents-self-hosted-sandboxes.md` § Memory stores -> 故障排查）。

**在多 agent session 中，省略 `session_thread_id` 会中断所有尚未归档的线程，包括主线程**。对于动态工作流，`shared/managed-agents-multiagent.md` § 动态工作流 -> 有尚未结束的 run 时执行中断 说明了中断对 run 的影响。传入 `session_thread_id` 可停止单个线程。请参阅 `shared/managed-agents-multiagent.md`。

> **注意**：在当前实现中，中断事件的 ID 可能为空。排查问题时，请结合 `processed_at` 时间戳和前后相邻事件的 ID。（此方法不适用于达到预算上限时发送的中断，因为该事件不会被持久化，因此无从查找。）

<a id="reaching-a-session-budget"></a>

### 达到 session 预算上限

创建时设有预算的 session（参见 `shared/managed-agents-core.md` § Session 预算）会通过暂停来避免超支。每次发起模型请求前，平台都会检查累计费用（按标价计算）是否已达到上限。如果已达到，平台会暂停线程，session 随后以 `stop_reason: budget_reached` 进入空闲状态并保持开启。流中会依次收到以下三种事件：

1. 每个线程暂停时都会发出带有 `stop_reason: budget_reached` 的 `session.thread_status_idle`。如果某个线程的最后一次请求既使费用超过上限，又完成了该线程的当前轮次，该线程会报告 `stop_reason: end_turn`，而 session 仍会报告 `budget_reached`。因此，应根据 **session 级别**的 `stop_reason` 判断是否暂停。
2. `session.usage`，即 session 累计用量和已记录的按标价计算的费用的快照。
3. 带有 `stop_reason: budget_reached` 的 `session.status_idle`。`session.usage` 事件总是紧接着出现在这次进入空闲状态之前。

达到预算上限时，session **只接受 settle 事件**（`user.tool_confirmation`、`user.tool_result`、`user.custom_tool_result`、`user.interrupt`）。任何会启动新工作的事件（包括 `user.message`）都会返回 400，并在响应中列出上述允许的事件。session 因达到预算上限而暂停时（所有线程都在上限处暂停），发出的 `user.interrupt` 会被接受并忽略，既不会出现在事件列表中，也不会引起任何变化。要继续执行，请提高或移除预算。当一个线程在等待对工具请求的响应，而另一个线程因达到上限而暂停时，session 级别的 `stop_reason` 为 `requires_action`，而非 `budget_reached`。处理该请求不会触发模型请求，因此可以照常响应。如果有尚未结束的工作流 run，请参阅 `shared/managed-agents-multiagent.md` § 动态工作流。达到上限时发出的中断不会结束任何 run，因为预算机制已经暂停了这些 run。每个因预算而暂停的 run 都会收到 `workflow_run.status_idle`，并在恢复时收到 `workflow_run.status_running`。

**你发送的任何事件都无法恢复因达到预算上限而暂停的 session。** 请更新 session 的预算，将其改为高于当前按标价计算的累计费用的值（可以高于或低于原上限），或使用 `"budget": null` 移除预算。更新一经接受，暂停的工作就会自动恢复。

**`session.usage`** 包含会话的累计 token 总量、`list_cost`（`{amount, currency}`，四舍五入到最接近的美分）、`active_seconds`（并发线程的重叠时段只计算一次，运行时费用以该数值为计费依据）、`server_tool_use` 的计数（`web_search_requests` 和 `web_fetch_requests`，仅供参考，目前始终为 0，因为 web fetch 不计量），以及会话的 `budget`（如果已设置，则返回其原值）。该事件会出现在事件列表和会话流中。读取会话流时，无需额外发起获取请求，即可看到触及预算上限的这次工作的最终费用。子线程各自的流中不包含该事件。会话对象的 `usage` 字段也包含相同的汇总数据，每个线程自己的 `usage` 则包含该线程的 `list_cost` 和 `active_seconds`。但各线程的费用相加**并不**等于会话总费用，因为会话总费用还计入了会话运行时间，而且各项费用分别进行四舍五入，因此应以会话总费用为准。要强制执行支出上限，请设置预算，无需自行轮询用量并中断会话。平台会在每次模型请求前检查预算。

<a id="event-payloads"></a>

### 事件载荷

有些事件除了报告状态变化，还携带有用的元数据：

`session.status_idle` 包含 `stop_reason` 字段，进一步说明 session 停止的原因，以及用户接下来需要采取哪类操作。
```json
{
  "id": "sevt_456",
  "processed_at": "2026-04-07T04:27:43.197Z",
  "stop_reason": {
    "event_ids": [
      "sevt_123"
    ],
    "type": "requires_action"
  },
  "type": "status_idle"
}
```

`span.model_request_end` 包含用于跟踪费用和分析效率的 `model_usage` 字段：

```json
{
  "type": "span.model_request_end",
  "id": "sevt_456",
  "is_error": false,
  "model_request_start_id": "sevt_123",
  "model_usage": {
    "cache_creation_input_tokens": 0,
    "cache_read_input_tokens": 6656,
    "input_tokens": 3571,
    "output_tokens": 727
  },
  "processed_at": "2026-04-07T04:11:32.189Z"
}
```

**`agent.thread_context_compacted`** 会在为适应上下文容量而对对话历史生成摘要时发出。它包含 `pre_compaction_tokens`，便于了解压缩了多少内容：

```json
{
  "id": "sevt_abc123",
  "processed_at": "2026-03-24T14:05:15.787Z",
  "type": "agent.thread_context_compacted"
}
```

<a id="archive-and-delete"></a>

### 归档和删除

run 结束后请保留 session，用户可在 Console 的 session 查看器中查看这些调试记录。仅在用户明确要求时才归档（`client.beta.sessions.archive(sessionId)`：只读，无法取消归档）或删除（`client.beta.sessions.delete(sessionId)`：永久删除）。

> 归档 agent 或 environment 同样是永久操作，新建的 session 无法引用已归档的对象。请参阅 `shared/managed-agents-overview.md` -> 常见问题。

<!-- 本文件基于 Anthropic Skills 进行简体中文本地化。 -->
