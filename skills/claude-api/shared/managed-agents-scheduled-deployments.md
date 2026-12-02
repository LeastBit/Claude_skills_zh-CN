<a id="managed-agents---scheduled-deployments"></a>

# Managed Agents - Scheduled Deployments

**Scheduled deployment** 会按循环的 cron 计划运行 agent——每次触发都会自主创建一个会话。适用于节奏可预测的工作：夜间分诊、每周合规扫描、每小时监控。

需要 `managed-agents-2026-04-01` beta 请求头（SDK 在 `client.beta.deployments.*` / `client.beta.deployment_runs.*` 调用中会自动设置）。

<a id="create-a-deployment"></a>

## 创建 deployment

一个 deployment 会打包会话所需的一切（agent、environment、可选的 files / GitHub / memory stores / vaults），再加上 `schedule` 以及启动每次运行的 `initial_events`：

- `agent` 和 `environment_id` 为必填项——形状与 `sessions.create` 相同（见 `shared/managed-agents-core.md`）。以**自托管**（self-hosted）环境为目标的 deployment 可以附加 `memory_store` 资源（需要 SDK worker——`shared/managed-agents-self-hosted-sandboxes.md` § Memory stores）；`file` 和 `github_repository` 资源则需要云环境。Console 的 deployment 表单不为自托管环境提供 memory stores——请通过 API/SDK 附加。
- `initial_events` 必须至少包含一个起始事件——一个 `user.message` **或**一个 `user.define_outcome`。默认与会话相同：如果某次定时运行的工作是交付单一产物（周报、合规扫描的发现文件、数据集），则从 `user.define_outcome` 加上起草好的起始 rubric（`shared/managed-agents-outcomes.md`）开始；当运行是对话式的或没有可检查的输出时，使用 `user.message`。若运行的工作是变更外部系统中的记录（提交、升级或关闭工单），同样从 `user.message` 开始，因为没有可供 grader 评分的产物；而产出报告、数据集或 PR 的运行则保留其结果，即使随后又通过邮件发送或发布出去。（deployment 的 `initial_events` 也接受 `system.message`，而会话的则不接受。）
- `schedule` 接受 cron `expression` 和 IANA `timezone`。最高粒度为分钟级。

```bash
curl -fsSL https://api.anthropic.com/v1/deployments \
  -H "x-api-key: $ANTHROPIC_API_KEY" \
  -H "anthropic-version: 2026-10-21" \
  -H "anthropic-beta: managed-agents-2026-04-01" \
  -H "content-type: application/json" \
  -d @- <<EOF
{
  "name": "Weekly compliance scan",
  "agent": "$AGENT_ID",
  "environment_id": "$ENVIRONMENT_ID",
  "initial_events": [
    {"type": "user.message", "content": [{"type": "text", "text": "Run the weekly compliance scan."}]}
  ],
  "schedule": {
    "type": "cron",
    "expression": "0 20 * * 5",
    "timezone": "America/New_York"
  }
}
EOF
```

```python
deployment = client.beta.deployments.create(
    name="Weekly compliance scan",
    agent=agent.id,
    environment_id=environment.id,
    initial_events=[
        {
            "type": "user.message",
            "content": [{"type": "text", "text": "Run the weekly compliance scan."}],
        },
    ],
    schedule={
        "type": "cron",
        "expression": "0 20 * * 5",
        "timezone": "America/New_York",
    },
)
```

响应是一个 deployment 对象（ID 前缀为 `depl_`）。检查 `schedule.upcoming_runs_at`——即接下来的触发时间——以确认计划按你预期的方式解析：

```json
{
  "id": "depl_01xyz",
  "status": "active",
  "paused_reason": null,
  "schedule": {
    "type": "cron",
    "expression": "0 20 * * 5",
    "timezone": "America/New_York",
    "last_run_at": null,
    "upcoming_runs_at": ["2026-05-09T00:00:00Z", "2026-05-16T00:00:00Z", "2026-05-23T00:00:00Z"]
  }
}
```

`upcoming_runs_at` 反映的是所配置的确切计划，但**执行时间会加入抖动以分散负载：最多为运行间隔的 15%，下限 5 秒、上限 9 分钟。** 因此按小时执行的 deployment 最多可能晚 9 分钟触发；不要构建依赖所列时间戳的下游截止时间。每个组织最多 **1000 个 scheduled deployment**（如需更多请联系 Anthropic 支持）。

<a id="cron-and-timezone-semantics"></a>

### Cron 与时区语义

- **表达式：**标准 POSIX cron（`minute hour day-of-month month day-of-week`）。
- **时区：**IANA 标识符（例如 `"America/Los_Angeles"`）。
- **DST：**按字面墙钟时间匹配——`America/New_York` 中的 `"0 20 * * *"` 在当地时间晚上 8:00 触发，不受 EST/EDT 影响。

> 警告：**DST 边界：**在夏令时开始当天并不存在的墙钟时间（例如凌晨 2 点）会被**跳过**；在回拨当天出现两次的时间会**触发两次**。如果无法接受漏执行或重复执行，请安排在本地 1-3AM 窗口之外，或使用 UTC。

<a id="deployment-budgets"></a>

## Deployment 预算

deployment 接受与会话相同的 `budget` 对象（`{type: "limit", max_list_cost: {amount, currency}}`——以最小货币单位表示的 cents 字符串，仅支持 `USD`；见 `shared/managed-agents-core.md` § Session budgets）。该上限会在**触发时复制到每个会话**，该会话之后的行为与任何设有预算的会话完全一致。

Deployment 预算的更新语义与会话不同：

