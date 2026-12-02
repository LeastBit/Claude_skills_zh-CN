<a id="prompt-caching---design--optimization"></a>

# 提示词缓存的设计与优化

本文介绍如何设计提示词构建代码，以有效利用缓存。有关各语言的具体语法，请参阅相应语言的 README 或单文件文档中的 `## Prompt Caching` 小节。

<a id="the-one-invariant-everything-follows-from"></a>

## 决定其余设计的一条不变规则

**提示词缓存按前缀匹配。前缀中任何位置发生变化，都会使从该位置起的缓存失效。**

每个 `cache_control` 断点的缓存键都根据渲染后的提示词截至该断点的确切字节生成。只要位置 N 有一个字节不同，无论是因为时间戳、JSON 键的顺序发生变化，还是列表中的某个工具不同，位置 >= N 的所有断点对应的缓存都会失效。

渲染顺序为 `tools` -> `system` -> `messages`。在最后一个 system 块上设置断点，会将工具和 system 一起缓存。

围绕这一约束设计提示词的构建流程。顺序正确时，大部分内容自然就能利用缓存。顺序错误时，再多的 `cache_control` 标记也无济于事。

---

<a id="workflow-for-optimizing-existing-code"></a>

## 优化现有代码的工作流程

收到添加或优化缓存的请求时，按以下步骤操作。

1. **追踪提示词的组装流程。** 找到构建 `system`、`tools` 和 `messages` 的位置，并识别传入它们的每一项输入。
2. **按稳定性对每项输入进行分类。**
   - 始终不变的输入应放在提示词靠前的位置，位于所有断点之前。
   - 随会话变化的输入应放在全局前缀之后，并按会话缓存。
   - 每轮都变化的输入应放在末尾，位于最后一个断点之后。
   - 每次请求都变化的输入（时间戳、UUID、随机 ID）应**移除或移到最末尾**。
3. **检查渲染顺序是否与稳定性顺序一致。** 在渲染结果中，稳定内容必须位于易变内容之前。如果把时间戳插入系统提示词的开头，无论如何设置标记，该时间戳之后的所有内容都无法缓存。
4. **在稳定性发生变化的位置设置断点。** 参见下文的断点设置方式。
5. **排查会悄然导致缓存失效的因素。** 参见反模式表。

---

<a id="placement-patterns"></a>

## 断点设置方式

<a id="large-system-prompt-shared-across-many-requests"></a>

### 多个请求共用较长的系统提示词

在最后一个 system 文本块上设置断点。如果使用了工具，工具会先于 system 渲染，因此最后一个 system 块上的标记会将工具和 system 一起缓存。

```json
"system": [
  {"type": "text", "text": "<large shared prompt>", "cache_control": {"type": "ephemeral"}}
]
```

<a id="multi-turn-conversations"></a>

### 多轮对话

在最近追加的一轮对话的最后一个内容块上设置断点。后续每次请求都会复用此前的整个对话前缀。较早的断点仍可用于读取缓存，因此随着对话变长，缓存命中会不断累积。

```json
// Last content block of the last user turn
messages[-1].content[-1].cache_control = {"type": "ephemeral"}
```

<a id="shared-prefix-varying-suffix"></a>

### 前缀相同，后缀不同

许多请求共用一段较长的固定开头（少样本示例、检索到的文档、指令），但最后的问题各不相同。将断点放在**共用**部分结束的位置。若将断点放在整个提示词的末尾，每次请求都会写入不同的缓存条目，始终无法从缓存读取。

```json
"messages": [{"role": "user", "content": [
  {"type": "text", "text": "<shared context>", "cache_control": {"type": "ephemeral"}},
  {"type": "text", "text": "<varying question>"}  // no marker - differs every time
]}]
```

<a id="mid-conversation-system-messages"></a>

### 对话中途的 system 消息

**Claude Opus 5、Claude Opus 5.5、Claude Opus 4.8、Claude Fable 5、Claude Fable 5.1、Claude Fable 5.2、Claude Mythos 5、Claude Mythos 5.1、Claude Mythos 5.2、Claude Sonnet 5.5 和 Claude Haiku 5.5 均支持此功能，无需 beta 请求头。Claude Sonnet 5 不支持此功能**，在该模型上使用顶层 `system`。（关于 Claude Sonnet 5，各来源说法不一致。模型配置将其标记为支持，但所有权威文档页面均未列出该模型。将其视为不支持，并捕获 400 错误。）如果在对话中途收到操作员指令，例如切换模式、更新上下文或动态注入状态，应将该指令作为 `{"role": "system", "content": "..."}` 追加到 `messages[]`。编辑顶层 `system` 会改变系统指令的原有位置上的内容。编辑顶层 `system` 会改变整段对话历史之前的前缀，导致每个已缓存的轮次都要在不使用缓存的情况下重新处理。`role: "system"` 消息位于对话历史之后，因此已缓存的前缀保持完整。

