<a id="upgrading-the-anthropic-python-sdk-0x---1x"></a>

# 将 `anthropic` Python SDK 从 0.x 升级到 1.x

> **如果你是通过 `/claude-api upgrade` 来到这里的：** 这就是你要找的文件。按顺序执行下面的步骤，不要向用户复述步骤概要。修改任何文件前，先执行步骤 0。

`anthropic` 1.x 有意将相对于最后一个 0.x 版本的改动控制在较小范围内。所有方法的结构保持不变，也无需采用新的用法。长期弃用的接口已移除，HTTP 层已从 `httpx` 迁移到其仍在维护的分支 `httpx2`，最低 Python 版本现为 3.10。几乎所有必要的修改都可以机械地完成。安装 1.x 后，类型检查器几乎能标出所有需要修改的位置，因此可以用 `pyright` / `mypy` 的输出交叉核对下面的清单。

SDK 仓库中的 `MIGRATION.md` 是权威的变更清单。条件允许时获取该清单（URL 见 `shared/live-sources.md` -> SDK 主版本升级指南）。如果它与本文件有出入，以 `MIGRATION.md` 为准，并在报告中说明。此 Agent Skill 中的其他 Python 文件可能仍包含 0.x 版本的细节。对于使用 1.x 的项目，以本文件为准。


---

<a id="step-0-confirm-scope-current-version-and-target"></a>

## 步骤 0：确认范围、当前版本和目标版本

**范围——除非范围已经明确，否则先询问再编辑。** 规则与模型迁移相同。如果请求未指定确切文件、具体目录或明确的文件列表，请提出一个问题，提供三个选项：（1）整个工作目录，（2）指定子目录，（3）指定文件，然后等待答复。`upgrade`、`upgrade python` 和“把我的项目迁移到 anthropic v1”都没有明确范围。子命令末尾的路径（`upgrade python src/`）可用于指定范围。只要范围包含项目根目录下的任何代码，该根目录中的依赖清单和锁文件（`pyproject.toml`、`requirements*.txt`、`setup.py`/`setup.cfg`、`Pipfile`、`uv.lock`、`poetry.lock`）也在范围内，确认范围时应说明这一点。

**当前版本。** 查看已声明的依赖要求（上述依赖清单中的 `anthropic...`）。如果项目环境可用，也查看已安装的版本（`python -c "import anthropic; print(anthropic.__version__)"`）。如果项目已经使用 1.x，则跳过依赖升级，只清理调用点。如果范围内没有声明该依赖（例如目录中只有脚本，或 `anthropic` 是传递依赖），无需新建依赖清单，升级代码并在报告中列出安装命令即可。

**目标版本。** 本文件涵盖的升级目标为 1.x，该版本发送的 API 版本为 `2023-06-01`。2.x 发送的 API 版本为 `2026-10-21`，升级到 2.x 应遵循 `shared/api-version-migration.md`。如果项目继续使用 1.x，该指南会引导你回到本文件。写入任何版本约束前，先确认确实已有 1.x 版本发布。使用 `pip index versions anthropic`（或使用 `curl -s https://pypi.org/pypi/anthropic/json` 并查看 `releases` 的键）。使用查到的最新 1.x 版本。如果尚无 1.x 版本发布，停止操作并告知用户，避免写入无法安装的依赖要求。如果因没有网络而无法核实，则使用 `>=1,<2` 继续，并在报告中列出未经核实的版本约束。

如果所选范围受 git 管理，编辑前先检查 `git status`。出现意外修改表示有进程在并行操作，应先暂停并查明情况，再继续。

<a id="step-1-inventory-the-call-sites"></a>

## 步骤 1：梳理调用点

在选定范围内搜索下列各项（使用 `rg -n -F` 搜索字面字符串，排除虚拟环境、`.git`、构建产物和随项目纳入的第三方代码），并保留命中列表作为检查清单。完成后重新运行搜索以验证结果。

