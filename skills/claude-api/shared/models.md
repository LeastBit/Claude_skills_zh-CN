<a id="claude-model-catalog"></a>

# Claude 模型目录

**仅使用此文件中列出的确切模型 ID。** 切勿猜测或自行构造模型 ID，因为错误的 ID 会导致 API 报错。只要有别名，就使用别名。要获取最新信息，请访问 `shared/live-sources.md` 中的 Models Overview URL，或直接查询 Models API（参见下文的「通过编程方式发现模型」）。

<a id="programmatic-model-discovery"></a>

## 通过编程方式发现模型

要获取**实时**能力数据，包括上下文窗口、最大输出 token 数以及功能支持情况（thinking、视觉、effort、结构化输出等），请查询 Models API，而不要依赖下方的缓存表格。当用户询问「X 的上下文窗口有多大」「模型 X 是否支持视觉、thinking 或 effort」「哪些模型支持功能 Y」，或希望在运行时按能力选择模型时，请使用这种方式。

```python
m = client.models.retrieve("claude-opus-4-8")
m.id                 # "claude-opus-4-8"
m.display_name       # "Claude Opus 4.8"
m.max_input_tokens   # 上下文窗口（int）
m.max_tokens         # 最大输出 token 数（int）

# capabilities 是一个无类型的嵌套 dict，使用方括号访问，并在叶节点检查 ["supported"]
caps = m.capabilities
caps["image_input"]["supported"]                       # vision
caps["thinking"]["types"]["adaptive"]["supported"]     # 自适应 thinking
caps["effort"]["max"]["supported"]                     # effort 为 max（也支持 low/medium/high）
caps["structured_outputs"]["supported"]
caps["context_management"]["compact_20260112"]["supported"]

# 在所有模型中筛选时，直接迭代分页对象（会自动翻页），切勿使用 .data
[m for m in client.models.list()
 if m.capabilities["thinking"]["types"]["adaptive"]["supported"]
 and m.max_input_tokens >= 200_000]
```

顶层字段（`id`、`display_name`、`max_input_tokens`、`max_tokens`）是带类型的属性。`capabilities` 是 dict，请使用方括号访问，避免使用属性访问语法。API 会为每个模型返回完整的能力树，每个叶节点都包含 `supported: true/false`，因此可以安全地使用链式方括号访问，无需用 `.get()` 做防护检查。TypeScript SDK 使用相同的方法名，迭代时也会自动翻页。

<a id="raw-http"></a>

### 原始 HTTP 请求

```bash
curl https://api.anthropic.com/v1/models/claude-opus-4-8 \
  -H "x-api-key: $ANTHROPIC_API_KEY" \
  -H "anthropic-version: 2026-10-21"
```

```json
{
  "id": "claude-opus-4-8",
  "display_name": "Claude Opus 4.8",
  "max_input_tokens": 1000000,
  "max_tokens": 128000,
  "capabilities": {
    "image_input": {"supported": true},
    "structured_outputs": {"supported": true},
    "thinking": {"supported": true, "types": {"enabled": {"supported": false}, "adaptive": {"supported": true}}},
    "effort": {"supported": true, "low": {"supported": true}, ..., "max": {"supported": true}},
    ...
  }
}
```

<a id="current-models-recommended"></a>

## 当前模型（推荐）

