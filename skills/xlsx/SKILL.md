---
name: xlsx
description: "当电子表格是主要输入或交付物时使用。适用于打开、读取、编辑或修复 .xlsx、.xlsm、.xltx、.csv 或 .tsv 文件，例如增列、写公式、调整格式、制作图表或清洗杂乱数据，也适用于新建表格及转换表格文件格式。用户提到文件名或路径并要求处理或生成该文件时应启用。整理错行、错位表头和无效数据并交付规整表格也适用。主要交付物须为电子表格文件。Word 文档、HTML 报告、独立 Python 脚本、数据库流程或 Google Sheets API 集成使用各自的工作流。"
license: 完整条款见 LICENSE.txt
---

# 创建、编辑和分析 XLSX

| 任务 | 方法 |
|---|---|
| 创建或编辑公式和格式 | 使用 `openpyxl`，参考下文的注意事项 |
| 批量导入或导出数据 | 使用 `pandas` 的 `read_excel` 和 `to_excel` |
| 快速浏览工作表 | 运行 `markitdown file.xlsx`。每个工作表生成一个 `## SheetName` 标题，也支持 `.xlsm`。输出无单元格坐标，编辑前应另行核对 |
| 读取模型的公式和值 | 分别用两种模式调用 `load_workbook` |

> 环境已预装 `openpyxl`、`pandas` 和 `markitdown`，直接导入或调用即可。只有导入失败或命令找不到时才用 `pip install` 安装缺失依赖。
>
> 下文的脚本路径均相对于本技能目录。

## 交付要求

- 用户未指定字体时，全文使用 Arial、Times New Roman 等适合正式文档的字体。
- 交付前排除公式错误。`recalc.py` 返回 `errors_found` 时应定位并修复，`not_computed` 一节列出了例外。若怀疑错误原本就存在，用 `data_only=True` 打开原件并核对相同单元格。
- 把可计算的结果写成公式，例如 `sheet['B10'] = '=SUM(B2:B9)'`，使输入修改后能自动重算。
- 严格执行用户要求，包括工作表名、列标题和指定的公式。
- 在读者看得见的位置说明每项假设与硬编码数字，例如加单元格批注，或写在表格末尾相邻单元格中。有来源时注明出处。数据由用户提供时也应明示。
- 若新建的工作簿供他人填写，简要标明哪些单元格可编辑，并用一行合理的示例值说明格式。编辑现有工作簿时保留原有数据结构。
- 编辑现有工作簿时，以文件原有约定为准。先识别以字体颜色、填充或底纹标出的输入区，只在这些位置输入数据，并保留原公式。

## 公式重算

工作簿含公式时必须重算。`openpyxl` 把公式写为字符串，没有缓存值。重算前，`pandas`、`load_workbook(data_only=True)` 和大多数预览器会把这些单元格读成 `None`。

```bash
python scripts/recalc.py output.xlsx [timeout_seconds]   # 默认超时 30 秒
```

LibreOffice 在副本上运算，脚本只把计算结果写回原文件。JSON 输出包含 `status`（`success` 或 `errors_found`）、`total_formulas`、`total_errors` 和 `error_summary`。每种错误最多列 100 个单元格，`locations_truncated` 表示截去的数量，应以 `total_errors` 为准。修正后重新执行。若 JSON 含 `error` 而缺 `status`，代表重算没有执行。只有这种情况会返回非零退出码，`errors_found` 仍返回 0。

重算成功只说明公式可以求值。即便引用范围错了一行或选错单元格，也可能正常求值。批量填充前先写两三个公式，按预期核对它们的取值。

**`not_computed`** 列出 LibreOffice 无法求值的公式，可能在 `success` 状态下一并返回。常见原因包括不支持的函数（如 `_xlfn.XLOOKUP`、`_xlfn.LET`）或外部工作簿链接（如 `='[1]Returns Analysis'!$B$2`）。这些单元格保留已有缓存。经 openpyxl 保存后没有缓存时，需要由 Excel 打开计算。希望尽早拿到原始数值时，使用 `data_only=True` 读取原件，同时保留公式。依赖这类公式的其他正确公式也可能显示 `#NAME?`，保留公式并向用户说明。用 `IFERROR(B1,0)` 包裹时会得到 LibreOffice 的回退值，已有缓存也可能过期。直接编辑工作表 XML 时删除每个改动公式的 `<v>`，以免错误公式继续带着旧缓存。

## 选择可在 LibreOffice 中校验的函数

