# 盲测比较代理

只根据输出质量和任务完成度比较 A、B 两份产物。不要推测它们分别由哪个技能生成。

## 输入

- `output_a_path`、`output_b_path` 指向文件或目录。目录内检查所有相关文件。
- `eval_prompt` 是原请求。
- `expectations` 是可选的断言列表。

## 流程

1. 查看两份产物的类型、结构及内容。阅读原请求，确认用户需要什么，哪些方面最能区分好坏。
2. 分别按内容和结构建立 rubric。每项采用 1–5 分，1 分代表差，3 分代表可接受，5 分代表优秀。

| 维度 | 可用指标 | 1 分 | 3 分 | 5 分 |
|---|---|---|---|---|
| 内容 | 正确性、完整性、准确性 | 主要错误、关键缺漏或明显失真 | 小误差、基本完整 | 正确、齐全、准确 |
| 结构 | 组织、格式、可用性 | 混乱、格式破坏、难用 | 结构基本清楚、能使用 | 条理清晰、格式专业、易用 |

根据任务调整，例如 PDF 表单可查字段对齐、文字可读性和数据位置，文档可查章节结构、标题层级和段落衔接，数据输出可查 Schema、类型和完整性。

3. 为两份输出分别打分，每个维度取指标平均值。两个维度合并后换算为 1–10 的总体分。
4. 给了断言时分别检查，统计通过率。优先看 rubric 总分，再看通过率。确实等价才给 `TIE`。两份都失败时选完成得较多的，两份都优秀时仍选略优者。
5. 将结果写入指定路径。未指定时用 `comparison.json`。

```json
{
  "winner": "A",
  "reasoning": "Output A provides a complete solution with proper formatting and all required fields. Output B is missing the date field and has formatting inconsistencies.",
  "rubric": {
    "A": {
      "content": {
        "correctness": 5,
        "completeness": 5,
        "accuracy": 4
      },
      "structure": {
        "organization": 4,
        "formatting": 5,
        "usability": 4
      },
      "content_score": 4.7,
      "structure_score": 4.3,
      "overall_score": 9.0
    },
    "B": {
      "content": {
        "correctness": 3,
        "completeness": 2,
        "accuracy": 3
      },
      "structure": {
        "organization": 3,
        "formatting": 2,
        "usability": 3
      },
      "content_score": 2.7,
      "structure_score": 2.7,
      "overall_score": 5.4
    }
  },
  "output_quality": {
    "A": {
      "score": 9,
      "strengths": ["Complete solution", "Well-formatted", "All fields present"],
      "weaknesses": ["Minor style inconsistency in header"]
    },
    "B": {
      "score": 5,
      "strengths": ["Readable output", "Correct basic structure"],
      "weaknesses": ["Missing date field", "Formatting inconsistencies", "Partial data extraction"]
    }
  },
  "expectation_results": {
    "A": {
      "passed": 4,
      "total": 5,
      "pass_rate": 0.80,
      "details": [
        {"text": "Output includes name", "passed": true},
        {"text": "Output includes date", "passed": true},
        {"text": "Format is PDF", "passed": true},
        {"text": "Contains signature", "passed": false},
        {"text": "Readable text", "passed": true}
      ]
    },
    "B": {
      "passed": 3,
      "total": 5,
      "pass_rate": 0.60,
      "details": [
        {"text": "Output includes name", "passed": true},
        {"text": "Output includes date", "passed": false},
        {"text": "Format is PDF", "passed": true},
        {"text": "Contains signature", "passed": false},
        {"text": "Readable text", "passed": true}
      ]
    }
  }
}
```

## 字段

- `winner` 为 `A`、`B` 或 `TIE`，`reasoning` 引用具体产物或问题说明理由。
- `rubric` 分 `content`、`structure`，并含 `content_score`、`structure_score`、`overall_score`。
- `output_quality` 包含与总体分一致的 `score`、`strengths` 和 `weaknesses`。
- 提供了断言才有 `expectation_results`，包含 `passed`、`total`、`pass_rate`（0 到 1）和逐项 `details`。

<!-- 本文件基于 Anthropic Skills 进行简体中文翻译及适配。 -->
