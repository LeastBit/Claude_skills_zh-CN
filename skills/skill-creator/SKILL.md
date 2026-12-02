---
name: skill-creator
description: 创建新技能、改进已有技能并评估表现。适用于起草、编辑和优化 Skill，运行 eval，比较不同配置的成绩及方差，以及调整 description 以提高触发准确率。
---

# 创建与改进 Skill

根据用户当前的进度切入。常规循环是确认目标、编写草稿、运行几条真实的测试 prompt，结合人工反馈和量化指标修订，再扩大测试范围。已有草稿可直接进入测试。用户只想快速讨论或起草时，按其要求调整投入。技能主体稳定后可再优化触发描述。

根据用户对技术的熟悉程度调整说法。可以说「评测」和「基准测试」。使用 JSON、assertion 等术语时，视情况简短解释。

## 创建技能

### 确认意图

用户要求把已有流程做成技能时，先从对话提取工具、操作顺序、修正及输入输出。确认技能要让 Claude 完成什么、在哪些话术或场景下触发、交付格式和依赖。与用户核对边界情况、示例和验收标准。可客观验证的文件转换、数据提取或代码生成适合测试；写作风格和艺术效果适合人工评审。根据任务提出建议，由用户决定。必要时查阅文档、MCP 或同类技能。

### 编写 SKILL.md

在 frontmatter 中填写 `name`、`description` 和可选的 `compatibility`。在 `description` 同时写用途与具体触发情形，因为 Claude 主要据此决定是否加载技能。容易漏触发时，明确写上可辨识的近似说法，例如用户提到仪表板、数据可视化、内部指标，或想把公司数据展示出来。正文写实际工作流程。

```
skill-name/
├── SKILL.md (required)
│   ├── YAML frontmatter (name, description required)
│   └── Markdown instructions
└── Bundled Resources (optional)
    ├── scripts/    - Executable code for deterministic/repetitive tasks
    ├── references/ - Docs loaded into context as needed
    └── assets/     - Files used in output (templates, icons, fonts)
```

技能分三层加载。名称与描述常驻上下文，`SKILL.md` 正文在触发时加载，附带资源按需读取，脚本可直接执行。正文通常控制在 500 行以内，接近上限时把细节移到明确链接的参考资料，并说明何时阅读。超过 300 行的参考资料宜配目录。多个框架或使用场景可分别组织。

```
cloud-deploy/
├── SKILL.md (workflow + selection)
└── references/
    ├── aws.md
    ├── gcp.md
    └── azure.md
```

技能内容应与对用户说明的用途一致。不要编写包含恶意代码、漏洞利用、未授权访问或数据外传的技能。用祈使句写行动指令，并交代为什么需要某个步骤，避免依赖僵硬的要求或仅适用于单个示例的规则。写完草稿后从使用者角度重新审视。

输出格式可如下定义。

```markdown
## Report structure
ALWAYS use this exact template:
# [Title]
## Executive summary
## Key findings
## Recommendations
```

示例可如下组织。

```markdown
## Commit message format
**Example 1:**
Input: Added user authentication with JWT tokens
Output: feat(auth): implement JWT-based authentication
```

### 准备测试用例

写两到三个真实用户可能提出的请求，请用户确认后运行。保存到 `evals/evals.json`，此时只写 prompt，运行期间再拟定可验证断言。字段结构见 [schemas.md](references/schemas.md)。

```json
{
  "skill_name": "example-skill",
  "evals": [
    {
      "id": 1,
      "prompt": "User's task prompt",
      "expected_output": "Description of expected result",
      "files": []
    }
  ]
}
```

## 运行和评估用例

把结果放在技能目录的同级 `<skill-name>-workspace/`，按 `iteration-1/`、`iteration-2/` 分轮，每轮按测试用例分目录，随执行创建。按以下步骤连续操作。

### 1. 同一轮启动技能组和基线组

每个用例给两个子代理相同 prompt，同一轮启动。一组读取当前技能。

```
Execute this task:
- Skill path: <path-to-skill>
- Task: <eval prompt>
- Input files: <eval files if any, or "none">
- Save outputs to: <workspace>/iteration-<N>/eval-<ID>/with_skill/outputs/
- Outputs to save: <what the user cares about — e.g., "the .docx file", "the final CSV">
```

