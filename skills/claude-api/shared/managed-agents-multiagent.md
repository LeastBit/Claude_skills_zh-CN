<a id="managed-agents---multiagent-sessions"></a>

# Managed Agents - 多智能体会话

协调智能体可以在同一个会话中将任务委派给其他智能体。所有智能体**共享容器和文件系统**，每个智能体都在自己的**线程**中运行。线程是上下文相互隔离的事件流，各自拥有独立的对话历史、模型、系统提示词、工具、MCP 服务器和技能，具体由该智能体自身的配置决定。线程会持续保留，因此协调智能体可以向先前调用过的子智能体发送后续消息，而该子智能体会保留此前的对话轮次。

SDK 会自动为所有 `client.beta.{agents,sessions}.*` 调用设置 `managed-agents-2026-04-01` Beta 请求头。使用多智能体功能无需额外设置请求头。

---

<a id="when-to-use-it---start-with-self-then-add-cheaper-workers"></a>

## 何时使用多智能体会话：先用 `self`，再加入成本更低的工作智能体

**如果智能体的工作可以拆成彼此独立的部分**，例如调研多个来源、处理大量文件或记录，或执行任何类似“调查 N 项内容，然后汇总”的工作，或者光是阅读其中一部分材料就会占满智能体的上下文，**请使用多智能体会话，避免在单个线程中长时间循环处理。** 每项委派任务都在自己的线程中运行，使用全新的上下文窗口。各线程在同一个容器中并行运行，协调智能体只会收到各子智能体的报告，因此其上下文可以保持精简。无需编写编排代码。协调智能体会自动获得委派工具，并自行决定何时使用。客户端仍然只需创建一个会话、读取一个流。也为每个这样的智能体启用动态工作流，并在 `system` 提示词中加一行，说明何时启动一次工作流运行。对于涉及大量子任务的工作，例如处理数百份文档，使用工作流运行比使用智能体名单更合适。参见下文的“动态工作流”一节。

**不适用于逐个处理问题。** 对于逐个回答问题或求解的智能体，例如基于文档的问答智能体、辅导解题智能体或客服智能体，每个答案都应由该智能体自行得出。无需在名单中额外安排答题者、检查者、投票者或审查者来重答同一个问题或给同一个答案打分，也无需在客户端进行第二轮处理，例如循环复查、另开会话或再调用一次模型来检查答案、投票或索要另一个答案。无论请求多么强调准确性，这条原则都适用，因为每增加一轮处理，都会成倍增加每个答案的成本。可以在自己的代码中执行不调用模型的检查，例如确认每段引文都逐字出现在原文中。如果答案未通过检查，也可以将其发回同一会话，最多重试几次。为提高准确性，请为智能体提供所需的文档和工具，在其 `system` 提示词中要求它在回复前自行核查，并将 effort 提高到模型默认值以上（`model: {"id": ..., "effort": ...}` - `shared/managed-agents-core.md`，参见“智能体模型的 Effort”一节）。对于 Claude Fable 5.2 和 Claude Mythos 5.2，只有在测得实际收益时，才将 effort 提高到 `high` 以上。智能体在当前轮次中途咨询顾问（参见“Advisor”一节）是一个独立选项，不算额外一轮处理。若用户明确要求加入检查者，请实现它，并说明它会给每个答案增加多少成本。当回答一个问题所需的工作可以拆成彼此独立的部分时，可以使用智能体名单或启动工作流运行。如果一个问题需要阅读许多来源或文件，仍可以把阅读任务委派给该智能体的副本（按步骤 1 操作，但使用 `workflows: {"type": "disabled"}`，并省略步骤 1 中要求写入 `system` 提示词的工作流运行说明）。只有当一个问题涉及数百份文档时，才保持工作流开启。这个例外只适用于单个智能体把某个问题的阅读任务委派给自身副本的情况。如果用户要求组建由助手或专门智能体组成的团队，即使团队每次只处理一项任务，也要开启工作流。

**步骤 1 - 最小的实用名单只包含智能体自身。** 添加一个 `multiagent` 配置块，并将 `{"type": "self"}` 设为名单中的唯一条目。这样，协调智能体就能把可独立完成的子任务交给自身的副本，再汇总它们的报告。这些副本使用相同的模型、系统提示词和工具，但无法继续委派。保持工作流开启，并在其 `system` 提示词中说明何时启动一次工作流运行（参见“动态工作流”一节）。

```python
agent = client.beta.agents.create(
    name="Research assistant",
    description="Researches a question end to end. A copy can be spawned to own one well-scoped sub-question.",
    model="claude-opus-5-5",
    system="You are a research assistant. When a request splits into independent sub-questions, delegate each to a copy of yourself, one self-contained task per copy, then verify and combine their reports. When a request needs dozens of sources read, start a workflow run that reads them in parallel and combines the findings.",
    tools=[{"type": "agent_toolset_20260401",
            "default_config": {"permission_policy": {"type": "auto"}},
            "configs": [{"name": n, "enabled": True} for n in ("web_fetch", "web_search")]}],  # 调研需要访问网络
    multiagent={"type": "multiagent_20261001",
                "subagents": {"type": "enabled", "predefined_agents": [{"type": "self"}]},
                "workflows": {"type": "enabled"}},
)

session = client.beta.sessions.create(
    agent=agent.id, environment_id=env.id,
    budget={"type": "limit", "max_list_cost": {"amount": "2500", "currency": "USD"}},  # 上限为 $25.00，包含工作流运行费用
)
```

**步骤 2 - 把阅读量大的工作交给成本更低的模型。** 委派出去的调研工作主要是搜索、阅读和提取信息，消耗大量输入 token，但很少需要复杂推理。使用当前一代中规模较小的模型创建第二个智能体（使用 Claude Haiku 5.5，若工作智能体需要做更多判断，则使用 Claude Sonnet 5.5），为它编写任务范围明确的 `system` 提示词，只提供它所需的工具，并将它与 `self` 一同列入名单。名单中的条目仅提供引用。工作智能体使用自己的 `model`、`system` 和 `tools` 运行，其 token 按自身模型的费率计费。大模型将 token 用于规划、核查和综合整理，小模型负责大部分阅读工作。

```python
worker = client.beta.agents.create(
    name="Web researcher",
    description="Fast, low-cost, read-only researcher. Give it one well-scoped question; it searches, reads, and reports findings with sources.",
    model="claude-haiku-5-5",
    system="Answer exactly the question you are given. Search and read as much as you need, then report concise findings with a source URL or file path for every claim.",
    tools=[{
        "type": "agent_toolset_20260401",
        "default_config": {"enabled": False, "permission_policy": {"type": "auto"}},
        "configs": [{"name": n, "enabled": True} for n in ("read", "glob", "grep", "web_fetch", "web_search")],
    }],
)

lead = client.beta.agents.create(
    name="Research lead",
    description="Plans and synthesizes research. A copy can be spawned to own one large sub-analysis.",
    model="claude-opus-5-5",
    system="Plan the work. Delegate each independent, reading-heavy question to Web researcher, one self-contained task per spawn, several in parallel. When there are more questions than a few spawns can cover, start a workflow run that gives each to Web researcher. Keep verification and the final synthesis for yourself; spawn a copy of yourself only for a sub-analysis that needs your full capability.",
    tools=[{"type": "agent_toolset_20260401",
            "default_config": {"permission_policy": {"type": "auto"}},
            "configs": [{"name": n, "enabled": True} for n in ("web_fetch", "web_search")]}],  # 主智能体自行核实来源
    multiagent={"type": "multiagent_20261001",  # 无论在线程中还是在工作流运行中，阅读任务都交给成本更低的工作智能体
                "subagents": {"type": "enabled", "predefined_agents": [worker.id, {"type": "self"}],
                              "inline_agents": {"type": "disabled"}},
                "workflows": {"type": "enabled", "predefined_agents": [worker.id],
                              "inline_agents": {"type": "disabled"}}},
)
```

**步骤 3 - 加入各司其职的专门智能体。** 如果各项子任务需要不同的技能，就为每一项配置专门的智能体，为它选定模型、编写任务范围明确的 `system` 提示词，并只提供所需的工具。然后按 ID 将这些智能体与 `self` 一同列入名单。在这个示例中，主智能体先亲自完成一项修改，再将同一份审查说明发给多个只读审查线程，让它们独立审查（名单中的同一个智能体可以启动多次），同时向负责编写测试的智能体提供一份内容完整的任务说明。随后，主智能体去除重复发现，逐条对照代码核查，并亲自完成修复和总结。

