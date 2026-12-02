<a id="live-documentation-sources"></a>

# 实时文档来源

本文件列出 platform.claude.com 上当前文档以及各 SDK 仓库的 URL，并说明每个来源应查找的内容。

<a id="how-to-fetch"></a>

## 如何获取

- 推荐方式是使用 Claude Platform 文档 MCP 服务器。如果其工具 `search_docs` 和 `get_doc` 在本会话中可用，请使用它们；它还有 `get_navigation` 和 `get_api_endpoint`。只有当工具的服务器名称包含 `claude-platform` 时，该工具才属于此服务器；在 Claude Code 中，完整名称以 `mcp__` 和该服务器名称开头，例如 `mcp__claude-platform-docs__search_docs`。其他任何服务器的 `search_docs` 工具都不属于此服务器。
- 如果文档 MCP 服务器的工具不可用，或对其中某个工具的调用失败，请使用网页抓取工具或 `curl`（以 `.md` 结尾的文档 URL 会返回 Markdown）。请尝试抓取，不要假设它被屏蔽。

<a id="claude-api-documentation-urls"></a>

## Claude API 文档 URL

<a id="models--pricing"></a>

### 模型与定价

| 主题 | URL | 应查找的内容 |
| --- | --- | --- |
| 模型概览 | `https://platform.claude.com/docs/en/about-claude/models/overview.md` | “提取所有 Claude 模型的当前模型 ID、上下文窗口、定价和相对延迟” |
| 迁移指南 | `https://platform.claude.com/docs/en/about-claude/models/migration-guide.md` | “列出各模型的迁移指南，以便接下来获取目标模型对应的指南” |
| Claude Fable 5.2 的新增内容 | `https://platform.claude.com/docs/en/models/fable-5-2/whats-new-fable-5-2.md` | “提取 Claude Fable 5.2 和 Claude Mythos 5.2 的能力、API 变更和可用性” |
| 为 Claude Fable 5.2 编写提示词 | `https://platform.claude.com/docs/en/build-with-claude/prompt-engineering/prompting-claude-fable-5-2.md` | “提取 Claude Fable 5.2 和 Claude Mythos 5.2 的提示词文本，以及关于 effort、提前停止、审批、代码所有权、进度更新、子代理、逐步建立起的谨慎、为早期模型编写的指令和 harness、报告与拒答，以及应用这些建议的顺序的建议” |
| Claude Fable 5 简介 | `https://platform.claude.com/docs/en/about-claude/models/introducing-claude-fable-5.md` | “提取 Claude Fable 5 和 Claude Mythos 5 的能力、API 变更和可用性阶段” |
| 定价 | `https://platform.claude.com/docs/en/about-claude/pricing.md` | “提取当前每百万 token 的输入和输出价格” |
| 成本优化 | `https://platform.claude.com/docs/en/about-claude/models/optimizing-for-cost-and-intelligence.md` | “提取经过实测的成本优化手段、缓存和批处理节省、effort 与模型每任务成本的对比、预算控制、多模型使用指导，以及如何告知模型时间很重要并向其展示已用时间” |
| 降低延迟 | `https://platform.claude.com/docs/en/test-and-evaluate/strengthen-guardrails/reduce-latency.md` | “提取页面列出的所有降低延迟的方法，以及页面所述测量延迟的方式” |
| 发布说明 | `https://platform.claude.com/docs/en/release-notes/overview.md` | “提取近期新增或更改模型、功能、参数或默认值的条目，并附日期” |
| 功能概览 | `https://platform.claude.com/docs/en/build-with-claude/overview.md` | “提取功能列表，以及每项功能的用途和可用位置” |

<a id="core-features"></a>

### 核心功能

