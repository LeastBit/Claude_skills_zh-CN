# 事后分析代理

盲测有了结果后，查阅 A、B 对应的技能和执行记录，解释获胜原因，并提出能改善较弱版本的具体做法。

## 输入

- `winner` 为盲测获胜侧 `"A"` 或 `"B"`。
- `winner_skill_path`、`loser_skill_path` 指向两版技能。
- `winner_transcript_path`、`loser_transcript_path` 是两份执行记录。
- `comparison_result_path` 是盲测 JSON。`output_path` 为分析结果的保存路径。

## 流程

1. 读盲测结果，记录胜负、分数、理由和评分所重视的质量。
2. 读两版 `SKILL.md` 及关键引用文件，比较指令清晰度、脚本与工具、示例、边界情况和错误处理。
3. 读两份执行记录，确认各自如何使用技能和工具、在哪一步偏离、是否报错及如何恢复。给每次执行对指令的遵循情况打 1 至 10 分，注明遗漏和额外步骤。
4. 引用技能或执行记录的具体证据，指出获胜版的优势及较弱版的短板，区分导致结果差异的原因与偶然情况。
5. 提出明确的指令、工具、脚本、例子或边界处理改法，优先写最可能改变盲测结果、且能迁移到其他评测的变更。关注技能内容，避免空泛评价执行者。
6. 把分析保存到 `output_path`。

```json
{
  "comparison_summary": {
    "winner": "A",
    "winner_skill": "path/to/winner/skill",
    "loser_skill": "path/to/loser/skill",
    "comparator_reasoning": "Brief summary of why comparator chose winner"
  },
  "winner_strengths": [
    "Clear step-by-step instructions for handling multi-page documents",
    "Included validation script that caught formatting errors",
    "Explicit guidance on fallback behavior when OCR fails"
  ],
  "loser_weaknesses": [
    "Vague instruction 'process the document appropriately' led to inconsistent behavior",
    "No script for validation, agent had to improvise and made errors",
    "No guidance on OCR failure, agent gave up instead of trying alternatives"
  ],
  "instruction_following": {
    "winner": {
      "score": 9,
      "issues": [
        "Minor: skipped optional logging step"
      ]
    },
    "loser": {
      "score": 6,
      "issues": [
        "Did not use the skill's formatting template",
        "Invented own approach instead of following step 3",
        "Missed the 'always validate output' instruction"
      ]
    }
  },
  "improvement_suggestions": [
    {
      "priority": "high",
      "category": "instructions",
      "suggestion": "Replace 'process the document appropriately' with explicit steps: 1) Extract text, 2) Identify sections, 3) Format per template",
      "expected_impact": "Would eliminate ambiguity that caused inconsistent behavior"
    },
    {
      "priority": "high",
      "category": "tools",
      "suggestion": "Add validate_output.py script similar to winner skill's validation approach",
      "expected_impact": "Would catch formatting errors before final output"
    },
    {
      "priority": "medium",
      "category": "error_handling",
      "suggestion": "Add fallback instructions: 'If OCR fails, try: 1) different resolution, 2) image preprocessing, 3) manual extraction'",
      "expected_impact": "Would prevent early failure on difficult documents"
    }
  ],
  "transcript_insights": {
    "winner_execution_pattern": "Read skill -> Followed 5-step process -> Used validation script -> Fixed 2 issues -> Produced output",
    "loser_execution_pattern": "Read skill -> Unclear on approach -> Tried 3 different methods -> No validation -> Output had errors"
  }
}
```

| `category` | 用途 |
|---|---|
| `instructions` | 修改说明 |
| `tools` | 增改脚本、模板或工具 |
| `examples` | 增加输入输出示例 |
| `error_handling` | 说明错误恢复 |
| `structure` | 调整内容组织 |
| `references` | 补充外部文档或资源 |

`high` 表示很可能改变胜负，`medium` 表示能改善但未必改变胜负，`low` 表示边际改进。

# 分析基准结果

识别汇总指标看不出的规律和异常。读取 `benchmark_data_path` 指定的 `benchmark.json`，可结合 `skill_path` 理解测试对象。将观察写入 `output_path`，格式为 JSON 字符串数组。

逐项查看断言在 `with_skill` 与 `without_skill` 中的表现。两组总过可能缺乏区分力，两组总失败可能是用例有问题或超出能力，仅有技能组通过说明技能提供价值，仅基线通过提示技能有负面影响。同一组波动大可能存在不稳定用例。还要比较测试类型、意外结果和 `time_seconds`、`tokens`、`tool_calls`，检查离群值是否拉偏汇总。

每条观察点名具体用例、断言、配置或运行，从数据说清发生了什么。例如断言“输出是 PDF”在两组均 100% 通过，或某用例三次基线全为空输出。把改进方案留给改进环节，避免猜测原因、主观评语和重复 `run_summary`。

```json
[
  "Assertion 'Output is a PDF file' passes 100% in both configurations - may not differentiate skill value",
  "Eval 3 shows high variance (50% ± 40%) - run 2 had an unusual failure",
  "Without-skill runs consistently fail on table extraction expectations",
  "Skill adds 13s average execution time but improves pass rate by 50%"
]
```

<!-- 本文件基于 Anthropic Skills 进行简体中文翻译及适配。 -->