```python
reviewer = client.beta.agents.create(
    name="Concurrency reviewer",
    description="Read-only reviewer for race conditions, deadlocks, lost updates, and retry/idempotency bugs. Give it the changed file paths and the invariants that must hold; it reports findings with file:line evidence. Spawn several on the same change for independent reviews.",
    model="claude-sonnet-5-5",
    system="Review only the files you are pointed at. Look for concurrency bugs: unsynchronized shared state, lock ordering, non-atomic read-modify-write, retries without idempotency. Report each finding as file:line, the interleaving that triggers it, and a suggested fix; say plainly if you found none.",
    tools=[{"type": "agent_toolset_20260401", "default_config": {"enabled": False, "permission_policy": {"type": "auto"}},
            "configs": [{"name": n, "enabled": True} for n in ("read", "glob", "grep")]}],
)
test_writer = client.beta.agents.create(
    name="Test writer",
    description="Writes and runs tests. Give it the module path, the behavior to pin down, and the test command; it adds test files, runs them, and reports results with output.",
    model="claude-sonnet-5-5",
    system="Write focused tests for the behavior you are given, run them with the command you are given, and report pass/fail, the relevant output, and the paths of files you added. Do not edit non-test code; if the code under test looks wrong, report that instead.",
    tools=[{"type": "agent_toolset_20260401", "default_config": {"enabled": True, "permission_policy": {"type": "auto"}},
            "configs": [{"name": n, "enabled": False} for n in ("web_fetch", "web_search")]}],
)
lead = client.beta.agents.create(
    name="Engineering lead",
    description="Plans and makes code changes and integrates specialist reports. A copy can be spawned to own one independent change.",
    model="claude-opus-5-5",
    system="Make the change yourself. Then, in parallel, send the changed paths and invariants to three Concurrency reviewers and the module path and test command to Test writer. When the change touches more files than three reviewers can cover, start a workflow run that gives each file to a Concurrency reviewer instead. Merge and de-duplicate the reviewers' findings, check each against the code before acting on it, fix, and have Test writer re-run. Keep design decisions and the final summary for yourself.",
    tools=[{"type": "agent_toolset_20260401",
            "default_config": {"permission_policy": {"type": "auto"}},
            "configs": [{"name": n, "enabled": False} for n in ("web_fetch", "web_search")]}],
    multiagent={"type": "multiagent_20261001",  # 只使用名单中列出的智能体，不使用内联定义的智能体
                "subagents": {"type": "enabled", "predefined_agents": [reviewer.id, test_writer.id, {"type": "self"}],
                              "inline_agents": {"type": "disabled"}},
                "workflows": {"type": "enabled", "predefined_agents": [reviewer.id],
                              "inline_agents": {"type": "disabled"}}},
)
```

同样的安排也适用于由不同专门智能体组成的流水线。首先由一个快速的文档提取智能体（例如使用 Claude Haiku 5.5）为每份输入文档写入一个 JSON 文件，然后由核验智能体逐一对照原文检查文件，最后由主智能体应用修正并将最终表格写入 `/mnt/session/outputs/`。在每项任务中都写明输入和输出路径，因为线程共享容器的文件系统，但无法访问彼此的对话。

- **适用场景：** 并行调研多个来源。在不占满协调智能体上下文的情况下阅读大量材料。让各个专门智能体使用范围明确的提示词和工具集，避免由一个智能体配备所有工具。**不适用的场景：** 只需一步即可完成的小任务，因为每次委派都要经历一次往返，并重新交代任务。
- **编写供协调智能体读取的 `name` 和 `description`。** 协调智能体根据名单中各条目的名称和描述决定启动哪个智能体（`self` 条目以协调智能体自身的名称列出），因此请写明每个智能体擅长什么、应交给它哪些任务。名单中的名称必须唯一，且不能将智能体命名为 `self`。
- **在协调智能体的 `system` 提示词中说明如何委派。** 写清哪些工作交给谁、一次委派多少项、哪些工作由协调智能体自行处理，以及哪些任务太小，无需委派。可以参考 `shared/model-migration.md` 中的*委派给子智能体*示例提示词。子智能体看不到协调智能体的任何对话，因此每项任务都必须包含所需的路径、约束和报告格式。启动子智能体的调用会立即返回，子智能体的报告会在协调智能体之后的某个轮次中送达。
- **Web 工具的域名列表逐层叠加，只会收紧访问范围。** 名单中智能体发起的 `web_search` / `web_fetch` 调用同时受该智能体自身的 `allowed_domains` / `blocked_domains`、调用链上每个调用方智能体的相应列表以及协调智能体当前列表的约束（允许列表取交集，阻止列表取并集）。确保名单中每个智能体的允许列表都是协调智能体允许列表的子集。如果两者没有交集，工具仍会存在，但每次调用都会失败并返回 `url_not_allowed`。参见 `shared/managed-agents-tools.md` 中的“Web search 和 Web fetch 设置”一节。
- **每个团队都启用动态工作流。** 此类型默认启用工作流，请保持开启，并在 `system` 提示词中说明哪些任务应启动一次工作流运行，例如审查数百份文档、交叉核查多个来源，或对大量条目重复执行同一步骤。参见下文的“动态工作流”一节。
- **限制：** 名单最多包含 20 个条目（其中 `self` 最多出现一次，名单中的每个智能体都可以启动多次）。委派仅支持一层（名单成员不得拥有自己的 `multiagent`）。每个会话最多有 25 个子线程，空闲线程也计入其中。如果长会话需要更多子线程，请归档已完成的线程（参见下文的*中断和归档线程*）。

以下各节是有关智能体名单、线程、事件和客户端处理的参考说明。平台指南见 `https://platform.claude.com/docs/en/managed-agents/multiagent-orchestration.md`。

---

<a id="declare-the-roster-on-the-coordinator"></a>

## 在协调 agent 上声明成员名单

`multiagent` 是 `agents.create()` / `agents.update()` 的**顶级字段**，**不是** `tools[]` 中的条目。它的类型是 `multiagent_20261001`，`subagents.predefined_agents` 最多可列出 20 个成员条目。除非 `workflows` 为 `{"type": "disabled"}`，否则动态工作流处于启用状态。请显式写出 `{"type": "enabled"}`，并添加 `system` 中说明何时启动工作流运行的那行提示词，除非用户明确要求不使用工作流，或要求控制 agent 的成本（见 § 动态工作流）。系统根据协调 agent 的配置解析成员名单，因此 `sessions.create()` 无需为此额外配置。启用工作流时，请为会话设置预算（`shared/managed-agents-core.md` § 会话预算）。

```python
orchestrator = client.beta.agents.create(
    name="Engineering lead",
    model="claude-opus-5-5",
    system="You coordinate engineering work. Delegate code review to the reviewer and test writing to the test agent. For a change across many files, start a workflow run that reviews them in parallel.",
    tools=[{"type": "agent_toolset_20260401",
            "default_config": {"permission_policy": {"type": "auto"}},
            "configs": [{"name": n, "enabled": False} for n in ("web_fetch", "web_search")]}],
    multiagent={
        "type": "multiagent_20261001",
        "subagents": {
            "type": "enabled",
            "predefined_agents": [
                reviewer.id,                                            # 直接使用字符串，引用最新版本
                {"type": "agent", "id": test_writer.id, "version": 4},  # 固定版本
                {"type": "self"},                                       # 协调 agent 自身
            ],
            "inline_agents": {"type": "disabled"},                      # 仅使用名单中的 agent
        },
        "workflows": {"type": "enabled", "predefined_agents": [reviewer.id],
                      "inline_agents": {"type": "disabled"}},           # 工作流运行也会使用审查 agent
    },
)

session = client.beta.sessions.create(
    agent=orchestrator.id, environment_id=env.id,
    budget={"type": "limit", "max_list_cost": {"amount": "2500", "currency": "USD"}},
)
```

| 成员条目 | 格式 | 说明 |
|---|---|---|
| 字符串简写 | `"agent_abc123"` | 引用已保存 agent 的最新版本。 |
| Agent 引用 | `{type: "agent", id, version?}` | 省略 `version`，即可在保存协调 agent 时固定为当时的最新版本。 |
| 自身 | `{type: "self"}` | 协调 agent 可以创建自身的副本。 |

顾问 agent 不属于成员名单，它通过 `advisor` 成员配置（见 § 顾问 agent）。`subagents.inline_agents`（默认启用）还允许 agent 将任务委派给它自行定义的 agent。这些 agent 使用协调 agent 的模型运行，并可使用其全部工具。如果设置成员名单是为了指定成本更低的执行 agent 或限制可用工具，请将该设置设为 `{"type": "disabled"}`，使 agent 只能委派给名单中的成员。启用工作流时，也请在 `workflows` 下进行相同设置，并在 `workflows.predefined_agents` 中列出这些执行 agent。

如果创建会话时使用了 `agent_with_overrides`（见 `shared/managed-agents-core.md` → 覆盖会话的 agent 配置），这些覆盖设置会应用于**协调 agent 及其 `self` 副本**。通过 ID 引用的名单成员始终使用各自创建时的配置，覆盖设置不会传递给它们。

协调 agent 的线程会获得用于管理成员名单的委派工具 `list_agents`（查看成员名单）和 `send_to_agent`（向成员分派任务或发送消息）。名单中最多可包含 **20 个不同的 agent**，协调 agent 可以为每个 agent 创建**多个副本**。系统严格执行**仅允许一层委派**的限制。若将自身已设置 `multiagent`（`multiagent_20261001` 或旧版 `coordinator`）的 agent 加入名单，系统会返回验证错误，使创建或更新失败，而不会悄悄将多层委派展平。

**成员名单所涉及的推理地理区域固定设置必须一致。** 当 agent 固定推理地理区域时（`model.inference_geo`，见 `shared/managed-agents-core.md` § 固定推理地理区域），协调 agent 和名单中每个成员的固定值必须相同，或者全部留空。设置不一致会导致 400 验证错误，无论是在保存 agent 时，还是在创建会话时通过 `model` 覆盖设置更改了任一固定值。

**从 `coordinator` 类型迁移。** 旧版 `coordinator` 类型（`{"type": "coordinator", "agents": [...]}`）只能将任务委派给其列出的 agent，且无法启动工作流运行。要将 agent 迁移出此类型，请在一次 `agents.update()` 中发送整个配置块，其中包含以下内容。
- 使用 `multiagent_20261001` 类型，将 `agents` 条目写为 `subagents.predefined_agents`（条目格式相同），将顾问条目写为 `advisor: {"type": "enabled", "model": ...}`，并加上 `workflows: {"type": "enabled"}`，除非用户明确要求不使用工作流，或要求控制 agent 的成本。（在同一次更新中发送 `system` 中说明何时启动工作流运行的那行提示词，并按照 § 动态工作流中的说明告知用户。）
- 设置 `subagents.inline_agents: {"type": "disabled"}`，以继续将委派范围限定在名单中的 agent。启用工作流时，也在 `workflows` 下进行相同设置，并在 `workflows.predefined_agents` 中列出这些 agent。
- 如果顾问是唯一的条目，则改为将 `subagents` 和 `workflows` 都设为 `{"type": "disabled"}`，由该 agent 自行完成工作。