| 主题 | URL | 应查找的内容 |
| --- | --- | --- |
| 扩展思考 | `https://platform.claude.com/docs/en/build-with-claude/extended-thinking.md` | “提取扩展思考参数、budget_tokens 要求和用法示例” |
| 自适应思考 | `https://platform.claude.com/docs/en/build-with-claude/adaptive-thinking.md` | “提取自适应思考的设置、effort 级别和 Claude Opus 5.5 用法示例” |
| 思考 | `https://platform.claude.com/docs/en/build-with-claude/thinking.md` | “提取各模型的思考配置、哪些模型可在不进行思考的情况下运行以及如何通过 Models API 检查这一点、各显示选项及其 beta 请求头和流式行为、哪些模型会写入进度更新，以及思考与 effort 的关系” |
| effort 参数 | `https://platform.claude.com/docs/en/build-with-claude/effort.md` | “提取 effort 级别、成本与质量权衡、与思考的交互，以及对话中途更改 effort 的两种方式” |
| 按消息设置 effort | `https://platform.claude.com/docs/en/build-with-claude/effort-per-message.md` | “提取按消息设置 effort 的请求结构（系统消息和 beta 请求头）、该消息必须放置的位置、更改何时生效及持续多久、其错误和限制，以及支持它的平台和模型” |
| 工具使用 | `https://platform.claude.com/docs/en/agents-and-tools/tool-use/overview.md` | “提取工具定义 schema、tool_choice 选项和处理工具结果” |
| 流式 | `https://platform.claude.com/docs/en/build-with-claude/streaming.md` | “提取流式事件类型、SDK 示例和最佳实践” |
| 提示词缓存 | `https://platform.claude.com/docs/en/build-with-claude/prompt-caching.md` | “提取 cache_control 用法、缓存时长、预热及其会拒绝的内容、会使缓存失效的因素、并发请求的时序、定价收益，以及实现示例” |
| 缓存诊断 | `https://platform.claude.com/docs/en/build-with-claude/cache-diagnostics.md` | “提取如何查明请求未命中提示词缓存的原因，以及所需的任何 beta 请求头” |
| 保留式思考 | `https://platform.claude.com/docs/en/build-with-claude/preserved-thinking/prefix-checks.md` | “提取会检查对先前轮次的哪些编辑、在哪些模型上检查、检查失败后各模型分别会怎样，以及如何处理这两种结果” |
| 快速模式 | `https://platform.claude.com/docs/en/build-with-claude/fast-mode.md` | “提取支持的模型以及哪些模型需要 beta 请求头、平台可用性、访问权限、定价及其适用于哪些 token、不能与哪些功能组合、限流、快速模式加速的内容（每秒输出 token 数还是首 token 时间）、与缓存的交互，以及回退模式” |
| 任务预算 | `https://platform.claude.com/docs/en/build-with-claude/task-budgets.md` | “提取任务预算统计的内容、模型如何查看并据此控制节奏、支持的模型和 beta 请求头，以及预算耗尽时会发生什么” |
| 对话中途的系统消息 | `https://platform.claude.com/docs/en/build-with-claude/mid-conversation-system-messages.md` | “提取如何在对话中途追加系统消息、哪些模型接受它、按轮次生效的消息及其 beta 请求头，以及对提示词缓存的影响” |

<a id="media--files"></a>

### 媒体与文件

| 主题 | URL | 应查找的内容 |
| --- | --- | --- |
| 视觉 | `https://platform.claude.com/docs/en/build-with-claude/vision.md` | “提取支持的图像格式、大小限制、分辨率和 token 成本，以及代码示例” |
| PDF 支持 | `https://platform.claude.com/docs/en/build-with-claude/pdf-support.md` | “提取 PDF 处理能力、限制和示例” |

<a id="api-operations"></a>

### API 操作

| 主题 | URL | 应查找的内容 |
| --- | --- | --- |
| 创建消息 | `https://platform.claude.com/docs/en/api/messages/create.md` | “提取响应字段、usage 对象（包括缓存和思考 token 计数）、停止原因，以及流式事件类型” |
| 批处理 | `https://platform.claude.com/docs/en/build-with-claude/batch-processing.md` | “提取批处理 API 端点、请求格式和轮询获取结果” |
| Files API | `https://platform.claude.com/docs/en/build-with-claude/files.md` | “提取文件上传、下载、在消息中引用文件、支持的文件类型，以及从 files-api-2025-04-14 迁移的步骤” |
| token 计数 | `https://platform.claude.com/docs/en/build-with-claude/token-counting.md` | “提取 token 计数 API 的用法和示例” |
| 限流 | `https://platform.claude.com/docs/en/api/rate-limits.md` | “提取当前按层级和模型划分的限流” |
| 用量与成本分析 API | `https://platform.claude.com/docs/en/manage-claude/usage-cost-analytics-api.md` | “提取用量和成本端点、beta 请求头、每种组织类型和平台对应的凭证、维度和筛选条件、日期范围和时间桶限制、数据新鲜度，以及从旧版报告迁移的对照表” |
| API 版本 | `https://platform.claude.com/docs/en/api/versioning.md` | “提取每个版本的迁移指南 URL” |
| 错误 | `https://platform.claude.com/docs/en/api/errors.md` | “提取 HTTP 错误代码、含义和重试指导” |
| Amazon Bedrock | `https://platform.claude.com/docs/en/build-with-claude/claude-in-amazon-bedrock.md` | “提取各语言的 AnthropicBedrockMantle 客户端、以 `anthropic.` 为前缀的模型 ID、认证路径、功能可用性和区域” |
| Amazon Bedrock (`bedrock-runtime`) | `https://platform.claude.com/docs/en/build-with-claude/claude-on-amazon-bedrock-legacy.md` | "提取各语言的 AnthropicBedrock 客户端、模型 ID、全球端点与区域端点，以及不支持的功能" |
| Claude Platform on AWS | `https://platform.claude.com/docs/en/build-with-claude/claude-platform-on-aws.md` | "提取各语言的 AnthropicAWS 客户端、SigV4 认证、凭证优先级、短期 API 密钥、workspace_id 和区域要求" |
| Claude Platform on AWS - IAM actions | `https://platform.claude.com/docs/en/api/claude-platform-on-aws-iam-actions.md` | "提取每项 API 能力所需的 IAM 操作名称、资源 ARN 和策略示例" |
| Claude Models on Google Cloud (Anthropic managed) | `https://platform.claude.com/docs/en/build-with-claude/claude-models-on-google-cloud/anthropic-managed.md` | "提取各语言的 AnthropicGoogleCloud 客户端、凭证、设置和不支持的功能" |

