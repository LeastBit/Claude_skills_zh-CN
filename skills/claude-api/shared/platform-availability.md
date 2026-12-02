<a id="platform-availability"></a>

# 平台可用性

下表列出了各功能在哪些提供商的平台上可用。**本技能以此表为唯一权威依据**，其他章节介绍各项功能时会引用此表。为第三方平台（Bedrock、Vertex、Foundry）或 Claude Platform on AWS 编写代码前，请先查阅此表。如果目标平台不支持某项功能，请改用第一方 Claude API 提供的接口或采用其他方案。

各列含义如下。**1P** = 第一方 Claude API，**P-AWS** = Claude Platform on AWS（由 Anthropic 运营，功能同日同步），**Bedrock** = Amazon Bedrock，**Vertex** = Google Cloud Vertex AI，**Foundry** = Microsoft Foundry。是 = GA，beta = beta，不支持 = 不支持，未确认 = 撰写时尚未核实是否支持。

**Amazon Bedrock 上的 Claude Fable 5.2 和 Claude Mythos 5.2：** Bedrock 仅通过 `bedrock-runtime` 提供这两个模型，因此仅凭 Bedrock 列无法确定它们支持哪些功能。该端点的页面（`shared/live-sources.md`）列出了不支持的功能，自动缓存的支持情况则以下表为准。对于 Bedrock 上的这两个模型，文档均未列出以下功能，请勿依赖它们：按需压缩、后台压缩或保留尾部内容的压缩、tool runner 的压缩辅助功能、回退额度、对话中途更换工具，以及将 browser use 或 computer use 连接到你自己的浏览器或桌面的 SDK 类。Token 计数也尚未确认。

**Claude Models on Google Cloud (Anthropic managed)** 的可用性请参阅表格后的章节，表中没有对应列。文档将 Vertex AI 上的 Claude 称为“Claude Models on Google Cloud (Google managed)”。