| 模型显示名称 | 别名（请使用此列） | 完整 ID | 上下文窗口 | 最大输出 | 状态 |
|-------------------|---------------------|-------------------------------|----------------|------------|--------|
| Claude Fable 5.2 | `claude-fable-5-2` | - | 1M | 128K | 可用 |
| Claude Mythos 5.2 | `claude-mythos-5-2` | - | 1M | 128K | 可用（仅限已验证的组织） |
| Claude Fable 5.1 | `claude-fable-5-1` | - | 1M | 128K | 可用 |
| Claude Mythos 5.1 | `claude-mythos-5-1` | - | 1M | 128K | 可用（仅限已验证的组织） |
| Claude Fable 5 | `claude-fable-5` | - | 1M | 128K | 可用 |
| Claude Mythos 5 | `claude-mythos-5` | - | 1M | 128K | 可用（仅限已验证的组织） |
| Claude Opus 5.5 | `claude-opus-5-5` | - | 1M | 128K | 可用 |
| Claude Opus 5 | `claude-opus-5` | - | 1M | 128K | 可用 |
| Claude Opus 4.8 | `claude-opus-4-8` | - | 1M | 128K | 可用 |
| Claude Opus 4.7 | `claude-opus-4-7` | - | 1M | 128K | 可用 |
| Claude Opus 4.6 | `claude-opus-4-6` | - | 1M | 128K | 可用 |
| Claude Sonnet 5.5 | `claude-sonnet-5-5` | - | 1M | 128K | 可用 |
| Claude Sonnet 5 | `claude-sonnet-5` | - | 1M | 128K | 可用 |
| Claude Sonnet 4.6 | `claude-sonnet-4-6` | - | 1M | 128K | 可用 |
| Claude Haiku 5.5 | `claude-haiku-5-5` | - | 1M | 128K | 可用 |
| Claude Haiku 4.5 | `claude-haiku-4-5` | `claude-haiku-4-5-20251001` | 200K | 64K | 可用 |

<a id="model-descriptions"></a>