<a id="opentelemetry"></a>

### OpenTelemetry

| 主题 | URL | 关注内容 |
| --- | --- | --- |
| OpenTelemetry 概览 | `https://platform.claude.com/docs/en/manage-claude/opentelemetry.md` | "提取 SDK 与 API 的追踪覆盖范围、内容模式与限制、示例追踪，以及 token 计数规则" |
| SDK 追踪 | `https://platform.claude.com/docs/en/manage-claude/opentelemetry/sdk.md` | "提取适用于我所在语言的安装命令、tracer provider 设置、SDK 选项和环境变量" |
| API 追踪 | `https://platform.claude.com/docs/en/manage-claude/opentelemetry/api.md` | "提取如何通过 Admin API 或 Console 添加目的地、工作区选择、traceparent 传播、投递规则、限制和投递错误" |
| 遥测目的地 API 参考 | `https://platform.claude.com/docs/en/api/beta/organization/telemetry_destinations.md` | "提取遥测目的地及其所属工作区的 create、list、update、delete 和 test 请求、每个请求字段，以及包括 state 和 delivery_health 在内的响应字段" |
| Span 参考 | `https://platform.claude.com/docs/en/api/opentelemetry/spans.md` | "提取 span 名称、父级与子级，以及我所询问的 span 的属性" |

如果抓取失败，请使用 `shared/opentelemetry.md`。

<a id="admin-api-organization-management"></a>

### Admin API (Organization Management)

| 主题 | URL | 关注内容 |
| --- | --- | --- |
| Admin API 指南 | `https://platform.claude.com/docs/en/manage-claude/admin-api.md` | "提取 Admin API 认证、SDK/CLI 用法，以及成员/邀请/密钥管理" |
| Admin API 参考 | `https://platform.claude.com/docs/en/api/admin.md` | "提取 Admin API 的端点参数、响应和分页" |
| 工作区 | `https://platform.claude.com/docs/en/manage-claude/workspaces.md` | "提取通过 API 创建工作区、列出工作区和归档工作区，以及成员管理" |
| Rate Limits API | `https://platform.claude.com/docs/en/manage-claude/rate-limits-api.md` | "提取组织和工作区限流报告的端点与筛选条件" |
| WIF Admin | `https://platform.claude.com/docs/en/manage-claude/wif-admin-api.md` | "提取服务账号、联合身份颁发者和联合规则管理" |
| 用量与成本报告（旧版） | `https://platform.claude.com/docs/en/manage-claude/usage-cost-api.md` | "提取旧版 usage_report 和 cost_report 端点（仅支持 curl，不在 SDK 中），以及哪些平台提供这些端点" |

<a id="tools"></a>

### Tools