| 搜索项 | 可找到的内容 | 对应章节 |
|---|---|---|
| 依赖清单、CI 配置、`tox.ini`、`noxfile.py`、`.python-version`、`Dockerfile` 中的 `requires-python`、`python_requires`、`python-version`、`py39`、`3.9` | 将 Python 最低版本设为 3.9 的配置 | 步骤 2 |
| 依赖清单或锁文件中的 `anthropic` 条目，以及 `httpx-aiohttp`、`httpx_aiohttp` | 需要调整的版本约束 | 步骤 2 |
| `import httpx`、`from httpx` | 可能将 `httpx` 对象传给 SDK 的模块 | 步骤 3 |
| `respx`、`pytest_httpx` / `httpx_mock`、`vcr`、`MockTransport`，以及 `HTTPXClientInstrumentor` / `opentelemetry.instrumentation.httpx`、`HttpxIntegration`（Sentry） | 对 `httpx` 打补丁，并会在没有提示的情况下失去对 SDK 流量可见性的 HTTP 模拟、链路追踪和 APM 插桩 | 步骤 3 |
| `with_raw_response` | 使用原始响应的调用点 | 步骤 4 |
| `LegacyAPIResponse`、`_legacy_response` | 引用已移除类的类型注解和导入语句 | 步骤 4 |
| `completions.create`、`HUMAN_PROMPT`、`AI_PROMPT`、`max_tokens_to_sample` | 已移除的 Text Completions API | 步骤 5 |
| `temperature`、`top_p`、`top_k`（关键字参数和带引号的字典键） | 已移除的采样参数，仅计入传给 Anthropic SDK 调用的命中项 | 步骤 6 |
| `output_format` | 原始 `output_format={...}` 字典与保持不变的辅助函数参数 `output_format=Model` | 步骤 6 |
| `BetaBase64PDFBlockParam`、`READ_MAX_BYTES`，从 `anthropic` 导入的 `ProxiesTypes` / `Transport`，以及从 `anthropic._types` 导入的 `AsyncTransport` / `ProxiesDict` | 已重命名或移除的导出项 | 步骤 7 |
| 传入 `stream=` 的 `.parse(` 调用 | `messages.parse(stream=...)` | 步骤 8 |
| `compaction_control` | 客户端工具运行器的上下文压缩 | 步骤 8 |
| `client.get` / `post` / `put` / `patch` / `delete` 调用中值为 `bytes` 的 `body=`（`b"..."`、`.encode()` 或 bytes 类型的变量） | 作为 `body=` 传入的原始字节数据 | 步骤 8 |
| 针对 `Stream` / `AsyncStream` 执行的 `isinstance(` 检查 | 针对消息流的检查 | 步骤 8 |
| `default_headers`、`extra_headers`、`ANTHROPIC_CUSTOM_HEADERS` | 需要检查是否有仅大小写不同的重复键或 `bytes` 值的 HTTP 标头映射 | 步骤 9 |
| `AnthropicBedrock(`、`AsyncAnthropicBedrock(` | 可能依赖旧区域回退机制的 Bedrock 客户端 | 步骤 10 |

编辑前先对每项命中结果分类：**SDK 调用点**（修改）、**使用同名标识符但与 SDK 无关的代码**（保留原样，例如对其他服务的 `httpx` 调用、`urllib.parse`、pydantic 的 `.parse_obj`，或恒温器的 `temperature` 变量）、**测试**（修改并保留测试的实际验证作用）、**范围内的文档或 README 片段，或 notebook**（修改。对于 `.ipynb`，搜索会命中 JSON 单元格的源内容。修改源代码字符串，包括含 `%pip install` 的行，并确保 JSON 仍然有效）。切勿修改已安装的软件包或随项目纳入的第三方代码。

<a id="step-2-environment---python--310-and-the-dependency-pins"></a>

## 步骤 2：环境要求——Python >= 3.10 和依赖版本约束

- **[需决定] Python 最低版本。** 1.x 要求 Python 3.10 或更高版本。如果项目仍声明支持或测试 3.9（例如 `requires-python = ">=3.9"`、Trove 分类器、`3.9` CI 矩阵中的条目、tox/nox 环境或 `python:3.9` 基础镜像），应由用户决定是否调整。将提高最低版本和调整 CI 矩阵作为独立的变更块提出，并在报告中明确说明。在 Python 3.9 上，`pip` 会继续解析到最后一个 0.x 版本，因此在用户升级 Python 之前，现有用法不会受影响。
- **[破坏性变更] `anthropic` 的依赖要求。** 按文件现有的写法更新。版本范围使用 `anthropic>=1,<2`，兼容版本约束使用 `anthropic~=1.0` 或 Poetry 的 `^1.0`，项目固定到确切版本时使用 `anthropic==<latest 1.x from Step 0>`。可选依赖组（`anthropic[bedrock]`、`[vertex]`、`[aiohttp]`）保持不变。如果能够运行项目使用的工具（`uv lock`、`poetry lock`、`pip-compile`、`pipenv lock`），就用它重新生成锁文件，否则向用户提供确切的命令。
- **`httpx-aiohttp`。** 如果固定其版本仅仅是为了让 `DefaultAioHttpClient()` 正常工作，请移除这项依赖。aiohttp 传输层现在随 SDK 一同发布，`aiohttp` 可选依赖组仅安装 `aiohttp`。
- **`httpx2` / `httpx`。** 完成步骤 3 后，如果有任何项目模块直接导入 `httpx2`，请将 `httpx2` 加入已声明的依赖（`anthropic` 会传递引入它，但直接导入的依赖应显式声明）。`httpx2` 有独立的版本序列，从 2.0 开始。请写入 `httpx2>=2.0`（或采用 `anthropic` 解析出的版本 `pip index versions httpx2`），切勿沿用旧的 `httpx` 版本约束中的写法，例如 `>=0.27`。只有项目在 SDK 之外仍使用 `httpx` 时，才保留这项依赖声明。