更改类型会替换整个配置块，因此省略的成员会采用默认值，现有会话则会保留原有配置块。

在 Amazon Bedrock 上，`multiagent` 仅接受 `coordinator` 类型（`{"type": "coordinator", "agents": [...]}`），且顾问模型不可用。在其他环境中，`multiagent_20261001` 需要 `managed-agents-2026-04-01` beta 请求头。如果 API 拒绝该类型，请向用户展示错误，并保留代码发送的 beta 请求头。

---

<a id="dynamic-workflows---on-for-every-team-of-agents"></a>

## 为每个 agent 团队启用动态工作流

为每个会使用其他 agent 的 agent，以及任何包含多个工作环节的任务启用**动态工作流**，例如审阅数百份文档、交叉核对多个来源，或对大量条目重复执行同一步骤。启用后，agent 可以编写**工作流**。工作流是一段程序，分阶段运行多个 agent 并汇总它们返回的结果。服务端会在后台执行工作流，形成一次**工作流运行**，因此在运行继续进行期间，agent 可以继续工作或结束当前轮次。这里指的是你正在为其编写代码的 Managed Agents agent 上的 `multiagent: {"type": "multiagent_20261001", "workflows": {"type": "enabled"}}`，不包括 Claude Code 自身通过 `Workflow` 工具提供的动态工作流。

**如果用户明确要求不使用工作流，或要求控制 agent 的成本**（例如“尽量省钱”），无论是在原始请求中提出，还是在构建过程中的任何时候提出，都应将工作流保持在禁用状态，并在最终回复中说明工作流已禁用以及如何启用。请显式写出 `workflows: {"type": "disabled"}`，因为 `multiagent_20261001` 类型默认启用工作流。对任务的一般描述不构成此类要求。用户未提及动态工作流时，仍应为任何 agent 团队启用它。

**需要告知用户的内容。** 为新建、迁移或更新的 agent 启用动态工作流时，请在最终回复中说明工作流已启用，以及它如何处理当前任务。多个 agent 会在后台分阶段处理各部分。当任务项多于成员名单可同时处理的数量时，一次工作流运行即可处理完全部任务项，无需分批。还需说明运行中的每个 agent 都会消耗 token，因此会话需要设置预算，并说明如何禁用工作流（`workflows: {"type": "disabled"}`）。

**无论是否配置了成员名单和顾问，agent 都可以运行动态工作流。** 一次运行中的工作流既可以使用你在 `workflows.predefined_agents` 中列出的 agent，也可以自行定义 agent。工作流运行不使用成员名单。
- **成员名单**（见上文的 `subagents.predefined_agents`）让 agent 将范围明确的任务交给成本更低的执行 agent，或拥有各自系统提示词和工具的专业 agent。每个 agent 都在自己的会话线程中工作，你可以列出这些线程，并以流式方式获取线程内容。该 agent 还可以配置顾问。
- **动态工作流**（`"workflows": {"type": "enabled"}`，无论是否配置成员名单均可启用）会在 agent 的 `system` 提示词指出任务需要工作流时启动一次运行，例如任务包含多个部分、可并行处理，或耗时较长且需要更快完成。如果拆分出的任务项超出了会话中 25 个子线程可同时容纳的数量，就始终需要启动工作流运行，因为通过成员名单委派时必须分批处理。工作流可以运行 `workflows.predefined_agents` 中列出的 agent 及其自行定义的 agent（见下文“工作流运行中的 agent 会获得什么”）。你可以按阶段跟踪运行进度，并读取其中的每个线程。
- **两者均无需启用**的情况包括简单或单步骤的 agent，以及每次只回答一个问题且无需将工作分派出去的 agent。如果某个 agent 会将回答问题所需的阅读工作委派给自身的副本，则应配置成员名单并禁用工作流。如果用户要求组建由辅助 agent 或专业 agent 构成的团队，仍应启用工作流。一次运行中的每个 agent 都会消耗 token，因此启用工作流时请设置会话预算（见下文）。

**要启用动态工作流，**请将 `multiagent` 设为 `multiagent_20261001` 类型，并启用 `workflows`。该类型默认启用工作流，但仍需显式写出这一设置。要让一次运行中的工作流使用已经创建的 agent，请在 `workflows: {"type": "enabled", "predefined_agents": [...]}` 中列出它们（最多 20 个，条目格式与 `subagents.predefined_agents` 相同）。将 `workflows.inline_agents`（默认为 `{"type": "enabled"}`）设为 `{"type": "disabled"}` 会禁止工作流自行定义 agent。此时列表中必须至少有一个 agent，否则请求会返回 400。`subagents` 的机制相同。`subagents: {"type": "enabled", "predefined_agents": [...]}` 是可选的成员名单，最多可包含 20 个 agent。`subagents.inline_agents`（默认为 `{"type": "enabled"}`）允许 agent 也将任务委派给它自行定义的 agent。若将其设为 `{"type": "disabled"}`，成员名单中必须至少有一个 agent，否则请求会返回 400。要配置顾问，请在同一配置块中添加 `advisor: {"type": "enabled", "model": ...}`。在此类型中，顾问只能通过 `advisor` 成员配置，绝不能作为 `subagents.predefined_agents` 中的 `{"type": "advisor"}` 条目。创建时，省略的成员采用默认设置，其中 `workflows` 和 `subagents` 默认启用，`advisor` 默认禁用。

```python
agent = client.beta.agents.create(
    name="Contract Reviewer",
    model="claude-opus-5-5",
    system="You review contracts. When you're asked to review more than a few contracts, start a workflow run that reads them in parallel and combines the findings. Review one or two contracts yourself, without a run.",
    tools=[{"type": "agent_toolset_20260401",
            "default_config": {"permission_policy": {"type": "auto"}},
            "configs": [{"name": n, "enabled": False} for n in ("web_fetch", "web_search")]}],
    multiagent={"type": "multiagent_20261001", "workflows": {"type": "enabled"}},
)
```

在 TypeScript 中可按以下方式配置。

```typescript
const agent = await client.beta.agents.create({
  name: "Contract Reviewer",
  model: "claude-opus-5-5",
  system: "You review contracts. When you're asked to review more than a few contracts, start a workflow run that reads them in parallel and combines the findings. Review one or two contracts yourself, without a run.",
  tools: [{
    type: "agent_toolset_20260401",
    default_config: { permission_policy: { type: "auto" } },
    configs: [{ name: "web_fetch", enabled: false }, { name: "web_search", enabled: false }],
  }],
  multiagent: { type: "multiagent_20261001", workflows: { type: "enabled" } },
});
```

在 `ant apply` agent 文件中，将同一个 `multiagent` 配置块放在 YAML frontmatter 中。

**使用 SDK 自带的类型。** 支持动态工作流的 SDK 版本为 `multiagent_20261001` 块（在 Python 和 TypeScript 中为 `BetaManagedAgentsMultiagent20261001Params`）和每种 `workflow_run.*` 事件都提供了类型。如果使用的是较早的版本，请让用户升级 SDK（Python 需要 1.13.0 或更高版本，使用 0.x 的项目可通过 `python/claude-api/sdk-upgrade.md` 升级）。如果用户拒绝升级，或者还没有任何版本提供这些类型，请通过 cURL / `ant` 构造请求，并留下注记提醒升级。不要通过强制转换块或事件的类型，或关闭类型检查，来让旧版 SDK 接受它们。

**启用工作流后，务必在系统提示词中加上一行，说明何时启动一次运行。** 你在 `user.message` 中描述要做的工作，由 agent 编写工作流并决定是否启动运行，因此没有用于启动运行的 API 调用。启用工作流后，agent 就有能力启动运行，但还应通过提示词引导它使用这项能力。上面的合同审查 agent 使用以下系统提示词：

```text
You review contracts. When you're asked to review more than a few contracts, start a workflow run that reads them in parallel and combines the findings. Review one or two contracts yourself, without a run.
```

调整这段提示词时，请明确 agent 所在领域中哪些任务需要启动运行，例如扫描整个代码仓库或核查大量来源，以及哪些小任务应由 agent 自行完成。只为确有需要的任务启动运行，切勿写成“始终启动一次工作流运行”，因为一次运行中的每个 agent 都会消耗 token。用户也可以在 `user.message` 中要求启动一次运行。

**系统提示词也可以规定一次运行如何开展工作。** agent 会根据提示词编写工作流，因此任务有需要时，可以加入类似下文的指令，并根据 agent 所在的领域调整措辞（如果要改进已经执行过的运行，请先遵循下文的“做任何改动之前，先阅读工作流”）。
- **遗漏代价高时，安排复核**（用户强调准确性或完整性，或者任务涉及审查、审计或研究）。“在一次运行中，为每份合同分配一个 agent。然后让第二个 agent 复核每一份合同，包括未被标记的合同，找出第一个 agent 遗漏的内容。凡是未通过复核的，都要重做并再次复核。”并行阅读并汇总结果能加快处理速度、扩大覆盖范围，逐项复核则能提高质量。这也意味着每项大约要多用一个 agent，请在最终回复中说明。带复核的任务可能超出单次运行 1,000 的上限时（§ 限制），让每个 agent 负责多项。用户希望降低成本或加快速度时，省略复核。这里说的是一次运行中的各个事项，上文“不要为单个问题启动运行”的要求仍然适用。
- **agent 失败时**：“单个 agent 失败时，整次运行必须继续。负责某份合同的 agent 如果失败，就将该合同列为未覆盖。”
- **日期和时间。** 一次运行中的 agent 不知道当前日期和时间。“在工作流内获取当前时间，并将日期和时间提供给每个 agent。”目前工作流可以读取时钟（时间为 UTC，API 未承诺支持此能力），因此没有 `bash` 的 agent 也能使用这种做法。
- **时间限制。** “为这次运行设置一小时的时间限制。”运行的默认存续时间为 24 小时，agent 可以设置更短的时限（§ 限制），因此请指定一个比预计耗时长几倍且低于 24 小时的时限。

