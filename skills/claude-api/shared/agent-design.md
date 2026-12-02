<a id="agent-design-patterns"></a>

# Agent 设计模式

本文介绍在 Claude API 上构建 Agent 的决策启发式：该选用哪些原语、如何设计工具面，以及如何在长时间运行中管理上下文与成本。关于各工具的机制细节和代码示例，请参见 `tool-use-concepts.md` 以及各语言的文件夹。

---

<a id="model-parameters"></a>

## 模型参数

| 参数 | 何时使用 | 预期效果 |
| --- | --- | --- |
| **Adaptive thinking**（`thinking: {type: "adaptive"}`） | 当你希望由 Claude 控制何时思考以及思考多少时。 | Claude 会按请求决定思考深度，并在工具调用之间自动穿插思考。无需调整 token 预算。 |
| **Effort**（`output_config: {effort: ...}`） | 需要在详尽程度与 token 效率之间做权衡时。 | 降低 effort -> 工具调用更少、更集中，前置说明更少，确认更简洁。`medium` 通常是较为理想的平衡点。当正确性比成本更重要时，使用 `max`。 |

关于模型支持与参数细节，请参见 `SKILL.md` §Thinking & Effort。

---

<a id="designing-your-tool-surface"></a>

## 设计你的工具面

<a id="bash-vs-dedicated-tools"></a>

### Bash 与专用工具

Claude 不了解你的应用的安全边界、审批策略或 UX 界面。Claude 发出工具调用；由你的 harness 负责处理。这些工具调用的形态决定了 harness 能做什么。

**bash 工具**为 Claude 提供了广泛的编程操控能力——它几乎可以执行任何操作。但它交给 harness 的只是一个不透明的命令字符串，每个操作都是同一种形态。将某个操作提升为**专用工具**，则能为 harness 提供针对该操作的钩子，带有类型化参数，可被拦截、管控、渲染或审计。

**何时应将某个操作提升为专用工具：**

- **安全边界。** 需要管控的操作是天然的候选对象。可逆性是一个有用的判断标准：难以撤销的操作（调用外部 API、发送消息、删除数据）可以置于用户确认之后。`send_email` 工具很容易管控；`bash -c "curl -X POST ..."` 则不行。
- **陈旧性检查。** 如果文件在 Claude 上次读取之后发生了变化，专用的 `edit` 工具可以拒绝写入。Bash 无法强制这一不变式。
- **渲染。** 有些操作适合使用自定义 UI。Claude Code 把提问提升为工具，使其能渲染为模态框、展示选项，并阻塞 Agent 循环直到得到回答。
- **调度。** 像 `glob` 和 `grep` 这样的只读工具可以标记为并行安全。当同样的操作通过 bash 运行时，harness 无法区分并行安全的 `grep` 与并行不安全的 `git push`，因此只能串行执行。

**经验法则：** 先用 bash 覆盖广度。当需要对操作进行管控、渲染、审计或并行化时，再提升为专用工具。

---

<a id="anthropic-provided-tools"></a>

## Anthropic 提供的工具

| 工具 | 侧 | 何时使用 | 预期效果 |
| --- | --- | --- | --- |
| **Bash** | 客户端 | Claude 需要执行 shell 命令。 | Claude 发出命令；由你的 harness 执行。提供参考实现。 |
| **Text editor** | 客户端 | Claude 需要读取或编辑文件。 | Claude 通过你的实现查看、创建和编辑文件。提供参考实现。 |
| **Computer use** | 客户端或服务端 | Claude 需要与 GUI、Web 应用或可视化界面交互。 | Claude 截取屏幕截图并发出鼠标/键盘命令。可自托管（由你运行环境）或由 Anthropic 托管。 |
| **Code execution** | 服务端 | Claude 需要在你不想管理的沙箱中运行代码。 | 由 Anthropic 托管的容器，内置文件和 bash 子工具。无客户端执行。 |
| **Web search / fetch** | 服务端 | Claude 需要其训练截止时间之后的信息（新闻、时事、近期文档），或某个特定 URL 的内容。 | Claude 发出查询或 URL；Anthropic 执行并返回带引用的结果。 |
| **Memory** | 客户端 | Claude 需要跨会话保存上下文。 | Claude 读/写 `/memories` 目录。由你实现存储后端。 |

**客户端**工具由 Anthropic 定义（名称、schema、Claude 的使用方式），但由你的 harness 执行。Anthropic 提供参考实现。**服务端**工具完全运行在 Anthropic 基础设施上——在 `tools` 中声明它们，其余交给 Claude 处理。

---

<a id="composing-tool-calls-programmatic-tool-calling"></a>