```json
// Top-level system stays byte-identical; new instruction goes after the cached history
"system": [{"type": "text", "text": "<stable core>", "cache_control": {"type": "ephemeral"}}],
"messages": [
  ...history,
  {"role": "user", "content": "..."},
  {"role": "system", "content": "Terse mode enabled - keep responses under 40 words."}
]
```

要避免提示词注入，也可用这种方式替代把操作员指令作为文本嵌入 user 轮次的做法（`<system-reminder>` 模式）。这两种做法的缓存行为相同。`role: "system"` 是无法伪造的操作员指令通道，而任何能写入用户可见输入的来源都可以伪造 user 或 tool 内容中的文本。

这类消息必须紧跟在一条 `role: "user"` 消息之后，也可以紧跟在一条以服务端工具调用结束的 `assistant` 消息之后。它必须是 `messages` 中的最后一项，或后面紧跟一个 `assistant` 轮次。它不能是 `messages[0]`，初始提示词应使用顶层 `system`。内容仅支持文本。不支持此功能的模型会返回 400（`BadRequestError`: `role 'system' is not supported on this model`）。捕获该错误后，将指令放入 user 轮次的 `<system-reminder>` 块中。

**工具循环中的逐轮提醒应使用作用域为单轮的消息，并始终保留这些消息。** 将提醒注入对话历史后又在下一次请求中移除，会被视为编辑历史记录。缓存从该位置起无法命中，而且在 Claude Fable 5.2、Claude Mythos 5.2、Claude Fable 5.1、Claude Mythos 5.1、Claude Opus 5.5、Claude Sonnet 5.5 和 Claude Haiku 5.5 上，之后的所有 thinking 块都会失效。应为 `role: "system"` 消息设置 `clear_at: "next_user_message"`（beta `mid-conversation-system-clear-at-2026-08-21`，支持的模型和平台与对话中途的 system 消息相同）。这条消息会渲染一轮，随后清空内容并保留在对话记录中。清空后，它不消耗输入 token，不具备缓存资格（在其上设置 `cache_control` 会返回 400，应在前一个 user 轮次设置断点），并且仍然是前缀的一部分。在每条 `tool_result` 消息后追加一份新的提醒，并保留先前追加的提醒。未启用该 beta 功能时，在同一条 user 消息中的 `tool_result` 块之后添加一个 `text` 块，并保留先前添加的提醒。另有按消息设置的 effort 功能（beta `mid-conversation-output-config-2026-07-01`，支持启用了 thinking 的 Claude Fable 5.2、Claude Mythos 5.2、Claude Fable 5.1、Claude Mythos 5.1、Claude Opus 5、Claude Opus 5.5、Claude Sonnet 5.5 和 Claude Haiku 5.5，支持的平台为 `shared/platform-availability.md`）。带有 `content: []` 和 `output_config: {effort: ...}` 的 `role: "system"` 消息会更改后续轮次的 effort（如果将变更放在仅含 `tool_result` 块的轮次之后，则要等到下一轮有新输入的 user 轮次才会生效），并且**不会**像更改顶层 `effort` 那样使消息缓存失效。单独使用这类消息时，它不受放置规则约束（任意位置均可接受，但应将其追加到所有已发送内容之后，并保留在原位。如果它与一条有内容的消息相邻，两条消息都必须遵守放置规则）。参见下文的缓存失效层级，以及 `shared/model-migration.md` -> 从 Claude Fable 5 迁移到 Claude Fable 5.1 -> 新增 API 功能。

<a id="prompts-that-change-from-the-beginning-every-time"></a>

### 每次都从开头发生变化的提示词

关闭缓存。如果每次请求的前 1K 个 token 都不同，就没有可复用的前缀。添加 `cache_control` 只会产生缓存写入的额外费用，读取次数仍为零。保持关闭即可。

---

<a id="architectural-guidance"></a>

## 架构设计指南

以下设计决策比标记的放置位置更重要，应优先解决。

**保持系统提示词固定。** 避免将“当前日期为 X”“模式为 Y”“用户名为 Z”等内容插入系统提示词。这些内容会出现在前缀的开头，并使其后的缓存全部失效。应在 `messages` 中靠后的位置注入动态上下文。支持时使用 `{"role": "system", ...}` 消息（参见上文“对话中途的 system 消息”一节），否则将其作为文本放在 user 消息中。第 5 轮的消息不会使第 5 轮之前的任何缓存失效。

**对话过程中不要更改工具或切换模型。** 工具从位置 0 开始渲染。添加、移除工具或调整工具顺序都会使整个缓存失效。切换模型也会使整个缓存失效，因为缓存按模型划分。如果需要支持不同的“模式”，应为 Claude 提供一个记录模式切换的工具，或将模式作为消息内容传入，避免更换工具集。以确定性方式序列化工具（按名称排序）。