| 主题 | URL | 关注内容 |
| --- | --- | --- |
| Code Execution | `https://platform.claude.com/docs/en/agents-and-tools/tool-use/code-execution-tool.md` | "提取代码执行工具的设置、文件上传、容器复用和响应处理" |
| Computer Use | `https://platform.claude.com/docs/en/agents-and-tools/tool-use/computer-use-tool.md` | "提取 computer_toolset_20260801 的设置（配置、成员工具、批量操作、结果上的 toolset_name）、API 支持部分，以及从 computer_20251124 迁移的步骤" |
| Bash Tool | `https://platform.claude.com/docs/en/agents-and-tools/tool-use/bash-tool.md` | "提取 bash 工具的 schema、参考实现和安全注意事项" |
| Text Editor | `https://platform.claude.com/docs/en/agents-and-tools/tool-use/text-editor-tool.md` | "提取文本编辑器工具的命令、schema 和参考实现" |
| Memory Tool | `https://platform.claude.com/docs/en/agents-and-tools/tool-use/memory-tool.md` | "提取记忆工具的命令、目录结构和实现模式" |
| Tool Search | `https://platform.claude.com/docs/en/agents-and-tools/tool-use/tool-search-tool.md` | "提取工具搜索的设置、适用场景，以及与缓存的交互" |
| Parallel Tool Use | `https://platform.claude.com/docs/en/agents-and-tools/tool-use/parallel-tool-use.md` | "提取单个响应中多个工具调用的执行语义、让并行调用持续正常工作的结果格式规则，以及如何禁用并行调用" |
| Programmatic Tool Calling | `https://platform.claude.com/docs/en/agents-and-tools/tool-use/programmatic-tool-calling.md` | "提取 PTC 的设置、脚本执行模型、从代码中调用工具，以及何时值得采用" |
| Fine-grained Tool Streaming | `https://platform.claude.com/docs/en/agents-and-tools/tool-use/fine-grained-tool-streaming.md` | "提取如何在工具输入写入时对其进行流式传输、可用性，以及如何处理无效或不完整的 JSON" |
| Skills | `https://platform.claude.com/docs/en/agents-and-tools/agent-skills/overview.md` | "提取 skill 文件夹结构、SKILL.md 格式和加载行为" |
| Skills 指南 | `https://platform.claude.com/docs/en/build-with-claude/skills-guide.md` | "提取 Skills API（/v1/skills）的用法，以及从 skills-2025-10-02 迁移的步骤" |

<a id="advanced-features"></a>

### Advanced Features

| 主题 | URL | 关注内容 |
| --- | --- | --- |
| Structured Outputs | `https://platform.claude.com/docs/en/build-with-claude/structured-outputs.md` | "提取 output_config.format 的用法、schema 强制执行，以及语法编译和缓存" |
| Compaction | `https://platform.claude.com/docs/en/build-with-claude/compaction.md` | "提取压缩的设置、所有可触发的方式、触发配置、支持的模型和 beta 标头，以及压缩下的流式传输" |
| Message Threads | `https://platform.claude.com/docs/en/build-with-claude/message-threads.md` | "提取 thread 字段规则、重放以及什么会终止一个 thread、thread 的持续时长、thread 上的 cache_control、对价格和限流的影响、适用于我所在语言的 SDK 辅助方法、不支持的功能、可用性和数据保留" |
| Context Editing | `https://platform.claude.com/docs/en/build-with-claude/context-editing.md` | "提取上下文编辑的阈值、会被清除的内容、最少清除量设置、对提示词缓存的影响以及配置" |
| Citations | `https://platform.claude.com/docs/en/build-with-claude/citations.md` | "提取引用格式和实现" |
| Context Windows | `https://platform.claude.com/docs/en/build-with-claude/context-windows.md` | "提取上下文窗口大小和 token 管理" |

<a id="managed-agents"></a>

### Managed Agents

当缓存的 `shared/managed-agents-*.md` 概念文件或 `{lang}/managed-agents/README.md` 中未涵盖 Managed Agents 的绑定、行为或协议层细节时，请使用这些来源。