Pydantic v1 和 v2 仍受支持，环境的其他方面均无变化。

<a id="step-3-httpx---httpx2-only-where-objects-cross-the-sdk-boundary"></a>

## 步骤 3：从 `httpx` 迁移到 `httpx2`，仅修改与 SDK 交换对象的地方

`httpx2` 是 `httpx` 仍在维护的分支，与其 API 兼容（类和行为均相同）。这一变更只影响**传给** SDK 或**从** SDK 接收的 `httpx` 对象。普通值（`timeout=30.0`、`max_retries=3`）无需修改。

- **[不兼容变更] 传入的对象。** `httpx.Timeout`、`httpx.Limits`、传输层对象（`httpx.HTTPTransport(...)`、`AsyncHTTPTransport`、`MockTransport`）以及完整的客户端实例（用作 `http_client=` 的 `httpx.Client` / `AsyncClient`）都必须来自 `httpx2`。将基于旧版 `httpx` 的客户端作为 `http_client=` 传入，会在构造时引发 `TypeError`。除了交给 `Anthropic(...)` 的最外层对象，项目自身的中间件也要迁移。`class TracingTransport(httpx.BaseTransport)` 的子类、封装器委托调用的内部 `httpx.HTTPTransport()`、`httpx.Auth` 流程以及 `event_hooks` 可调用对象的类型注解，都要改用 `httpx2`。如果封装器仍委托给基于旧版 `httpx` 的传输层对象，它交给 SDK 的就是 `httpx.Response` 对象。如果模块只为 SDK 使用 `httpx`，给导入设置别名（`import httpx2 as httpx`）即可，其余代码无需修改。如果模块还用 `httpx` 与其他服务通信，就同时导入两个包，只将传给 SDK 的对象切换到 `httpx2`。如果可以直接省去该导入，优先使用 SDK 自身重新导出的 `anthropic.Timeout`、`anthropic.DefaultHttpxClient`、`anthropic.DefaultAsyncHttpxClient`、`anthropic.DefaultAioHttpClient`（它们都已基于 `httpx2`，且保持不变）。

  ```python
  # Before
  import httpx
  from anthropic import Anthropic, DefaultHttpxClient

  client = Anthropic(
      timeout=httpx.Timeout(60.0, connect=5.0),
      http_client=DefaultHttpxClient(proxy="http://proxy.example", transport=httpx.HTTPTransport(retries=1)),
  )

  # After
  import httpx2 as httpx
  from anthropic import Anthropic, DefaultHttpxClient

  client = Anthropic(
      timeout=httpx.Timeout(60.0, connect=5.0),
      http_client=DefaultHttpxClient(proxy="http://proxy.example", transport=httpx.HTTPTransport(retries=1)),
  )
  ```

- **[需决策] 应用程序也可以在整个进程中设置别名。** `httpx2.alias_httpx()` 会让整个进程中的 `import httpx` / `import httpcore` 分别解析为 `httpx2` / `httpcore2`，因此无需修改其他代码。如果迁移范围是一个**应用程序**，且该应用程序在 SDK 与其他 `httpx` 代码之间共享客户端、传输层对象或异常类型，或者依赖直接对 `httpx` 打补丁的工具（追踪 / APM 插桩、HTTP 模拟，见下文的**插桩和测试**），就用这个办法代替修改导入语句。必须遵守两条规则。第一，必须在任何代码导入 `httpx` 或 `httpcore` 之前调用它，因此要放在入口点最开头。否则会引发 `RuntimeError`，重复调用则不会产生任何效果。第二，此方法仅适用于应用程序。切勿代表**库**的用户将它加入该库的导入路径，库中应改写导入语句。在报告中说明你选择了哪种方案及其原因。

  ```python
  # 应用程序入口点最开头的几行
  import httpx2

  httpx2.alias_httpx()

  import httpx  # 现在指向 httpx2 模块：`httpx.Client is httpx2.Client`
  ```

