# 填写 PDF 表单

**请按以下顺序操作，在识别字段和确认坐标后再编写或执行填表代码。** 在本文件所在目录运行 `python scripts/check_fillable_fields.py <file.pdf>`。根据检测结果选择可填写字段或文本注释流程。

## 可填写字段

1. 运行 `python scripts/extract_form_field_info.py <input.pdf> <field_info.json>`，导出字段清单。JSON 格式如下。

```
[
  {
    "field_id": (unique ID for the field),
    "page": (page number, 1-based),
    "rect": ([left, bottom, right, top] bounding box in PDF coordinates, y=0 is the bottom of the page),
    "type": ("text", "checkbox", "radio_group", or "choice"),
  },
  // 复选框具有 "checked_value" 和 "unchecked_value" 属性：
  {
    "field_id": (unique ID for the field),
    "page": (page number, 1-based),
    "type": "checkbox",
    "checked_value": (Set the field to this value to check the checkbox),
    "unchecked_value": (Set the field to this value to uncheck the checkbox),
  },
  // 单选组用 "radio_options" 列出各个选项。
  {
    "field_id": (unique ID for the field),
    "page": (page number, 1-based),
    "type": "radio_group",
    "radio_options": [
      {
        "value": (set the field to this value to select this radio option),
        "rect": (bounding box for the radio button for this option)
      },
      // 其他单选项
    ]
  },
  // 选择字段用 "choice_options" 列出可选值：
  {
    "field_id": (unique ID for the field),
    "page": (page number, 1-based),
    "type": "choice",
    "choice_options": [
      {
        "value": (set the field to this value to select this option),
        "text": (display text of the option)
      },
      // 其他选项
    ],
  }
]
```

2. 运行 `python scripts/convert_pdf_to_images.py <file.pdf> <output_directory>`，为每一页生成 PNG。查看图片以判断字段用途，并把 bounding box 的 PDF 坐标转换成图像坐标。
3. 按下列格式编写 `field_values.json`，写入各字段的值。

```
[
  {
    "field_id": "last_name", // 必须与 `extract_form_field_info.py` 输出的 field_id 一致
    "description": "The user's last name",
    "page": 1, // 必须使用 field_info.json 中的 "page" 值
    "value": "Simpson"
  },
  {
    "field_id": "Checkbox12",
    "description": "Checkbox to be checked if the user is 18 or over",
    "page": 1,
    "value": "/On" // 勾选复选框时用 "checked_value"；单选组从 "radio_options" 中选一个 "value"。
  },
  // 其他字段
]
```

4. 运行 `python scripts/fill_fillable_fields.py <input pdf> <field_values.json> <output pdf>`。脚本会验证字段 ID 和取值，按报错修正后重试。

## 无可填写字段

这类 PDF 通过添加文本注释填表。优先从 PDF 的结构读取精确坐标。扫描件等无法提取结构时改用图片估算。

### 第 1 步 检测页面结构

运行 `python scripts/extract_form_structure.py <input.pdf> form_structure.json`，提取标签、线条和复选框。输出包括：

- `labels` 是所有文本元素及其精确坐标（以 PDF point 为单位的 `x0`、`top`、`x1`、`bottom`）。
- `lines` 是划分行边界的水平线。
- `checkboxes` 是检测到的小正方形及其中心坐标。
- `row_boundaries` 是依据水平线计算的行上、下边界。

找到与表单字段对应的文字标签时采用方案 A。扫描件等几乎没有可用标签时采用方案 B。

#### 方案 A 从结构读取坐标

读取 `form_structure.json`，把相邻且属于同一标签的词合在一起，例如 “Last” 和 “Name”。`top` 接近的标签通常在同一行。字段输入区从标签右侧开始，`x0 = label.x1 + gap`。复选框可直接取结构里的坐标。此坐标系以页面顶部为 `y=0`，向下递增。

检查图片上可见而 JSON 中未识别出的字段，例如圆形复选框、复杂图形或浅色元素。对这些字段按下文的混合方案处理。

为每个文本框计算 `entry_bounding_box`：

- 左边界为标签的 `x1 + 5`，在标签后留少量间隙。
- 右边界取下一标签的 `x0` 或该行的边界。
- 上边界与标签的 `top` 对齐。
- 下边界取该行下方边线，或标签 `bottom` 加一行高度。