- `budget` 在**创建和更新**时都被接受——并非仅限创建时。
- 更新时传入 `budget: null` 会**清除**它，而已清除的预算**之后可以重新添加**——不存在单向门。
- 变更**从下一次触发的会话开始**生效——已在运行的会话保留其创建时的上限（如需修改，请通过各自的会话更新操作）。

<a id="deployment-runs"></a>

## Deployment 运行记录

每一次触发尝试——无论成功与否——都会写入一条 **deployment run** 记录（前缀 `drun_`），因此你可以独立于会话生命周期审计失败。成功的运行会带上所创建的 `session_id`；照常通过事件流（`shared/managed-agents-events.md`）或 webhook（`shared/managed-agents-webhooks.md`）跟踪该会话。运行触发时没有客户端连接，因此对于因等待批准而暂停的调用（未给出判定的 `auto`，或 MCP 默认的 `always_ask`），需由 `session.status_idled` webhook 处理器来应答，否则该运行会无限期等待。失败的运行会带上一个 `error`，其 `type` 说明会话创建被拒绝的原因。

```python
# 某个 deployment 的所有运行
for run in client.beta.deployment_runs.list(deployment_id=deployment.id):
    print(run.created_at, run.session_id or run.error.type)

# 仅失败项
for run in client.beta.deployment_runs.list(deployment_id=deployment.id, has_error=True):
    print(run.created_at, run.error.type, run.error.message)
```

```typescript
for await (const run of client.beta.deploymentRuns.list({
  deployment_id: deployment.id,
  has_error: true,
})) {
  console.log(run.created_at, run.error?.type, run.error?.message);
}
```

原始 HTTP：`GET /v1/deployment_runs?deployment_id=...&has_error=true`。要按 ID 获取单条运行记录，使用 `GET /v1/deployment_runs/{deployment_run_id}`（SDK：`client.beta.deployment_runs.retrieve(run_id)`）——`deployment_run.*` webhook 事件会把运行 ID 放在其 `data.id` 中。

失败的运行如下所示：

```json
{
  "type": "deployment_run",
  "id": "drun_01abc124",
  "deployment_id": "depl_01xyz",
  "trigger_context": { "type": "schedule", "scheduled_at": "2026-05-09T00:00:00Z" },
  "session_id": null,
  "error": { "type": "environment_archived_error", "message": "environment `env_01abc` is archived" },
  "agent": { "type": "agent", "id": "agent_01ghi789", "version": 3 },
  "created_at": "2026-05-09T00:00:01Z"
}
```

错误类型包括 `environment_archived_error`、`agent_archived_error`、`vault_not_found_error`、`vault_archived_error`、`session_rate_limited_error` 和 `unknown_error`。

每次**定时**运行的结果（started/succeeded/failed）以及每次 deployment 生命周期变更（created/updated/paused/unpaused/archived/deleted）也会作为 webhook 事件投递——`deployment.*` 和 `deployment_run.*` 事件类型见 `shared/managed-agents-webhooks.md`——因此你无需轮询即可做出反应。手动运行**不会**发出 `deployment_run.*` webhook 事件。

<a id="lifecycle-pause--unpause--archive"></a>

## 生命周期：pause / unpause / archive

| 操作 | SDK | 效果 |
|---|---|---|
| Pause | `client.beta.deployments.pause(id)` | 此后抑制定时触发。已在运行的会话继续进行。**暂停期间仍允许手动运行。** 设置 `paused_reason: {"type": "manual"}`。 |
| Unpause | `client.beta.deployments.unpause(id)` | 从下一个计划时间点恢复。**错过的触发不会被补执行。** 清除 `paused_reason`。 |
| Archive | `client.beta.deployments.archive(id)` | **终态**——计划停止，deployment 不能再被修改。任何可逆的操作请使用 pause。 |

原始 HTTP：`POST /v1/deployments/{deployment_id}/pause`（`/unpause`、`/archive` 同理）。

<a id="failure-behavior"></a>

### 失败行为

- **被限流：**立即记录为一条 `session_rate_limited_error` 运行，**不重试**——计划只会在下一个时间点再次尝试。（会话*内部* API 调用的限流由会话自身处理。）
- **子 agent 已归档：**下一次触发会记录一条带 `agent_archived_error` 的失败运行，并暂停该 deployment。在更新 agent 时移除或替换该子 agent，然后用同一个 agent ID 更新 deployment 的 `agent`，使其迁移到 agent 的最新版本（即使 agent 发生变化，deployment 仍保留自己的版本），之后再取消暂停。
- **其他不可恢复的会话创建错误**（例如 `environment_archived_error`、`vault_archived_error`、`vault_not_found_error`）：触发会记录一条失败运行并**暂停该 deployment**；`paused_reason.error.type` 会镜像该运行的 `error.type`。请修复所引用的资源，或更新 deployment 改用其他资源，然后取消暂停。
- **Agent 已归档：**该 deployment 会在同一操作中被自动**归档**（终态）。**Agent 已删除：**下一次定时触发会发现 agent 缺失，届时将该 deployment 归档。无论哪种情况，都不会记录 deployment run，也不会再创建会话。

<a id="manual-runs"></a>

## 手动运行

`POST /v1/deployments/{deployment_id}/run`（SDK：`client.beta.deployments.run(id)`）会立即创建一个会话，并写入一条带 `trigger_context.type: "manual"` 的运行记录。可用它在**正式采用该计划之前测试 deployment**——并请注意，即使 deployment 处于暂停状态，它依然有效。

<!-- 本文件基于 Anthropic Skills 进行简体中文本地化。 -->