- **[不兼容变更] 返回的对象。** `APIStatusError.response`、`APIConnectionError.request`、原始响应和流式响应上的 `.http_response` / `.headers` / `.url`、`http_client` 事件钩子收到的 `request` / `response` 参数，以及低层 `client.get/post/...` 方法上的 `cast_to=httpx.Response`，现在都采用 `httpx2` 的类型，属性完全相同。只有 `isinstance` 检查以及写有 `httpx.Response` / `httpx.Request` / `httpx.Headers` / `httpx.URL` 的类型注解需要改动（`httpx2.Response`，……）。
- **已移除的重新导出。** `anthropic.Transport` 和 `anthropic.ProxiesTypes` 已移除，`anthropic._types` 也不再导出 `AsyncTransport` / `ProxiesDict`。请使用 `httpx2.BaseTransport`、`httpx2.AsyncBaseTransport`、`httpx2.Proxy`（或代理 URL 字符串）。
- **插桩和测试。** 通过对 `httpx` 打补丁来观测 HTTP 流量或为 HTTP 提供桩的库，包括 OpenTelemetry 的 `HTTPXClientInstrumentor`、Sentry 的 `httpx` 集成、`respx`、`pytest-httpx` 和 `vcrpy`，仍能正常导入，却会悄无声息地丢失对 SDK 请求的观测，因此不会出现明显的报错。修复方法仍是调用 `httpx2.alias_httpx()`，并且要在导入上述任何库或 `httpx` 之前调用。无需换用某个 `*-httpx2` 插桩包（如果要依赖这类包，先确认该名称对应的发行版本确实存在且包含实际内容）。对于插桩，将调用放在应用程序入口点的最开头。对于 pytest，将调用放在提前加载的插件中，确保它先于 `respx` / `pytest-httpx` 和测试模块的加载执行，如下所示。

  ```python
  # tests/_alias_httpx.py
  import httpx2

  httpx2.alias_httpx()  # `import httpx` / `import httpcore` 现在分别解析为 httpx2 / httpcore2
  ```

  ```toml
  # pyproject.toml
  [tool.pytest.ini_options]
  addopts = "-p tests._alias_httpx"
  pythonpath = ["."]
  ```

  将这段配置合并到现有的 `addopts` 中，保留原有配置（等效的 `pytest.ini` / `setup.cfg` / `tox.ini` 也采用相同方式）。传输层的测试替身（`httpx2.Client(transport=httpx2.MockTransport(handler))` 和类型标注为 `httpx2.Request -> httpx2.Response` 的处理函数）只需更换导入。

<a id="step-4-with_raw_response-returns-apiresponse--asyncapiresponse"></a>

## 第 4 步：`.with_raw_response` 返回 `APIResponse` / `AsyncAPIResponse`

过去，两种客户端上的 `.with_raw_response` 都返回 `LegacyAPIResponse`。现在它返回的类与 `.with_streaming_response` 已在使用的类相同，由此带来两项变化。

- **[不兼容变更] 在异步客户端上，读取响应体需要使用 await**。`parse()`、`json()`、`text()`、`read()` 都是协程。要判断使用同步还是异步方式，请查看该访问器所属的客户端（`AsyncAnthropic` 和其他 `Async*` 平台客户端），或者检查 `.with_raw_response...(...)` 调用本身是否带有 `await`。仅凭外层函数无法判断。
- **[不兼容变更] `.text` 和 `.content` 现在都是方法，同步客户端也是如此。** `.text` -> `.text()`，`.content` -> `.read()`。新类也直接公开 `json()` 和 `iter_bytes()` / `iter_text()` / `iter_lines()` 迭代器。0.x 代码通过 `r.http_response` 访问它们，这种用法仍然有效，无需改写。

| 0.x（`LegacyAPIResponse`） | 1.x 同步（`APIResponse`） | 1.x 异步（`AsyncAPIResponse`） |
|---|---|---|
| `r.parse()` | `r.parse()` | `await r.parse()` |
| `r.text` | `r.text()` | `await r.text()` |
| `r.content` | `r.read()` | `await r.read()` |
| -（仅有 `r.http_response.json()`） | `r.json()` | `await r.json()` |
| -（仅有 `r.http_response.iter_bytes()` ...） | `r.iter_bytes()` / `.iter_text()` / `.iter_lines()` | `async for chunk in r.iter_bytes():` ... |
| `.headers`、`.status_code`、`.url`、`.request_id`、`.retries_taken`、`.http_response`、`.elapsed` | 不变 | 不变（普通属性，始终无需 await） |