**分叉操作必须复用与父请求完全一致的前缀。** 辅助计算（摘要生成、上下文压缩、子代理）通常会发起单独的 API 调用。如果分叉请求重新构建的 `system` / `tools` / `model` 有任何差异，就完全无法命中父请求的缓存。原样复制父请求的 `system`、`tools` 和 `model`，然后在末尾追加分叉请求特有的内容。

---

<a id="silent-invalidators"></a>

## 导致缓存悄然失效的因素

审查代码时，在所有为提示词前缀提供内容的代码中用 grep 搜索以下模式：

| 模式 | 导致缓存失效的原因 |
|---|---|
| 系统提示词中的 `datetime.now()` / `Date.now()` / `time.time()` | 每次请求的前缀都会变化 |
| 出现在内容前部的 `uuid4()` / `crypto.randomUUID()` / 请求 ID | 原因相同，每次请求的前缀都不同 |
| 使用 `json.dumps(d)` 时未指定 `sort_keys=True` / 遍历 `set` | 序列化结果不确定，导致前缀字节不同 |
| 通过 f-string 将会话 ID 或用户 ID 插入系统提示词 | 每个用户都有自己的前缀，缓存无法跨用户共享 |
| 按条件纳入的系统提示词段落（`if flag: system += ...`） | 每种标志组合都会产生不同的前缀 |
| `tools=build_tools(user)` 的集合因用户而异 | 工具定义从位置 0 开始呈现，用户之间无法共享任何缓存 |

要解决这个问题，可以将动态内容移到最后一个断点之后，使其输出确定，或在该内容并非必需时将其删除。

---

<a id="api-reference"></a>

## API 参考

```json
"cache_control": {"type": "ephemeral"}              // 5-minute TTL (default)
"cache_control": {"type": "ephemeral", "ttl": "1h"} // 1-hour TTL
```

- 每个请求最多可设置 **4** 个 `cache_control` 断点。
- 可设置在任意内容块上，包括系统文本块、工具定义和消息内容块（`text`、`image`、`tool_use`、`tool_result`、`document`）。
- 在 `messages.create()` 顶层设置 `cache_control` 时，断点会自动放在最后一个可缓存的内容块上。无需精细控制断点位置时，这是最简单的选项（§ 自动断点与显式断点）。
- Claude API、Claude Platform on AWS 和 Microsoft Foundry 按工作区隔离缓存，Amazon Bedrock 和 Google Cloud 则按组织隔离，缓存始终不会跨组织共享。同一提示词的请求流量如果分散到不同工作区，各工作区会分别读写各自的缓存条目。若命中率偏低，先检查流量是否分散，再判断是否由提示词导致。
- 可缓存前缀的最短长度因模型而异。更短的前缀即使带有标记也不会被缓存，且不会报错，只会出现 `cache_creation_input_tokens: 0`：

| 模型 | 最短长度 |
|---|---:|
| Claude Opus 5.5、Claude Opus 5、Claude Fable 5、Claude Mythos 5、Claude Fable 5.1、Claude Mythos 5.1、Claude Fable 5.2、Claude Mythos 5.2、Claude Sonnet 5.5 和 Claude Haiku 5.5（采用这些数值前，请查阅提示词缓存文档） | 512 tokens |
| Opus 4.8, Claude Sonnet 5, Sonnet 4.6, Sonnet 4.5, Opus 4.1, Opus 4, Sonnet 4 | 1024 tokens |
| Opus 4.7, Mythos Preview, Haiku 3.5 | 2048 tokens |
| Opus 4.6, Opus 4.5, Haiku 4.5 | 4096 tokens |

**最短长度并不随模型代际单调变化**。最新模型的最短长度为 512 tokens，而 Opus 4.6/4.5 和 Haiku 4.5 为 4096 tokens。长度为 3K tokens 的提示词在 Claude Opus 5、Opus 4.8 和 Sonnet 4.6 上可以缓存，在 Opus 4.6 或 Haiku 4.5 上则不会缓存，也不会报错。Claude Opus 5 的最短长度是 Opus 4.8 的一半（从 1024 降至 512），因此从前因太短而无法缓存的提示词现在无需修改代码即可创建缓存条目。

这些最短长度适用于提供相应模型的所有平台。文档也引导 Amazon Bedrock 用户查阅 AWS 的提示词缓存文档，了解各模型的最短长度、失败时的行为和用量字段名称。

**成本**。缓存读取费用约为基础输入价格的 0.1×，其中 **Claude Fable 5.2 / Claude Mythos 5.2 为 0.025×**（$0.20/MTok），**Claude Fable 5.1 / Claude Mythos 5.1** 同样为 0.025×（$0.25/MTok），Claude Opus 5.5（$0.20/MTok）和 Claude Sonnet 5.5（$0.10/MTok）为 0.05×。这些费率会使下文的各个盈亏平衡点按比例变化。缓存写入费用在 **TTL 为 5 分钟时是 1.25×，为 1 小时时是 2×**。达到盈亏平衡所需的请求次数取决于 TTL。TTL 为 5 分钟时，2 次请求即可达到盈亏平衡（1.25× + 0.1× = 1.35×，无缓存时为 2×）。TTL 为 1 小时时，至少需要 3 次请求（2× + 0.2× = 2.2×，无缓存时为 3×）。流量呈突发状时，1 小时 TTL 能让缓存条目跨过流量间歇继续有效，但写入费用翻倍，需要更多次读取才能划算。