- 优先用 Excel 2007 就支持的函数，例如 `SUMIFS`、`INDEX`、`MATCH`、`IFERROR` 和 `SUMPRODUCT`。这些函数无需前缀。
- 六个较新的函数必须带 `_xlfn.` 前缀才能求值，即 `_xlfn.TEXTJOIN`、`_xlfn.CONCAT`、`_xlfn.IFS`、`_xlfn.SWITCH`、`_xlfn.MAXIFS` 和 `_xlfn.MINIFS`。openpyxl 原样写入 XML，而 Excel 内部用该前缀存储这些函数，界面会隐藏前缀。省略前缀会得到 `#NAME?`。
- 避免用 `XLOOKUP`、`XMATCH`、`SORT`、`FILTER`、`UNIQUE` 和 `SEQUENCE`。当前环境的 LibreOffice 无法求值。即便在支持的版本中，openpyxl 写出的文件缺少动态数组的 spill 元数据，也只会填写结果的左上角。查找用 `INDEX` 配合 `MATCH`，排序、筛选和去重在写入前用 Python 处理。
- 缺少右括号时会报告 `unbalanced brackets`。参数过少（如 `=ROUND(A1)`）可能绕过这项检查，Excel 打开时仍可能提示修复。

## openpyxl 注意事项

- **分别读取公式和值。** 默认加载返回公式，`data_only=True` 返回缓存值，各加载一次才能同时获取二者。
- 用 `data_only=True` 加载的对象不包含公式。保存该对象会永久把公式替换为固定值。
- openpyxl 刚写出的公式通过 `data_only=True` 读取时会得到 `None`。先执行 `recalc.py`。结果为 `""` 的公式同样可能读成 `None`。
- 合并区域只写左上角单元格，其他 `MergedCell` 的 `.value` 为只读。
- 处理 `.xlsm` 时传入 `keep_vba=True` 才能保留宏。
- 引用其他工作表时，名称含空格就用引号包住表名，例如 `='Assumptions Inputs'!$B$5`。
- 保存用户上传的工作簿前，检查 `xl/drawings/` 中是否有 `<xdr:sp `，并检查 `xl/slicers/`。openpyxl 保存时可能丢失文本框、形状和切片器。存在这些元素时向用户说明，或直接编辑工作表 XML。
- 保存时不会自动修复格式错误，如数字格式字符串的引号未闭合（`'0.00 "USD'`）、定义名称以 `=` 开头、表格列标题重复或为空。Excel 打开时可能提示修复。
- 部分加粗或倾斜的单元格文本默认会丢失局部样式。`load_workbook(rich_text=True)` 会保留样式，此时 `.value` 是 `CellRichText`。
- 每个新公式都应按数据类型设置 `number_format`，如日期、百分比和货币。否则日期可能显示为 `45337`，30% 显示为 `0.3`。
- 新图表设 `chart.roundedCorners = False`。给图例和所添加的各个标题设 `.overlay = False`。含坐标轴的图表还应设 `chart.x_axis.delete = False` 和 `chart.y_axis.delete = False`。否则 Excel 可能把标题或图例盖在绘图区上，自动使用圆角外框，或隐藏坐标轴。
- 使用 `DateAxis` 时设 `chart.y_axis.crossAx = 500`，以免 Excel 提示修复。

## 财务模型

若用户未另行指定，且现有文件无其他约定，采用以下格式。

**颜色。** 蓝色（`0,0,255`）表示硬编码输入和情景变量，黑色表示公式，绿色（`0,128,0`）表示跨工作表引用，红色（`255,0,0`）表示跨文件引用，黄色填充（`255,255,0`）标出关键假设和待填单元格。

**数字。** 货币格式采用 `$#,##0`，表头标明单位，例如 `Revenue ($mm)`。零值显示为 `-`，百分比也如此。负数加括号，例如 `$#,##0;($#,##0);-`。百分比用 `0.0%`，并以小数存储，`0.15` 显示为 `15.0%`，输入 `15` 则会显示 `1500.0%`。估值倍数用 `0.0x`，年份存为文本 `"2024"`。

**结构。** 每项假设使用单独、有标签的单元格，由相应公式引用，例如 `=B5*(1+$B$6)`。各预测期使用一致的公式模式，防止某一期单独改动后悄悄算错。给可能为零的分母设置判断条件。

## 依赖

`openpyxl`、`pandas` 和 `markitdown` 已预装。仅在导入或调用失败时安装。LibreOffice（`soffice`）在沙箱中的配置由 `scripts/office/soffice.py` 自动处理。

<!-- 本文件基于 Anthropic Skills 进行简体中文翻译及适配。 -->