```python
# 修改前（异步客户端）
raw = await client.messages.with_raw_response.create(...)
print(raw.headers["request-id"], raw.text)
message = raw.parse()

# After
raw = await client.messages.with_raw_response.create(...)
print(raw.headers["request-id"], await raw.text())
message = await raw.parse()
```

每处修改都应针对能够确认来自 `.with_raw_response.` 调用的值，沿变量、返回值和 fixture 追踪该值。其他对象上的 `.parse()` / `.text` 不要改，也不要重复使用 await。将 `anthropic._legacy_response.LegacyAPIResponse` 的类型注解和导入改为 `anthropic.APIResponse` / `anthropic.AsyncAPIResponse`。`.with_streaming_response` 代码保持不变。

<a id="step-5-text-completions---messages-the-one-non-mechanical-change"></a>

## 第 5 步：从 Text Completions 迁移到 Messages（唯一无法机械替换的变更）

**[不兼容变更]** `client.completions.create()`（`/v1/complete`）、`Completion` 类型以及 `anthropic.HUMAN_PROMPT` / `anthropic.AI_PROMPT` 常量均已移除，`AnthropicBedrock` 中也不再提供它们。将每处调用迁移到 `client.messages.create()`，具体改动如下。

- 将 `f"{HUMAN_PROMPT} ...{AI_PROMPT}"` 提示词字符串改为 `messages=[{"role": "user", "content": "..."}]`。将首个 `HUMAN_PROMPT` 之前用作指令的文本移入 `system=`。将交替出现的 `HUMAN_PROMPT`/`AI_PROMPT` 对话轮次改成交替出现的 `user`/`assistant` 消息。
- `max_tokens_to_sample=` -> `max_tokens=`。保留 `stop_sequences=`。按第 6 步处理 `temperature`/`top_p`/`top_k`。
- `completion.completion` -> `message.content` 的文本块（`"".join(b.text for b in message.content if b.type == "text")`）。沿用 `stop_reason` 的值（`"stop_sequence"`、`"max_tokens"`），并用新的 `"end_turn"` 表示正常完成。
- 将 `stream=True` 的补全调用迁移到 `client.messages.stream(...)` 及其 `text_stream`。

```python
# Before
from anthropic import AI_PROMPT, HUMAN_PROMPT

completion = client.completions.create(
    model="claude-2.1",
    max_tokens_to_sample=256,
    prompt=f"{HUMAN_PROMPT} Why is the sky blue?{AI_PROMPT}",
)
print(completion.completion)

# After
message = client.messages.create(
    model="claude-opus-5-5",
    max_tokens=256,
    messages=[{"role": "user", "content": "Why is the sky blue?"}],
)
print("".join(block.text for block in message.content if block.type == "text"))
```

**[需决策] 模型。** 仍使用 Text Completions 的代码通常会固定使用已退役的模型（`claude-2.x`、`claude-instant-*`），这类模型无论使用哪个 SDK 版本都会返回 404。如果固定的模型仍在提供服务，就继续使用。否则切换到 `claude-opus-5-5`，使代码能够运行，在报告中醒目地说明这项变更，并引导用户使用 `/claude-api migrate` 在新模型上验证提示词。Text Completions 时期的提示词正是 `shared/prompt-audit.md` 所针对的场景。

<a id="step-6-removed-request-parameters"></a>

## 第 6 步：已移除的请求参数