<a id="choosing-the-ttl"></a>

### 选择 TTL

无论采用哪种 TTL，读取缓存都会重置条目的计时器，无需额外付费。有效期从写入或读取该条目的请求**开始**时算起。生成时间也计入有效期，因此生成耗时 4 分钟后，下一次请求只有约 1 分钟可以在 5 分钟缓存条目过期前启动。如果共享前缀的相邻请求启动时间间隔始终小于 5 分钟，TTL 为 5 分钟的缓存就能一直保持有效。此时，选择 1 小时 TTL 只会使写入费用翻倍。请根据共享同一前缀的相邻请求的启动时间间隔选择 TTL：

| 共享同一前缀的相邻请求的启动时间间隔 | TTL |
|---|---|
| 不到 5 分钟（持续流量，或每轮生成耗时远低于 5 分钟的代理循环） | 5 分钟。每次请求都会重置计时器，费用一定更低 |
| 5–60 分钟（例如用户在 20 分钟后回复，或两次读取之间的代理辅助任务或生成耗时超过 5 分钟） | 1 小时。只有在这一时间范围内，支付 2× 的写入费用才划算 |
| 超过 1 小时 | 两种 TTL 都无法直接解决。可以定期重新预热缓存（§ 预热缓存），或接受冷缓存未命中 |

**Claude Fable 5.2 / Claude Fable 5.1（及对应的 Mythos 模型）通常使用保活请求比采用 1 小时 TTL 更便宜。** 这些模型的缓存读取费率为 0.025x（Claude Opus 5.5 和 Claude Sonnet 5.5 为 0.05x，其他模型为 0.1x，见上文的成本说明）。因此，缓存未命中*相对于命中*的成本高得多，而读取几乎免费。对于 5–60 分钟的间隔，可以继续使用默认的 5 分钟 TTL，在空闲期间于条目即将过期时带上 `max_tokens: 0` 重发上一次请求，从而省去 1 小时 TTL 的 2x 写入费用。该请求会重置条目的计时器，只收取低廉的缓存读取费用（不产生输出 token）。按这些模型的价格计算，只要暂停时间不经常接近 1 小时，这种做法就比 1 小时 TTL 便宜。`max_tokens: 0` 同样受 § 预热缓存所列的不允许组合限制。对这些模型而言，可能遇到的组合涉及 `stream: true`、结构化输出和 Batches（强制指定 `tool_choice` 和 `thinking.type: "enabled"` 在这些模型上本来就会返回 400）。发送保活请求时关闭 `stream`。流式传输是传输选项，不属于缓存前缀，因此仅在这一次请求中关闭它不会增加费用。如果请求无法这样调整，例如使用结构化输出（`output_config.format`）或位于 Message Batches 请求中，则使用 1 小时 TTL。Cost Optimization 页面（`shared/live-sources.md`）提供了示例工作负载的成本对比和保活请求示例。

在 Claude API 上，大多数模型的缓存读取也不计入输入 token 限流额度（文档列出的例外是 Haiku 3.5，详见限流文档）。因此，让缓存条目在请求间歇期间保持有效，既能降低成本，也能提高实际吞吐量。

---

<a id="automatic-vs-explicit-breakpoints"></a>

## 自动断点与显式断点

自动缓存通过请求顶层的 `cache_control` 字段设置，无需在任何内容块上设置。系统会将断点放在最后一个可缓存块上，并随着对话增长将其向后移动。如果最后一个块不符合条件，系统会静默向前回溯到最近一个符合条件的块。如果找不到这样的块，就跳过缓存。自动断点的 TTL 默认为 5 分钟（顶层字段接受 `ttl: "1h"`），并占用 4 个断点名额中的 1 个。自动缓存可以与同一请求中的显式标记配合使用。文档列出了两种会返回 400 的情况：4 个名额均已被显式标记占用，或最后一个块上的显式标记与顶层字段的 TTL 不同（如果该标记的 TTL 相同，自动缓存不会执行额外操作）。

对于多轮对话，默认使用自动缓存即可。它遵循上文所述的多轮断点放置模式，省去逐一管理标记的工作。以下情况应使用显式断点：

