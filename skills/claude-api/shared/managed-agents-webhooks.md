<a id="managed-agents---webhooks"></a>

# Managed Agents - Webhooks

当 Managed Agents 资源的状态发生变化时，Anthropic 可以向你的 HTTPS 端点发送 POST 请求——这是除了保持 SSE 流或轮询之外的另一种方式。载荷是**精简的**（仅包含事件类型 + 资源 ID）；收到后请获取该资源以取得当前状态。每次投递都经过 HMAC 签名。

> **方向很重要。** 本页介绍的是 *Anthropic -> 你* 关于会话/vault 状态的通知。它**不**涵盖 *第三方 -> 你* 的、用于*触发*会话的 webhook（例如调用 `sessions.create()` 的 GitHub push 处理器）——那是你侧的普通应用代码，没有 Anthropic 特有的传输格式。

---

<a id="register-an-endpoint-console-only"></a>

## 注册端点（仅限 Console）

Console -> **Manage -> Webhooks**。目前尚无通过编程方式管理端点的 API。同一页面支持签名密钥轮换。

| 字段 | 约束 |
|---|---|
| URL | 端口 443 上的 HTTPS，主机名可公开解析 |
| 事件类型 | 按 `data.type` 订阅——端点只接收其订阅的类型 |
| 签名密钥 | 以 `whsec_` 为前缀，32 字节，**创建时仅显示一次**——请将其保存 |

---

<a id="verify-the-signature"></a>

## 验证签名

每次投递都会携带 `webhook-id`、`webhook-timestamp` 和 `webhook-signature` 头。**请使用 SDK 的 `client.beta.webhooks.unwrap()`**——它会验证签名、拒绝早于约 5 分钟的载荷，并返回解析后的事件。它会从 `ANTHROPIC_WEBHOOK_SIGNING_KEY` 读取 `whsec_` 密钥。请原样传递这些头；不要针对单个 `X-Webhook-Signature` 头自行实现验证，那并不是传输格式。

```python
import anthropic
from flask import Flask, request

client = anthropic.Anthropic()  # 从环境变量读取 ANTHROPIC_WEBHOOK_SIGNING_KEY
app = Flask(__name__)


@app.route("/webhook", methods=["POST"])
def webhook():
    try:
        event = client.beta.webhooks.unwrap(
            request.get_data(as_text=True),
            headers=dict(request.headers),
        )
    except Exception:
        return "invalid signature", 400

    if event.id in seen_event_ids:  # 对重试去重——id 是按事件而非按投递的
        return "", 204
    seen_event_ids.add(event.id)

    match event.data.type:
        case "session.status_idled":
            session = client.beta.sessions.retrieve(event.data.id)
            notify_user(session)
        case "vault_credential.refresh_failed":
            alert_oncall(event.data.id)

    return "", 204
```

将**原始请求体**传给 `unwrap()`——会重新序列化 JSON 的框架（Express `.json()`、Flask `.get_json()`）会改变字节并破坏 MAC。对于其他语言，请在 SDK 仓库（`shared/live-sources.md`）中查找 `beta.webhooks.unwrap` 绑定；不要自行实现验证。

---

<a id="payload-envelope"></a>

## 载荷信封

```json
{
  "type": "event",
  "id": "whe_9d5c1f7e...",
  "created_at": "2026-03-18T14:05:22Z",
  "data": {
    "type": "session.status_idled",
    "id": "session_01XYZ...",
    "organization_id": "8a3d2f1e-...",
    "workspace_id": "c7b0e4d9-..."
  }
}
```

根据 `data.type` 进行分支处理，用 `data.id` 获取资源，返回任意 **2xx** 以确认。`created_at` 是*事件发生*的时间，而不是尝试投递的时间——`webhook-timestamp` 头是本次尝试的时钟（见投递行为）。

顶层 `id` 与 `webhook-id` 头是同一个值，它按*事件*而非按投递划分——每次重试都原样携带。请据此去重。

---

<a id="supported-datatype-values"></a>

## 支持的 `data.type` 值

