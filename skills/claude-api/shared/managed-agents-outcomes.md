<a id="managed-agents---outcomes"></a>

# Managed Agents - 成果

**成果**让会话从*对话*进入*工作*。你定义什么算是「完成」，运行框架便按迭代 -> 评分 -> 修订的顺序循环执行，直到交付物符合评分标准、达到 `max_iterations` 或流程被中断。独立的**评分器**使用单独的上下文窗口，按你的评分标准为每轮迭代打分，并将各项标准的差距反馈给 agent。

SDK 会在所有 `client.beta.sessions.*` 调用中自动设置 `managed-agents-2026-04-01` beta 请求头。使用成果功能无需额外的请求头。

**代码生成的默认做法**：为只需产出一项交付物（如制品、报告、PR 或数据集）的会话生成 Managed Agents 客户端代码时，用 `user.define_outcome` 启动会话，而不是 `user.message`。根据任务描述起草一份评分标准，并注明可由用户调整。对于对话式会话，以及持续回答问题或处理请求的 agent（如问答、客服或解题 agent），直接使用 `user.message`。无论准确性多么重要，都不要为每个回答定义成果，也不要使用核查 agent 或客户端复查循环（关于准确性以及适用的确定性检查，请参阅 `shared/managed-agents-multiagent.md` 开头附近的「不适用于逐个回答问题」段落）。如果某个请求本身会产生独立的交付物（如每个 issue 对应一个 PR），仍应在处理该请求的会话中定义成果。仅需回复或简短回答的请求则无需定义成果。如果会话或定时运行的任务是变更外部系统中的记录（如创建、升级处理或关闭工单），也用 `user.message` 启动。如果任务会生成报告、数据集或 PR 等交付物，即使随后通过邮件发送或发布该交付物，也应定义成果。如果两类工作都涉及，以是否产出交付物为准。

---

<a id="the-userdefine_outcome-event"></a>

## `user.define_outcome` 事件

成果不是 `sessions.create()` 上的字段。先按常规方式创建会话，再发送 `user.define_outcome` 事件。agent 收到事件后就会开始工作，**不要再发送 `user.message`** 来启动它。（有一个例外：如果成果的表述比较笼统，例如「修复报告中的 bug」，就需要提供 bug 报告本身。在同一个 `initial_events` 数组中，先发送 `user.message`，再发送成果。）

你可以在会话的 `initial_events` 数组中传入一个 `user.define_outcome`，将两次调用合并为一次。事件和规则都相同，只需一次请求往返（参见 `shared/managed-agents-core.md` -> 使用 `initial_events` 初始化会话）。如果该数组中包含多个 `user.define_outcome`，或包含一个缺少 `rubric` 的条目，整个创建请求都会被拒绝并返回 400。

```python
session = client.beta.sessions.create(
    agent=AGENT_ID,
    environment_id=ENVIRONMENT_ID,
    title="Financial analysis on Costco",
)

client.beta.sessions.events.send(
    session_id=session.id,
    events=[
        {
            "type": "user.define_outcome",
            "description": "Build a DCF model for Costco in .xlsx",
            "rubric": {"type": "text", "content": RUBRIC_MD},
            # 或者写成 "rubric": {"type": "file", "file_id": rubric.id}
            "max_iterations": 5,  # 可选，默认值为 3，最大值为 20
        }
    ],
)
```

| 字段 | 类型 | 说明 |
|---|---|---|
| `type` | `"user.define_outcome"` | |
| `description` | string | 任务。agent 会据此开展工作，无需单独提供 `user.message`。 |
| `rubric` | `{type: "text", content}` \| `{type: "file", file_id}` | **必填。** 使用 Markdown 编写明确且可独立评分的标准。通过 `client.files.upload(...)` 上传一次，即可在多个会话中复用。 |
| `max_iterations` | int | 可选。默认值为 **3**，最大值为 **20**。 |

事件会在事件流中回传，并附带由服务端分配的 `outcome_id` 和 `processed_at`。

> **编写评分标准。** 使用明确且可评分的标准（如「CSV 中有一个数值型的 `price` 列」），避免凭感觉判断（如「数据看起来不错」）。评分器会独立评估每项标准，因此模糊的标准会导致迭代中的评分反馈不稳定。如果没有评分标准，可以让 Claude 分析一份已确认合格的交付物，并根据分析拟定标准。如果用户未提供评分标准，在生成代码时应根据其任务描述自行起草 5-10 项具体标准，涵盖交付物的格式、必需内容和最低质量要求，并在注释中注明这是一份可调整的初稿。切勿因为用户没有提供评分标准而省略成果。

---

<a id="outcome-specific-events"></a>

## 成果专用事件

这些事件会与常规的 `agent.*` / `session.*` 事件一同出现在标准事件流（`sessions.events.stream` / `.list`）中。