| 情况 | 自动缓存不适用的原因 |
|---|---|
| 提示词末尾包含每次请求独有的内容（检索返回的行、该请求专有的上下文、只问一次的问题） | 自动断点会落在这段独有内容之后，因此每次请求都会为永远不会从缓存读回的字节支付写入溢价，这笔费用没有任何收益。典型表现是每次请求都有 `cache_creation_input_tokens`，而 `cache_read_input_tokens` 始终无法覆盖完整的共享前缀。应在共享部分的末尾放置显式标记（见 § 共享前缀与可变后缀）。 |
| 各部分的变化频率不同（工具始终不变，上下文每天变化，对话每轮变化） | 自动缓存只放置 1 个断点。要标记多个变化频率不同的部分之间的边界，需要使用显式标记。 |
| 一个块需要 1 小时的 TTL，另一个块需要 5 分钟的 TTL | 为各个块单独设置 TTL 需要使用显式标记。TTL 较长的条目必须排在较短的条目之前（TTL 为 1 小时的条目必须排在所有 TTL 为 5 分钟的条目之前）。 |
| 单轮对话追加了超过 20 个位置（连续的 tool_use 块和连续的 tool_result 块各自合并计为 1 个位置） | 回溯时可能找不到上一条缓存条目，见 § 20 块回溯窗口。 |
| 模型或平台不支持自动缓存（查阅 `shared/platform-availability.md`） | 这类模型或平台会拒绝带有该顶层字段的请求，因此只能使用显式标记。 |

**智能体循环中稳妥的组合方式：**在静态系统前缀的最后一个块上设置一个显式断点，为成本较高的共享部分提供一个可靠的缓存读取点，无论 `messages` 后续如何变化，该读取点都能保留。同时，在支持自动缓存的情况下，为不断增长的对话尾部启用顶层自动缓存（见 `shared/platform-availability.md`）。如果根据 § 选择 TTL 选用了 1 小时的 TTL，请在显式标记和顶层字段上都设置 `ttl: "1h"`。两者的 TTL 均默认为 5 分钟。如果 TTL 为 1 小时的自动缓存条目排在 TTL 为 5 分钟的标记之后，就会违反上述顺序规则，即 TTL 较长的条目必须排在前面。反过来，TTL 为 1 小时的标记后接 TTL 为 5 分钟的对话尾部是允许的。

---

<a id="verifying-cache-hits"></a>

## 验证缓存命中

响应中的 `usage` 对象会报告缓存活动：

| 字段 | 含义 |
|---|---|
| `cache_creation_input_tokens` | 本次请求写入缓存的 token 数（按约 1.25× 的写入费率计费） |
| `cache_read_input_tokens` | 本次请求从缓存读取的 token 数（按约 0.1× 的费率计费） |
| `input_tokens` | 按全价处理的 token 数（未使用缓存） |

如果多次使用相同前缀发出请求，`cache_read_input_tokens` 始终为零，说明有因素导致缓存静默失效。逐字节比较两次请求中渲染后的提示词，即可找出原因。

**`input_tokens` 只统计未缓存的剩余部分。** 提示词总大小 = `input_tokens + cache_creation_input_tokens + cache_read_input_tokens`。如果智能体已运行数小时，而 `input_tokens` 显示 4K，其余部分都来自缓存。应查看各字段的总和，而非只看单个字段。

各语言的访问方式为 `response.usage.cache_read_input_tokens`（Python/TS/Ruby）、`$message->usage->cacheReadInputTokens`（PHP）、`resp.Usage.CacheReadInputTokens`（Go/C#）、`.usage().cacheReadInputTokens()`（Java）。

**初次设置和此后每次更改后都要验证。** 生产环境中代价最高的缓存故障会悄无声息地发生。请求继续成功，没有错误或其他提示，只有账单变高。这通常是后续变更引入的回归：缓存最初运行正常，之后提示词组装逻辑发生变化（例如在系统提示词中新增动态字段、加入重写历史记录的功能，或让工具列表失去确定性），导致每次请求都无法命中缓存，却可能过了数月才被发现。要确认缓存是否正常工作，唯一可靠的依据是 `usage` 字段。每次修改提示词组装代码后，都应重新检查这些字段。优先采用持续检查，例如在集成测试中断言第二次发送相同请求时会显示 `cache_read_input_tokens > 0`，或监控用量字段。

**循环正常运行时的特征。** 缓存写入只对最后一个缓存命中位置之后的增量计费。因此，在稳定运行的多轮循环中，每次请求都应从缓存读取此前累积的全部内容，并且只写入上一轮新增的内容：

- `cache_read_input_tokens` 对应此前的完整前缀，随对话逐轮增长
- `cache_creation_input_tokens` 大致对应上一轮的助手输出加上新追加的输入，占整个对话的比例很小
- `input_tokens` 仅对应最后一个断点之后的尾部