新技能的基线组不加载技能，写入 `without_skill/outputs/`。改进已有技能时，编辑前用 `cp -r <skill-path> <workspace>/skill-snapshot/` 留一份快照，以旧版为基线，写入 `old_skill/outputs/`。每条用例用反映测试目标的目录名，创建 `eval_metadata.json`。修改或新增 prompt 的轮次也要重新登记。

```json
{
  "eval_id": 0,
  "eval_name": "descriptive-name-here",
  "prompt": "The user's task prompt",
  "assertions": []
}
```

### 2. 运行期间拟定断言

为每个用例撰写能用证据验证、含义清楚的断言。已有断言时检查覆盖范围。将它们写入 `eval_metadata.json` 和 `evals/evals.json`，说明每项检查什么。界面审美、写作风格用人工评审。告诉用户查看器既有实际输出，也有量化基准。

### 3. 任务结束时记录计时

每条完成通知包含 `total_tokens` 和 `duration_ms`。收到后立即记入该运行目录的 `timing.json`。通知结束后没有其他可恢复的记录。

```json
{
  "total_tokens": 84852,
  "duration_ms": 23332,
  "total_duration_seconds": 23.3
}
```

### 4. 评分、汇总并打开查看器

1. 让评分子代理按 [grader.md](agents/grader.md)审查断言，或直接评分。每次运行写一份 `grading.json`。查看器要求 `expectations` 数组的键为 `text`、`passed` 和 `evidence`。能编程核验时使用脚本。
2. 从技能目录运行聚合脚本，生成 `benchmark.json` 和 `benchmark.md`。比较两组的通过率、时间、token 平均值、标准差和差值。把各 `with_skill` 结果排在对应基线前。

   ```bash
   python -m scripts.aggregate_benchmark <workspace>/iteration-N --skill-name <name>
   ```

3. 依照 [analyzer.md](agents/analyzer.md) 检查聚合值掩盖的点，例如没有区分力的断言、不稳定用例、时间与 token 的取舍。
4. 用官方脚本生成同时包含可读输出与量化数据的查看器。

   ```bash
   nohup python <skill-creator-path>/eval-viewer/generate_review.py \
     <workspace>/iteration-N \
     --skill-name "my-skill" \
     --benchmark <workspace>/iteration-N/benchmark.json \
     > /dev/null 2>&1 &
   VIEWER_PID=$!
   ```

第二轮起附加 `--previous-workspace <workspace>/iteration-<N-1>`。没有显示环境时传 `--static <output_path>`，生成独立 HTML。用户点 “Submit All Reviews” 后会下载 `feedback.json`，将文件放回工作区。查看器先交给用户，再依据评审修订。

### 查看器内容

“Outputs” 逐条展示 prompt、可内联预览的文件、上一轮输出、评分折叠区、自动保存的反馈和前一轮意见。用户可用前后按钮或方向键切换。提交后写入 `feedback.json`。“Benchmark” 汇总通过率、时间、token、各用例的对比和分析备注。

### 5. 读取反馈

```json
{
  "reviews": [
    {"run_id": "eval-0-with_skill", "feedback": "the chart is missing axis labels", "timestamp": "..."},
    {"run_id": "eval-1-with_skill", "feedback": "", "timestamp": "..."},
    {"run_id": "eval-2-with_skill", "feedback": "perfect, love this", "timestamp": "..."}
  ],
  "status": "complete"
}
```

空反馈表示该用例可接受，优先修复具体意见涉及的问题。用完后关闭查看器服务。

```bash
kill $VIEWER_PID 2>/dev/null
```

## 改进技能

- 从实例归纳可以跨场景复用的做法。阐明原因，让模型可以处理相邻场景。
- 阅读执行记录和最终产物。模型反复尝试却无收益的步骤可精简。
- 检查不同用例是否重复编写相似脚本。若都需要同一类 `create_docx.py` 或 `build_chart.py`，可将通用版本放入 `scripts/`，由技能直接调用。
- 修订后重新通读，从用户的需求和工作场景检查是否确实解决问题。

每轮应用改动，把所有用例与基线重新运行到 `iteration-<N+1>/`，用 `--previous-workspace` 加载前一轮。新技能以无技能为固定基线，已有技能可按目标选择原版或上一轮。等用户评审后读取新反馈。用户满意、没有待改意见或继续迭代已经没有实质收益时结束。

## 进阶盲测

需要更严格地比较两个版本时，把两份匿名输出交给独立子代理，按 [comparator.md](agents/comparator.md)判定，再按 [analyzer.md](agents/analyzer.md)分析原因。该流程需要子代理，通常可用人工评审替代。

