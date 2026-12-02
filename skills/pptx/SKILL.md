---
name: pptx
description: "凡涉及 .pptx 或 .potx 文件均使用本技能，无论文件用作输入还是输出。适用于制作幻灯片、路演稿和演示文稿，读取或提取内容，编辑、合并、拆分文件，以及使用模板、版式、演讲者备注和批注。即使提取的内容随后用于邮件或摘要，仍应使用本技能。用户提及 deck、slides、presentation、幻灯片、演示文稿或相应文件名时启用。"
license: 完整条款见 LICENSE.txt
---

# 创建、编辑和分析 PPTX

`.pptx` 是包含 XML 文件的 ZIP 归档。按任务选择工具。

| 任务 | 方法 |
|---|---|
| 创建演示文稿 | 用 `pptxgenjs` 编写脚本。常规交付使用[结构化演示文稿](#structured-decks) |
| 编辑现有文稿或套用模板 | 解包、编辑 `ppt/slides/slideN.xml` 后重新打包 |
| 读取内容 | 运行 `python scripts/slide_text.py deck.pptx`，每页位于 `<!-- Slide number: N -->` 标记下。缩略图用 `python scripts/thumbnail.py deck.pptx` |

## 脚本

下列路径相对于本技能目录。其他操作使用 Python、`node` 或 shell。

| 脚本 | 用途 |
|---|---|
| `scripts/slide_text.py deck.pptx` | 以 Markdown 输出每页标题、文字、表格、图表数据、图片替代文本和演讲者备注。散点图和气泡图仅输出系列名。支持 `.potx` |
| `scripts/thumbnail.py deck.pptx [prefix]` | 生成带标签的全稿缩略图网格，便于从模板选版式。仅支持 `.pptx`。为 `prefix` 指定不同名称以避免覆盖默认的 `thumbnails` |
| `scripts/add_slide.py unpacked/ slide2.xml [--after slideN.xml]` | 复制幻灯片或 `slideLayoutN.xml` 并登记所需的包关系。也能直接读取 `.pptx`，用 `-o out.pptx` 指定输出 |
| `scripts/clean.py unpacked/` | 清理失去引用的幻灯片、媒体及关系。确定 `<p:sldIdLst>` 后再运行 |
| `scripts/apply_theme.js` | Node 模块导出 `applyTheme`。在 `pres.writeFile()` 后调用 `await applyTheme("deck.pptx", THEME)`，写入主题的颜色和经过 XML 转义的名称。也可运行 `node scripts/apply_theme.js deck.pptx theme.json` |
| `scripts/office/validate.py deck.pptx [--original src.pptx]` | 校验 Schema、关系、内容类型、图表及幻灯片并给出修复提示。从模板生成时提供 `--original`，以模板为 XSD 检查基准 |
| `scripts/office/soffice.py --headless --convert-to pdf deck.pptx` | LibreOffice 包装脚本。在当前沙箱直接调用 `soffice` 可能挂起 |

## 使用 pptxgenjs 创建文稿

环境预装 `pptxgenjs`，直接调用 `require('pptxgenjs')`。加载失败时才运行 `npm install pptxgenjs`。

- 添加幻灯片前设置 `pres.layout`。默认 `LAYOUT_16x9` 为 10″ × 5.625″，`LAYOUT_WIDE` 为 13.3″ × 7.5″。超出范围的坐标会照常保存，图形可能落在页面外。
- 颜色使用六位 Hex 字符串，例如 `color: "FF0000"`。带 `#` 或八位带 Alpha 的颜色可能使文件损坏。填充和图片用 `transparency: 0-100`，阴影用 `opacity: 0.0-1.0`。
- pptxgenjs 会就地修改 options 对象，首次使用时把数值转换为 EMU。每次 `add*` 调用应新建对象，包括 `shadow`。
- 阴影的 `offset` 必须大于或等于 0。向上投影用 `angle: 270` 和正偏移。
- 字符间距使用 `charSpacing`，`letterSpacing` 会被忽略。
- 列表每项用 `bullet: true`，除最后一项外均设 `breakLine: true`。用 `paraSpaceAfter` 控制项目间距，直接插入 `•` 会出现双符号，用 `lineSpacing` 可能产生过大间隔。
- 每个输出文件创建一个 `new pptxgen()` 实例。
- `rectRadius` 仅对 `ROUNDED_RECTANGLE` 有效。当前不支持渐变填充，可把渐变图片作为背景。
- 未指定 `placeholder` 的 `addText` 调用应设置 `isTextBox: true`，使 XML 包含 `txBox="1"`，屏幕阅读器便可识别为文本框。需要文字贴合图形、线条或图标的 x 坐标时设置 `margin: 0`。
- 每页调用一次 `slide.addNotes("...")` 写入纯文本演讲者备注。
- PowerPoint 支持的图表用 `addChart()` 生成原生图表。组合图传入 `{type, data, options}` 数组。趋势线、误差线等库未提供的功能可计算额外系列或后处理 OOXML。Sankey、网络图、弦图等无原生类型的图表使用图片。
- 默认图表缺少标题、数据标签，颜色也较陈旧。设置 `showTitle`、`title`、`showValue: true`、`dataLabelPosition` 和 `chartColors`。用 `catAxisLabelColor`、`valAxisLabelColor`、`valGridLine: { color, size }`、`catGridLine: { style: "none" }` 弱化辅助线和轴标签，单系列可设 `showLegend: false`。
- 堆积条形图或柱状图的 `dataLabelPosition` 必须为 `ctr`、`inEnd` 或 `inBase`。`outEnd` 会损坏文件。
- 组合图的系列使用 `secondaryValAxis` 或 `secondaryCatAxis` 时，图表的 `valAxes` 和 `catAxes` 各需两项。否则会出现未声明的轴 ID，PowerPoint 会丢弃图表并提示修复。
- 调用 `writeFile()` 后运行 `python scripts/office/validate.py deck.pptx`。根据提示修复生成脚本并重新生成。
- 保持 `<p:presentation>` 子元素原顺序。pptxgenjs 会把 `<p:notesMasterIdLst>` 放在 `<p:sldIdLst>` 后，两个母版共同引用主题。移动节点后可能无法打开。
- 图标可用 `ReactDOMServer.renderToStaticMarkup` 将 `react-icons` 渲染成 SVG，用 `sharp` 以至少 256 px 转 PNG，再以 `addImage({ data: "image/png;base64," + buf.toString("base64") })` 插入。保留 `image/png;base64,` 前缀。依赖已预装，仅在加载失败后安装。
- `defineSlideMaster()` 每次实际生成一个位于同一母版下的 `slideLayoutN.xml`。与用户沟通时称其为版式。
- `pres.company` 与 `defineSlideMaster()` 的 `title` 未做 XML 转义。其中的 `&` 应写成 `&amp;`，对应的 `masterName` 也要一致。稿件标题、主题、作者、节标题、`objectName`、备注和页内文本会自动转义。

<a id="structured-decks"></a>

### 结构化演示文稿

通过主题、版式、占位符和节组织文稿，使用者可统一改样式，也可在 PowerPoint 中继续编辑。用户要求一次性快速草稿时可简化。

1. **定义主题。** 使用 `const THEME = { name, headFontFace, bodyFontFace, colors: { dk1, lt1, dk2, lt2, accent1 … accent6, hlink, folHlink } }`，颜色为 Hex。`pres.theme` 仅接收两类字体。标题和其他内容继承主题的标题、正文字体。图表字体默认 Arial，可把 `*FontFace` 设为 `"+mn-lt"`（正文字体）或 `"+mj-lt"`（标题字体）。
2. **通过方案色应用颜色。** 用 `const C = pres.SchemeColor`。`C.text1`、`C.text2` 对应 `dk1`、`dk2`，`C.background1`、`C.background2` 对应 `lt1`、`lt2`。以下位置仅支持直接使用 `THEME` 内的 Hex 值：`valGridLine.color`、`catGridLine.color`、`shadow.color`，以及单系列条形图的 `invertedColors` 或多项 `chartColors`。传入方案色会生成类似 `<a:srgbClr val="bg2"/>` 的无效值。这些使用 Hex 的项也不会随主题修改。
3. **划分节。** 在每节首张幻灯片前调用 `pres.addSection({ title })`，每次 `addSlide` 都填入 `sectionTitle`。漏填的页面会进入额外的 `Default-N` 节。若预先声明所有节，表格自动分页生成的续页也可能进入默认节。
4. **定义每类页面的版式。** 用 `defineSlideMaster()` 定义封面、分节页、仅标题、图表配解说、表格等版式，需要交替呈现时配置深浅两种。给文字区域使用具名占位符，设置位置、字号、字重和 `color`。图表、图片和表格占位符也要设置 `color`，避免提示文字或 run 数组变成硬编码黑色 `000000`。将页脚、Logo 和 `slideNumber` 放在版式中。
5. **按名称填充。** 用 `addSlide({ masterName, sectionTitle })`，再用 `addText("…", { placeholder: "title" })` 继承位置、尺寸和颜色。占位符未定义的斜体、`align` 或 `fontFace` 仍可指定。单独设置 run 可用 `[{ text, options }]`。拼错 `placeholder` 或 `masterName` 会悄悄产生位于原点的文本框或空白版式。标题、正文和图表只需名称。图片只继承坐标，需另设 `w`、`h`。表格也只继承坐标，应传 `w`。自动分页时还需传 `x`、`y` 和与 `y` 相同的 `autoPageSlideStartY`，为版式指定避开页脚的下边距，并用 `slide.newAutoPagedSlides` 填入续页标题。
6. **按页构图。** 版式为幻灯片提供框架。卡片、图标、数据重点和图像仍逐页编排，使用方案色，为对象添加 `objectName`。大多数内容页可从仅标题的版式开始。
7. **写文件后应用主题。** 调用 `await pres.writeFile({ fileName: "deck.pptx" })`，接着调用 `await applyTheme("deck.pptx", THEME)`。执行前方案色会使用 Office 默认颜色。若 Hex 专用选项中出现方案色，脚本会报错并保留原件，修正后重新生成。

## 编辑现有文稿和模板

先选择版式。`python scripts/thumbnail.py template.pptx template-thumbs` 会创建带标签的 `template-thumbs.jpg`。超过 12 页时拆成 `template-thumbs-N.jpg`。为每个文件传入不同前缀，避免同目录下的默认输出互相覆盖。`.potx` 可先复制成 `.pptx` 后生成缩略图。结合 `slide_text.py` 将内容段落映射到模板页，灵活选择版式。视觉检查需要[转换为图片](#converting-to-images)得到的完整渲染。

```bash
python3 -c "import sys,zipfile; zipfile.ZipFile(sys.argv[1]).extractall('unpacked')" deck.pptx
python scripts/add_slide.py unpacked/ slide2.xml --after slide2.xml   # 复制幻灯片或版式，并输出新页面的路径
# 编辑 ppt/presentation.xml 的 <p:sldIdLst> 来调整顺序或删除页面
python scripts/clean.py unpacked/                                     # 删除页面后，清理失去引用的页面、媒体和关系
# 在 ppt/slides/slideN.xml 编辑页内内容
(cd unpacked && rm -f ../out.pptx && zip -XrDy ../out.pptx .)         # 进入解包目录后打包。先移除旧归档，以免已删除部件被保留
python scripts/office/validate.py out.pptx --original deck.pptx
```

- 增删和排序等结构调整应在改内容前完成。`add_slide.py` 会原样复制当前内容，`clean.py` 会删除任何未列入 `<p:sldIdLst>` 的页面。
- 用 `add_slide.py` 复制并登记所需关系，例如 `Created ppt/slides/slide17.xml from slide2.xml`。直接处理 PPTX 时用 `add_slide.py deck.pptx slide2.xml -o out.pptx`，省略 `-o` 会原位覆盖输入。副本仍引用原页的图表、SmartArt 和嵌入对象，修改对应资源可能影响两页。
- `python-pptx` 只能用 `add_slide(layout)` 增页。整体赋值 `text_frame.text = "..."` 会把段落合成一个无格式的 run，保留格式时编辑 `run.text`。常见模板 SVG 或 EMF 可能使 `add_picture` 抛出 `UnidentifiedImageError`。
- 旧版 `.ppt` 先运行 `python scripts/office/soffice.py --headless --convert-to pptx file.ppt` 转换。`.potx` 按同样方式解包和打包，输出时保留扩展名。
- 复用模板的图标或图片时可复制已包含该元素的幻灯片或版式。

填充模板时：

- XML 脚本使用 `defusedxml.minidom` 解析。`xml.etree.ElementTree` 往返序列化会重写 namespace 前缀，造成文稿损坏。
- 内容少于模板占位时移除多余元素组。例如模板四人而只有三人，应删掉第四人的图片和文字组合，检查有无残留。
- 每个列表项对应一个 `<a:p>`。复制相邻的 `<a:pPr>` 保留间距。标题、小标题和行内标签的 `<a:rPr>` 可用 `b="1"` 加粗。
- 项目符号默认从版式继承。需要覆盖时才使用 `<a:buChar>`、`<a:buAutoNum>` 或 `<a:buNone>`。
- 文本前后有空格时，为 `<a:t>` 设置 `xml:space="preserve"`。

## 内容与叙事顺序

- 每页传达一个核心信息，逐个主题展开。
- 常用金字塔结构。先给核心结论，再用执行摘要概括各节，然后详细展开，结尾提出与发现对应的下一步。
- 按文稿长度调整结构。短稿可以精简引言和结尾，长稿可用分节页分隔。
- 围绕演示目标组织内容，例如促成决策、达成共识、庆祝、解决分歧或开启讨论。
- 现场演示有口头讲解，给管理层看的页面应少字并突出视觉。预读稿要独立承载叙事，面向专家时可适量增加细节。分析报告可多用图表和表格。
- 现场演讲按每页约 1.5 至 2 分钟估算，并预留问答时间。

## 设计建议

选择与主题有联系的配色。一种颜色占约 60% 至 70% 的视觉比重，再配一到两种辅助色和一个强调色。可用深色封面及结尾夹浅色内容页，也可全稿采用深色。挑选一种可重复的视觉元素贯穿全稿，例如圆形底上的图标或圆角图框。装饰性的色带和细条应省去。

| 配色主题 | 主色 | 辅色 | 强调色 |
|---|---|---|---|
| Midnight Executive | `1E2761` | `CADCFC` | `FFFFFF` |
| Forest & Moss | `2C5F2D` | `97BC62` | `F5F5F5` |
| Coral Energy | `F96167` | `F9E795` | `2F3C7E` |
| Warm Terracotta | `B85042` | `E7E8D1` | `A7BEAE` |
| Ocean Gradient | `065A82` | `1C7293` | `21295C` |
| Charcoal Minimal | `36454F` | `F2F2F2` | `212121` |
| Teal Trust | `028090` | `00A896` | `02C39A` |
| Berry & Cream | `6D2E46` | `A26769` | `ECE2D0` |
| Sage Calm | `84B59F` | `69A297` | `50808E` |
| Cherry Bold | `990011` | `FCF6F5` | `2F3C7E` |

每页安排与内容有关的图片、图表、图标或图形。可以用图文双栏、图标配标题和说明、2×2 或 2×3 内容网格，或让图片铺满半页并叠放文字。数据可以用 60–72 pt 的重点数字和小标签、并列比较、时间线或流程。可以为关键数字或短语使用斜体强调。

### 字体和间距

字体名由用户的 PowerPoint 解释。视觉检查使用 LibreOffice，字体缺失时会替换，字宽差异可能造成预览中的意外换行或遮盖。

- Arial、Calibri、Cambria、Times New Roman、Courier New、Bookman Old Style、Century Schoolbook 在当前预览和 Office 中的字宽较可靠。
- 可用 Cambria、Bookman Old Style 或 Century Schoolbook 作标题，Calibri 或 Arial 作正文。
- 用户指定 Georgia、Trebuchet MS 等字体时照办，为容器多留约 10% 空间。Impact、Arial Black、Garamond、Consolas、Palatino Linotype、Calibri Light 的预览字宽也可能有差异。Aptos 在当前环境缺少度量兼容的替代字体，旧 Office 也可能未安装。
- 边距至少 0.5″，内容块间留 0.3–0.5″，并保持全稿间距一致。

| 元素 | 字号 |
|---|---|
| 页标题 | 36–44 pt，加粗 |
| 小标题 | 20–24 pt，加粗 |
| 正文 | 14–16 pt |
| 图注 | 10–12 pt，降低视觉权重 |

### 常见问题

- 用列、卡片或重点数字变化构图。同类页面的标题位置、字号、字体和对齐统一，标题末尾省去句号。段落和列表左对齐。
- 统一图表中坐标轴和数据标签的颜色、字体和字号。第二坐标轴、强调的系列或深色柱上的标签可单独处理。
- 选择与主题匹配的配色。没有指定背景时可用白色 `FFFFFF` 或用户的品牌色，避免惯用的米白底、标题下强调线、页眉页脚色带、侧边色条及卡片单侧装饰线。需要区分卡片时可用淡色底、阴影或图标。
- 文字和图标与背景保持对比度。文字需要与线形或图形边缘对齐时，设置 `margin: 0` 或补偿文本框内边距。
- 文本放不下时扩大容器、精简或分成多页。新稿正文不低于 14 pt，图注不低于 10 pt。编辑现有稿件时沿用模板字号。

## 质量检查

首轮渲染后检查重叠、溢出和错位。修好后重新渲染并复查。

### 内容检查

```bash
python scripts/slide_text.py output.pptx
```

检查缺漏、错字和顺序。使用模板时查找遗留占位文本。

```bash
python scripts/slide_text.py output.pptx | grep -iE "\bx{3,}\b|lorem|ipsum|\bTODO|\[insert|this.*(page|slide).*layout"
```

查到结果时修正后再交付。

### 文件检查

```bash
python scripts/office/validate.py output.pptx                      # 校验新建文稿
python scripts/office/validate.py output.pptx --original src.pptx  # 以原模板为基准校验
```

模板派生稿件始终传 `--original`，使 Schema 和页面检查以模板为基准，过滤模板自身已有错误。关系、内容类型和图表检查不使用此参数，仍会报告继承自模板的结构问题。

某些图表 XML 可通过 XSD 并被 LibreOffice 渲染，却仍会被 PowerPoint 拒绝打开。根据报错修复生成器。校验也无法发现 PowerPoint 会修复的所有错误，例如图表元素超过可重复次数。若从模板页删除带动画的形状，同时删除该页的 `<p:timing>` 及相关动画设置，以免触发修复。

### 视觉检查

将幻灯片转换成图像并逐页查看。检查文本框和页面边界的溢出或截断、元素重叠、来源和页脚与正文相撞、块间距小于 0.3″、版面疏密不均、页边图片或文字距边不到 0.5″、同列未对齐、文字或图标对比度不足、标题换行后装饰错位、文本框过窄导致频繁折行、跨页标题和图表标签样式不一致、单词或数字与单位被拆开，以及未替换的占位内容。字体预览不可靠时，以预留空间为判断依据。

<a id="converting-to-images"></a>

## 转换为图片

```bash
python scripts/office/soffice.py --headless --convert-to pdf output.pptx
rm -f slide-*.jpg
pdftoppm -jpeg -r 150 output.pdf slide
ls -1 "$PWD"/slide-*.jpg
```

用命令打印的绝对路径查看图片。`rm` 会清除上一次的残留图。`pdftoppm` 按总页数补零，小于 10 页为 `slide-1.jpg`，10–99 页为 `slide-01.jpg`，100 页起为 `slide-001.jpg`。

修改稿件后重跑完整转换流程，以重新生成 PDF 和图片。

## 依赖

`pptxgenjs`（预装）、`python-pptx`、`Pillow`、`defusedxml`、`lxml`、LibreOffice（使用 `scripts/office/soffice.py`）和 Poppler 的 `pdftoppm`。

<!-- 本文件基于 Anthropic Skills 进行简体中文翻译及适配。 -->

<!-- 本文件基于 Anthropic Skills 进行简体中文本地化。 -->