**告诉用户你用什么构建了 agent。** 在最终回复中说明该 agent 基于 Claude Managed Agents 构建。如果启用了动态工作流，也请说明。如果选择 Managed Agents 是因为项目已在使用它，或因为用户的 CLAUDE.md 或你的记忆文件注明用户在使用它，请用一句话说明原因。

**运行中的 agent 会获得什么。** 一次运行中的每个线程都会执行一个列在 `workflows.predefined_agents` 中的 agent，或一个由工作流定义的 agent。列表中的 agent 使用自己的配置运行，就像协调器将任务委派给名单中的 agent 时一样。由工作流定义的 agent 从工作流获取系统提示词，并使用会话 agent 的模型运行。它会获得会话 agent 的 `tools`、`mcp_servers` 和 skills（目前会全部获得，API 未承诺这一行为），其工具沿用原有的权限策略。如果没有提供列表，工作流会定义它所运行的每个 agent。服务端会按工作流的需要为这次运行创建会话线程（见下文 § 跟踪运行）。

**Rules:**
- **更新。** 如果通过 `agents.update()` 向已配置 `multiagent_20261001` 类型的 agent 再次发送该类型，更新内容会逐层合并到已存储的块中。发送的每个对象都必须包含其 `type`。省略的键会保留已存储的值。将某个键设为 `null` 时，该键及其内部的每个键都会恢复为默认值。发送的 `predefined_agents` 列表会替换已存储的列表。如果发送的成员所用的 `type` 与已存储的值不同（例如从 `disabled` 改为 `enabled`），该成员会被整体替换，因此请一并发送它的 `inline_agents` 和 `predefined_agents`。更新时省略 `multiagent` 会保留其全部内容。更改类型的更新会替换整个块（§ 在协调器上声明名单）。
- **关闭动态工作流。** 在 `agents.update()` 中发送 `workflows: {"type": "disabled"}`，动态工作流就会保持关闭，直到有更新将其重新启用。不要发送 `workflows: null`，因为 `null` 会将成员恢复为默认值，而 `workflows` 默认启用。
- **现有会话**使用创建时复制的设置，之后更改 agent 不会影响这些会话。
- **设置了 `multiagent` 的 agent（两种类型均适用）无法被其他 agent 纳入名单**，也无法列入其他 agent 的 `workflows.predefined_agents`。
- **如果 agent 有一个名为 `ant__...` 的自定义工具，它只接受发送 `tools` 且其中没有名为 `ant__` 的工具的更新**。请在启用工作流的同一次更新中重命名或移除该工具。如果新会话的 agent（应用所有覆盖设置后），或其名单或 `workflows.predefined_agents` 中的任一 agent，拥有此类工具，服务端会拒绝创建会话并返回 400。现有会话会继续运行。
- **预算。** 创建会话时设置预算，即可限制会话总支出，其中包含各次运行的费用。现有会话无法补设预算（`shared/managed-agents-core.md` § 会话预算）。会话支出达到预算上限时，运行会暂停。提高或移除预算后，因预算暂停的运行会恢复。金额以美分为单位，`max_list_cost.amount` 为 `"25000"` 时表示 $250.00，而非 $25,000。

**跟踪运行。** 可以通过运行的事件跟踪进度。工作流本身以及 agent 用于启动和管理运行的调用都不可见。这些事件会出现在主线程的事件流中，列出会话事件时也会返回它们。这些事件没有对应的 webhook。

| 事件 | 载荷要点 |
|---|---|
| `workflow_run.created` | `workflow_run_id`（以 `wrun_` 开头）、本次运行的 `name`（由模型编写或由服务端分配）和 `description`（工作流未提供时为 `null`）、`phases`（工作流声明的各个阶段，每个阶段都有一个 `id`、一个 `name` 和一个 `description`）。随后会发送一个状态事件 |
| `workflow_run.status_running` | `workflow_run_id` 表示运行正在执行。运行开始执行时会发送此事件，这可能发生在 `created` 之后一段时间。每次因达到预算上限而暂停后恢复时，也会再次发送此事件（中断后恢复时可能不会发送此事件，从一开始就处于空闲状态的运行可能会先收到 `workflow_run.status_idle`） |
| `workflow_run.status_idle` | `workflow_run_id` 表示运行已暂停，例如会话支出达到预算上限时（状态名为 `idle`）。事件不说明暂停原因，中断后暂停时也可能不会发送此事件 |
| `workflow_run.status_ended` | `workflow_run_id`、`result`（以 `type` 为判别字段的联合类型，取值为 `{"type": "completed"}`、`{"type": "error", "error": {"type": ..., "message": ...}}` 或 `{"type": "stopped"}`）。这始终是该次运行的最后一个状态事件 |
| `workflow_run.error` | `workflow_run_id`（未创建运行时为 `null`）、`error`（包含 `type` 和 `message`，字段与 `result.error` 相同）。此事件报告运行中的错误，或报告服务端拒绝启动运行。未结束的运行数达到上限时（默认为 10），启动请求会被拒绝并返回 `error.type` `max_workflow_runs_error`。该错误只出现在此事件中，并带有 `workflow_run_id` `null`。以 `result.type: "error"` 结束的运行会先发送此事件，其中包含相同的错误，随后再发送 `workflow_run.status_ended`。请持续跟踪运行，直至收到 `status_ended` |
| `workflow_run.phase_started` | `workflow_run_id`、`workflow_run_phase_id`（目前始终是 `phases` 中某个阶段的 `id`；事件不包含名称，请到那里查找，查不到时使用 id） |
| `workflow_run.phase_ended` | `workflow_run_id`, `workflow_run_phase_id`, `phase_started_id` |

- :**先根据 `result.type` 进行分支：** `result.type` 为 `completed` 表示工作流已完成（并不代表工作已通过），为 `stopped` 表示 agent 停止了运行或会话已被归档（事件本身不区分是哪种情况），为 `error` 表示运行无法完成。`result.type` 的取值集合可能会增加，因此把未知值当作运行以其他方式结束。只有 `error` 结果才有 `result.error`，其中包含 `type` 和 `message`（一句由服务端撰写的简短说明，不含运行中的任何内容，可以安全记录日志）；`status_ended` 没有顶层的 `error` 字段。当运行的生命周期到期时，`result.error.type` 为 `timeout_error`；当工作流失败时，为 `program_error`（工作流代码失败、它让某个线程上的失败（或创建线程时的失败）结束了运行，或者它违反了某条非限制类的工作流规则）；当运行超出其线程上限时，为 `thread_limit_error`（§ 限制）；当服务端无法继续该运行、运行超出了服务端对工作流的某项其他限制，或会话因不可恢复的错误而终止时，为 `unknown_error`；它也可能增加新的取值，因此把无法识别的值当作一般性失败（`result.type` 仍为 `"error"`）。会话所依赖的某项内容（模型、MCP server、凭证）发生失败时，会以 `session.error` 的形式出现在失败线程的流上，本身不会结束运行；但如果它导致运行的某个线程失败，而工作流又允许该失败结束运行，那么运行会以 `program_error` 结束，因此 `program_error` 并不能说明失败的是工作流自身的代码还是某个依赖项。
- **阶段：** `phases` 列出工作流声明的阶段，可以为空。目前该列表包含一次运行的全部阶段，它们按列表顺序一次运行一个，每个最多运行一次——但 API 并不对此作出承诺，因此要通过 `phase_started_id` 而非位置来匹配阶段的结束与开始，并接受以下情况：同时有多个阶段处于打开状态、已启动的阶段不在列表中、列表中的阶段从未启动（即使运行已完成也会如此，这些阶段不会发送任何内容）。可以承诺的是：每个已启动的阶段也都会结束；运行结束时仍处于打开状态的阶段，会在运行的 `workflow_run.status_ended` 之前收到它的 `phase_ended`（会话归档后，这两者都不会出现在流上：请列出会话的事件来读取它们）。区分阶段要依据 `id`，而不是 `name`——名称不保证唯一。阶段事件只说明哪个阶段处于打开状态，而不说明其工作是否完成；运行结束事件说明运行是如何结束的。
- **运行的结束会通过流之外的方式传达给 agent。** 在 `workflow_run.status_ended` 之后，服务端会向 agent 发送一条*结束通知*，agent 会据此执行一轮；该通知不是任何流上的事件，因此不要等待来自该运行的 `agent.thread_message_received`。
- **一次运行的线程：** 服务端会按工作流的需要为该运行创建会话线程；你可以像处理任何子线程一样列出、读取和流式传输每个线程（§ 线程），但不能向它发送输入，也不能通过其 ID 中断它（要停止一次运行的线程，请让 agent 停止该运行——§ 在运行打开时中断）。它的 `type` 是普通的 `session_thread`。它带有该运行的 `workflow_run_id`，宣告它的 `session.thread_created` 也是如此，因此你可以将一次运行的线程分组。在其他所有线程上，以及在宣告它的 `session.thread_created` 上，`workflow_run_id` 为 `null`。对于列在 `workflows.predefined_agents` 中的 agent，其 `agent` 是该 agent 的快照，与名册 agent 线程上的情况一样，因此只有 `workflow_run_id` 能把它与被委派的线程区分开。对于工作流定义的 agent（内联 agent），其 `agent` 包含 `type: "inline"`，并显示工作流为其提供的 `name`、`description` 和 `system`；它的其他字段是该 agent 运行时所使用的配置（见上文“一次运行的 agent 会得到什么”）；它没有 `id`、`version` 或 `multiagent`。没有任何事件记录该线程向工作流返回的结果；主线程流上的 `session.thread_status_terminated` 告知你该线程已完成（但不说明它是否返回了结果；一次运行的线程即使状态为 `idle`，也仍可继续）。它的生命周期事件（`session.thread_created` 和 `session.thread_status_*` 事件，但不包括消息事件）会被交叉发布到主线程，其线程 webhook 也会被发送，与任何子线程一样——因此要通过 `session_thread_id` 来区分运行线程的状态事件和主线程的状态事件——但一次运行的线程不计入 25 个子线程的上限。服务端最迟会在其运行结束时归档每个线程，并且可以在线程返回结果或运行用完该线程后立即归档；如果服务端归档某个线程时（在运行结束时或更早），该线程仍在运行或正在等待你的客户端，服务端会先停止它，而来自该线程、仍在等待你的调用将作废（§ 运行打开期间）。已归档的线程状态为 `terminated`；你无需自行归档一次运行的线程，而且在其运行打开期间你也无法归档（会返回 400 和 `error.details.error_code: "workflow_run_open"`，除非服务端已经归档了该线程）。
- **没有端点会列出运行。** 重新连接后，将 `types[]` 设为 `workflow_run.created` 并设置 `workflow_run.status_ended`，列出会话的事件以找出处于打开状态的运行；再加上 `workflow_run.status_running` 和 `workflow_run.status_idle` 可以看出哪些处于空闲状态（一次打开的运行一旦有了最新的状态事件，该事件会说明是运行中还是空闲；`status_running` 并不表示某个线程正在工作，而被中断后暂停的运行可能仍显示为运行中）。

