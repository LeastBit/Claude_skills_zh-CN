<a id="managed-agents---common-client-patterns"></a>

# Managed Agents - 常见客户端模式

驱动 Managed Agent 会话时将在客户端编写的模式，均以可实际运行的 SDK 示例为依据。

代码示例采用 TypeScript；其他语言遵循相同结构；等效示例见 `{lang}/managed-agents/README.md`（cURL 和 C#：`curl/managed-agents.md`）。

---

<a id="1-lossless-stream-reconnect"></a>

## 1. 无损流重连

**问题：**SSE 不支持重放。如果连接在会话中途断开，简单的重连会从“当前时刻”重新打开流，导致你悄无声息地错过期间发出的所有事件。

**解决方案：**重连时，在消费实时流*之前*通过 `events.list()` 获取完整事件历史，并在实时流追平进度时按事件 ID 去重。

```ts
const seenEventIds = new Set<string>()
const stream = await client.beta.sessions.events.stream(session.id)

// 流现已打开，并在服务端缓冲。请先读取历史记录。
for await (const event of client.beta.sessions.events.list(session.id)) {
  seenEventIds.add(event.id)
  handle(event)
}

// 读取实时流的后续内容。仅当 handle() 的门控条件不满足时去重——终止状态检查必须执行
// 即使事件已见过也必须执行，否则历史记录中已有的终止事件
// 对应的响应会被 `continue` 跳过，循环将永远不会退出。
for await (const event of stream) {
  if (!seenEventIds.has(event.id)) {
    seenEventIds.add(event.id)
    handle(event)
  }
  if (event.type === 'session.status_terminated') break
  if (event.type === 'session.status_idle' && event.stop_reason.type !== 'requires_action') break
}
```

---

<a id="2-processed_at---queued-vs-processed"></a>

## 2. `processed_at` - 已排队与已处理

流中的每个事件都带有 `processed_at`（ISO 8601），该时间戳在事件处理完成时设置。对于客户端发送的事件（`user.message`、`user.interrupt`、`user.tool_confirmation`），当事件排在先前事件之后等待处理时，`null` 为空；代理处理该事件后才会填充，因此同一事件会在流中出现两次，一次带有 `null`，另一次带有时间戳。（例外情况：在会话因预算而暂停时发送的 `user.interrupt` 会被接受并忽略，根本不会出现在流中；参见 `shared/managed-agents-events.md` § 达到会话预算。）

**三种事件类型会跳过排队阶段：**`user.define_outcome`、`user.custom_tool_result` 和 `user.tool_result` 会在收到后立即处理，并原样返回，此时 `processed_at` 已经填充。如果待处理 -> 已确认的 UI 假定“首次看到时始终是 `null`”，这些事件将始终无法清除——首次看到时，如果 `processed_at` 已填充，就应立即视为已确认。

```ts
for await (const event of stream) {
  if (event.type === 'user.message') {
    if (event.processed_at == null) onQueued(event.id)
    else onProcessed(event.id, event.processed_at)
  }
}
```

对于发送的任何内容，都应使用此机制驱动待处理 -> 已确认的 UI 状态。如何将本地渲染的乐观消息映射到服务器分配的 `event.id`，取决于具体应用（通常通过 `events.send()` 的返回值或 FIFO 顺序实现）。

---

<a id="3-interrupt-a-running-session"></a>

## 3. 中断正在运行的会话

将 `user.interrupt` 作为普通事件发送。会话会继续运行，直到到达安全边界，然后进入空闲状态。

```ts
await client.beta.sessions.events.send(session.id, {
  events: [{ type: 'user.interrupt' }],
})

// 持续读取，直到会话真正完成——完整的门控条件参见模式 5。
for await (const event of stream) {
  if (event.type === 'session.status_terminated') break
  if (
    event.type === 'session.status_idle' &&
    event.stop_reason.type !== 'requires_action'
  ) break
}
```

参考：`interrupt.ts`——看到 `span.model_request_start` 后立即发送中断，读取至空闲，然后通过 `sessions.retrieve()` 验证。

---

<a id="4-tool_confirmation-round-trip"></a>

## 4. `tool_confirmation` 往返

当一次调用评估为 `ask`——工具具有 `permission_policy: { type: 'always_ask' }`，或具有 `{ type: 'auto' }` 但服务器无法得出确定结论——`agent.tool_use` / `agent.mcp_tool_use` 事件会携带 `evaluated_permission === 'ask'`，会话进入空闲状态并等待决定。请使用 `user.tool_confirmation` 响应。