| `data.type` | 触发时机 |
|---|---|
| `session.status_scheduled` | 会话已创建，并准备好接收事件 |
| `session.status_run_started` | Agent 执行已启动（每次转换到 `running`） |
| `session.status_idled` | Agent 正在等待输入（工具审批、自定义工具结果或下一条消息）——或已暂停于其会话预算。webhook 载荷是精简的——请列出会话的事件，并检查最新的 `session.status_idle` 事件的 `stop_reason`（会话对象本身没有 `stop_reason` 字段）：如果它是 `budget_reached`，进一步的 `user.message` 事件会返回 400，只有更改或移除预算才能恢复会话（`shared/managed-agents-core.md` § Session budgets） |
| `session.status_rescheduled` | 发生了瞬时错误；会话正在自动重试 |
| `session.status_terminated` | 会话已结束——**无论是完成还是出错**，并非仅在出错时 |
| `session.thread_created` | 多 Agent：协调者打开了新的子 Agent 线程，或会话的 advisor 正在被咨询（`shared/managed-agents-multiagent.md` -> Advisor） |
| `session.thread_idled` | 仅子线程：某个子 Agent 线程正在等待输入——或因会话达到预算上限而暂停。当整个会话在上限处暂停时，也会触发 `session.status_idled` webhook，且流中的 `session.status_idle` 事件会携带 `stop_reason: budget_reached`——除非另一个线程正在等待工具询问，在会话层面它的优先级高于上限（`shared/managed-agents-core.md` § Session budgets）。 |
| `session.thread_terminated` | 某个线程已结束——子线程完成了工作，或该线程被归档。**仅限子线程**；主线程的结束会以 `session.status_terminated` 呈现 |
| `session.outcome_evaluation_ended` | 结果评分器完成了一轮迭代 |
| `session.updated` | 会话属性已更改（名称、配置） |
| `session.deleted` | 会话已被永久删除——没有可获取的对象；请将事件本身视为最终结果 |
| `vault.archived` | Vault 已归档 |
| `vault.created` | Vault 已创建 |
| `vault.deleted` | Vault 已删除——每个底层凭证也会触发一个 `vault_credential.deleted`。没有可获取的对象；请将事件本身视为最终结果 |
| `vault_credential.archived` | 凭证已归档，无论是直接归档还是通过 vault 归档 |
| `vault_credential.created` | Vault 凭证已创建 |
| `vault_credential.deleted` | 凭证已删除，无论是直接删除还是通过 vault 删除。没有可获取的对象；请将事件本身视为最终结果 |
| `vault_credential.refresh_failed` | MCP OAuth vault 凭证刷新失败 |
| `agent.created` | Agent 已创建 |
| `agent.updated` | 发布了新的 Agent 版本。不会创建新版本的更新**不会**触发此事件。 |
| `agent.archived` | Agent 已归档 |
| `agent.deleted` | Agent 已被永久删除——没有可获取的对象；请将事件本身视为最终结果 |
| `deployment.created` | 定时部署已创建 |
| `deployment.updated` | 部署属性已更改（例如编辑了调度） |
| `deployment.paused` | 部署已暂停——由请求触发，或在定时运行因**不可恢复**错误（子 Agent 已归档、环境已归档或缺失）失败时自动暂停。可恢复的失败（包括限流）**不会**自动暂停。 |
| `deployment.unpaused` | 部署已取消暂停；调度恢复 |
| `deployment.archived` | 部署已归档——直接归档，或因 Agent 归档/删除而归档 |
| `deployment.deleted` | 部署已被永久删除——没有可获取的对象；请将事件本身视为最终结果 |
| `deployment_run.started` | **定时**运行已开始。手动运行**不会**发出 `deployment_run.*` 事件。 |
| `deployment_run.succeeded` | 定时运行已创建其会话。与该运行的 `.started` 事件具有相同的 `data.id`（运行 ID）——获取部署运行以取得其 `session_id`，然后订阅会话事件以跟踪工作进展。 |
| `deployment_run.failed` | 定时运行未创建会话。与该运行的 `.started` 事件具有相同的 `data.id`——获取部署运行以取得 `error.type` / `error.message`。 |
| `environment.created` | 环境已创建 |
| `environment.updated` | 环境已更新，且至少有一个字段发生变化。无实际变更的更新不会发出任何事件。 |
| `environment.archived` | 环境已归档。再次归档已归档的环境不会发出任何事件。 |
| `environment.deleted` | 环境已删除，包括删除已归档的环境。没有可获取的对象；请将事件本身视为最终结果 |
| `memory_store.created` | 记忆存储已创建——由你创建，或由 Anthropic 运行的进程克隆你的某个存储时创建 |
| `memory_store.archived` | 记忆存储已归档。对已归档的存储再次归档不会发出任何事件。 |
| `memory_store.deleted` | 记忆存储已删除，包括删除已归档的存储。会级联到其记忆和版本，**不会**产生逐个记忆的事件——这一个事件就是信号。没有对象可供获取；请将其视为最终状态 |