如果每次请求的 `cache_creation_input_tokens` 都接近整个对话的大小，可能是断点之前的前缀被重写了，也可能是发生了请求体差异比较和缓存诊断都无法定位原因的写入。如果启用了 thinking，而模型会移除前几轮的 thinking 块，缓存就会在服务端失效（见 § 失效层级）。如果单轮追加了超过 20 个位置（连续的并行工具调用合并计为 1 个位置，见 § 20 块回溯窗口），上一条缓存条目就会移出回溯范围。即使请求体逐字节完全相同，每次请求也会把整个对话重新写入缓存（见 § 20 块回溯窗口）。先根据所用模型和单轮追加内容的结构排除这两种无法通过比较发现的情况。缓存读取只能在先前请求写入过断点的位置命中，所以用量字段只能表明前缀匹配*确实*中断了（读取量骤降，通常降为零）。要确定中断的具体位置，请使用下文介绍的请求体差异比较或缓存诊断。

**找出导致缓存失效的原因。** 记录连续几次请求的完整 JSON 请求体，并逐对比较相邻请求。在不断增长的对话中，相邻请求体的末尾因新增一轮对话而出现差异是正常的。必须逐字节相同的是重叠部分，即上一次请求的提示词应原样作为下一次请求的前缀。比较前先移除 `cache_control` 标记。移动中的标记在相邻请求间总会不同，但它不会导致缓存失效（先前标记过的块仍可命中缓存）。重叠部分中剩下的第一处差异就是缓存失效的位置。这种方法能发现代码审查容易遗漏的问题，例如非确定性序列化、库重新排列键或字段的顺序，或某个值在单次请求内保持不变、却在请求之间发生变化。在 Claude API 中，启用缓存诊断（beta 请求头 `cache-diagnosis-2026-04-07`）后，服务端会执行此比较。请在**每次**请求中都发送该请求头，因为系统只为带有此请求头的请求保存指纹，事后只补发一次会收到 `previous_message_not_found`。然后，将上一次响应中的 `id` 作为 `diagnostics.previous_message_id` 传入，响应中的 `diagnostics` 对象会指出两次请求在哪个部分出现差异（模型、系统、工具或消息历史记录）。无需记录请求体。可用性见 `shared/platform-availability.md`。

**未预期的写入：**`usage.cache_creation` 会按 TTL（`ephemeral_5m_input_tokens` / `ephemeral_1h_input_tokens`）细分 `cache_creation_input_tokens`。如果请求已使用缓存，网络搜索等服务端工具会在工具结果之后自动插入一次 TTL 为 5 分钟的缓存写入。写入虽发生在未标记的位置，但这是预期行为，不会导致缓存失效。

---

<a id="invalidation-hierarchy"></a>

## 失效层级

并非每次参数变更都会使所有缓存失效。API 有 3 个缓存层级，变更只会使其所在层级以及更低层级的缓存失效：

| 变更 | 工具缓存 | 系统缓存 | 消息缓存 |
|---|:---:|:---:|:---:|
| 工具定义（添加、移除或重新排序） | 否 | 否 | 否 |
| 切换模型 | 否 | 否 | 否 |
| 切换 `speed`、web-search 或 citations 的开关 | 是 | 否 | 否 |
| 系统提示词内容 | 是 | 否 | 否 |
| `tool_choice`、图像 | 是 | 是 | 否 |
| 更改 `thinking` 或 `effort` | 取决于模型 | 取决于模型 | 否 |
| 消息内容 | 是 | 是 | 否 |

这意味着你可以按请求更改 `tool_choice`，同时保留工具和系统缓存。消息内容的更改也始终不会影响这两级缓存。更改 thinking 或 `effort` 始终会使消息缓存失效。对于在工具和系统内容之前呈现 thinking 配置的模型，这些更改也会使工具和系统缓存失效，因此应为每条路由固定 thinking 和 effort 设置，避免按请求调整。在所有模型上，只有更改工具定义或切换模型才会强制重建全部缓存。

**其中三行对应的更改可以在保留缓存的情况下完成**，分别是工具行、系统提示词行，以及 `effort` 所在的行（适用于 Claude Fable 5.2 / Claude Mythos 5.2 / Claude Fable 5.1 / Claude Mythos 5.1 / Claude Opus 5.5 / Claude Opus 5 / Claude Sonnet 5.5 / Claude Haiku 5.5）。这三种情形都可以将更改从请求顶层移到 `messages[]` 内的一条系统消息中，并将这条消息放在已缓存的前缀之后。对于先注入再删除的提醒，也有保留缓存的办法，即在用户消息的 `tool_result` 块之后追加一个文本块，并始终保留该文本块。**各行的可用条件不同**，每行都有独立的启用条件。

