<a id="managed-agents---onboarding-flow"></a>

# Managed Agents - 入门流程

> **通过 `/claude-api managed-agents-onboard` 调用？** 你来对地方了。执行下面的访谈——不要把它总结给用户，而是直接提问。**如果子命令后面跟着一个 URL**（`/claude-api managed-agents-onboard https://...`），则它指向的页面会取代这次访谈：阅读 `shared/managed-agents-onboarding-from-url.md` 并照其执行。**如果后面跟着一个 quickstart 名称**（`/claude-api managed-agents-onboard deep-researcher`；这些名称就是 `shared/managed-agents-quickstarts/` 中的文件名主干），阅读 `shared/managed-agents-onboarding-from-quickstart.md`。另外，一旦用户描述了任务：如果其中某个模板合适，在继续之前先提议一次。

Claude Managed Agents 是一种托管式 agent：Anthropic 负责运行 agent 循环，并为每个会话预置一个沙箱容器，agent 的工具在其中执行（或者使用你自己的 worker，配合 `self_hosted` 环境——见 `shared/managed-agents-self-hosted-sandboxes.md`）。你提供 **agent config**（工具、skills、模型、system prompt——可复用、带版本）和 **environment config**（沙箱——可跨 agent 复用）。每次运行都是一个**会话**。

整个流程分四步——**描述 -> agent -> 环境 -> 会话**——与 Console quickstart 的脉络一致，理念也相同：**先体现价值，再谈凭证**。用户在任何认证请求出现之前，就已经从想法走到一个可运行的会话；每个凭证都在设计使其变得相关的那一刻被*标记*（§2），并在会话设置阶段（§4）一次性*收集*，在那里完成绑定（`sessions.create()`）并被实际验证（冒烟测试）。请将 `shared/managed-agents-core.md` 与本文对照阅读——其中对每个配置项都有完整细节；本文是访谈脚本。

---

<a id="1-describe-the-task"></a>

## 1. 描述任务

**先用一句话做路标，再给一个开放式问题——不要猜测，也不要发问卷。** 用你自己的话说：

> Managed Agents 是托管的——Anthropic 负责运行 agent 循环、沙箱和基础设施；你只需定义 agent。我们分三步来做：agent、它运行的环境，然后是一个实时测试会话。那么，请描述你想要的 agent——它应该做什么，以及由什么触发（一个人、一个事件、一个定时计划）？

在开始任何配置之前，先让对方完整作答。

<a id="2-configure-the-agent---propose-dont-interrogate"></a>

## 2. 配置 agent——提方案，不要审问

用户的描述本身就完成了访谈的工作。据此起草 agent config，并**把它作为提案呈现，把你的建议直接写在里面**——用户针对一份具体的配置做出反应，而不是回答一串问题。对真正的缺口，最多做一次批量追问。在描述给你留出空间的地方主动建议：