| 主题 | URL | 关注内容 |
| --- | --- | --- |
| 概览 | `https://platform.claude.com/docs/en/managed-agents/overview.md` | "提取高层架构，以及 agents/sessions/environments/vaults 如何组合在一起" |
| 快速开始 | `https://platform.claude.com/docs/en/managed-agents/quickstart.md` | "提取最小的端到端代码路径：agent -> environment -> session -> stream" |
| Agent 设置 | `https://platform.claude.com/docs/en/managed-agents/agent-setup.md` | "提取 agent 的创建/更新/列出版本/归档生命周期和参数" |
| 定义结果 | `https://platform.claude.com/docs/en/managed-agents/define-outcomes.md` | "提取结果定义、评测钩子和成功标准配置" |
| 会话 | `https://platform.claude.com/docs/en/managed-agents/sessions.md` | "提取会话生命周期、状态转换、idle/terminated 语义和恢复规则" |
| 环境 | `https://platform.claude.com/docs/en/managed-agents/environments.md` | "提取环境配置（云/网络）、管理端点和复用模型" |
| 自托管沙盒 | `https://platform.claude.com/docs/en/managed-agents/self-hosted-sandboxes.md` | "提取配置：{type:self_hosted}、ANTHROPIC_ENVIRONMENT_KEY、EnvironmentWorker.run/handle_item、environments.work.poller(drain)、beta_agent_toolset、ant beta:worker poll/run、webhook 驱动的唤醒、记忆存储（ANTHROPIC_WORK_SECRET、memory_sync_interval/memory_sync_deletes）" |
| 自托管沙盒 - 安全 | `https://platform.claude.com/docs/en/managed-agents/self-hosted-sandboxes-security.md` | "提取客户负责的部分（加固、出网、密钥保管、信任边界）与 Anthropic 无法做到的部分" |
| 事件与流式传输 | `https://platform.claude.com/docs/en/managed-agents/events-and-streaming.md` | "提取事件流类型、流优先的顺序、重连/去重，以及引导模式" |
| 工具 | `https://platform.claude.com/docs/en/managed-agents/tools.md` | "提取内置工具集、自定义工具定义，以及工具结果的传输格式" |
| 文件 | `https://platform.claude.com/docs/en/managed-agents/files.md` | "提取文件上传、挂载路径、会话资源，以及列出和下载会话输出" |
| Web 搜索与抓取限制 | `https://platform.claude.com/docs/en/managed-agents/tools-web-restrictions.md` | "提取 `allowed_domains` / `blocked_domains` 规则与校验错误、`allowed_hosts` 与组织的 Console Web 设置如何在会话中生效，以及会话中途的变更" |
| 权限策略 | `https://platform.claude.com/docs/en/managed-agents/permission-policies.md` | "提取权限策略类型（`always_allow` / `always_ask` / `auto`）、三种 `auto` 结果、`evaluated_permission` + `evaluation` 事件字段，以及按工具配置" |
| 多智能体 | `https://platform.claude.com/docs/en/managed-agents/multiagent-orchestration.md` | "提取多智能体组合模式、子智能体调用，以及结果交接" |
| 可观测性 | `https://platform.claude.com/docs/en/managed-agents/observability.md` | "提取托管智能体暴露的日志、追踪与用量遥测" |
| Webhooks | `https://platform.claude.com/docs/en/managed-agents/webhooks.md` | "提取 webhook 端点注册、HMAC 签名验证、支持的事件类型，以及投递语义" |
| GitHub | `https://platform.claude.com/docs/en/managed-agents/github.md` | "提取 github_repository 资源结构、多仓库挂载，以及令牌轮换" |
| MCP 连接器 | `https://platform.claude.com/docs/en/managed-agents/mcp-connector.md` | "提取在智能体上声明 MCP 服务器，以及在会话时通过 vault 注入凭据" |
| Vaults | `https://platform.claude.com/docs/en/managed-agents/vaults.md` | "提取 vault 的创建、凭据的添加与轮换、OAuth 刷新结构，以及归档" |
| Skills | `https://platform.claude.com/docs/en/managed-agents/skills.md` | "提取面向托管智能体的技能打包与加载模型" |
| Memory | `https://platform.claude.com/docs/en/managed-agents/memory.md` | "提取 memory 资源结构、作用域与生命周期" |
| 入门 | `https://platform.claude.com/docs/en/managed-agents/onboarding.md` | "提取首次运行设置、前置条件，以及账户/区域要求" |
| 云端容器 | `https://platform.claude.com/docs/en/managed-agents/cloud-containers.md` | "提取云端容器运行时、镜像配置，以及网络/存储相关可调参数" |
| 迁移 | `https://platform.claude.com/docs/en/managed-agents/migration.md` | "提取从早期 API/预览形态迁移到正式版托管智能体的路径" |

<a id="anthropic-cli"></a>

### Anthropic CLI

`ant` CLI 提供对 Claude API 的终端访问。每个 API 资源都作为一个子命令暴露出来。推荐用它把智能体、环境、技能、memory store、vault 和部署维护为受版本控制的文件（`ant apply` - 参见 `shared/anthropic-cli.md`）；它还暴露会话及其他所有 API 资源，便于编写脚本和交互式检查。