| 导致缓存失效的顶层更改 | 保留缓存的写法 | 支持范围 |
|---|---|---|
| 工具定义（添加或移除） | `tool_addition` / `tool_removal` 块，参见 `shared/tool-use-concepts.md` 的「在对话中途更改工具」一节 | Claude Opus 5、Claude Opus 5.5、Claude Opus 4.8、Claude Fable 5、Claude Fable 5.1、Claude Fable 5.2、Claude Mythos 5、Claude Mythos 5.1、Claude Mythos 5.2、Claude Sonnet 5.5、Claude Haiku 5.5（Claude Sonnet 5 除外），需要通过 `mid-conversation-tool-changes-2026-07-01` 或 `inline-tools-2026-09-15` 启用 |
| 系统提示词内容 | 一条 `{"role": "system", "content": "..."}` 消息，参见上文「在对话中途发送系统消息」一节 | Claude Opus 5、Claude Opus 5.5、Claude Opus 4.8、Claude Fable 5、Claude Fable 5.1、Claude Fable 5.2、Claude Mythos 5、Claude Mythos 5.1、Claude Mythos 5.2、Claude Sonnet 5.5、Claude Haiku 5.5，无需 beta 请求头 |
| 每轮提醒（先注入，再在下一次请求中删除） | 使用一条仅在当前轮次生效的 `clear_at: "next_user_message"` 系统消息，并将其保留在对话记录中。参见上文「在对话中途发送系统消息」一节（未启用 beta 时，在 `tool_result` 块之后追加一个文本块，并保留此前追加的文本块） | 支持在对话中途发送系统消息的同一组模型，需要通过 `mid-conversation-system-clear-at-2026-08-21` 启用 |
| 更改 `effort` | 一条 `{"role": "system", "content": [], "output_config": {"effort": ...}}` 消息，参见 `shared/model-migration.md` ->「从 Claude Fable 5 迁移到 Claude Fable 5.1」 | Claude Fable 5.2、Claude Mythos 5.2、Claude Fable 5.1、Claude Mythos 5.1、Claude Opus 5.5、Claude Opus 5、Claude Sonnet 5.5 和 Claude Haiku 5.5（仅在启用 thinking 时），需要通过 `mid-conversation-output-config-2026-07-01` 启用 |
| 被丢弃的 thinking 块（API 在该次请求中丢弃的任何块，例如将某个块重新传给无法读取它的模型时被丢弃的块，或历史记录编辑检查中的 `drop_block`。更早发布的模型均无法读取 Claude Fable 5.2 或 Claude Mythos 5.2 的 thinking 块，其他模型的 thinking 块可由哪些模型读取，请参见 `shared/model-migration.md`） | 无。API 会在该次请求中丢弃该块，消息缓存从该块所在位置起发生变化，工具和系统缓存仍然有效。将接收模型能够读取的块原样传回，即可保留缓存 | - |

缓存按模型隔离，因此切换模型时无法保留缓存。让主循环始终使用同一个模型，并为成本较低的子任务启动子智能体（参见 `agent-design.md` 的「智能体缓存」一节）。

**thinking 块与消息缓存（因模型而异）。** Claude Fable 5、Claude Fable 5.1、Claude Fable 5.2、Claude Mythos 5、Claude Mythos 5.1、Claude Mythos 5.2、Mythos Preview、Opus 4.5 及更新版本（包括 Claude Opus 5.5）、Sonnet 4.6 及更新版本以及 Claude Haiku 5.5 默认保留前几轮的 thinking 块。因此，在启用 thinking 时传入一条普通用户消息（不含工具结果），消息缓存仍然有效。对于更早的 Opus 和 Sonnet 模型，以及截至 Haiku 4.5 的 Haiku 模型，同一请求会从上下文中移除先前缓存的 thinking 块，第一处被移除的块之后的所有消息都会失去缓存。在智能体循环中，这表现为工具调用之后接着收到普通用户消息的轮次里，`cache_creation_input_tokens` 会出现峰值。（在两次请求之间切换 thinking 开关是另一种会使所有模型的消息缓存失效的操作，参见上方的失效层级表。更改 `output_config.effort` 与更改 thinking 参数的效果相同。显式设置模型的默认 effort 等同于省略该设置，因此固定使用默认值不会带来额外成本。）

---

<a id="20-block-lookback-window"></a>

## 20 块回溯窗口

每个断点向前回溯**最多 20 个位置**，以查找已有的缓存条目。在 Claude API 中，一串连续的 `tool_use` 块算作一个位置，一串连续的 `tool_result` 块也算作一个位置。因此，即使某一轮包含许多*并行*工具调用，也不会将上次请求的缓存条目挤出回溯窗口。如果某一轮新增的其他内容超过 20 个位置（例如很长的串行工具调用循环，或大量文本块和图像块），仍可能将该条目挤出窗口。这样，下一次请求的断点就找不到上次的缓存，从而在没有提示的情况下发生缓存未命中。

对于较长的轮次，每隔约 15 个位置设置一个中间断点，或者将标记放在距离上一轮最后一个已缓存块不超过 20 个位置的块上。

---

<a id="concurrent-request-timing"></a>

## 并发请求的时序

只有在首个响应**开始流式传输**后，缓存条目才可读取。如果 N 个具有相同前缀的请求并行发出，每个请求都按全价计费，因为它们都无法读取其他请求仍在写入的缓存条目。