- **工具**——启用预置工具集（`agent_toolset_20260401`：`bash`、`read`、`write`、`edit`、`glob`、`grep`、`web_fetch`、`web_search`），并关闭两个 web 工具：`configs: [{name: web_fetch, enabled: false}, {name: web_search, enabled: false}]`。始终把这两项都显式列出，而不是依赖 API 默认值：只写 `{type: agent_toolset_20260401}` 会启用全部八个工具，而在环境的 `networking` 选项中（§3），只有 `limited` 会限制 web 工具，且仅限 `allowed_hosts` 中的主机。只有当描述提到了确实需要某个 web 工具的内容时，才把它设为 `enabled: true`（`web_search` 用于查找页面，`web_fetch` 用于读取 URL）；开放式或通用型任务不是理由——两个都关掉，并告诉用户如何开启。当你确实启用其中一个时，要在提案中说明；如果相关站点事先已知，把它们加入该工具的 `allowed_domains`（`shared/managed-agents-tools.md` § Web search & web fetch settings），并在 `limited` 网络配置下加入环境的 `allowed_hosts`（§3），这也会向沙箱开放这些站点。把工具集的 `default_config` 设为 `permission_policy: {type: auto}`：服务端会执行它判定为安全的调用，拒绝高风险调用，并暂停它无法判定的调用。对任何必须先由人审核的工具设置 `always_ask`，并把 `mcp_toolset` 保持默认值（`always_ask`）。**建议 MCP 服务器**：只要任务提到第三方服务（GitHub、Linear、Slack……），就在建议的同时指出它所需的凭证（“Linear MCP -> 你需要在启动时提供一个 Linear API token”），这样 §4 的认证步骤就只是走个形式，而不是意外。凭证的实际收集留到 §4。只有当用户自己的应用必须响应调用时才使用自定义工具（名称、描述、输入 schema——他们的处理代码由他们自己负责，不要生成）。
- **Skills**——当任务会产出这些产物时，**建议**使用预置的 `xlsx`/`docx`/`pptx`/`pdf`；自定义 skills 通过 `skill_id` 提供（每个会话最多 500 个，预置与自定义合计）。
- **Outcome——当任务只有一项交付物时的默认启动方式。** 如果任务产出的是可检查的单一样东西（一个产物、一份报告、一个 PR、一个数据集），就根据描述起草一份起步 rubric——标准要明确、可独立评分：不是“一份好报告”，而是“一个 CSV，每个 SKU 对应一列数值 `price`”——并把它与配置一起作为提案给出；harness 会据此评分并迭代（`shared/managed-agents-outcomes.md`）。用户没有 rubric 并不是跳过这一步的理由——起草它就是你的工作；标注它是待调优的起步版本。当任务是交互式的（聊天界面、人在环路中引导），或要回应一连串问题或请求时，使用对话式启动——每个回答都不产生 outcome。
- **手头资源**——磁盘上的代码库（`github_repository`：URL，可选 `mount_path`/`checkout`；token 在 §4 提供）、要预置的文件（通过 Files API 上传 -> `{type: "file", file_id, mount_path}`；只读），前提是任务会用到它们。
- **模型**——默认 `claude-opus-5-5`；最困难的长程任务用 `claude-fable-5-2`（`shared/model-migration.md` -> Migrating to Claude Fable 5.2）。
- **动态工作流——适用于任何使用多个 agent 的任务。** 如果任务要拆分到多个 agent，或包含很多环节（审阅数百份文档、交叉核对大量来源、在许多条目上重复同一步骤），就把 dynamic workflows 加入你提议的配置：`multiagent: {type: "multiagent_20261001", workflows: {type: "enabled"}}`，并在 system prompt 中加一行，说明哪类任务需要跑工作流（`shared/managed-agents-multiagent.md` § Dynamic workflows）。要说明它们已开启、它们对这个任务起什么作用，以及一次运行中的每个 agent 都会消耗 token，因此会话需要设定预算。简单任务不要开启；用户表示不要使用，或要求控制 agent 成本时，也不要开启。

> 重要提示：**创建 PR 还需要 GitHub MCP 服务器**——`github_repository` 挂载仅是文件系统。在挂载中编辑 -> 通过 `bash` 推送分支 -> 通过 MCP 的 `create_pull_request` 工具打开 PR。

各项配置的完整细节：`shared/managed-agents-tools.md`（工具集、MCP、自定义工具、skills）、`shared/managed-agents-environments.md`（代码库、文件）。

<a id="3-environment"></a>

## 3. 环境

通常零个或一个问题：

- **复用还是新建？** 环境可跨 agent 共享——先检查是否已有现成的。
- **网络**——始终显式设置，而不是依赖 API 默认值。优先使用 `limited`，只允许任务所需的内容：如果任务要安装软件包，则允许 `allow_package_managers: true`；如果 agent 声明了 MCP 服务器，则允许 `allow_mcp_servers: true`（或 `allowed_hosts` 中每个 MCP 服务器的域名）——否则会话创建会失败并返回 400，并指名被阻止的主机。如果启用了 `web_search` 或 `web_fetch`，在 `allowed_hosts` 中列出它必须访问的站点：当 `allowed_hosts` 未列出任何主机时，这些工具不会返回页面或搜索结果。只有当 agent 必须访问你无法事先列出的主机时，才使用 `unrestricted`。
- **建议使用 `self_hosted`**的情况：工具必须运行在他们自己的基础设施上、密钥不能离开该环境，或者他们需要云容器里没有的二进制文件/数据（`shared/managed-agents-self-hosted-sandboxes.md`；在 Claude Platform on AWS 上，worker 使用 IAM 而非环境密钥进行认证，且那里的会话无法挂载 memory store）。否则用 `cloud`——简单任务不要主动提起。

<a id="4-session---auth-then-test-run"></a>

## 4. 会话——认证，然后测试运行