- **[不兼容变更] `temperature`、`top_p`、`top_k`** 已不再被 `messages.create()` / `.stream()` / `.parse()`、它们对应的 `beta.messages` 接口或 `beta.messages.tool_runner()` 接受（传入这些参数会引发 `TypeError`）。`messages.batches.create()` 中用于单个请求的 `params` TypedDict 也已移除这些参数（类型检查器会标记相应的键，但 SDK 在运行时仍会转发它们）。请删除这些参数。移除发生在 1.x 的签名中，API 版本 `2023-06-01` 本身并未移除这些参数（在 `2026-10-21` 上，API 会对所有模型拒绝这三个参数，见 `shared/api-version-migration.md`）。是否仍遵循这些参数取决于具体模型（`shared/model-migration.md`）。Opus 4.7 及更高版本对任何携带其中一个参数的请求都返回 400，即使传入的是默认值。Claude Sonnet 5.5、Claude Sonnet 5 和 Claude Haiku 5.5 会拒绝非默认值。早于上述版本且仍在提供服务的模型都接受这些参数，包括 Claude 4.6 / 4.5 系列（Opus 4.6、Sonnet 4.6、Haiku 4.5，以及在 2027-01-22 退役前的 Opus 4.5），以及 Amazon Bedrock 和 Google Cloud Vertex AI 各自仍在提供的更早期模型（这些平台自行制定退役时间表）。因此，**[需决策]** 如果升级后代码仍会发送 `2023-06-01`，该调用固定使用上述某个接受这些参数的模型，并且代码明确依赖这项设置（例如有文档记录的确定性要求，或针对 temperature 参数的 A/B 测试），就将相应参数移入 `extra_body` 并保留它。`extra_body={"temperature": 0.2}` 会原样合并到请求 JSON 中。对于 `messages.batches.create()` 请求，请将该键保留在该请求的 `params` 字典中（如上所述，SDK 会转发它）。如果某个调用固定使用的模型已被所在平台退役（对于 Claude API，请查看 `shared/models.md` 中的 Retired Models，或查看 Deprecated Models 中 Retires 日期已过的模型），应先通过 `migrate` 流程处理。该调用需要替换模型，能否保留这项设置由替换后的模型决定。在报告中说明哪些调用以这种方式保留了设置。如果某项测试原本只用于断言这些参数会被透传，就保留该测试并改为断言仍然存在的参数（`stop_sequences`、`metadata`、`service_tier`、`max_tokens`），让测试继续发挥作用。

  ```python
  # Before
  client.messages.create(..., model="claude-sonnet-4-6", temperature=0.2)

  # 修改后（仅当固定使用的模型接受该参数、代码依赖该参数且代码发送 2023-06-01 时）
  client.messages.create(..., model="claude-sonnet-4-6", extra_body={"temperature": 0.2})
  ```

- **[BREAKS] 以原始 dict 或 TypedDict 传入 `output_format={...}`。** `beta.messages.create()`、`beta.messages.count_tokens()` 和批处理参数已移除这个参数。`messages.stream()`、`messages.count_tokens()`、`beta.messages.stream()` 这些 helper 过去也接受字典，现在传入会抛出 `TypeError`。把字典形式改为 `output_config={"format": {...}}`。若已传入 `output_config`，例如其中已设置 `effort`，将格式合并到同一个对象中。若值为一个类型，例如传给 `parse()`、`stream()`、`tool_runner()` 或非 Beta 的 `messages.count_tokens()` 的 Pydantic 模型或类，则保留 `output_format=SomeModel`。这是这些 helper 仍接受的形式。`beta.messages.count_tokens()` 过去只接受字典形式，现在已经没有 `output_format`。按传入的值区分。字典字面量如 `{"type": "json_schema", ...}` 需要迁移，类名继续沿用。

  ```python
  # Before
  client.beta.messages.create(..., output_format={"type": "json_schema", "schema": Order.model_json_schema()})

  # After
  client.beta.messages.create(..., output_config={"format": {"type": "json_schema", "schema": Order.model_json_schema()}})
  # 也可以用 client.beta.messages.parse(..., output_format=Order)，这种写法通常更合适
  ```

<a id="step-7-renamed-and-removed-names-pure-renames"></a>

## 第 7 步：名称重命名与移除（仅涉及名称变更）

**[不兼容变更]** 替换导入和所有引用。替代类型完全相同。

| 已移除 | 替代项 |
|---|---|
| `anthropic.types.beta.BetaBase64PDFBlockParam` | `anthropic.types.beta.BetaRequestDocumentBlockParam` |
| `anthropic.Transport` / `anthropic.ProxiesTypes`（以及 `anthropic._types.AsyncTransport` / `ProxiesDict`） | `httpx2.BaseTransport` / `httpx2.Proxy`（`httpx2.AsyncBaseTransport`） |
| `anthropic.HUMAN_PROMPT` / `anthropic.AI_PROMPT` | 无，见第 5 步 |
| `anthropic.lib.tools.agent_toolset.READ_MAX_BYTES` | `anthropic.lib.tools.agent_toolset.DEFAULT_MAX_FILE_BYTES` |

<a id="step-8-removed-helper-arguments-and-behaviour"></a>

## 第 8 步：移除的辅助函数参数和行为