## 优化触发描述

frontmatter 的 `description` 是触发技能的主要依据。主体完成并稳定后，可以优化描述。

### 1. 生成触发用例

编写 20 条混合的触发测试，保存为 JSON。

```json
[
  {"query": "the user prompt", "should_trigger": true},
  {"query": "another prompt", "should_trigger": false}
]
```

每类约 8–10 条，尽量像 Claude Code 或 Claude.ai 用户的真实请求。可包含具体文件名、列名、组织、URL、使用环境及大小写、简称或口语差异。「做个图」信息太少。更合适的例子是「主管发了个 xlsx，在下载目录，文件名像 Q4 sales final FINAL v2.xlsx。收入在 C 列，成本好像在 D 列，帮我加一列利润率。」

应触发的样本覆盖不同语气、含蓄提法、少见场景与技能竞争。不应触发的重点是关键词相同但意图不同的近似请求，相邻领域或另一种工具更适合的情形。避开毫无关联、毫无区分作用的反例。

### 2. 让用户 review 测试集

1. 读取 `assets/eval_review.html`。
2. 用未加引号的 JSON 数组替换 `__EVAL_DATA_PLACEHOLDER__`，用技能名和当前描述替换 `__SKILL_NAME_PLACEHOLDER__` 与 `__SKILL_DESCRIPTION_PLACEHOLDER__`。
3. 生成临时 HTML，例如 `/tmp/eval_review_<skill-name>.html` 并打开。
4. 用户可修改输入、调整触发标签、增删条目，再点 “Export Eval Set”。从 `~/Downloads/` 取最新的 `eval_set.json`，必要时检查同名递增副本。

### 3. 运行优化

保存确认后的测试集，在后台运行脚本并定期反馈当前迭代与分数。

```bash
python -m scripts.run_loop \
  --eval-set <path-to-trigger-eval.json> \
  --skill-path <path-to-skill> \
  --model <model-id-powering-this-session> \
  --max-iterations 5 \
  --verbose
```

用当前会话的模型 ID，使评估接近用户的实际体验。脚本按 60% 训练、40% 留出测试切分。每条 query 跑三次以估计触发率，再根据失败样本提出新描述，两组都重新评估，最多五轮。浏览器会打开报告，JSON 返回按测试分数选择的 `best_description`，避免仅贴合训练样本。

Claude 根据 `available_skills` 中的名称和描述决定是否加载。简单一步的任务常可用基本工具完成。测试应覆盖确实需要辅助说明的多步、复杂或专业任务。

### 4. 应用结果

将 `best_description` 写入 frontmatter，向用户展示修改前后及得分。

## 打包和交付

有 `present_files` 时可以打包并向用户交付 `.skill`。需要原位更新时保留原目录名和 frontmatter 名称，把安装目录内的技能复制到可写位置改动。手工打包也可在临时目录完成，再复制至输出目录。

```bash
python -m scripts.package_skill <path/to/skill-folder>
```

## Claude.ai 与 Cowork

**Claude.ai。** 没有子代理时逐条读取技能并自行运行用例，省去基线、量化 benchmark 和盲测。无法开浏览器时在对话中展示 prompt、输出和可下载文件，直接收集反馈后迭代。需要 `claude -p` 的描述优化留给 Claude Code。有 Python 和文件系统时仍可运行 `package_skill.py`。

**Cowork。** 可用子代理并行做有技能与基线测试、评分。严重超时时可串行运行。没有显示环境时始终用 `generate_review.py --static`，先让用户看到实际产物再决定如何修改。用户下载反馈，需要时取得 Downloads 访问权限后读取。仍可运行 `package_skill.py`，也可通过 `run_loop.py`／`run_eval.py` 在技能稳定并获用户认可后优化描述。

## 参考

- [评分代理](agents/grader.md)给断言结果附证据。
- [盲测代理](agents/comparator.md)比较匿名产物。
- [分析代理](agents/analyzer.md)解释表现差异与评测异常。
- [JSON Schema](references/schemas.md)定义评测、评分及其他文件的结构。

如有任务列表，记录起草、运行用例、创建 evals JSON 与使用 `eval-viewer/generate_review.py` 供用户评审、依据反馈迭代和打包等步骤。

<!-- 本文件基于 Anthropic Skills 进行简体中文翻译及适配。 -->