## 组合工具调用：程序化工具调用

在标准工具使用中，每次工具调用都是一次往返：Claude 调用工具，结果进入 Claude 的上下文，Claude 对其推理，然后调用下一个工具。三个顺序操作（读取资料 -> 查询订单 -> 检查库存）意味着三次往返。每次往返都会增加延迟和 token，而大部分中间数据之后再也用不到。

**程序化工具调用（PTC）** 则让 Claude 把这些调用组合成一个脚本。脚本在代码执行容器中运行。当脚本调用某个工具时，容器暂停，该调用被执行（在客户端或服务端），结果返回给正在运行的代码——而不是进入 Claude 的上下文。脚本用常规控制流（循环、过滤、分支）处理它。只有脚本的最终输出会返回给 Claude。

| 何时使用 | 预期效果 |
| --- | --- |
| 大量顺序工具调用，或有大量中间结果需要在进入上下文窗口之前先过滤掉。 | Claude 编写将工具作为函数调用的代码。在代码执行容器中运行。token 成本随最终输出而非中间结果增长。 |

---

<a id="scaling-the-tool-and-instruction-set"></a>

## 扩展工具与指令集

| 功能 | 何时使用 | 预期效果 |
| --- | --- | --- |
| **Tool search** | 可用工具很多，但每次请求只有少数几个相关。不希望一开始就把所有 schema 放进上下文。 | Claude 搜索工具集，只加载相关的 schema。工具定义是追加而非替换——保留缓存（见下文“Caching”）。 |
| **Skills** | Claude 应仅在相关时加载的、针对具体任务的指令。 | 每个 skill 是一个包含 `SKILL.md` 的文件夹。skill 的描述默认位于上下文中；当任务需要时，Claude 会读取完整文件。 |

这两种模式都能让固定上下文保持精简，并按需加载细节。

---

<a id="long-running-agents-managing-context"></a>

## 长时运行的 Agent：管理上下文

| 模式 | 何时使用 | 预期效果 |
| --- | --- | --- |
| **Context editing** | 在多轮对话后上下文逐渐变得陈旧（旧的工具结果、已完成的思考）。 | 工具结果和思考块会根据可配置的阈值被清除。无需摘要即可保持对话记录精简。 |
| **Compaction** | 对话可能达到或超出上下文窗口上限。 | 较早的上下文会在服务端被摘要进一个 compaction 块。关于关键的 `response.content` 处理，请参见 `SKILL.md` §Compaction。 |
| **Memory** | 状态必须跨会话持久化（而不仅是在单个对话内）。 | Claude 在 memory 目录中读/写文件。可经受进程重启。 |

**如何选择：**上下文编辑和压缩都在会话内发挥作用——编辑会修剪过期的对话轮次，压缩则在你接近上下文限制时进行摘要。Memory 用于跨会话持久化。许多长时间运行的代理都会同时使用这三种机制。

---

<a id="caching-for-agents"></a>

## 代理缓存

**请先阅读 `prompt-caching.md`。**该文档涵盖前缀匹配不变量、断点放置、静默失效器审计，以及为何在会话中途更改工具或模型会破坏缓存。本节仅介绍针对这些约束的代理专用变通方案。

| 约束（来自 `prompt-caching.md`） | 代理专用变通方案 |
| --- | --- |
| 在会话中途编辑系统提示词会使缓存失效。 | 改为向 `messages[]` 追加一条 `{"role": "system", ...}` 消息（不使用 beta header；在支持的模型上适用——参见 `prompt-caching.md` § 对话中途的系统消息）。缓存前缀保持完整，模型会将该消息视为操作者权限指令，而非用户文本。在不支持此功能的模型上，请改用用户轮次中的 `<system-reminder>` 文本块。 |
| 在会话中途切换模型会使缓存失效。 | 使用成本较低的模型为子任务启动一个 **subagent**；主循环始终使用同一个模型。在 Managed Agents 上，这是一项 `multiagent` roster 条目——参见 `managed-agents-multiagent.md`。 |
| 在会话中途添加或移除工具会使缓存失效。 | 使用 **tool search** 进行动态发现——它会追加工具 schema，而不是替换工具，因此现有前缀得以保留。 |

| 对于多轮对话中的断点放置，请采用 `prompt-caching.md` § 自动断点与显式断点中描述的组合：在静态系统前缀上设置一个显式断点，同时为对话尾部启用顶层自动缓存（前提是模型支持自动缓存）。 |

---

有关上述任何功能的最新文档，请参见 `live-sources.md`。

<!-- 本文件基于 Anthropic Skills 进行简体中文本地化。 -->