采用扇出模式时，先发送 1 个请求，等到收到流式响应的第一个 token 后立即发出剩余的 N-1 个请求，无需等待完整响应。后续请求会读取第一个请求刚写入的缓存。

同样的成本计算也适用于多智能体设计。N 个并行工作进程基于相同的上下文各自组装略有不同的提示词，会写入 N 个独立的缓存条目，彼此无法读取对方写入的条目。当输入成本占主导时，可以减少并行工作进程的数量并让它们共享逐字节一致的前缀，或者让一个工作进程依次执行 N 次处理，从而将这些写入转化为读取。

<a id="pre-warming-the-cache"></a>

## 预热缓存

为消除*首个*实际请求因缓存未命中而产生的延迟，可在启动时发送一个 **`max_tokens: 0`** 请求（也可定期发送）。API 执行预填充，在你设置的 `cache_control` 断点处写入缓存，然后立即返回 `content: []`、`stop_reason: "max_tokens"` 和一个已填充的 `usage` 块（计费的输出 token 数为 0，`cache_creation_input_tokens` 按正常缓存写入费率计费）。

**何时预热**。预热是用*现在*的一次缓存写入费用换取*下一次*实际请求更短的 TTFT。同时满足三个条件时，预热才值得采用。(a) 用户能感知首次请求的延迟（如聊天、语音或交互式场景，后台任务除外）。(b) 共享前缀足够长，冷缓存写入会带来明显延迟。(c) 有机会在流量到达*之前*发出预热请求，例如应用启动时、工作进程启动时、部署后或预定时间窗口开始时。

| 可跳过预热的情形 | 原因 |
|---|---|
| 流量持续不断（相邻请求的间隔 <= TTL） | 首个实际请求会预热缓存，之后每个请求都会命中。单独发送预热请求只会增加一次写入 |
| 前缀较短或低于可缓存的最小长度 | 冷缓存写入造成的延迟可忽略 |
| 前缀随请求或用户而变化 | 没有可供预热的共享前缀 |
| 要提前预热许多未必会用到的不同前缀 | 每个前缀都要支付约 1.25× 的写入费用，成本可能超过缩短延迟带来的收益 |

**定期重新预热：**仅当请求间隔超过 TTL 时才需要。如果真实请求的到达间隔短于 5 分钟，这些请求本身就能让缓存保持预热状态，无需安排定期重新预热。如果流量集中到达且空闲间隔较长，可以按略短于 TTL 的间隔重新预热，也可以切换到 `ttl: "1h"`，降低重新预热的频率。

```python
client.messages.create(
    model="claude-opus-5-5",
    max_tokens=0,
    # 示例值。发送与真实请求相同的 thinking 和 effort 设置（见下文）。
    thinking={"type": "adaptive"},
    output_config={"effort": "high"},
    system=[{
        "type": "text",
        "text": SYSTEM_PROMPT,
        "cache_control": {"type": "ephemeral"},
    }],
    messages=[{"role": "user", "content": "warmup"}],
)
```

**断点位置：**将 `cache_control` 放在**与真实请求共用的最后一个块**上（系统提示词或工具定义）。**不要**将它放在占位用户消息上，也**不要**通过顶层自动缓存来设置它，因为这样会根据占位消息生成缓存键。占位消息可以是任何至少包含一个非空白字符的字符串。模型会在预填充阶段读取这条消息，但不会回复。

**使用与真实请求相同的 thinking 和 effort 设置。**这两项设置都会被渲染到提示词中（见 § 失效层级），因此使用不同设置的预热请求可能会写入一个真实请求始终无法命中的缓存条目。如果真实请求使用 adaptive thinking，请在预热请求中发送相同的 `thinking` 和 `effort` 值。如果真实请求使用 extended thinking（`thinking.type: "enabled"`，仅 Claude 4.6 及更早的模型以及 Claude Mythos Preview 接受此设置），预热请求便无法使用相同的设置，因为 `max_tokens: 0` 会拒绝该设置（见下文「会被拒绝的组合」）。预热对这类请求是否仍然有效，取决于模型将 thinking 配置渲染到提示词的哪个位置。文档没有逐一说明各模型的渲染位置，因此请在首个真实请求中检查 `cache_read_input_tokens`。

**会被拒绝的组合：**`max_tokens: 0` 会导致 `invalid_request_error`，条件是将其与 `stream: true`、`thinking.type: "enabled"`、`output_config.format` 或取值为 `{"type":"tool"}` 或 `{"type":"any"}` 的 `tool_choice` 搭配使用，或者在 Message Batches 请求中使用。

**TTL 仍然适用**。使用默认缓存时，至少每 5 分钟重新预热一次，也可以使用 1 小时的 TTL。这种方式取代了旧的 `max_tokens: 1` 变通方案（无需丢弃仅含一个 token 的回复，不收取输出 token 费用，预热意图明确）。

<!-- 本文件基于 Anthropic Skills 进行简体中文本地化。 -->