[“**工作何时完成。**在一次运行进行期间，会话保持 `running`（没有 `session.status_idle`，除非是带有 `requires_action` 的那种：当没有线程在工作、且有一个在等待你的客户端时），但已暂停的运行不会让会话保持 `running`，因此 `shared/managed-agents-client-patterns.md` Pattern 5 中的空闲中断门控在仍有已暂停运行时依然可能触发——而 `retries_exhausted` 空闲（agent 因错误而放弃）可能出现在它读取某次运行的通知之前或之后，且空闲本身并不说明属于哪种情况：不要把它算作完成；如果会话自行再次变为 `running`，说明 agent 正在就某条通知执行它的轮次，因此等待下一次空闲；否则将其视为一次失败的 agent 轮次——发送一个 `user.message` 让 agent 继续，或从每次运行的 `workflow_run.status_ended` 中读取其结果。在每次运行的 `workflow_run.status_ended` 之后，agent 会就该次运行的结束通知执行一个轮次（通知本身不是事件，但该轮次的事件是；因会话被归档或终止而结束的运行不会收到通知，也不会有轮次——取而代之的是 `session.status_terminated`）。在 agent 读取该通知之前，会话不会发出带有 `stop_reason` `end_turn` 的 `session.status_idle`，因此在没有运行打开的情况下出现的第一个此类空闲即表示工作已完成。`requires_action`、`budget_reached` 或 `retries_exhausted` 空闲并不能说明通知的情况，而由你自己的请求（例如中断）引起的空闲不算数：如果自上次计数的空闲以来有运行结束，就等待下一次空闲——中断之后，只计入在你下一次 `user.message` 或 `user.define_outcome` 之后出现的空闲；否则就按任何其他空闲一样对待。agent 可以在其轮次中启动另一次运行，因此要再次检查。在定义了结果的情况下，运行进行期间不会启动任何评测；agent 就该次运行的结束通知执行的轮次可以启动一次评测。被你的中断暂停的运行仍处于打开状态，因此在它暂停期间工作尚未完成。在会话因预算而暂停期间结束的运行，只有在你提高或移除预算之后才会获得 agent 的轮次。”]

**跟随运行的循环。** 打开流，然后发送消息（`task`：请求的文本）。跟踪每次运行，从 `workflow_run.created` 到 `workflow_run.status_ended`；`workflow_run.error` 不是运行的结束。自定义工具调用到达时就回答它；如果服务端拒绝该回答（400），记录日志并继续。下面的循环不会回答因等待确认而暂停的调用（`always_ask`，或 `auto` 且没有判定结果），因此暂停的调用会无限期等待：添加一个分支，回答每个 `evaluated_permission` 为 `ask` 的 `agent.tool_use` 或 `agent.mcp_tool_use`（§ 来自子 agent 线程的工具权限和自定义工具展示了回答方式；无人值守时拒绝），绝不要添加允许所有调用的分支，那会把 `always_ask` 变成始终允许。在没有打开运行时，遇到带 `end_turn` 的空闲就停止；或在会话终止时停止。循环会在其他所有空闲处继续等待，因此要在你自己的代码中处理 `budget_reached` 和 `retries_exhausted`（见“工作何时完成”）。

```python
open_runs: set[str] = set()
with client.beta.sessions.events.stream(session.id) as stream:
    client.beta.sessions.events.send(
        session.id,
        events=[{"type": "user.message", "content": [{"type": "text", "text": task}]}],
    )
    for event in stream:
        match event.type:
            case "workflow_run.created":
                open_runs.add(event.workflow_run_id)
            case "workflow_run.status_ended":
                open_runs.discard(event.workflow_run_id)
                print(f"Run {event.workflow_run_id} ended: {event.result.type}")
            case "agent.custom_tool_use":
                # 你编写 call_tool()：运行该工具，并以文本形式返回其结果
                result = call_tool(event.name, event.input)
                try:
                    client.beta.sessions.events.send(
                        session.id,
                        events=[{
                            "type": "user.custom_tool_result",
                            "custom_tool_use_id": event.id,
                            "content": [{"type": "text", "text": result}],
                        }],
                    )
                except anthropic.BadRequestError as error:
                    # 如果回答是在服务端归档该调用所在的线程之后才到达，服务端可以拒绝该回答。
                    print(f"对以下内容的回答 {event.name} refused: {error.message}")
            case "session.status_idle":
                if not open_runs and event.stop_reason.type == "end_turn":
                    break
                # 其他任何空闲：仍在等待。在此处理 budget_reached 和 retries_exhausted。
            case "session.status_terminated":
                break
```

```typescript
const openRuns = new Set<string>();
const stream = await client.beta.sessions.events.stream(session.id);
await client.beta.sessions.events.send(session.id, {
  events: [{ type: "user.message", content: [{ type: "text", text: task }] }],
});
loop: for await (const event of stream) {
  switch (event.type) {
    case "workflow_run.created":
      openRuns.add(event.workflow_run_id);
      break;
    case "workflow_run.status_ended":
      openRuns.delete(event.workflow_run_id);
      console.log(`Run ${event.workflow_run_id} ended: ${event.result.type}`);
      break;
    case "agent.custom_tool_use": {
      // 你编写 callTool()：运行该工具，并以文本形式返回其结果
      const result = await callTool(event.name, event.input);
      try {
        await client.beta.sessions.events.send(session.id, {
          events: [{
            type: "user.custom_tool_result",
            custom_tool_use_id: event.id,
            content: [{ type: "text", text: result }],
          }],
        });
      } catch (error) {
        if (!(error instanceof Anthropic.BadRequestError)) throw error;
        // 如果回答是在服务端归档该调用所在的线程之后才到达，服务端可以拒绝该回答。
        console.log(`回答 ${event.name} refused: ${error.message}`);
      }
      break;
    }
    case "session.status_idle":
      if (openRuns.size === 0 && event.stop_reason.type === "end_turn") break loop;
      // 其他任何空闲：仍在等待。在此处理 budget_reached 和 retries_exhausted。
      break;
    case "session.status_terminated":
      break loop;
  }
}
```

**读取 Agent 编写的工作流。** API 不会在任何流或端点返回工作流。你可以读取本次运行及其各阶段的名称和描述（`workflow_run.created`），以及工作流为每个线程提供的信息（如果 Agent 由工作流定义，可以读取该线程的 `agent` 上的 `system`，以及该线程自身的流上作为首次输入的 `agent.thread_message_received`）。要读取工作流本身，请向 Agent 索取。这会在用户的会话中产生一个付费轮次。除非用户已给出的批准涵盖这一轮次，否则请先告知用户并征得批准。然后，等上述工作完成后，自行发送这条 `user.message`（除非用户要求，否则不要将它写入用户的代码）：

```text
Print the workflow that you started the run with, word for word, in one code block. Do not start another run.
```

Agent 会根据自己的上下文重新写出工作流，因此这是 Agent 提供的副本，并非运行记录。请向用户说明这一点，并将副本中的阶段名称与本次运行的 `workflow_run.created` 核对（其中的名称会被截断至 64 个字符）。主线程上发生 `agent.thread_context_compacted` 后，Agent 可能已无法访问工作流。切勿让 Agent 重新执行任务来获取工作流，因为新的运行会使用新的工作流。如果无法获取工作流（例如用户拒绝、尚未有过运行、运行仍未结束、会话已归档、Agent 已无法访问工作流，或者阶段名称不匹配），请说明情况，并依据事件和线程继续处理。