**认证在这里进行——配置既已确定，现在收集 §2 中标记的凭证：**一个 vault（已有的或 `vaults.create()`）+ 针对 §2 中声明的每个 MCP 服务器的 `vaults.credentials.create()`，针对任务所用 API key 的 `environment_variable` 凭证（在出口处替换；沙箱看到的是占位符），以及每个代码库挂载所需的 `authorization_token`。凭证是只写的；MCP 凭证按 URL 匹配服务器并自动刷新。参见 `shared/managed-agents-tools.md` -> Vaults。

**静默可行性检查——在输出任何内容之前先自行走一遍；只暴露缺口。** 逐条走查任务描述：每个动作动词都对应到一个已启用的工具或 MCP server（“开一个 PR” -> GitHub MCP，而不只是挂载仓库；“上网查一下” -> `web_search` / `web_fetch` 设为 `enabled: true`）；每个 MCP server 和仓库挂载都具备来自鉴权步骤的凭据；每个外部主机在所选网络配置下都可访问；任务引用的每个文件/仓库/数据集都已挂载；“完成”是可检验的。如果有缺失，就指出来并解决它——不要输出一个你已知道资源不足的配置。

**启动方式——二选一，绝不同时使用。默认是 Outcome：**
- `user.define_outcome` + rubric——当任务只有一个交付物时的默认选择（§2 会起草 rubric）；harness 会反复迭代并评分，直到 rubric 通过。
- `user.message`——适用于对话式会话、回答一连串问题或请求的 agent，以及不产出交付物、而是修改外部系统（工单）中记录的运行。
- **是定时运行形态？** 完全跳过按会话的 kickoff——创建一个 **deployment**（`deployments.create()` 带 `schedule` + `initial_events`）；每次触发都会自主创建会话。参见 `shared/managed-agents-scheduled-deployments.md`。

要写进运行时代码的机制：创建会话会解析资源（挂载有问题会在这里暴露，早于 token），但创建会话本身不会预置沙箱；在发送 kickoff *之前*先打开事件流；遇到 `session.status_terminated` 时中断，或遇到 `session.status_idle` 且带有任何非 `requires_action` 的 `stop_reason` 时中断——该情况为终态；或遇到 `budget_reached`，它不是终态（只有更改或移除预算才能让它恢复执行）（`shared/managed-agents-client-patterns.md` 模式 5）；对每个 `agent.tool_use` / `agent.mcp_tool_use`，只要其 `evaluated_permission` 为 `ask`，就用 `user.tool_confirmation` 应答（模式 4）——被暂停的调用会无限等待并阻塞新消息；用量记录在 `span.model_request_end` 上；产物落到 `/mnt/session/outputs/`（`files.list({scope_id: session.id, ...})`）。

<a id="5-integrate---emit-the-code"></a>

## 5. 集成 - 输出代码

从上一个回答直接进入代码——不要前言，不要讲 setup 与 runtime 的区别；两个代码块的结构本身就说明了这一点。生成**两个清晰分隔的代码块**：

**第 1 块 - 设置（文件 + `ant apply`；ID 会写入 `claude-lock.json`）。** Agent 和环境都是受版本控制的定义——将它们写成文件，并用 `ant apply` 同步（`shared/anthropic-cli.md` -> 受版本控制的 Managed Agents 资源）：

1. `agents/<name>.md` - YAML frontmatter（`name`、`model`、`tools`、`mcp_servers`、`skills`），系统提示词作为 Markdown 正文 - 以及 `environments/<name>.yaml`。复用现有环境（§3）？不要写环境文件（否则会创建第二个环境），在下面的命令中不要包含它，并在任何指定环境的地方使用现有的 `env_...` ID（第 2 块、部署文件的 `environment_id`）。
2. ```sh ant apply --dry-run -v agents/<name>.md environments/<name>.yaml   # 打印完整计划及每个字段；不做任何更改 ant apply agents/<name>.md environments/<name>.yaml                # 询问，然后创建；任何编辑后再次运行以更新
   ```
   Name the files you just wrote - never `.` or a directory, which is walked and also creates whatever else in the repo looks like a resource (a Claude Code plugin's `agents/*.md` and `skills/*/SKILL.md`, files the user never read). Without a terminal (a coding agent's shell) the second command prints the plan and exits; it applies only with `--yes`, which is the user's approval, not yours: show them the dry-run plan and add it only once they say go ahead. If the plan would create or change anything you did not write, or a file you did not write sits at a path you need, stop and ask; never add `--force` or `--prune` on your own.