> **这里刻意没有 `memory_store.updated`。** 单个记忆和记忆版本完全不会发出 webhook 事件，环境的自托管工作项也不会。如果需要按记忆跟踪变更，请轮询 memory-versions 端点（`shared/managed-agents-memory.md`）。

> 这些是 **webhook** 的 `data.type` 值——与 SSE 事件类型是独立的命名空间（`shared/managed-agents-events.md` 中的 `session.status_idle`、`span.outcome_evaluation_end` 等）。不要在 webhook 处理器中复用 SSE 常量。

---

<a id="delivery-behavior--pitfalls"></a>

## 投递行为与常见陷阱

- **重复投递。** 一个端点可能多次收到同一事件；每次尝试都携带相同的顶层 `event.id`（即 `webhook-id` 请求头）。请据此去重。
- **订阅范围。** 事件只会送达**在其发出时刻**已订阅该类型的端点。发出时无人订阅的事件永远不会被投递，之后再订阅也不会补发——请在你需要该类型之前就订阅。
- **不保证顺序。** 事件不会按发生顺序投递：`session.status_idled` 可能先于 `session.outcome_evaluation_ended` 到达，同一资源的 `.deleted` 也可能先于 `.archived` 到达。**请根据你获取到的资源来驱动状态，而不是根据到达顺序。**
- **重试：每个端点每个事件最多三次尝试**，采用 5 到 120 秒之间的抖动指数退避。触发自动禁用的响应永远不会重试。**最后一次尝试失败后，事件即被丢弃**——不会排队，也不会发出任何丢失信号。Webhook 不是持久日志：如果你必须观察每一次状态转换，请通过列出或获取资源来对账。
- **每次尝试都会重新打上 `webhook-timestamp` 时间戳**，因此重试不会让 SDK 的 5 分钟新鲜度检查失败。它记录的是*投递尝试*的时间；事件发生时间请使用载荷中的 `created_at`。
- **自动禁用——三种触发条件**，每种都会设置 `disabled_reason`，均可从 Console 恢复（禁用期间发出的事件**不会**重放）：
  - 收到 `3xx` 响应。永远不会跟随重定向；在第一次尝试时立即禁用。原因：`auto-disabled: endpoint URL returned a redirect (3xx)`。
  - 连接时该 URL 解析到非公网 IP。立即禁用。原因：`auto-disabled: endpoint URL resolved to an invalid address`。
  - 持续一段时间内连续失败。原因：`auto-disabled after sustained delivery failures`。**触发条件是持续时间，而不是投递次数**——单次 `2xx` 就会重置窗口，因此单个偶发失败的事件不会导致端点被禁用。
- **载荷精简是有意为之。** 不要指望 webhook 正文中包含 `stop_reason`（如需这些，请列出会话的事件——会话对象没有 `stop_reason` 字段）、`outcome_evaluations`、凭证密钥等——请获取资源。

<!-- 本文件基于 Anthropic Skills 进行简体中文本地化。 -->