- **[不兼容变更] `messages.parse(..., stream=True)`**（以及 `beta.messages.parse`）已移除该参数（该参数从未启用过流式传输）。请使用支持相同结构化输出类型的流式辅助函数：

  ```python
  # Before
  result = client.messages.parse(..., output_format=Order, stream=True)

  # After
  with client.messages.stream(..., output_format=Order) as stream:
      order = stream.get_final_message().parsed_output
  ```

  对于 `parse(..., stream=False)`，只需移除该参数。
- **[不兼容变更] `tool_runner(compaction_control=...)`** - 客户端上下文压缩已移除，改用服务端上下文压缩。沿用原有的 `context_token_threshold` 作为触发阈值（API 允许的最小值为 50,000。低于该值时调高至 50,000，并说明这一调整）：

  ```python
  # Before
  runner = client.beta.messages.tool_runner(..., compaction_control={"enabled": True, "context_token_threshold": 100_000})

  # After
  runner = client.beta.messages.tool_runner(
      ...,
      betas=["compact-2026-01-12"],
      context_management={"edits": [{"type": "compact_20260112", "trigger": {"type": "input_tokens", "value": 100_000}}]},
  )
  ```

  如果 runner 外层的循环自行重建 `messages`，请确保它追加完整的 `message.content`（包括上下文压缩块）。参见 `python/claude-api/README.md` 中的 Compaction 一节。
- **[不兼容变更] 在 `client.get/post/put/patch/delete` 上将原始 `bytes` 用作 `body=`**。现在 `body=` 始终会被序列化为 JSON。原始载荷以及用于流式上传的迭代器应通过 `content=` 传入：

  ```python
  # Before
  client.post("/v1/example", body=b"raw payload", cast_to=httpx.Response)

  # After
  client.post("/v1/example", content=b"raw payload", cast_to=httpx2.Response)
  ```

- **[不兼容变更] 用于匹配 `client.messages.stream()` 对象的 `isinstance(x, anthropic.Stream)` / `AsyncStream`** 现在返回 `False`（兼容层及其 `DeprecationWarning` 已移除）。请改为检查 `anthropic.lib.streaming.MessageStream` / `AsyncMessageStream`，仅在值确实是原始 `create(stream=True)` 流时保留 `Stream`。

<a id="step-9-header-names-are-matched-case-insensitively"></a>

## 第 9 步：匹配标头名称时忽略大小写

通常无需修改。SDK 现在合并 `default_headers`、`extra_headers`、`with_options(default_headers=...)` 和 `ANTHROPIC_CUSTOM_HEADERS` 时会忽略标头名称的大小写。后出现的条目会覆盖先前的同名标头（包括 SDK 自行设置的标头），`omit` 删除标头时也按同样的规则匹配。检查第 1 步的匹配结果，只修正以下两种情况。**[需决定]** 同一个标头名称有两种大小写写法，且代码依赖两行都被发送时，请将两个值用逗号连接后作为一个值发送。**[不兼容变更]** `bytes` 类型的标头值现在会引发异常，请对这些值执行 `.decode()`。

<a id="step-10-bedrock---a-region-is-required"></a>

## 第 10 步：Bedrock 必须指定区域

**[需决定]** 未配置区域时，`AnthropicBedrock()` / `AsyncAnthropicBedrock()` 此前会发出警告并回退到 `us-east-1`，现在会在构造时引发 `ValueError`。区域按以下顺序查找：`aws_region=` -> `AWS_REGION` / `AWS_DEFAULT_REGION` -> 为 boto3 session / `aws_profile` 配置的区域（查找区域时现在会采用 profile 配置）。对于每个未传入 `aws_region=` 的构造调用，请检查部署配置是否提供了区域（查看仓库中的环境变量文件、Dockerfile、部署清单和 AWS profile 配置）。如果能确认部署已提供区域，则无需修改。如果无法确认，**不要**自行指定区域，在报告中列出该调用位置并注明需要 `aws_region=` 或 `AWS_REGION`。只有用户确认实际使用的确实是原先的隐式默认区域时，才将 `"us-east-1"` 硬编码进去。

Bedrock 的流式传输行为也有变化。SDK 现在会跳过无法识别的事件类型。唯一已知的情况是 `amazon-bedrock-invocationMetrics` 帧。可以删除过滤这些帧的代码。*读取*调用指标的代码在 1.x 中将无法再收到这些指标。**[需决定]** 在报告中列出这类代码（SDK 请这类用户提交 issue）。

<a id="step-11-verify"></a>

## 第 11 步：验证