复选框用 `[checkbox.x0, checkbox.top, checkbox.x1, checkbox.bottom]`。在 `fields.json` 中写入 `pdf_width`、`pdf_height` 和 PDF 坐标。

```json
{
  "pages": [
    {"page_number": 1, "pdf_width": 612, "pdf_height": 792}
  ],
  "form_fields": [
    {
      "page_number": 1,
      "description": "Last name entry field",
      "field_label": "Last Name",
      "label_bounding_box": [43, 63, 87, 73],
      "entry_bounding_box": [92, 63, 260, 79],
      "entry_text": {"text": "Smith", "font_size": 10}
    },
    {
      "page_number": 1,
      "description": "US Citizen Yes checkbox",
      "field_label": "Yes",
      "label_bounding_box": [260, 200, 280, 210],
      "entry_bounding_box": [285, 197, 292, 205],
      "entry_text": {"text": "X"}
    }
  ]
}
```

运行 `python scripts/check_bounding_boxes.py fields.json`，修正重叠及容纳不下指定字号的输入框。

#### 方案 B 根据图像估算坐标

PDF 是扫描件或结构提取只给出类似 `(cid:X)` 的结果时使用本方案。先运行 `python scripts/convert_pdf_to_images.py <input.pdf> <images_dir/>`。逐页粗定位标签、横线、文本框、空白输入区及复选框，记录近似像素坐标。

用 ImageMagick 裁出字段附近的图像来精确定位。

```bash
magick <page_image> -crop <width>x<height>+<x>+<y> +repage <crop_output.png>
```

`<x>`、`<y>` 是留出边距后裁剪区域的左上角，`<width>`、`<height>` 包含字段及四周各约 50 px 的余量。下例细查约在 `(100, 150)` 的姓名栏。

```bash
magick images_dir/page_1.png -crop 300x80+50+120 +repage crops/name_field.png
```

没有 `magick` 时可用相同参数运行 `convert`。检查裁剪图，记录标签后的输入起点、下一字段或页边之前的终点，以及输入区上下边界。将裁剪内坐标加上裁剪偏移，换算回全图。例如裁剪起于 `(50, 120)`，输入框在裁剪图中起于 `(52, 18)`，则全图位置为 `(102, 138)`。逐个核对字段，相邻字段可以一起裁取。

在 `fields.json` 写入 `image_width`、`image_height` 和校准后的像素坐标。

```json
{
  "pages": [
    {"page_number": 1, "image_width": 1700, "image_height": 2200}
  ],
  "form_fields": [
    {
      "page_number": 1,
      "description": "Last name entry field",
      "field_label": "Last Name",
      "label_bounding_box": [120, 175, 242, 198],
      "entry_bounding_box": [255, 175, 720, 218],
      "entry_text": {"text": "Smith", "font_size": 10}
    }
  ]
}
```

运行 `python scripts/check_bounding_boxes.py fields.json`，修正重叠及字号过大的问题。

#### 混合方案

结构提取正常但漏掉部分字段时，已识别的字段按方案 A，遗漏的字段按方案 B。将图像坐标统一换算为 PDF 坐标，使用 `pdf_x = image_x * (pdf_width / image_width)` 和 `pdf_y = image_y * (pdf_height / image_height)`。`fields.json` 中只保留这一套坐标，并提供 `pdf_width` 和 `pdf_height`。

### 第 2 步 校验边界框

填写前运行 `python scripts/check_bounding_boxes.py fields.json`。脚本会检查边界框相交和字号超出输入区的问题。修正所有报错后继续。

### 第 3 步 填表

运行 `python scripts/fill_pdf_form_with_annotations.py <input.pdf> fields.json <output.pdf>`。脚本会识别所用坐标系并做必要的转换。

### 第 4 步 检查输出

运行 `python scripts/convert_pdf_to_images.py <output.pdf> <verify_images/>`，逐页核对文字位置。发生偏移时，方案 A 核对结构坐标与 `pdf_width`／`pdf_height`，方案 B 核对实际图像尺寸与像素定位，混合方案核对估算字段的坐标转换。

<!-- 本文件基于 Anthropic Skills 进行简体中文翻译及适配。 -->