### 模型说明
- **Claude Fable 5.2** 是当前版本的 Fable，也是 Anthropic 向所有客户开放的能力最强的模型，适合要求较高的推理和长周期智能体任务。它是 Claude Fable 5.1 的后继版本，价格更低（每 MTok $8 / $40，缓存读取为 $0.20/MTok，即 0.025x，5 分钟缓存写入为 $10，1 小时为 $16，批处理为 $4 / $20）。API 接口与 Claude Fable 5.1 相同（thinking 始终开启，默认 effort 为 `high`，不支持 prefill 或采样参数，强制使用 `tool_choice` 会返回 400，停止原因为 `refusal`，缓存最低门槛为 512 token，使用相同的分词器，上下文窗口为 1M，最大输出为 128K），但有四项不兼容变更。第一，**每个**账户都会强制执行历史记录编辑检查。第二，所有更早发布的模型都无法读取它的 thinking 块，包括 Claude Fable 5.1（Claude Fable 5.2 可以在 Claude API 上读取这些早期模型的 thinking 块，也可以在提供该模型的 Google Cloud Vertex AI 上读取）。第三，旧版 `computer_20251124` computer use 工具在 Amazon Bedrock 以外的所有平台上都会返回 400（请使用 `computer_toolset_20260801`）。第四，使用 advisor 工具时，作为执行模型的 Claude Fable 5.2 只接受 `claude-fable-5-2` 或 `claude-mythos-5-2` 作为顾问模型。thinking 块只能在生成它的账户或与该账户关联的账户中使用。CMEK 组织无法使用结构化输出。作为 Covered Model，该模型要求保留数据 30 天，ZDR 组织会收到 `400 invalid_request_error`。不提供 Priority Tier。有关快速模式，请参阅 SKILL.md -> Fast Mode。该模型有独立的限流额度，与 Claude Fable 5.1 和 Claude Fable 5 共用的额度分开。对于大多数工作负载，请先使用 Claude Opus 5.5，如果提高 effort 后评测结果仍未达标，再切换到此模型。请参阅 `shared/model-migration.md` -> 迁移到 Claude Fable 5.2。
- **Claude Mythos 5.2** 与 Claude Fable 5.2 是同一个模型（能力、限制、按 token 计费的价格和 API 行为均相同，包括对每个账户执行的历史记录编辑检查），仅向通过 Anthropic 验证计划（例如 Cyber Verification Program）验证的组织开放。该模型可通过 Claude API 和 Claude Models on Google Cloud（由 Anthropic 管理）使用。其他平台的支持情况请查阅该模型的文档页面（文档未将其列为 Claude Platform on AWS 提供的模型）。它与 Claude Mythos 5.1 和 Claude Mythos 5 共用一个限流额度。仅在组织有访问权限时使用此模型，否则请使用 `claude-fable-5-2`。
- **Claude Fable 5.1** 是上一版 Fable，仍在提供服务，可以通过模型 ID 选用。新任务优先使用 `claude-fable-5-2`。它是 Claude Fable 5 的后继版本，属于同一档位，按 token 计费的价格相同（每 MTok $10/$50，缓存读取为 $0.25/MTok，即 0.025x，是 Claude Fable 5 的四分之一，批处理为 $5/$25）。它在长时间运行的智能体编程任务、涉及文档、电子表格和幻灯片的知识工作、多步骤研究、视觉、长上下文检索和 computer use 方面能力更强。API 接口与 Claude Fable 5 相同（thinking 始终开启，不支持 prefill 或采样参数，停止原因为 `refusal`，缓存最低门槛为 512 token），但有三项不兼容变更。第一，强制使用工具（`tool_choice` `any` / `tool`）会返回 400。第二，thinking 块与生成它的模型绑定（只有 Claude Mythos 5.1 以及后来发布的 Claude Fable 5.2 和 Claude Mythos 5.2 能读取这些块，其他模型会将其丢弃）。第三，编辑较早的对话轮次会使 thinking 块失效（「保留 thinking」机制。对于 2026-08-31 当天或之后创建的新账户，在任何平台上使用编辑过的历史记录都会收到 400，具体执行范围按模型确定。需主动启用的控制功能 beta 版可在 Claude API、Claude Platform on AWS、Bedrock 和 Vertex 上使用，Foundry 尚未确认，参见 `shared/platform-availability.md`）。新增消息级 `effort`、仅在当前轮次生效的 `clear_at` 系统消息、`thinking.display: "updates"` 进度更新和内容来源追溯功能。它使用与 Claude Fable 5 相同的分词器，默认上下文窗口为 1M，最大输出为 128K。作为 Covered Model，该模型要求保留数据 30 天（只有获得 Anthropic 明确授权才能使用 ZDR）。与 Claude Fable 5 一样，ZDR 组织会收到 `400 invalid_request_error`。不提供 Priority Tier，与 Claude Fable 5 共用限流额度。请参阅 `shared/model-migration.md` -> 从 Claude Fable 5 迁移到 Claude Fable 5.1。
- **Claude Fable 5** / **Claude Mythos 5**（`claude-fable-5` / `claude-mythos-5`）是 Fable / Mythos 的较早版本。模型档位、限制和按 token 计费的价格均与 Claude Fable 5.1 相同，只有缓存读取价格不同，为 $1/MTok，而 Claude Fable 5.1 为 $0.25。Claude Fable 5.1 相比这两个版本引入了三项向后不兼容的 API 变更（见上文）。这两个版本仍在提供服务，可通过 ID 选择。Claude Mythos 5 未运行任何安全分类器，因此不会出现 `stop_reason: "refusal"`。新项目优先使用 `claude-fable-5-2`。
- **Claude Mythos 5.1** 是上一代 Mythos，仅向通过验证的组织提供。它与 Claude Fable 5.1 是同一个模型，能力、限制、按 token 计费的价格及 API 行为均相同，唯一的例外是，在 Claude API、Vertex 和 Foundry 上，无论账号创建了多久，API 都默认强制执行历史记录编辑检查。在 Amazon Bedrock 上，该检查默认不强制执行。Claude Mythos 5.1 接替 Claude Mythos 5，后者接替了仅限受邀用户使用的 `claude-mythos-preview`。与 Claude Mythos 5 不同，Claude Mythos 5.1 会运行因访问计划而异的安全防护措施，因此需要处理 `stop_reason: "refusal"`。Claude Platform on AWS 不提供此模型。新项目中，如果组织有访问权限，优先使用 `claude-mythos-5-2`，否则使用 `claude-fable-5-2`。
- **Claude Opus 5.5** 是 Opus 系列中 Claude Opus 5 的后继模型，适用于长时间运行的智能体编程和知识型工作，价格更低（每 MTok $4 / $20，缓存读取 $0.20）。其 1M 上下文、128K 输出、分词器和功能集均与 Claude Opus 5 相同，但有四项向后不兼容的变更：无法关闭思考（只能通过 effort 控制，默认值为 `medium`），强制设置 `tool_choice` 会返回 400，思考块与模型和对话绑定，computer use 需要 `computer_toolset_20260801` 工具集。安全分类器的覆盖范围更广（在 `cyber` 和 `reasoning_extraction` 的基础上新增了 `bio`）。这是当前的 Opus 模型，也是默认模型。参见 `shared/model-migration.md` -> 迁移到 Claude Opus 5.5。
- **Claude Opus 5** 适用于复杂的智能体编程和企业工作，能力较 Claude Opus 4.8 有显著跃升，在深度推理、智能体任务、长周期任务以及推理时算力扩展方面表现最强，成本为 Claude Fable 5.1 的一半（Fable 模型仍处于能力最高的档位）。安全分类器可能返回 `stop_reason: "refusal"`，请先处理它，再读取 `content`。可直接替换 Opus 4.8，沿用其定价（每 MTok $5/$25）和功能集。默认开启思考（省略 `thinking` 时采用自适应思考，`{type: "adaptive"}` 的效果相同）。`thinking: {type: "disabled"}` 仅在 effort 为 `high` 或更低时可用，与 `xhigh`/`max` 搭配使用会返回 400。API 始终不返回原始思考 token。支持完整的 effort 档位，最高为 `max`。提示词缓存的最低门槛为 512 token，Opus 4.8 的门槛为 1024 token。快速模式仅在 Claude API 上可用。采用更严格的网络安全防护措施。使用独立的限流桶，与 Opus 4.x 共用的限流桶分开。上下文窗口默认为 1M，最大也是 1M，最大输出为 128K。参见 `shared/model-migration.md` -> 迁移到 Claude Opus 5。
- **Claude Opus 4.8** 是 Opus 4 系列中能力最强的模型，自主性高，在长周期智能体任务、知识型工作和记忆方面处于领先水平，写作更清晰、更有温度。API 接口与 Opus 4.7 相同（仅支持自适应思考，已移除采样参数和 `budget_tokens`）。1M 上下文窗口按标准 API 价格计费，无需为长上下文额外付费。参见 `shared/model-migration.md` -> 迁移到 Opus 4.8。从 4.7 升级到 4.8 只需更换模型 ID 并重新调优提示词，没有新增向后不兼容的变更。
- **Claude Opus 4.7** 是上一代 Opus 模型。自主性高，擅长长周期智能体任务、知识型工作、视觉和记忆。仅支持自适应思考，已移除采样参数和 `budget_tokens`。上下文窗口为 1M。参见 `shared/model-migration.md` -> 迁移到 Opus 4.7。
- **Claude Opus 4.6** 是较早的 Opus 模型。支持自适应思考（推荐），最多输出 128K token（输出量较大时须使用流式传输）。上下文窗口为 1M。
- **Claude Sonnet 5** 是上一代 Sonnet 模型，在编程和智能体任务中的表现接近 Opus。默认开启自适应思考（省略 `thinking` 时采用自适应思考）。已移除手动设置的 `budget_tokens`，并拒绝采样参数的非默认值（在 API 版本 `2026-10-21` 中，任何值都会被拒绝）。`effort` 支持 `low`/`medium`/`high`/`xhigh`/`max`。采用新的分词器（同一文本的 token 数比 Sonnet 4.6 多约 30%）。支持高分辨率视觉输入（2576px）。上下文窗口为 1M，最大输出为 128K。参见 `shared/model-migration.md` -> 迁移到 Claude Sonnet 5。
- **Claude Sonnet 5.5** 是 Sonnet 系列中 Claude Sonnet 5 的后继模型，沿用其每 MTok $2 / $10 的价格，缓存读取价格为 $0.10。沿用 Claude Sonnet 5 的分词器，上下文为 1M，最大输出为 128K。默认开启自适应思考，effort 默认值为 `high`，各档位已重新校准。有五项向后不兼容的变更：`thinking: {type: "disabled"}` 会返回 400（要关闭思考，请在 effort 为 `high` 或更低时发送 `{type: "between_tools"}`），强制设置 `tool_choice` 会返回 400，思考块与模型和对话绑定，在 Claude API 和 Google Cloud 上使用 computer use 需要 `computer_toolset_20260801` 工具集，advisor 工具拒绝使用 Claude Opus 4.8、Claude Opus 4.7 和 Claude Sonnet 5 作为 advisor。参见 `shared/model-migration.md` -> 迁移到 Claude Sonnet 5.5。
- **Claude Sonnet 4.6** 是上一代 Sonnet 模型。支持自适应思考（推荐）。上下文窗口为 1M，最多输出 128K token。
- **Claude Haiku 5.5** 是当前的 Haiku 模型，也是用户要求使用 Haiku 时的默认模型。它速度快、成本低，适用于分类、路由、提取和子智能体任务等处理量大且对延迟敏感的工作。它接替 Claude Haiku 4.5，上下文窗口为 1M，最大输出为 128K。提示词为 100K token 或更少时，每 MTok 收费 $0.10 / $0.50，超过该阈值时为 $0.50 / $2.50。仅支持自适应思考，且默认开启（effort 为 `high` 或更低时接受 `{type: "disabled"}`）。`effort` 的取值从 `low` 到 `max`，默认值为 `medium`。对于为 Claude Haiku 4.5 编写的代码，有以下向后不兼容的变更：使用 `budget_tokens`、采样参数的非默认值（在 API 版本 `2026-10-21` 中，任何值都会被拒绝）或 assistant 预填内容都会返回 400。在 Claude API 和 Google Cloud 上使用 computer use 需要 `computer_toolset_20260801` 工具集。编辑较早的对话轮次会使重放的思考块失效（保留的思考）。默认省略思考文本（使用 `display: "summarized"` 可查看摘要）。新版分词器对同一文本计出的 token 数约多 30%。安全分类器可能返回 `stop_reason: "refusal"`，此模型没有服务端回退机制。参见 `shared/model-migration.md` -> 迁移到 Claude Haiku 5.5。
- **Claude Haiku 4.5** 是上一代 Haiku 模型，仍在提供服务。上下文窗口为 200K，最大输出为 64K，可通过 `budget_tokens` 手动设置扩展思考，没有 `effort` 参数。