```ts
for await (const event of stream) {
  if ((event.type === 'agent.tool_use' || event.type === 'agent.mcp_tool_use') && event.evaluated_permission === 'ask') {
    await client.beta.sessions.events.send(session.id, {
      events: [{
        type: 'user.tool_confirmation',
        tool_use_id: event.id,         // 不是 toolu_ ID——请使用 event.id
        result: (await approve(event)) ? 'allow' : 'deny', // you write approve(): ask a person or apply your own rule; deny when unattended
        // deny_message: '...',        // 可选，仅在 result: 'deny' 时使用
      }],
    })
  }
}
```

要点：
- `tool_use_id` 是 `event.id`（通常是 `sevt_...`），**而不是** `toolu_...` ID。
- `result` 是 `'allow' | 'deny'`。使用 `deny_message` 向模型说明你拒绝的*原因*——该原因会反馈给代理。
- 存在多个待处理工具时，每个 `agent.tool_use` / `agent.mcp_tool_use` 事件都要分别使用 `evaluated_permission === 'ask'` 响应一次。
- 应根据 `evaluated_permission === 'ask'` 设置门控，而不是根据你配置的政策设置——它同时涵盖 `always_ask` 和 `auto` 无法确定的情况。在 `auto`（`evaluated_permission === 'deny'`、`evaluation.evaluated_permission.reason_code === 'high_risk'`）下被服务器**拒绝**的调用不会进入此流程：代理会收到错误工具结果，会话继续运行；为其中某个调用发送确认会返回 400。
- 记录 `event.evaluation` 以供审计（`type` + `reason_code`），并容忍无法识别的 `type` 或 `reason_code`——对已知值进行分支处理，未知值则原样传递。

Reference: `tool-permissions.ts`.

---

<a id="5-correct-idle-break-gate"></a>

## 5. 正确的空闲中断门控

不要仅凭 `session.status_idle` 就中断。会话可能暂时进入空闲状态——例如在并行执行工具之间、等待 `user.tool_confirmation` 时，或等待 `user.custom_tool_result` 时。出现以下情况时应中断：会话处于空闲状态且 `requires_action` 不为 `stop_reason`（即终止状态，或 `budget_reached`——只有更新预算才能恢复，因此除非打算更改或移除预算，否则应中断），或者出现 `session.status_terminated`。

```ts
for await (const event of stream) {
  handle(event)
  if (event.type === 'session.status_terminated') break
  if (event.type === 'session.status_idle') {
    if (event.stop_reason.type === 'requires_action') continue // waiting on you - handle it
    break // end_turn, retries_exhausted, or budget_reached - see list below
  }
}
```

`session.status_idle` 上的 `stop_reason.type` 值：
- `requires_action` - 代理正在等待客户端事件（工具确认、自定义工具结果）。请处理该事件，不要中断。**自行托管的例外情况：**如果会话在没有待处理的 `agent.tool_use` / `agent.mcp_tool_use`（`ask`）或 `agent.custom_tool_use` 需要响应的情况下进入 `requires_action`-空闲状态，则 worker 处理所声明的工作项时失败（通常是内存存储挂载错误，仅在 worker 主机上记录）。不要因此永远等待 `continue`——应报告该问题、修复主机，然后发送 `user.interrupt` 重新排队工作项（`shared/managed-agents-self-hosted-sandboxes.md` § 内存存储 -> 故障排除）。
- `retries_exhausted` - 终止性失败。中断，然后检查 `sessions.retrieve()` 中的错误状态。
- `end_turn` - 正常完成。
- `budget_reached` - 会话达到支出上限并已暂停。这既不是终止状态，也无法通过任何事件恢复：请更改（通常是提高）或移除会话的 `budget` 以恢复运行，或者将其视为已完成。带有最终成本的 `session.usage` 事件会紧接在此空闲状态之前出现。参见 `shared/managed-agents-core.md` § 会话预算。

---

<a id="6-post-idle-status-write-race"></a>

## 6. 空闲后状态写入竞态

SSE 流发出 `session.status_idle` 的时间略早于会话的可查询状态反映该状态。客户端如果在空闲时中断并立即调用 `sessions.delete()` 或 `sessions.archive()`，就会间歇性返回 400，并提示“cannot delete/archive while running.”

如果用户要求你删除或归档会话，请先轮询：

```ts
let s
for (let i = 0; i < 10; i++) {
  s = await client.beta.sessions.retrieve(session.id)
  if (s.status !== 'running') break
  await new Promise(r => setTimeout(r, 200))
}
if (s?.status !== 'running') {
  await client.beta.sessions.archive(session.id)
} // else: still running after 2s - don't archive, let it settle or escalate
```