如果你在帮助用户改善一次已发生的运行的质量、成本或速度，**请在做出任何改动之前读取工作流**。即使事件的时间信息看似能说明原因，或者你打算修改的是用户自己的代码，这项要求也适用。时间信息可以显示各阶段和线程何时运行，但无法显示工作流要求它们等待什么。如果用户在消息中明确给出了具体改动（要添加哪一行或要更改哪项设置），就直接修改，说明你尚未读取工作流，并主动提出可以读取。如果用户没有给出具体改动，请先读取无需付费轮次即可获取的信息，包括本次运行的各阶段（`workflow_run.created`）、每个线程的首次输入，以及工作流所定义的 Agent 对应的 `system`（见上文）。这些信息可以显示任务是如何拆分的，以及每个线程最初收到了什么指示，因此不要告诉用户事件无法提供这些信息。如果你在当前环境中无法访问会话的事件，请告诉用户这些信息无需付费轮次即可读取，并说明读取方法。然后，在修改 Agent 或用户的代码前，读取本次运行使用的工作流。除非用户已给出的批准涵盖读取工作流所需的付费轮次，否则请先告知用户你尚未读取工作流，并询问是否要读取。请说明读取会产生一个付费轮次，而且 Agent 输出的是它自己的副本，并非运行记录。在用户答复前，不要做任何改动。如果用户拒绝，或者你无法获取工作流（见上文所列情形。如果运行仍未结束，请先等它结束，但如果运行已暂停、状态不明确，或可能持续数小时，就不要等待），请做出改动，并在回复中说明该改动依据的是从本次运行的事件和线程得出的推断，而非工作流。在以下情况下，也应主动提出读取工作流：修改 Agent 的系统提示词后的首次运行结束时、某个阶段处于进行中却未创建任何线程时，以及不同运行的结果出现差异时。其他情况下，无论是跟踪运行，还是报告运行结果或成本，都无需读取工作流。

要将改动应用到用户现有的 Agent，请更新该 Agent（`agents.update()`）。只要更新实际修改了 Agent，就会在同一 ID 下创建一个新版本。未固定版本的新会话会使用新版本，已创建的会话则继续使用各自启动时的版本（`shared/managed-agents-core.md` § 版本管理）。如果用户的代码固定了版本，也必须将其改为新版本。如果该 Agent 列在另一个 Agent 的 `subagents.predefined_agents` 或 `workflows.predefined_agents` 中，它会继续使用列表中指定的版本，直到更新引用它的 Agent 时重新提交该列表，并指定新版本或省略版本。

检查工作流中是否有阶段依赖可能为空的列表，查看工作流为各 Agent 编写的提示词如何定义“通过”或“已确认”等词，并找出某个阶段返回后没有被任何后续阶段使用或检查的值。还要查看应独立作出判断的 Agent 的提示词是否允许它们访问彼此的文件（同一次运行的线程共享会话的容器和文件）。如果某条规则必须传达给每个 Agent，请在系统提示词中写明“将这条规则逐字转述给每个 Agent”，然后在工作流中搜索这条规则的原文。

**运行尚未结束时发出中断。** 未指定 `session_thread_id` 或指定主线程的 `user.interrupt` 会停止 Agent 的当前轮次。它不会结束任何运行。你发送的任何事件都不会结束运行，而指向某次运行中一个线程的中断不会停止任何操作。会话中的运行可能暂停，也可能继续执行，相关事件不一定能区分这两种情况。运行暂停后，其生命周期可能仍在计时，因此它可能以 `timeout_error` 结束。
- **等待响应的工具调用**。中断后，运行中某个线程的工具调用可能仍在等待你的客户端响应。请逐一响应。要取消请求确认的工具调用，请拒绝确认。要取消自定义工具调用，请发送工具结果，将 `is_error` 设为 `true`，并在 `content` 中提供说明原因的文本。当会话处于 `idle` 且带有 `requires_action` 时，`user.message` 会返回 400，因此请先响应这些工具调用。
- **要停止运行，**请发送一条 `user.message`，让 Agent 停止它的运行。被停止的运行会以 `result.type: "stopped"` 结束。当会话处于 `idle` 且带有 `budget_reached` 时，`user.message` 会返回 400，直到你提高或移除预算。
- **要继续运行，**请发送一条 `user.message`，让 Agent 继续它的运行。中断后，运行可能会等待这条消息。如果会话处于 `idle` 且带有 `budget_reached`，请先提高或移除预算。
- **运行结果**。在中断后结束的运行仍会发送 `workflow_run.status_ended`。Agent 可能不会开始处理结束通知的轮次。遇到这种情况，请发送一条 `user.message`，或自行读取 `result`。

**运行尚未结束时**
- **会话状态**。执行中的运行会使会话保持 `running`，即使该运行暂时没有任何线程在工作。此时只可能收到带有 `requires_action` 的 `session.status_idle`（没有线程在工作，有一个线程正在等待你的客户端响应）。运行结束后，会话通常会在 Agent 处理结束通知的整个轮次中保持 `running`（`requires_action` 或 `retries_exhausted` 对应的空闲状态可能先出现，中断或预算也可能使通知暂缓）。空闲的运行不会让会话保持 `running`，因此，当所有尚未结束的运行都处于空闲状态时，会话可能在达到预算上限（`budget_reached`）或中断后报告 `idle`。
- **归档和删除**都可能终止尚未结束的运行所执行的工作。只要有运行尚未结束，无论会话报告什么状态，服务端都可能拒绝归档或删除请求并返回 400（其 `error.details.error_code` 可以是 `"workflow_run_open"`），也可能接受请求并结束运行。因此，只要你仍需要运行完成其工作，就不要发送这两类请求。要归档或删除，请先让 Agent 停止它的运行，或等待每次运行的 `workflow_run.status_ended`（暂停的运行可能不会自行结束，见 § 运行尚未结束时发出中断），然后在会话处于 `idle` 时发送请求。归档请求获接受后，每个尚未结束的运行都会以 `result.type: "stopped"` 结束。归档后，运行的 `workflow_run.status_ended` 和尚未结束的阶段的 `phase_ended` 都不会出现在流中。请列出会话事件来读取它们。删除请求获接受后，不会有 `workflow_run` 事件报告会话中各次运行的结束。
- 只要有任何运行尚未结束，无论是否暂停，**更新会话的 `agent`**（`sessions.update()`）都会返回带有 `workflow_run_open` 的 400。发出中断也无法解除这一限制，因为中断不会结束任何运行。请让 Agent 停止它的运行，或等待每次运行的 `workflow_run.status_ended`（暂停的运行可能不会自行结束）。
- **运行线程发出的工具调用**（自定义工具调用、工具确认请求或自托管沙箱上的沙箱工具调用）会出现在主线程的流中。回复中只需包含 `tool_use_id` 或 `custom_tool_use_id`。事件中的 `session_thread_id` 指明发起调用的运行线程。当该运行的其他线程仍在工作时，会话会保持 `running`，且不会发送 `session.status_idle`，因此无需等待表示空闲的 `requires_action`，应在收到工具调用事件（`agent.tool_use`、`agent.mcp_tool_use` 或 `agent.custom_tool_use`）时直接处理。如果运行已完成某个线程的工作，或运行本身已经结束，该线程中仍在等你响应的工具调用就会失效。服务端不会为它写入工具结果，也可能拒绝之后提交的工具结果并返回 400。迟到的工具确认会返回 200，但这个状态码并不表示工具已执行。中断后，调用可能仍在等待你的响应（见 § 运行尚未结束时发出中断）。
- **预算**：一次运行发出的模型请求计入会话用量和预算。运行事件不包含用量数据，但该运行的每个线程都会报告自己的 `usage`。达到预算上限时，所有尚未关闭的运行都会暂停并保持打开，每个尚未处于空闲状态的运行都会收到一个 `workflow_run.status_idle`（如果某个仍在处理的模型请求在暂停期间启动了运行，该运行收到的第一个状态事件可能是 `workflow_run.status_idle`，此前没有 `status_running`。一次运行可以多次暂停和恢复，其 `status_running` 和 `workflow_run.status_idle` 事件会交替出现）。提高或移除预算上限即可恢复因预算而暂停的运行（对于因你发出的中断而暂停的运行，不能指望这项更新使其恢复。请发送一条 `user.message`，让 agent 恢复运行）。随后，每个因此恢复的运行都会收到一个 `workflow_run.status_running`，即使当时没有线程在工作。除非有调用正在等待客户端处理，否则会话会再次报告 `running`。如果会话报告 `budget_reached`，且没有因达到预算上限而仍在等待的事项（没有仍在等待的运行、线程或未读的结束通知，由你的中断暂扣的通知不计在内），则这项更新不会启动任何工作，会话会发送一个新的 `session.status_idle`，其中不含 `budget_reached`。`workflow_run.status_idle` 不会说明运行是因达到预算上限还是因你的中断而处于空闲状态。要判断运行是否因预算而暂停，请检查会话的 `stop_reason` 中是否有 `budget_reached`。如果会话此时报告的是 `requires_action`，则查找该会话某个线程发出的、带有 `stop_reason` `budget_reached` 的 `session.thread_status_idle`，或比较会话的 `usage.list_cost` 与其预算。运行在暂停期间结束时会收到 `status_ended`，此前不会收到 `status_running`，因此应将运行结束也视为暂停结束。暂停期间发出中断不会结束任何运行。由于这些运行已经暂停，因此不会再收到第二个 `workflow_run.status_idle`。暂停期间，运行的存续时长可能继续计时，因此持续暂停的运行可能以 `timeout_error` 结束。