<a id="deprecated-models-retiring-soon"></a>

## 已弃用的模型（即将下线）

本表及下方各表中的状态和日期适用于 Claude API、Claude Platform on AWS、Claude Models on Google Cloud（由 Anthropic 管理）和 Microsoft Foundry。Amazon Bedrock 和 Claude Models on Google Cloud（由 Google 管理）各自制定时间表。

| 显示名称 | 别名（请使用此项） | 完整 ID | 状态 | 下线日期 |
|-------------------|---------------------|-------------------------------|------------|--------------|
| Claude Opus 4.5 | `claude-opus-4-5` | `claude-opus-4-5-20251101` | 已弃用 | 2027 年 1 月 22 日 |
| Claude Mythos Preview | - | `claude-mythos-preview` | 已弃用 | 待公布 |

<a id="retired-models-no-longer-available"></a>

## 已下线的模型（不再可用）

| 显示名称 | 完整 ID | 下线日期 |
|-------------------|-------------------------------|-------------|
| Claude Sonnet 4.5 | `claude-sonnet-4-5-20250929` | 2026 年 11 月 30 日（Amazon Bedrock 的 `bedrock-runtime` 仍提供此模型） |
| Claude Opus 4.1 | `claude-opus-4-1-20250805` | 2026 年 8 月 5 日 |
| Claude Sonnet 4 | `claude-sonnet-4-20250514` | 2026 年 6 月 15 日 |
| Claude Opus 4 | `claude-opus-4-20250514` | 2026 年 6 月 15 日 |
| Claude Haiku 3 | `claude-3-haiku-20240307` | 2026 年 4 月 20 日 |
| Claude Sonnet 3.7 | `claude-3-7-sonnet-20250219` | 2026 年 2 月 19 日 |
| Claude Haiku 3.5 | `claude-3-5-haiku-20241022` | 2026 年 2 月 19 日 |
| Claude Opus 3 | `claude-3-opus-20240229` | 2026 年 1 月 5 日 |
| Claude Sonnet 3.5 | `claude-3-5-sonnet-20241022` | 2025 年 10 月 28 日 |
| Claude Sonnet 3.5 | `claude-3-5-sonnet-20240620` | 2025 年 10 月 28 日 |
| Claude Sonnet 3 | `claude-3-sonnet-20240229` | 2025 年 7 月 21 日 |
| Claude 2.1 | `claude-2.1` | 2025 年 7 月 21 日 |
| Claude 2.0        | `claude-2.0`                  | 2025 年 7 月 21 日 |