| 功能 | 1P | P-AWS | Bedrock | Vertex | Foundry | 备注 |
|---|---|---|---|---|---|---|
| Messages、流式传输、工具调用 | 是 | 是 | 是 | 是 | 是 | 核心 API |
| PDF 输入 | 是 | 是 | 是 | 是 | 是 | |
| 结构化输出 / 严格工具调用 | 是 | 是 | 是 | 是 | 是 | CMEK 组织中的 Claude Fable 或 Claude Mythos 模型不支持（`shared/tool-use-concepts.md`） |
| 自适应思考 / effort | 是 | 是 | 是 | 是 | 是 | |
| 扩展思考 | 是 | 是 | 是 | 是 | 是 | |
| 提示词缓存（5m、1h） | 是 | 是 | 是 | 是 | 是 | |
| 自动提示词缓存 | 是 | 是 | 是 | 是 | 是 | 在 Bedrock 的 `bedrock-runtime` 端点使用顶层 `cache_control` 会返回 400，请在该端点使用显式缓存断点 |
| Token 计数 | 是 | 是 | 是 | 是 | 是 | |
| 引用 | 是 | 是 | 是 | 是 | 是 | |
| 搜索结果内容块 | 是 | 是 | 是 | 是 | 是 | |
| 细粒度工具流式传输 | 是 | 是 | 是 | 是 | 是 | Bedrock 文档为所有模型列出了 `eager_input_streaming`，但较早的部署（Opus 4.5/4.6、Sonnet 4.0/4.5、Haiku 4.5）曾在使用该字段时返回 400 |
| 压缩 | beta | beta | beta | beta | beta | |
| 上下文编辑 | beta | beta | beta | beta | beta | |
| 消息线程 | beta | beta | 不支持 | 不支持 | beta | beta 版 `message-threads-2026-08-12`。只有 Claude API 的文档说明了如何结合线程使用服务端 `fallbacks` |
| 上下文窗口（1M） | 是 | 是 | 是 | 是 | 是 | |
| `inference_geo`（数据驻留） | 是 | 是 | 不支持 | 不支持 | 不支持 | |
| **服务端工具** | | | | | | |
| &nbsp;&nbsp;Web search | 是 | 是 | 不支持 | 是 | 是 | Vertex 仅支持基础版 `web_search_20250305`，不支持 `_20260209` 动态筛选。Foundry Hosted on Azure 仅支持基础版 `web_search_20250305` |
| &nbsp;&nbsp;Web fetch | 是 | 是 | 不支持 | 不支持 | 是 | Foundry Hosted on Azure 仅支持基础版 `web_fetch_20250910` |
| &nbsp;&nbsp;Code execution | 是 | 是 | 不支持 | 不支持 | 是 | Foundry 仅在 Hosted on Anthropic 部署中支持，Hosted on Azure 会返回 400 |
| &nbsp;&nbsp;Tool search | 是 | 是 | 是 | 是 | 是 | Bedrock 仅通过 InvokeModel API 支持，Converse 不支持 |
| &nbsp;&nbsp;Advisor tool | beta | beta | 不支持 | 不支持 | 不支持 | |
| **客户端实现的工具** | | | | | | |
| &nbsp;&nbsp;Bash、text editor、memory | 是 | 是 | 是 | 是 | 是 | |
| &nbsp;&nbsp;Computer use | beta | beta | beta | beta | beta | `computer_20251124` 及更早版本在五个平台上均为 beta。Claude Opus 5.5 在 Claude API 和 Google Cloud 上仅接受 `computer_toolset_20260801`（GA，无需 beta 请求头），在 Amazon Bedrock 上仍接受 `computer_20251124`（`shared/model-migration.md` -> 迁移到 Claude Opus 5.5，第 4 项破坏性变更）。Claude Sonnet 5.5 在 Claude API 和 Google Cloud 上仅接受该工具集，在 Amazon Bedrock 上仍接受 `computer_20251124`，并在所有平台上拒绝 `computer_20250124`（`shared/model-migration.md` -> 迁移到 Claude Sonnet 5.5，第 4 项破坏性变更）。Claude Fable 5.2 和 Claude Mythos 5.2 在 Amazon Bedrock 之外的所有平台上均拒绝 `computer_20251124`，在所有平台上均拒绝 `computer_20250124`，并在所有提供 computer use 的平台上接受该工具集 |
| **智能体功能 / 编排** | | | | | | |
| &nbsp;&nbsp;Agent Skills（Messages API） | 是 | 是 | 不支持 | 不支持 | 是 | Foundry 仅在 Hosted on Anthropic 部署中支持，Hosted on Azure 会返回 400 |
| &nbsp;&nbsp;程序化工具调用 | 是 | 是 | 不支持 | 不支持 | 是 | Foundry 仅在 Hosted on Anthropic 部署中支持，Hosted on Azure 会返回 400 |
| &nbsp;&nbsp;MCP connector | beta | beta | 不支持 | 不支持 | beta | |
| &nbsp;&nbsp;Managed Agents | beta | beta | beta | 不支持 | 不支持 | Bedrock 上的 Managed Agents 由 AWS 在 Claude in Amazon Bedrock 页面列出的区域运营，AWS 文档说明了 API 的差异。其他 Managed Agents 条目不适用于 Bedrock。Foundry 不支持（根据文档推断，Foundry 文档未说明是否支持） |
| &nbsp;&nbsp;自托管沙箱 | beta | beta | 不支持 | 不支持 | 不支持 | 在 P-AWS 上，worker 使用 IAM/SigV4 或 AWS Console API 密钥 + `AnthropicSelfHostedEnvironmentAccess` 进行身份验证（Console 环境密钥在此处不可用）。自托管环境中的会话无法挂载 memory store。`GET /v1/environments/{id}/work` 的列表端点不受支持，其他 work 端点可用 |
| OpenTelemetry 追踪 - SDK span | beta | beta | beta | beta | beta | 由 SDK 在应用程序中发出（`shared/opentelemetry.md`） |
| OpenTelemetry 追踪 - API span（目标位置） | beta | beta | 不支持 | 不支持 | 不支持 | 通过 Admin API 或 Console 添加目标位置。在 P-AWS 上，可通过 Amazon 的网关使用 SigV4 和 IAM 添加，也可通过 Console 添加。适用于 Messages API 和 Managed Agents（`shared/opentelemetry.md`） |
| **API 端点** | | | | | | |
| &nbsp;&nbsp;Message Batches | 是 | 是 | 不支持 | 不支持 | 不支持 | |
| &nbsp;&nbsp;Files API | 是 | 是 | 不支持 | 不支持 | 是 | Foundry 仅在 Hosted on Anthropic 部署中支持，Hosted on Azure 会返回 400 |
| &nbsp;&nbsp;Models API | 是 | 是 | 不支持 | 不支持 | 不支持 | |
| **其他** | | | | | | |
| &nbsp;&nbsp;对话中途插入系统消息 | 是 | 是 | 是 | 是 | 不支持 | Claude Opus 5、Claude Opus 5.5、Claude Opus 4.8、Claude Fable 5、Claude Fable 5.1、Claude Fable 5.2、Claude Mythos 5、Claude Mythos 5.1、Claude Mythos 5.2、Claude Sonnet 5.5 和 Claude Haiku 5.5 支持此功能。Claude Sonnet 5 不支持。Bedrock 的 InvokeModel API 支持此功能的模型较少，采用 ARN 版本标识的模型和较早的 Mythos 模型均不支持 |
| &nbsp;&nbsp;在对话中途更改工具 | beta | beta | beta | beta | 否 | 支持的模型与对话中途的系统消息相同。按引用传递时使用 beta `mid-conversation-tool-changes-2026-07-01`。在 Claude API、Claude Platform on AWS 和 Claude Models on Google Cloud（由 Anthropic 管理）上，按值或按引用传递时使用 beta `inline-tools-2026-09-15`。根据文档，Bedrock 的 InvokeModel API 不支持此功能 |
| &nbsp;&nbsp;作用域限定为单轮的系统消息（`clear_at`） | beta | beta | beta | beta | 否 | 支持的模型与对话中途的系统消息相同。使用 beta `mid-conversation-system-clear-at-2026-08-21`（在 Bedrock 和 Vertex 上，将该值作为 beta 参数传递） |
| &nbsp;&nbsp;按消息设置 `effort`（系统消息 `output_config`） | beta | beta | beta | beta | beta | Claude Fable 5.2、Claude Mythos 5.2、Claude Fable 5.1、Claude Mythos 5.1、Claude Opus 5、Claude Opus 5.5、Claude Sonnet 5.5 和 Claude Haiku 5.5（仅在启用 thinking 时可用，否则前一种情况返回带有 `between_tools` 的 400 错误，后一种情况返回带有 `disabled` 的 400 错误）。使用 beta `mid-conversation-output-config-2026-07-01`。在 Claude API 和 Google Cloud 上，任何发送该请求头的组织均可使用（Claude Fable 5.2 和 Claude Mythos 5.2 仅限提供这些模型的平台）。Claude Platform on AWS 不支持 Mythos 模型。Claude in Amazon Bedrock 支持 Claude Fable 5.1、Claude Mythos 5.1 和 Claude Opus 5.5。通过 Bedrock InvokeModel API，可使用 Claude Fable 5.2、Claude Mythos 5.2、Claude Fable 5.1 和 Claude Opus 5.5，并在请求正文的 `anthropic_beta` 数组中传入该值。Foundry 支持上述所有模型，其中 Fable 和 Mythos 模型仅限 Hosted on Anthropic 部署 |
| &nbsp;&nbsp;`thinking.display: "updates"` | beta | beta | beta | beta | beta | Claude Fable 5.2、Claude Mythos 5.2、Claude Fable 5.1、Claude Mythos 5.1、Claude Fable 5、Claude Opus 5.5、Claude Sonnet 5.5（启用 adaptive thinking）。使用 beta `thinking-display-updates-2026-08-18`（按各平台的要求传递 beta 值）。如果未传递该值，`"updates"` 会被视为未知的 `display` 值而遭拒绝 |
| &nbsp;&nbsp;Thinking 块绑定控制 | beta | beta | beta | beta | 未确认 | `thinking.block_binding` + `input_transformations`。使用 beta `thinking-binding-controls-2026-08-01`（Claude API、Claude Platform on AWS、Bedrock 和 Vertex 使用相同的 beta 名称。Bedrock 上，Claude in Amazon Bedrock 使用 `anthropic-beta` 请求头，InvokeModel 使用请求正文中的 `anthropic_beta` 字段。Vertex 使用 `anthropic-beta` HTTP 请求头）。Foundry 尚未确认。如果请求头被拒绝，移除该请求头后重试。编辑历史记录时，系统按 `shared/model-migration.md` → 从 Claude Fable 5 迁移到 Claude Fable 5.1 中的规则强制执行限制（在 Claude Fable 5.2 和 Claude Mythos 5.2 上，该规则对所有账户强制执行） |
| &nbsp;&nbsp;服务端 `fallbacks` | beta | beta | 否 | 否 | 否 | `"default"` 使用 beta `server-side-fallback-2026-07-01`。数组形式可使用同一个 beta，也可使用 beta `server-side-fallback-2026-06-01` |
| &nbsp;&nbsp;快速模式 | 是 | 否 | 否 | 未确认 | 是 | Claude Opus 5.5 的价格为 $8 / $40，无需 beta 标志。在 Foundry 上，仅通过 Azure 托管，且需作为单独的 `claude-opus-5-5-fast` 部署。Claude Opus 5 在第一方 API 上以研究预览版提供，需在 Messages API 请求中使用 beta `fast-mode-2026-02-01`，价格为 $10 / $50。Claude Fable 5.2 和 Claude Mythos 5.2 参见 SKILL.md → Fast Mode。在 Vertex 和 Foundry 上，只有 `shared/live-sources.md` 中的 Fast Mode 页面明确列出相应模型时，才可使用快速模式，因此 Vertex 一栏标为未确认。在 Vertex 上添加或移除 `speed` 之前，请先查阅该页面。Vertex 上的 Opus 模型不支持快速模式 |
| &nbsp;&nbsp;缓存诊断 | beta | 否 | 否 | 否 | 否 | 仅第一方 API 支持 |
| &nbsp;&nbsp;任务预算 | beta | beta | 否 | beta | beta | 使用 beta 请求头 `task-budgets-2026-03-13` |

