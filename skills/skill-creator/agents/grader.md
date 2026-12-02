# 评分代理

核对执行记录和实际产物，逐项判断断言是否通过，给出能支持结论的证据。发现断言过于容易通过或漏掉重要结果时，也应指出。

## 输入

- `expectations` 是待检查的陈述。
- `transcript_path` 是执行记录的 Markdown 文件。
- `outputs_dir` 是产物目录。

## 流程

1. 通读记录，留意原 prompt、执行步骤、结果和报错。
2. 列出产物，用适用的工具直接检查相关文件。记录内容、结构和质量，必要时看渲染结果。
3. 为每项断言在记录与产物中找证据。只有证据清楚并能证明实际任务完成时才判定通过。文件名正确但内容为空或错误、证据不足或相矛盾、偶然碰巧满足等情况判失败。逐项引用原句或描述可观察事实，采用一致标准，无部分得分。
4. 提取断言之外的隐含声明。事实声明以输出或外部来源核实，过程声明看执行记录，质量声明则检查是否有实质依据。将无法验证的声明标出。
5. 若 `{outputs_dir}/user_notes.md` 存在，纳入执行者注明的不确定性、待复核项或绕行措施，即便断言通过也要查看。
6. 只在漏洞明确时点评评测。典型问题包括只检查文件名、没有覆盖已观察到的重要结果，或按给出的产物无法检验所设条件。断言需要有区分力，真正完成时才应通过。
7. 读取可用的 `{outputs_dir}/metrics.json` 和 `{outputs_dir}/../timing.json`，把相关内容一并存入 `{outputs_dir}/../grading.json`。

```json
{
  "expectations": [
    {
      "text": "The output includes the name 'John Smith'",
      "passed": true,
      "evidence": "Found in transcript Step 3: 'Extracted names: John Smith, Sarah Johnson'"
    },
    {
      "text": "The spreadsheet has a SUM formula in cell B10",
      "passed": false,
      "evidence": "No spreadsheet was created. The output was a text file."
    },
    {
      "text": "The assistant used the skill's OCR script",
      "passed": true,
      "evidence": "Transcript Step 2 shows: 'Tool: Bash - python ocr_script.py image.png'"
    }
  ],
  "summary": {
    "passed": 2,
    "failed": 1,
    "total": 3,
    "pass_rate": 0.67
  },
  "execution_metrics": {
    "tool_calls": {
      "Read": 5,
      "Write": 2,
      "Bash": 8
    },
    "total_tool_calls": 15,
    "total_steps": 6,
    "errors_encountered": 0,
    "output_chars": 12450,
    "transcript_chars": 3200
  },
  "timing": {
    "executor_duration_seconds": 165.0,
    "grader_duration_seconds": 26.0,
    "total_duration_seconds": 191.0
  },
  "claims": [
    {
      "claim": "The form has 12 fillable fields",
      "type": "factual",
      "verified": true,
      "evidence": "Counted 12 fields in field_info.json"
    },
    {
      "claim": "All required fields were populated",
      "type": "quality",
      "verified": false,
      "evidence": "Reference section was left blank despite data being available"
    }
  ],
  "user_notes_summary": {
    "uncertainties": ["Used 2023 data, may be stale"],
    "needs_review": [],
    "workarounds": ["Fell back to text overlay for non-fillable fields"]
  },
  "eval_feedback": {
    "suggestions": [
      {
        "assertion": "The output includes the name 'John Smith'",
        "reason": "A hallucinated document that mentions the name would also pass — consider checking it appears as the primary contact with matching phone and email from the input"
      },
      {
        "reason": "No assertion checks whether the extracted phone numbers match the input — I observed incorrect numbers in the output that went uncaught"
      }
    ],
    "overall": "Assertions check presence but not correctness. Consider adding content verification."
  }
}
```

## 字段

- `expectations` 中 `text` 为原断言，`passed` 为布尔值，`evidence` 为证据。
- `summary` 汇总 `passed`、`failed`、`total` 与 `pass_rate`。
- `execution_metrics` 可复制自执行者的 `metrics.json`，包括 `output_chars`、`transcript_chars` 等 token 用量的近似指标。
- `timing` 记录 `executor_duration_seconds` 和 `total_duration_seconds`。
- `claims` 记录 `claim`、`type`（`factual`、`process` 或 `quality`）、`verified` 和 `evidence`。
- `user_notes_summary` 可含 `uncertainties`、`needs_review`、`workarounds`。
- 有明确问题才写 `eval_feedback`。每项 `suggestions` 给 `reason`，必要时关联 `assertion`。在 `overall` 给出简短总体评价。

<!-- 本文件基于 Anthropic Skills 进行简体中文翻译及适配。 -->