<a id="resolving-user-requests"></a>

## 处理用户请求

当用户指定模型名称时，可通过下表查找对应的模型 ID。

| 用户的说法 | 使用的模型 ID |
|-------------------------------------------|--------------------------------|
| "fable", "fable 5.2", "能力最强的模型" | `claude-fable-5-2` |
| "最强大" | `claude-fable-5-2` |
| "mythos", "mythos 5.2" | `claude-mythos-5-2`（仅限已通过验证的组织，其他组织使用 `claude-fable-5-2`） |
| "fable 5.1", "mythos 5.1"（上一版本） | `claude-fable-5-1` / `claude-mythos-5-1`（仍可使用，新任务优先使用 `claude-fable-5-2` / `claude-mythos-5-2`） |
| "fable 5", "mythos 5"（较早版本） | `claude-fable-5` / `claude-mythos-5`（仍可使用，新任务优先使用 `claude-fable-5-2`） |
| "mythos preview" | `claude-mythos-5-2`（`claude-mythos-preview` 的后继模型，详见迁移指南） |
| "opus" | `claude-opus-5-5` |
| "opus 5" | `claude-opus-5` |
| "opus 5.5" | `claude-opus-5-5` |
| "opus 4.8" | `claude-opus-4-8` |
| "opus 4.7" | `claude-opus-4-7` |
| "opus 4.6" | `claude-opus-4-6` |
| "opus 4.5" | `claude-opus-4-5`（已弃用，将于 2027-01-22 停止提供，建议使用 `claude-opus-5-5`） |
| "opus 4.1" | 已停止提供，建议使用 `claude-opus-5-5` |
| "opus 4", "opus 4.0" | 已停止提供，建议使用 `claude-opus-5-5` |
| "sonnet", "均衡" | `claude-sonnet-5-5` |
| "sonnet 5" | `claude-sonnet-5` |
| "sonnet 5.5" | `claude-sonnet-5-5` |
| "最便宜的 sonnet", "最新推出的 sonnet", "最新版 sonnet"（适用于任何描述模型属性的说法） | `claude-sonnet-5-5` |
| "sonnet 4.6" | `claude-sonnet-4-6` |
| "sonnet 4.5" | 已在 Anthropic 运营的平台上停止提供，建议使用 `claude-sonnet-5-5` |
| "sonnet 4", "sonnet 4.0" | 已停止提供，建议使用 `claude-sonnet-5-5` |
| "sonnet 3.7" | 已停止提供，建议使用 `claude-sonnet-5-5` |
| "sonnet 3.5" | 已停止提供，建议使用 `claude-sonnet-5-5` |
| "haiku", "快", "便宜" | `claude-haiku-5-5` |
| "haiku 5.5" | `claude-haiku-5-5` |
| "最新推出的 haiku", "最新版 haiku"（适用于任何描述模型属性的说法） | `claude-haiku-5-5` |
| "haiku 4.5" | `claude-haiku-4-5` |
| "haiku 3.5" | 已停止提供，建议使用 `claude-haiku-5-5` |
| "haiku 3" | 已停止提供，建议使用 `claude-haiku-5-5` |

<!-- 本文件基于 Anthropic Skills 进行简体中文本地化。 -->