<a id="claude-models-on-google-cloud-anthropic-managed"></a>

## Claude Models on Google Cloud（由 Anthropic 管理）

此平台由 Anthropic 运营。**Vertex** 列以及备注中所有的“Google Cloud”均专指 Google 的 Vertex AI。除下列功能外，此平台的可用性以 **1P** 列为准。客户端配置参见 `shared/google-cloud-anthropic-managed.md`。

如需依赖标为未确认的功能，请先查阅该功能在 `shared/live-sources.md` 中的页面。如果其中没有该功能的页面，或页面未提及此平台，请告知用户该功能尚未确认，并先测试再依赖它。

| 功能 | 此平台的支持状态 |
|---|---|
| OpenTelemetry 追踪中的 API span（目标位置） | 否 |
| 快速模式 | Claude Opus 5.5 支持。在普通 Messages 请求中设置 `speed: "fast"`，无需使用 `fast-mode-2026-02-01` beta 标志。此平台上的 Managed Agents 仅支持在 Claude Opus 5.5 上使用快速模式。Claude Opus 5 的快速模式仅在 Claude API（Messages 和 Managed Agents）上提供。对于 Claude Fable 5.2 和 Claude Mythos 5.2，请先查阅 `shared/live-sources.md` 中的 Fast Mode 页面，再添加或移除 `speed`。其他模型的支持情况尚未确认。在此平台上，对 Claude Opus 4.6 使用 `speed: "fast"` 会返回 400 错误 |
| 缓存诊断 | 未确认 |
| 任务预算 | 未确认，文档未提及此平台 |
| Thinking 块绑定控制 | 未确认 |
| 按消息设置 `effort`（系统消息 `output_config`） | Claude Fable 5.2、Claude Mythos 5.2、Claude Fable 5.1、Claude Mythos 5.1、Claude Opus 5.5、Claude Opus 5、Claude Sonnet 5.5 和 Claude Haiku 5.5 以 beta 版提供 |
| Managed Agents webhooks | 未确认 |
| MCP 隧道 | 否 |
| Computer use | beta。接受哪些工具版本尚未确认。已确认的是，Claude Fable 5.2 和 Claude Mythos 5.2 在此平台上会拒绝 `computer_20251124`，这与 Amazon Bedrock 以外的所有平台一致 |
| 自托管沙箱 | beta。由于此平台不支持 `ant beta:worker` 和 SDK 的 worker 辅助工具，请基于 Environments Work 端点自行编写 worker。该 worker 使用 Google Cloud 凭据进行身份验证，无需使用环境密钥，其会话无法使用记忆存储 |
| 服务端 `fallbacks` | beta，包括 Claude Sonnet 5.5 上的 `"default"` 形式。如果 API 拒绝该字段，请移除该字段并使用 SDK 的 `BetaRefusalFallbackMiddleware`（`shared/model-migration.md`） |
| 细粒度工具流式传输 | 是。如果 `eager_input_streaming` 返回 400 错误，请保持关闭 |
| `inference_geo`（数据驻留） | 是，默认为 `"global"`。如需将推理限定在美国，请在每个请求中设置 `"us"`（价格为 1.1 倍）。工作区的地理区域设置为只读 |
| 用户资料 | 是。`/v1/user_profiles` 使用不含工作区的基础 URL。旧版 SDK 会将这些调用发送到工作区 URL（Ruby 会抛出 `NotImplementedError`），请升级到最新版本的 SDK |

<!-- 本文件基于 Anthropic Skills 进行简体中文本地化。 -->