工作流运行处于打开状态时，仅凭状态并不足够：即使会话处于 `idle`，归档或删除也可能返回 400，而归档成功会结束运行。执行任一操作之前，请要求代理停止其运行，或等待每次运行结束（`shared/managed-agents-multiagent.md` § 运行处于打开状态）。

---

<a id="7-stream-first-then-send"></a>

## 7. 先打开流，再发送

务必在发送启动事件**之前**打开流。否则，代理可能已处理该事件并发出最初几个事件，而你的消费者尚未连接，从而错过这些事件。

```ts
const stream = await client.beta.sessions.events.stream(session.id)
await client.beta.sessions.events.send(session.id, {
  events: [{ type: 'user.message', content: [{ type: 'text', text: 'Hello' }] }],
})
for await (const event of stream) { /* ... */ }
```

`Promise.all([stream, send])` 的形式也可行，但先打开流更简单，效果相同——流一打开就会开始缓冲。

---

<a id="8-file-mount-gotchas"></a>

## 8. 文件挂载的注意事项

**已挂载资源的 `file_id` 与你上传的文件不同。**创建会话时，系统会创建会话范围的副本。

```ts
const uploaded = await client.beta.files.upload({ file })
// uploaded.id         -> 原始文件
const session = await client.beta.sessions.create({
  /* ... */
  resources: [{ type: 'file', file_id: uploaded.id, mount_path: '/data.csv' }],
})
// session.resources[0].file_id !== uploaded.id  <- ID 不同
```

原始文件会保留到你将其删除为止（`files.delete(uploaded.id)`）；会话范围的副本则随会话一起进行垃圾回收。`mount_path` 必须是绝对路径——参见 `shared/managed-agents-environments.md`。

---

<a id="9-secrets-for-non-mcp-apis-and-clis---keep-them-host-side-via-custom-tools"></a>

## 9. 非 MCP API 和 CLI 的密钥——通过自定义工具将其保留在主机端

**问题：**你希望代理调用需要密钥（API key、token、服务账户凭据）的第三方 API 或运行 CLI，但你无法或不想将该密钥交给 vault。

**首先检查：** 对于云环境，现在的首选方案是 vault `environment_variable` 凭证——agent 的 shell 看到的是不透明占位符，真实密钥在出口处被替换。参见 `shared/managed-agents-tools.md` -> Vaults。如果该方案不适用，则改用本模式：**自托管沙箱**（尚不支持环境变量凭证）、因本地格式校验而拒绝该占位符的客户端、绝不能离开你的基础设施的密钥，或需要宿主机侧二进制的调用。

**解决方案：** 将需要认证的调用移到你这一侧。在 agent 上声明一个自定义工具；当 agent 发出 `agent.custom_tool_use` 时，你的编排器（读取 SSE 流的进程）使用自己的凭证执行调用，并以 `user.custom_tool_result` 响应。容器始终不会看到密钥。

```ts
// Agent 模板：声明工具，不包含凭证
tools: [{ type: 'custom', name: 'linear_graphql', input_schema: { /* query, vars */ } }]

// 编排器：使用宿主机侧凭证处理调用
for await (const event of stream) {
  if (event.type === 'agent.custom_tool_use' && event.name === 'linear_graphql') {
    const result = await linear.request(event.input.query, event.input.vars) // host's key
    await client.beta.sessions.events.send(session.id, {
      events: [{
        type: 'user.custom_tool_result',
        custom_tool_use_id: event.id,
        content: [{ type: 'text', text: JSON.stringify(result) }],
      }],
    })
  }
}
```

同样的结构也适用于 `gh` CLI、本地评测脚本，或任何其他需要宿主机侧认证或二进制的场景。

**安全说明：** 这不会暴露公共端点。`agent.custom_tool_use` 会通过你的编排器已使用你的 Anthropic API key 保持打开的 SSE 流到达，而 `user.custom_tool_result` 会在同一密钥下通过 `events.send()` 返回。你的编排器是客户端，不是服务端——不存在任何未经认证的监听。

**不要**将 API 密钥嵌入系统提示词或用户消息作为变通方案。提示词和消息会存储在会话的事件历史中，由 `events.list()` 返回，并包含在压缩摘要中——放在其中的密钥会被持久保存，并在会话整个生命周期内可通过 API 读取。

<!-- 本文件基于 Anthropic Skills 进行简体中文本地化。 -->