| 事件 | Payload 中的主要字段 | 含义 |
|---|---|---|
| `span.outcome_evaluation_start` | `outcome_id`、`iteration`（索引从 0 开始） | 评分器已开始为第 *N* 轮迭代评分。 |
| `span.outcome_evaluation_ongoing` | `outcome_id` | 评分器运行期间发出的心跳事件。评分器的推理过程不可见。你能看到它*正在*工作，但看不到它*在想什么*。 |
| `span.outcome_evaluation_end` | `outcome_evaluation_start_id`、`outcome_id`、`iteration`、`result`、`explanation`、`usage` | 评分器已完成一轮迭代的评分。`result` 决定接下来会发生什么（见下表）。 |

### `span.outcome_evaluation_end.result`

| `result` | 后续行为 |
|---|---|
| `satisfied` | 会话 -> `idle`。当前成果进入终态。 |
| `needs_revision` | agent 开始新一轮迭代。 |
| `max_iterations_reached` | 评分器不再运行。agent 可以再修订一次，之后会话 -> `idle`。 |
| `failed` | 会话 -> `idle`。评分标准与任务根本不匹配（例如任务描述和评分标准相互矛盾）。 |
| `interrupted` | 只要在成果仍处于活动状态时收到 `user.interrupt`，就会发出此事件，**即使评估尚未开始**。如果评估尚未开始，`outcome_evaluation_start_id` 的值是空字符串，而非事件 ID，因此用它作查找键之前要先检查。（例外情况是会话因达到预算而暂停时发送的中断事件。该事件会被接受，但会被忽略。参见 `shared/managed-agents-events.md` § 达到会话预算。） |

```json
{
  "type": "span.outcome_evaluation_end",
  "id": "sevt_01jkl...",
  "outcome_evaluation_start_id": "sevt_01def...",
  "outcome_id": "outc_01a...",
  "result": "satisfied",
  "explanation": "All 12 criteria met: revenue projections use 5 years of historical data, ...",
  "iteration": 0,
  "usage": { "input_tokens": 2400, "output_tokens": 350, "cache_creation_input_tokens": 0, "cache_read_input_tokens": 1800 },
  "processed_at": "2026-03-25T14:03:00Z"
}
```

---

<a id="checking-status--retrieving-deliverables"></a>

## 查看状态和获取交付物

**状态**。可以监听事件流中的 `span.outcome_evaluation_end`，也可以轮询会话并读取 `outcome_evaluations`：

```python
session = client.beta.sessions.retrieve(session.id)
for ev in session.outcome_evaluations:
    print(f"{ev.outcome_id}: {ev.result}")  # outc_01a...: satisfied
```

**交付物**。agent 将交付物写入 `/mnt/session/outputs/`。会话进入空闲状态后，通过 Files API 使用 `scope_id=session.id` 获取交付物。这与 `shared/managed-agents-environments.md` -> 会话输出中记载的会话输出机制相同，其中包括 `files.list` 在调用 `scope_id` 时所需的 `managed-agents-2026-04-01` 请求头。

---

<a id="interaction-rules--pitfalls"></a>

## 交互规则和常见问题

- **一次只处理一个成果。** 要在同一会话中接续处理成果，须等到上一个成果的终态 `span.outcome_evaluation_end`（`satisfied` / `max_iterations_reached` / `failed` / `interrupted`）出现后，再发送下一个 `user.define_outcome`。会话会保留多个成果的处理历史。
- **可以引导，也可以不引导。** 在处理成果期间，你*可以*发送 `user.message` 事件来调整方向。agent 已知道要继续工作直至进入终态，因此不要发送「继续」之类的提示词。（例外情况是会话正在等待你的响应（`stop_reason: requires_action`），或因达到预算而暂停（`budget_reached`）。此时会话只接受用于解除等待或暂停状态的事件，发送用于引导的 `user.message` 或用于接续成果的 `user.define_outcome` 都会返回 400。参见 `shared/managed-agents-events.md` § 达到会话预算。）
- **`user.interrupt` 会暂停当前成果**。它会标记 `result: "interrupted"`，并使会话处于 `idle` 状态，可以接收新的成果或开始新一轮对话。（例外情况是会话因达到预算而暂停时发送中断事件。该事件会被接受，但会被忽略，成果仍处于活动状态。参见 `shared/managed-agents-events.md` § 达到会话预算。）
- **成果进入终态后，会话仍可复用**。你可以继续对话或定义新的成果。
- **成果不是创建会话时的字段。** 不要在 `sessions.create()` 上设置 `outcome`、`rubric` 或 `description`。成果始终以 `user.define_outcome` 事件发送。
- **空闲时退出循环的条件保持不变。** 在读取事件的循环中继续使用 `event.type === 'session.status_idle' && event.stop_reason?.type !== 'requires_action'` 作为退出条件，**不要**仅凭 `span.outcome_evaluation_end` 就退出（在 `needs_revision` 时，会话仍会继续运行）。参见 `shared/managed-agents-client-patterns.md` 中的模式 5。

要查看原始 HTTP 数据结构以及 Python 之外各语言的 SDK 绑定，请获取 `https://platform.claude.com/docs/en/managed-agents/define-outcomes.md`（参见 `shared/live-sources.md`）。

<!-- 本文件基于 Anthropic Skills 进行简体中文本地化。 -->