| 主题 | URL | 需要查找的内容 |
| --- | --- | --- |
| Anthropic CLI | `https://platform.claude.com/docs/en/cli-sdks-libraries/cli/quickstart.md` | "提取 CLI 安装、身份验证、命令结构，以及发送第一个请求" |
| `ant apply` | `https://platform.claude.com/docs/en/cli-sdks-libraries/cli/apply.md` | "提取各类资源对应的文件布局、文件类型如何推断、文件之间的路径引用、`claude-lock.json`、各个标志（`--dry-run`、`--yes`、`--force`、`--prune`、`--upgrade`、`--lock-file`），以及 CI 配置" |
| `ant beta:sessions connect` | `https://platform.claude.com/docs/en/cli-sdks-libraries/cli/sessions-connect.md` | "提取交互式会话查看器：按键绑定、工具调用的允许/拒绝提示、`--web` 本地查看器及其 URL/有效期规则" |
| 身份验证概览 | `https://platform.claude.com/docs/en/manage-claude/authentication.md` | "提取凭据选项（API 密钥、交互式 OAuth 登录、Workload Identity Federation）以及各自的使用场景" |
| WIF 参考 | `https://platform.claude.com/docs/en/manage-claude/wif-reference.md` | "提取凭据的优先级顺序、profile 配置文件的 schema，以及配置目录布局" |

---

<a id="claude-api-sdk-repositories"></a>

## Claude API SDK 仓库

当某个绑定（类、方法、命名空间、字段）未包含在缓存的 `{lang}/` 技能文件中，或未出现在上文的托管智能体文档中时，请抓取这些仓库。各 SDK 包含对 `/v1/agents`、`/v1/sessions`、`/v1/environments` 及相关资源的 beta 版托管智能体支持——在该仓库中搜索 `BetaManagedAgents`、`beta.agents`、`beta.sessions` 或对应语言的等效命名空间。

| SDK | URL | 需要查找的内容 |
| --- | --- | --- |
| Python | `https://github.com/anthropics/anthropic-sdk-python` | "提取 beta 版托管智能体的命名空间、类和方法签名（`client.beta.agents`、`client.beta.sessions`）" |
| TypeScript | `https://github.com/anthropics/anthropic-sdk-typescript` | "提取 beta 版托管智能体的命名空间、类和方法签名（`client.beta.agents`、`client.beta.sessions`）" |
| Java | `https://github.com/anthropics/anthropic-sdk-java` | "提取 beta 版托管智能体的类、构建器和方法签名（`client.beta().agents()`、`BetaManagedAgents*`）" |
| Go | `https://github.com/anthropics/anthropic-sdk-go` | "提取 beta 版托管智能体的类型和方法签名（`client.Beta.Agents`、`BetaManagedAgents*` 事件类型）" |
| Ruby | `https://github.com/anthropics/anthropic-sdk-ruby` | "提取 beta 版托管智能体的方法和参数结构（`client.beta.agents`、`client.beta.sessions`）" |
| C# | `https://github.com/anthropics/anthropic-sdk-csharp` | "提取 beta 版托管智能体的类和方法签名（NuGet 包、`BetaManagedAgents*` 类型）" |
| PHP | `https://github.com/anthropics/anthropic-sdk-php` | "提取 beta 版托管智能体的类和方法签名（`$client->beta->agents`、`BetaManagedAgents*` 参数）" |

每个 SDK 仓库还在 `examples/` 下提供可运行的程序，其中包括 refusal-fallback / `fallbacks` 示例（客户端中间件注册、回退状态、服务端 `fallbacks` 参数）。要获得各语言的准确语法，请抓取这些示例，而不要照搬另一种语言的示例。

<a id="sdk-major-version-upgrade-guides"></a>

### SDK 大版本升级指南

跨大版本升级 SDK 包本身的权威变更清单。随附的 `{lang}/claude-api/sdk-upgrade.md` 是可执行形式；两者不一致时，以仓库中的指南为准。

| SDK | URL | 需要查找的内容 |
| --- | --- | --- |
| Python（0.x -> 1.x） | `https://github.com/anthropics/anthropic-sdk-python/blob/main/MIGRATION.md` | "提取每项破坏性变更及其修改前后的代码、新的最低 Python 版本，以及升级命令" |

---

<a id="fallback-strategy"></a>

## 回退策略

如果抓取失败（网络问题、URL 变更）：

1. 使用特定语言文件中的缓存内容（注明缓存日期）
2. 告知用户数据可能已过时
3. 建议他们直接查看 platform.claude.com 或 GitHub 仓库

<!-- 本文件基于 Anthropic Skills 进行简体中文本地化。 -->