3. Keep `claude-lock.json` beside the files (commit both if this is a repo) - it holds the IDs, and without it the next `ant apply` creates duplicates. Copy the IDs Block 2 needs (agent, environment; scheduled shape: the deployment) into the app's own config or env vars once - `resources["./agents/<name>.md"].id` and so on, keyed by the path the plan printed - so the running app does not depend on the lockfile.

If `ant` is missing or older than 1.30.0 (`ant --version`), say so and offer to install or upgrade it (`shared/anthropic-cli.md` -> Install and auth). On Claude Platform on AWS the floor is 1.42.0, the first version that signs with AWS credentials, and the user sets `AWS_REGION` and `ANTHROPIC_AWS_WORKSPACE_ID` in place of `ant auth login` (same section). On Claude Models on Google Cloud (Anthropic managed) use the latest `ant` and follow `shared/google-cloud-anthropic-managed.md` -> `ant` CLI in place of `ant auth login`. Ask before running an installer, and do not silently fall back to the SDK; use the SDK fallback below only if the user declines or it cannot be installed.

SDK fallback if the user asks (on either platform above, with its client from `shared/claude-platform-on-aws.md` or `shared/google-cloud-anthropic-managed.md`): label it `# ONE-TIME SETUP - run once, save the IDs` and call `environments.create()` -> `agents.create()`.

> Warning: **Deployments are newer than the rest of the MA surface.** Before emitting `ant beta:deployments ...` or `client.beta.deployments` / `client.beta.deployment_runs` calls, verify the user's installed CLI/SDK exposes them (`ant beta:deployments --help`; `hasattr(client.beta, "deployments")`). If not, emit raw HTTP against `POST /v1/deployments` with the `managed-agents-2026-04-01` beta header, and leave an upgrade note marking what simplifies to SDK calls.

**Scheduled shape? The deployment is setup, not runtime.** Create it in Block 1. With `ant apply`: write `deployments/<name>.md` and add it to the same `ant apply` command. It names the agent and environment by path (a reused environment by its `env_...` ID); the frontmatter is `schedule` plus the rest of the create body, and the Markdown body becomes a `user.message` kickoff (for an Outcome kickoff put `initial_events` in the frontmatter and leave the body empty, not both). With the SDK: `deployments.create()` with `schedule` + `initial_events` after the agent/environment IDs exist. Block 2 is then **not** a session loop - there is no per-run kickoff to send. Emit instead: a manual-run trigger (`POST /v1/deployments/{id}/run`) so the user can test now rather than wait for the first firing - the manual run doubles as the smoke test - plus a fetch helper (latest `deployment_runs` entry -> `session_id` -> Console URL + `files.list(scope_id=session_id)` for the artifacts). Nobody streams a scheduled session, so a paused call (`evaluated_permission: ask`) would wait indefinitely: also emit a `session.status_idled` webhook handler (`shared/managed-agents-webhooks.md`; the user registers its URL in Console) that lists the session's events and answers each paused call with `user.tool_confirmation` - deny unless the user gives a rule.

**Block 2 - Runtime (every invocation; conversational and Outcome shapes).** SDK code in the detected language (Python/TS/cURL - SKILL.md -> Language Detection); don't emit shell loops here:

1. Load `agent_id` + `env_id` from config/env (where Block 1 put them)
2. `sessions.create(agent=AGENT_ID, environment_id=ENV_ID, resources=[...], vault_ids=[...])`, then print the Console URL so the user can watch live: `https://platform.claude.com/workspaces/default/sessions/{session.id}` (swap `default` for their workspace slug)
3. **Smoke-test when the job depends on MCP servers, credentials, or locked-down hosts** - `sessions.create()` returns a 400 when `limited` networking blocks one of the agent's MCP server hosts, but a wrong credential, or a blocked host the agent only reaches from the sandbox at run time, does not show up there, only on first use. One cheap probe turn ("Confirm you can reach <service> and list 1-2 items; don't start the task"), verify, then send the real kickoff. Skip when there are no external dependencies.
4. Open stream -> send the §4 kickoff -> loop with the terminal gate from §4.

> Warning: **Never emit `agents.create()` and `sessions.create()` in the same unguarded block** - that teaches creating a new agent per run, the #1 anti-pattern. Single-script requests: wrap creation in `if not os.getenv("AGENT_ID"):`.

Pull exact syntax from `{lang}/managed-agents/README.md` for your detected language (cURL and C#: use `curl/managed-agents.md` as the wire-level reference). Don't invent field names.

<!-- 本文件基于 Anthropic Skills 进行简体中文本地化。 -->