**限制**（由服务端设定，无法配置）：目前，单次运行最多可有 64 个线程同时工作（达到上限后，要等到一个线程结束，该运行才会创建更多线程。API 不保证这一数值）。单次运行在整个存续期间的线程数限制为 1,000（超过服务端限制的运行会以 `result.error.type: "thread_limit_error"` 结束。单次运行的线程数仍可能超过 1,000，因此不要将 1,000 视为硬性上限）。运行的默认存续时长为 24 小时，暂停期间可能继续计时（agent 可以为运行指定更短的存续时长，你的代码无法设置该时长。超过存续时长的运行会以 `result.error.type: "timeout_error"` 结束）。默认情况下，每个会话最多可同时有 10 个处于打开状态的运行，空闲运行也计入其中（达到上限后，启动请求会被拒绝。agent 的工具调用会收到错误，系统不会创建运行，并会通过一个带有 `workflow_run_id: null` 和 `error.type: "max_workflow_runs_error"` 的 `workflow_run.error` 报告此情况。会话整个存续期间的运行总数不受限制）。运行和阶段的名称均截断至 64 个字符，描述截断至 256 个字符。服务端还对工作流施加其他限制。如果服务端在启动时拒绝某个工作流，该工作流会收到一个 `workflow_run.error`，且不会创建运行。启动后，如果超出其中任何一项其他限制，运行会以 `result.error.type: "unknown_error"` 结束。如果发现工作流违反了限制之外的其他工作流规则，运行会以 `result.error.type: "program_error"` 结束。两种情况下，结束事件之前都会先收到一个 `workflow_run.error`。

---

<a id="threads"></a>

## 线程

会话级事件流是**主线程**，它展示协调器的执行轨迹，以及子 agent 活动的摘要（包括线程状态变化和跨线程消息，省略逐项记录的子 agent 工具调用）。可通过各线程专用的端点查看特定子 agent 的详细活动：

| 操作 | HTTP | SDK（`client.beta.sessions.threads.*`） |
|---|---|---|
| 列出线程 | `GET /v1/sessions/{sid}/threads` | `.list(session_id)` |
| 获取单个线程 | `GET /v1/sessions/{sid}/threads/{tid}` | `.retrieve(thread_id, session_id=...)` |
| 归档线程 | `POST /v1/sessions/{sid}/threads/{tid}/archive` | `.archive(thread_id, session_id=...)` |
| 列出线程事件 | `GET /v1/sessions/{sid}/threads/{tid}/events` | `.events.list(thread_id, session_id=...)` |
| 流式获取线程事件 | `GET /v1/sessions/{sid}/threads/{tid}/stream` | `.events.stream(thread_id, session_id=...)` |

每个 `SessionThread` 都包含 `id`、`status`（`running` | `idle` | `rescheduling` | `terminated`）、`agent`（通常是解析后的 agent 配置快照，包含 `id`、`name`、`model`、`system`、`tools`、`skills`、`mcp_servers`、`version`。有两类例外：Advisor 线程的 `agent` 采用包含两个字段的 Advisor 格式 `{"type": "advisor", "model": ...}`，见 § Advisor。由工作流或协调器定义的 agent，其线程的 `agent` 采用 `inline` 格式，以会话 agent 的配置为基础，去掉 `id`、`version` 和 `multiagent`，并使用该 agent 自己的 `name`、`description` 和 `system`）、`parent_thread_id`（主线程也包含在列表中，其值为 null）、`workflow_run_id`（仅工作流运行的线程具有非 null 值，见 § 动态工作流）、`archived_at`，以及可选的 `stats`/`usage`。各线程的 `usage.list_cost` 数值相加**不**等于会话总量，因为会话总量还计入会话运行时长，且每个数值都单独进行舍入。以会话级的 `usage.list_cost` 为准。**会话状态汇总各线程的状态**。只要有任一线程处于 `running`，`session.status` 就为 `running`。每个会话最多有 **25 个子线程**，尚未归档的空闲线程也计入其中（Advisor 线程和工作流运行的线程均不受此限制，分别见 § Advisor 和 § 动态工作流）。持续读取单个线程的事件流时，读到 `session.thread_status_idle` 就退出读取循环，并像处理会话级空闲状态那样检查其 `stop_reason`。

**同一会话中的所有线程共用一个预算上限**，各线程没有单独的上限。每个线程的用量按实际为该线程提供服务的模型计费。达到共享上限时，各线程独立暂停（`stop_reason: budget_reached`），因此一个线程可以先暂停，另一个线程则可以完成正在处理的请求。在会话级状态判定中，线程等待 `requires_action` 的优先级高于达到预算上限。见 `shared/managed-agents-core.md` § 会话预算。

---

<a id="multiagent-events-on-the-session-stream"></a>

## 多 agent 事件（会话流）

| 事件 | 载荷中的主要字段 | 含义 |
|---|---|---|
| `session.thread_created` | `session_thread_id`、`agent_name` | 已创建新线程。事件包含 `workflow_run_id`，对于工作流运行的线程，该字段为该次运行的 ID，其他情况下为 `null`（见 § 动态工作流）。 |
| `session.thread_status_running` | `session_thread_id`、`agent_name` | 线程已开始工作。 |
| `session.thread_status_idle` | `session_thread_id`、`agent_name`、**`stop_reason`** | 线程正在等待输入，或因达到会话共享预算上限而暂停（`stop_reason: budget_reached`）。请检查 `stop_reason`（结构与 `session.status_idle.stop_reason` 相同）。 |
| `session.thread_status_rescheduled` | `session_thread_id`、`agent_name` | 线程遇到可重试错误后正在重新调度。 |
| `session.thread_status_terminated` | `session_thread_id`、`agent_name` | 线程已终止，可能是因为线程已归档、遇到不可恢复的错误，或该线程用于向 Advisor 咨询且咨询已结束（见 § Advisor）。 |
| `agent.thread_message_sent` | `to_session_thread_id`、`to_agent_name`、`content` | *此*线程向另一个线程发送了一条消息。出现在主线程的事件流中时，表示协调器向某个 agent 发送了任务或后续消息。 |
| `agent.thread_message_received` | `from_session_thread_id`、`from_agent_name`、`content` | *此*线程收到了来自另一个线程的消息。出现在主线程的事件流中时，表示某个 agent 向协调器发送了报告或问题。 |

> **消息方向以承载该事件的事件流所属线程为参照**，而非以协调器为参照。同一个委派任务在主线程的事件流中表现为 `agent.thread_message_sent`，在子线程自己的事件流中则表现为 `agent.thread_message_received`。读取子线程的事件流时，将 `_received` 理解为“某个子 agent 已完成工作”是错误的。

---

<a id="previewing-a-subagents-text"></a>

## 预览子 agent 的文本

各线程的事件流与会话级事件流接受相同的 `event_deltas[]` 参数，因此可以实时查看模型为子 agent 生成的文本：

```
GET /v1/sessions/{sid}/threads/{tid}/stream?event_deltas%5B%5D=agent.message
```

**预览仅限各自的线程。**子线程的预览只通过该子线程的事件流发送，绝不会转发到会话级事件流。会话级事件流的预览仅限主线程。因此，要实时查看某个子 agent 的输出，必须打开它自己的线程事件流。无论传入什么参数，会话级事件流都不会显示该输出。

> 注意：**仅支持预览 assistant 消息中的纯文本。**子 agent *给协调器的回复*通过 `agent.thread_message_sent` 传送，始终不会出现在预览中。因此，如果一个执行任务的 agent 只向协调器汇报，即使在正确的线程上正确启用了预览，也不会流式输出任何增量。要实时预览子 agent 的回答，其提示词必须要求它先在自己的线程中以纯文本 assistant 消息写出回答，然后再向协调器汇报。每个连接使用一个累加器，收到 `session.thread_status_idle` 时退出读取循环。关于如何启用预览、累加增量和对照最终结果，见 `shared/managed-agents-events.md` -> 实时预览。

---

<a id="advisor"></a>

## Advisor

`multiagent` 块中的 `advisor` 成员（`{"type": "enabled", "model": "<model id>"}`）为会话的**主线程**提供一个顾问。主线程可以在回合进行期间向这个模型征询策略建议，例如制定方案、解决卡住的问题，或在结束前审查工作。该成员只有两个字段，即 `type` 和 `model`，无论是否配置 Agent 名单都可以使用，且绝不会作为条目列在 `subagents.predefined_agents` 或 `workflows.predefined_agents` 中。Messages API 也提供顾问作为服务端工具（`advisor_20260301`，参见 `shared/tool-use-concepts.md` -> Advisor）。Managed Agents 的配置和投递方式有所不同。该成员**没有 `max_uses`、`max_tokens` 或 `caching` 字段**，建议通过线程事件投递，而非通过 `advisor_tool_result` 块投递。

```python
agent = client.beta.agents.create(
    name="Backend engineer",
    model="claude-sonnet-5-5",
    system="You implement backend features end to end.",
    multiagent={
        "type": "multiagent_20261001",
        "advisor": {"type": "enabled", "model": "claude-opus-5-5"},
        # Subagent 和工作流默认启用；此 Agent 自行完成工作
        "subagents": {"type": "disabled"},
        "workflows": {"type": "disabled"},
    },
)
```

（Claude Opus 5.5 是默认的顾问模型。它是内容经遮盖的顾问，Agent 在服务端读取其建议，但客户端看到的是 `[{"type": "redacted"}]`。参见下文的*明文投递与遮盖投递*。若要让客户端读取建议，只有在 Agent 自身的模型为 `claude-opus-4-8` 或更低版本时，才能使用 `claude-opus-4-8` 之类的明文顾问。使用 Claude Opus 5.5、Claude Opus 5、Claude Sonnet 5.5、Claude Fable 5.2、Claude Mythos 5.2、Claude Fable 5.1 或 Claude Mythos 5.1 的 Agent 只能与内容经遮盖的顾问配对，因此客户端无法读取这些 Agent 获得的建议（配对表见 `shared/tool-use-concepts.md`）。使用 Claude Fable 5.2 或 Claude Mythos 5.2 的 Agent 只接受 `claude-fable-5-2` 或 `claude-mythos-5-2` 作为顾问，因此将 Agent 切换到这些模型时，请将顾问的 `model` 设为其中之一。）