1. 在工作范围内重新执行第 1 步的 grep 搜索。每个剩余的匹配项都要说明保留原因（例如无关的 `httpx` 用法、`Raw*` 名称、辅助函数 `output_format=Model`），并将原因写入报告。
2. `python -m compileall -q <scope>` 必须通过。如果项目配置了类型检查器，请运行它。几乎所有遗漏的调用位置都会在 1.x 上报类型错误。如果测试套件无需凭据即可运行，请运行它。
3. 如果环境中已安装 1.x，请执行 `python -c "import anthropic, httpx2; print(anthropic.__version__)"`。

<a id="step-12-report"></a>

## 第 12 步：报告

先说明结果，再列出以下内容：

- 按上述步骤归类的变更，注明文件数量和值得关注的文件。
- **由用户决定的事项**，包括 Python 最低版本和 CI 矩阵（第 2 步）、修改导入还是采用 `alias_httpx()`（第 3 步）、代码对采样参数的依赖（第 6 步）、为迁移后的 completions 调用选择的模型（第 5 步）、大小写不同的同名标头（第 9 步），以及 Bedrock 区域和调用指标（第 10 步）。
- 如果在任何位置引入了 `httpx2`，请用一行说明其来源，因为审阅者和供应链扫描工具可能会将陌生的包名标记为疑似利用拼写相近名称的仿冒包。它是 SDK 自身的 HTTP 依赖项，由 `httpx` 的原作者维护的 fork，由 Pydantic（`github.com/pydantic/httpx2`）发布，版本系列为 2.x。
- 未能验证的事项（如处于离线环境而无法完成的 PyPI 检查、缺少类型检查器、无法运行的测试，或需要先安装新包的 pre-commit hooks），以及完成验证所需的确切命令，包括安装或生成锁文件的命令，以及适用时的 `pip uninstall httpx-aiohttp`。

<a id="checklist"></a>

## 检查清单

- [ ] **[不兼容变更]** 已按项目固定依赖版本的方式将 `anthropic` 的版本要求更新为 1.x，并重新生成锁文件或提供了生成命令
- [ ] **[需决定]** 已将 Python >= 3.10 的最低版本要求和 CI 矩阵作为独立的差异块提出
- [ ] **[不兼容变更]** 传给 SDK 或从 SDK 接收的 `httpx` 对象（包括自定义 transport、认证流程和 event hooks）均来自 `httpx2`，或 **[需决定]** 在应用入口顶部使用 `httpx2.alias_httpx()`。别名已涵盖对 `httpx` 打补丁的插桩和 mocking（`respx`、`pytest-httpx`、`vcrpy`、OpenTelemetry、Sentry）。已移除 `httpx-aiohttp`。若导入了 `httpx2>=2.0`，则已声明该依赖项
- [ ] **[不兼容变更]** 异步 `.with_raw_response`：在 `parse()/json()/text()/read()` 上使用 `await`，所有 `.text` 均改为 `.text()`，所有 `.content` 均改为 `.read()`，且已替换 `LegacyAPIResponse` 类型注解
- [ ] **[不兼容变更]** `completions.create` / `HUMAN_PROMPT` / `AI_PROMPT` 已迁移到 Messages。**[需决定]** 已列出需要选择的模型
- [ ] **[不兼容变更]** 已从 SDK 调用中移除 `temperature` / `top_p` / `top_k`，或 **[需决定]** 仅在升级后代码仍发送 API 版本 `2023-06-01`、调用固定使用较旧的模型、*且*该调用明显依赖此设置时，才移至 `extra_body`。所有原始 `output_format={...}` 均已迁移到 `output_config={"format": ...}`（包括辅助函数中的用法），辅助函数的 `output_format=Model` 保持原样
- [ ] **[不兼容变更]** `BetaBase64PDFBlockParam` -> `BetaRequestDocumentBlockParam`，`Transport`/`AsyncTransport`/`ProxiesTypes` -> `httpx2` 系列名称，`READ_MAX_BYTES` -> `DEFAULT_MAX_FILE_BYTES`
- [ ] **[不兼容变更]** `parse(stream=)` -> `messages.stream()`，`compaction_control` -> 服务端上下文压缩，`body=bytes` -> `content=`，针对 `Stream` 的 isinstance 检查已改用新的类型
- [ ] **[需决定]** 大小写不同的同名标头值已合并。**[不兼容变更]** `bytes` 类型的标头值已解码
- [ ] **[需决定]** 已列出无法查明区域的 Bedrock 构造调用，未擅自指定区域。已标记使用调用指标的代码
- [ ] 已执行第 11 步的验证，并撰写第 12 步的报告

<!-- 本文件基于 Anthropic Skills 进行简体中文本地化。 -->