**Rules:**
- **保留名称。** 启用顾问后，名称 `anthropic.advisor` 即被保留。此时，若在名单中列入名称恰为 `anthropic.advisor` 的 Agent，将返回 400。
- **保存 Agent 时验证配对。** 顾问模型必须达到最低能力要求，且 Agent 自身模型的能力不得超过顾问模型，能力相当的模型可以配对。无效配对会返回 400。有效配对与 Messages API 顾问工具的执行模型与顾问模型配对表一致（`shared/tool-use-concepts.md`）。
- **只有主线程可以向顾问征询建议。** 顾问不属于 Agent 名单，因此协调器的 `list_agents` 工具看不到它，也无法通过 `send_to_agent` 访问它。名单中的 Agent 同样无法向它征询建议。

**征询过程。** 每次征询都在平台创建的名为 `anthropic.advisor` 的线程中运行，该线程在完成后自行终止。建议以 `agent.thread_message_received` 事件投递到主线程。典型的事件顺序如下（生命周期事件在 `agent_name` 中携带保留名称，投递事件则在 `from_agent_name` 中携带该名称）。

1. `session.thread_created`
2. `session.thread_status_running`
3. `agent.thread_message_received` — 建议内容
4. `session.thread_status_idle` (`stop_reason: end_turn`)
5. `session.thread_status_terminated`

征询期间不会发出 `agent.tool_use` 或 `agent.thread_message_sent`，而且**建议不一定会在顾问线程的空闲或终止事件之前投递**。因此，收到这些事件时，不要认定建议已经投递。

**明文投递与遮盖投递。** 客户端能否读取建议由顾问模型的策略决定，对应 Messages API 顾问工具的不同结果类型。在该工具中返回明文的模型在这里会投递可读的文本内容。在该工具中返回遮盖结果的模型则会在所有客户端界面上将 `[{"type": "redacted"}]` 作为消息内容，Agent 仍可在服务端读取完整的建议。顾问的思考过程始终不会对外公开。客户端不能自行发送 `redacted` 块，包含此类块的事件会导致返回 400。

**失败和中断。** 征询失败，或通过携带顾问线程 `session_thread_id` 的 `user.interrupt` 放弃征询，都不会导致 Agent 的回合失败。Agent 收到一条通用通知后会继续运行。在征询期间，会话级的 `user.interrupt` 会照常停止整个会话（包括主线程在内的所有线程）。顾问线程随之终止，建议不会投递。

**线程、计费和缓存。** 顾问线程**不受 25 个子线程的上限约束**。它们会出现在会话的线程列表中，其中 `agent` 设为 `{"type": "advisor", "model": ...}`（你配置的模型），`parent_thread_id` 设为主线程。征询按顾问模型的费率计费，消耗的 token 会计入顾问线程的用量和会话的总用量。顾问端会自动缓存提示词，无需配置。

**移除顾问。** 如果 Agent 已使用 `multiagent_20261001` 类型，请用 `multiagent: {"type": "multiagent_20261001", "advisor": {"type": "disabled"}}` 更新它。更新时省略 `advisor` 会保留顾问。如果 Agent 仍在使用旧版 `coordinator` 类型，请重新发送其 `multiagent` 块，保持原类型，并从 `agents` 列表中移除顾问条目。如果顾问是其中唯一的条目，则发送 `"multiagent": null`。如果要将 Agent 迁移到较新的类型，请参见 § 在协调器上声明 Agent 名单 -> 迁出 `coordinator` 类型。请勿向这类 Agent 发送上面的 `multiagent_20261001` 块，因为更改类型会替换整个块，从而丢弃其 `agents` 列表，并将 `subagents` 和 `workflows` 恢复为默认的启用状态。

---

<a id="tool-permissions-and-custom-tools-from-subagent-threads"></a>

## Subagent 线程中的工具权限和自定义工具

当 Subagent 需要客户端处理请求时，例如工具调用暂停等待批准（`always_ask`，或尚无判定的 `auto`），或需要自定义工具的结果，请求会**同时转发到主线程**，并附带 `session_thread_id` 来标识来源线程。因此，你只需监听会话流。请用 `user.tool_confirmation`（`tool_use_id`）或 `user.custom_tool_result`（`custom_tool_use_id`）回复。服务端按该 ID 路由，因此无需回传 `session_thread_id`。

```python
for event_id in stop.event_ids:
    pending = events_by_id[event_id]
    confirmation = {
        "type": "user.tool_confirmation",
        "tool_use_id": event_id,
        # 由你实现 approve()：请人审批或应用自定义规则；无人值守时拒绝
        "result": "allow" if approve(pending) else "deny",
    }
    client.beta.sessions.events.send(session.id, events=[confirmation])
```

同样的方式也适用于 `user.custom_tool_result`。工作流运行中的线程也会将其调用转发到主线程。每收到一个事件就处理对应的调用，无需等待 `requires_action` 进入空闲状态（§ 动态工作流 -> 运行处于打开状态时）。

**多 Agent 会话中的 `auto`。** 只有你的客户端在主线程上发送的 `user.message` 事件，才能让服务端放行原本会依据 `auto` 拒绝的调用。Subagent 线程中的任何消息都没有这种效力，因为客户端不会在那里发送消息，而协调器发给 Subagent 的消息也不具备这种效力。服务端依据 `auto` 拒绝的调用**不会**转发到主线程。对应事件和表示错误的工具结果只出现在该 Subagent 自己的线程流中，Subagent 会继续运行。

---

<a id="interrupting-and-archiving-threads"></a>

## 中断和归档线程

- **不带 `session_thread_id` 的 `user.interrupt` 会中断会话中所有尚未归档的线程，包括主线程**，而非只停止主线程。启用动态工作流后，此操作对尚未结束的运行及其线程的影响见 § 动态工作流 -> 有尚未结束的运行时执行中断。指定主线程的中断具有同样效果。若要指定单个线程，请传入 `session_thread_id`。
- **如果子线程因等待 `requires_action` 而阻塞**，中断会以表示*错误*的工具结果（`"Tool execution was interrupted before completion. Please retry."`）结束每个待处理的工具调用，并直接重新发出带有 `stop_reason: end_turn` 的 `session.thread_status_idle`，期间不对模型进行采样。对于工作流运行中的线程，参见 § 动态工作流 -> 有尚未结束的运行时执行中断。如果线程处于 `end_turn` 或 `budget_reached` 的空闲状态，中断不会产生任何效果。指定已终止的线程会返回 400。还有一种例外。如果自托管环境中的 Worker 未能完成已领取的工作项，例如因内存存储挂载出错，对应会话会停留在 `idle` 状态。此时，`user.interrupt` 会将该工作项重新加入队列，由下一次领取该工作项的 Worker 重试（`shared/managed-agents-self-hosted-sandboxes.md` § 内存存储 -> 故障排查）。
- **归档要求线程处于空闲状态，`requires_action` 也视为空闲**，因此，停在待处理工具调用上的线程可以直接归档。只有*正在运行*的线程才必须先中断。工作流运行中的线程是例外，只要所属运行尚未结束，该线程就无法归档。

---

<a id="pitfalls"></a>

## 常见问题

- **不要在 `sessions.create()` 上或在 `tools[]` 中配置 Agent 名单。** `multiagent` 是 Agent 的顶层字段。先更新协调器，再启动引用该协调器的会话。
- **不要假定线程共享上下文。** 线程共享文件系统，但各自拥有独立的对话历史和工具。如果协调器需要 Subagent 处理某项内容，就必须在委派消息中明确说明，或者将相关内容写入磁盘。
- **深度 > 1 会导致验证错误。** 如果将自身已设置 `multiagent` 的 Agent 列入名单，无论是哪种类型，即使已禁用工作流，创建或更新都会失败。只有会话的协调器可以委派任务。
- **清楚默认开启了哪些功能。** 在 `multiagent_20261001` 类型上，`workflows` 默认启用：当你创建 agent 或将其切换为该类型时，未提供 `workflows` 或提供了 `workflows: null`，以及当更新发送 `workflows: null` 时。无论如何都要显式写出来。当用户已表示不要使用 workflows，或要求控制 agent 的成本时，请设置 `workflows: {"type": "disabled"}`；后续更新若未包含 `workflows`，它会保持关闭。`subagents` 同样默认启用，且其 `inline_agents` 已启用，因此 agent 可以委派给它自己定义的 agent；若要保留一份 roster 并阻止这种委派，请将 `subagents.inline_agents` 设为 `{"type": "disabled"}`（`subagents: {"type": "disabled"}` 也会关闭 roster），并且当 workflows 开启时，在 `workflows` 下做同样的设置，在 `workflows.predefined_agents` 中列出 workers（§ 在 coordinator 上声明 roster）。
- **不要在 system prompt 中没有说明何时启动 run 的情况下开启 dynamic workflows，也不要把该说明写成无条件的。** 该设置赋予 agent 这项能力；那句说明告诉它何时使用。将 run 限制在确实需要它们的任务上，因为 run 中的每个 agent 都会消耗 token。对于简单的 agent，请让 workflows 保持关闭。

对于 Python 之外的其他语言绑定，请获取 `https://platform.claude.com/docs/en/managed-agents/multiagent-orchestration.md`（参见 `shared/live-sources.md`）。

<!-- 本文件基于 Anthropic Skills 进行简体中文本地化。 -->
