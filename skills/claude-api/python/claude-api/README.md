<a id="claude-api---python"></a>

# Claude API - Python

<a id="installation"></a>

## 安装

```bash
pip install anthropic
```

<a id="client-initialization"></a>

## 客户端初始化

```python
import anthropic

# 默认方式，从环境中获取凭据：
# ANTHROPIC_API_KEY、ANTHROPIC_AUTH_TOKEN 或 `ant auth login` 配置文件。
# 本地开发时优先使用此方式，避免硬编码密钥。
client = anthropic.Anthropic()

# 显式指定 API 密钥（仅在必须注入特定密钥时使用）
client = anthropic.Anthropic(api_key="your-api-key")

# 异步客户端
async_client = anthropic.AsyncAnthropic()
```

---

<a id="client-configuration"></a>

## 客户端配置

<a id="per-request-overrides"></a>

### 按请求覆盖配置

使用 `with_options()` 仅为单次调用覆盖客户端配置，同时保持客户端本身的配置不变：

```python
client.with_options(timeout=5.0, max_retries=5).messages.create(
    model="claude-opus-5-5",
    max_tokens=1024,
    messages=[{"role": "user", "content": "Hello"}],
)
```

<a id="timeouts"></a>

### 超时

默认请求超时为 10 分钟。传入浮点数（单位为秒）或 `anthropic.Timeout`，以便更细致地控制超时。发生超时时，SDK 会抛出 `anthropic.APITimeoutError`（并按 `max_retries` 的设置重试）。

```python
client = anthropic.Anthropic(timeout=20.0)
client = anthropic.Anthropic(
    timeout=anthropic.Timeout(60.0, read=5.0, write=10.0, connect=2.0),
)
```

`anthropic` 1.x 基于 [`httpx2`](https://pypi.org/project/httpx2/) 构建，而非 `httpx`。`anthropic.Timeout` 是 `httpx2.Timeout`。如果自行导入 HTTP 库，请使用 `import httpx2 as httpx`。来自 `httpx` 包的对象（`httpx.Timeout`、`httpx.Client`、传输层对象和连接限制对象）会被拒绝，或导致请求在发送时失败。关于 `httpx` 时期的现有代码，请参阅 [v1 迁移指南](https://github.com/anthropics/anthropic-sdk-python/blob/main/MIGRATION.md) 和 `/claude-api upgrade python`。

<a id="retries"></a>

### 重试

遇到连接错误或状态码 408、409、429 和 >=500 时，SDK 会按指数退避策略自动重试（默认重试 2 次）。在客户端上或通过 `with_options()` 设置 `max_retries`，设为 `max_retries=0` 可禁用重试。

<a id="async-performance-aiohttp-backend"></a>

### 异步性能（aiohttp 后端）

对于高并发异步工作负载，请安装 `anthropic[aiohttp]` 并传入 `DefaultAioHttpClient`，以替代默认的 httpx2 后端：

```python
from anthropic import AsyncAnthropic, DefaultAioHttpClient

async with AsyncAnthropic(http_client=DefaultAioHttpClient()) as client:
    ...
```

<a id="custom-http-client-proxy-base-url"></a>

### 自定义 HTTP 客户端（代理、基础 URL）

使用 `DefaultHttpxClient` / `DefaultAsyncHttpxClient`，避免直接使用原始的 `httpx2.Client`，且切勿使用 `httpx` 包中的客户端，以保留 SDK 的默认超时设置和连接限制：

```python
from anthropic import Anthropic, DefaultHttpxClient

client = Anthropic(
    base_url="http://my.test.server.example.com:8083",  # 也可使用环境变量 ANTHROPIC_BASE_URL
    http_client=DefaultHttpxClient(proxy="http://my.test.proxy.example.com"),
)
```

<a id="logging"></a>

### 日志记录

设置 `ANTHROPIC_LOG=debug`（或 `info`），即可通过标准的 `logging` 模块启用 SDK 日志记录。

---

<a id="basic-message-request"></a>

## 基本消息请求

```python
response = client.messages.create(
    model="claude-opus-5-5",
    max_tokens=16000,
    messages=[
        {"role": "user", "content": "What is the capital of France?"}
    ]
)
# response.content 是内容块对象列表（TextBlock、ThinkingBlock、
# ToolUseBlock 等）。访问 .text 前请检查 .type。
for block in response.content:
    if block.type == "text":
        print(block.text)
```

---

<a id="system-prompts"></a>

## 系统提示词

```python
response = client.messages.create(
    model="claude-opus-5-5",
    max_tokens=16000,
    system="You are a helpful coding assistant. Always provide examples in Python.",
    messages=[{"role": "user", "content": "How do I read a JSON file?"}]
)
```

<a id="mid-conversation-system-messages-model-gated"></a>

### 对话中的系统消息（仅部分模型支持）

如果在对话过程中收到操作者指令（例如切换模式或注入状态），请将 `{"role": "system", ...}` 追加到 `messages`，避免修改顶层 `system`。这样可以保留已缓存的前缀，并让指令具有操作者权限。该系统消息必须紧跟在用户消息之后（或紧跟在以服务端工具调用结尾的 `assistant` 消息之后），且必须是 `messages` 中的最后一项，或紧跟一个 `assistant` 轮次。该系统消息不能是 `messages[0]`。不支持此功能的模型会返回 400（`role 'system' is not supported on this model`）。有关何时使用这种消息、何时使用顶层 `system`，请参阅 `shared/prompt-caching.md`。

```python
response = client.messages.create(
    model=MODEL_ID,  # 模型必须支持对话中的系统消息
    max_tokens=16000,
    system=[{"type": "text", "text": STABLE_SYSTEM, "cache_control": {"type": "ephemeral"}}],
    messages=history + [
        {"role": "user", "content": user_message},
        {"role": "system", "content": "Terse mode enabled - keep responses under 40 words."},
    ],
)  # 直接使用常规的 client.messages.create，无需 beta 请求头
```

---

<a id="vision-images"></a>

## 视觉（图像）

<a id="base64"></a>

### Base64

```python
import base64

with open("image.png", "rb") as f:
    image_data = base64.standard_b64encode(f.read()).decode("utf-8")

response = client.messages.create(
    model="claude-opus-5-5",
    max_tokens=16000,
    messages=[{
        "role": "user",
        "content": [
            {
                "type": "image",
                "source": {
                    "type": "base64",
                    "media_type": "image/png",
                    "data": image_data
                }
            },
            {"type": "text", "text": "What's in this image?"}
        ]
    }]
)
```

<a id="url"></a>

### URL

```python
response = client.messages.create(
    model="claude-opus-5-5",
    max_tokens=16000,
    messages=[{
        "role": "user",
        "content": [
            {
                "type": "image",
                "source": {
                    "type": "url",
                    "url": "https://example.com/image.png"
                }
            },
            {"type": "text", "text": "Describe this image"}
        ]
    }]
)
```

---

<a id="prompt-caching"></a>

## 提示词缓存

缓存大段上下文可降低成本（最多节省 90%）。**缓存采用前缀匹配**，前缀中任何位置的字节发生变化，都会使该位置之后的缓存失效。有关缓存位置的设置方式、架构指导（固定系统提示词、确保工具顺序确定、安排易变内容的位置），以及排查无提示缓存失效的检查清单，请参阅 `shared/prompt-caching.md`。

<a id="automatic-caching-recommended"></a>

### 自动缓存（推荐）

使用顶层 `cache_control` 自动缓存请求中最后一个可缓存的内容块，无需逐个标注内容块：

```python
response = client.messages.create(
    model="claude-opus-5-5",
    max_tokens=16000,
    cache_control={"type": "ephemeral"},  # 自动缓存最后一个可缓存的内容块
    system="You are an expert on this large document...",
    messages=[{"role": "user", "content": "Summarize the key points"}]
)
```

<a id="manual-cache-control"></a>

### 手动控制缓存

如需精细控制，请将 `cache_control` 添加到指定的内容块：

```python
response = client.messages.create(
    model="claude-opus-5-5",
    max_tokens=16000,
    system=[{
        "type": "text",
        "text": "You are an expert on this large document...",
        "cache_control": {"type": "ephemeral"}  # 默认 TTL 为 5 分钟
    }],
    messages=[{"role": "user", "content": "Summarize the key points"}]
)

# 显式指定 TTL（生存时间）
response = client.messages.create(
    model="claude-opus-5-5",
    max_tokens=16000,
    system=[{
        "type": "text",
        "text": "You are an expert on this large document...",
        "cache_control": {"type": "ephemeral", "ttl": "1h"}  # TTL 为 1 小时
    }],
    messages=[{"role": "user", "content": "Summarize the key points"}]
)
```

<a id="verifying-cache-hits"></a>

### 验证缓存命中

```python
print(response.usage.cache_creation_input_tokens)  # 写入缓存的 token（费用约为 1.25x）
print(response.usage.cache_read_input_tokens)      # 从缓存读取的 token（费用约为 0.1x）
print(response.usage.input_tokens)                 # 未缓存的 token（按全价计费）
```

如果多次发送前缀完全相同的请求时，`cache_read_input_tokens` 始终为零，说明有因素在无提示的情况下导致缓存失效，例如系统提示词中包含 `datetime.now()` 或 UUID、`json.dumps()` 未排序，或工具集合发生变化。完整排查表见 `shared/prompt-caching.md`。

---

<a id="extended-thinking"></a>

## 扩展思考

> **Fable / Mythos 5/5.1/5.2、Claude Opus 5.5、Claude Opus 5、Opus 4.8、Opus 4.7、Opus 4.6 和 Sonnet 4.6：**使用自适应思考。Fable / Mythos 5/5.1/5.2、Claude Opus 5.5、Claude Opus 5、Opus 4.8 和 Opus 4.7 已移除 `budget_tokens`（传入时会返回 400）。Opus 4.6 和 Sonnet 4.6 已弃用该参数。
> **Claude Opus 5.5：**思考始终开启。可省略 `thinking`，也可传入效果相同的 `{"type": "adaptive"}`。无论 effort 取何值，传入 `{"type": "disabled"}` 都会返回 400，指定思考预算也会返回 400。使用 `output_config.effort` 控制思考深度。此模型的默认值为 `medium`，Claude Opus 5 的默认值为 `high`。
> **Claude Opus 5：**默认开启思考。省略 `thinking` 时会启用自适应思考（效果与传入 `{"type": "adaptive"}` 相同），而在 Opus 4.8/4.7 上省略该参数时不会启用思考。仅当 effort 为 `high` 或更低时才接受 `{"type": "disabled"}`。将它与 `xhigh`/`max` 搭配使用会返回 400。
> **Claude Haiku 5.5：**仅支持自适应思考，且默认开启。传入 `budget_tokens` 会返回 400。
> **较早的模型：**使用 `thinking: {type: "enabled", budget_tokens: N}`（必须 < `max_tokens`，最小值为 1024）。

```python
# Fable / Mythos 5/5.1/5.2 / Claude Opus 5.5 / Claude Opus 5 / Opus 4.8 / 4.7 / 4.6：自适应思考（推荐）
response = client.messages.create(
    model="claude-opus-5-5",
    max_tokens=16000,
    thinking={"type": "adaptive", "display": "summarized"},  # 需显式启用显示。在 Fable 5/5.1/5.2、Mythos 5/5.1/5.2、Claude Opus 5.5、Claude Opus 5、Opus 4.8/4.7、Claude Sonnet 5.5 和 Claude Sonnet 5 上，默认值为 omitted（思考文本为空）
    output_config={"effort": "high"},  # low | medium | high | xhigh | max
    messages=[{"role": "user", "content": "Solve this step by step..."}]
)

# 访问思考内容和响应
for block in response.content:
    if block.type == "thinking":
        print(f"Thinking: {block.thinking}")
    elif block.type == "text":
        print(f"Response: {block.text}")
```

---

<a id="error-handling"></a>

## 错误处理

```python
import anthropic

try:
    response = client.messages.create(...)
except anthropic.BadRequestError as e:
    print(f"请求无效： {e.message}")
except anthropic.AuthenticationError:
    print('API 密钥无效')
except anthropic.PermissionDeniedError:
    print('API 密钥缺少所需权限')
except anthropic.NotFoundError:
    print('模型或端点无效')
except anthropic.RateLimitError as e:
    retry_after = int(e.response.headers.get("retry-after", "60"))
    print(f"请求触发限流。请在以下时间后重试 {retry_after}s.")
except anthropic.APIStatusError as e:
    if e.status_code >= 500:
        print(f"服务端错误 ({e.status_code})。请稍后重试。")
    else:
        print(f"API 错误： {e.message}")
except anthropic.APIConnectionError:
    print('网络错误。请检查互联网连接。')
```

---

<a id="response-helpers"></a>

## 响应辅助功能

每个响应对象都提供 `_request_id`，其值来自 `request-id` 响应头。向 Anthropic 报告故障时，请将该值记入日志。该属性以下划线开头，但属于公开属性。

```python
message = client.messages.create(...)
print(message._request_id)       # req_018EeWyXxfu5pfWkrYcMdjWG
print(message.to_json())          # 序列化 Pydantic 模型
print(message.to_dict())          # 普通 dict
```

使用 `.with_raw_response` 获取原始响应头或其他响应元数据。

```python
raw = client.messages.with_raw_response.create(
    model="claude-opus-5-5",
    max_tokens=1024,
    messages=[{"role": "user", "content": "Hello"}],
)
print(raw.headers.get("request-id"))
message = raw.parse()  # messages.create() 原本会返回的 Message 对象
```

---

<a id="multi-turn-conversations"></a>

## 多轮对话

API 是无状态的，因此每次请求都要发送完整的对话历史记录，除非使用消息线程（`shared/message-threads.md`）。

```python
class ConversationManager:
    """使用 Claude API 管理多轮对话。"""

    def __init__(self, client: anthropic.Anthropic, model: str, system: str = None):
        self.client = client
        self.model = model
        self.system = system
        self.messages = []

    def send(self, user_message: str, **kwargs) -> str:
        """发送一条消息并获取响应。"""
        self.messages.append({"role": "user", "content": user_message})

        response = self.client.messages.create(
            model=self.model,
            max_tokens=kwargs.get("max_tokens", 16000),
            system=self.system,
            messages=self.messages,
            **kwargs
        )

        assistant_message = next(
            (b.text for b in response.content if b.type == "text"), ""
        )
        self.messages.append({"role": "assistant", "content": assistant_message})

        return assistant_message

# Usage
conversation = ConversationManager(
    client=anthropic.Anthropic(),
    model="claude-opus-5-5",
    system="You are a helpful assistant."
)

response1 = conversation.send("My name is Alice.")
response2 = conversation.send("What's my name?")  # Claude 记得 "Alice"
```

**Rules:**

- 允许连续发送角色相同的消息，API 会将它们合并为一轮。
- 第一条消息必须是 `user`。
- 支持此功能的模型允许在对话中途插入 `role: "system"` 消息（无需 beta 请求头）。请参阅上文的「对话中途的 system 消息」一节。

---

<a id="compaction-long-conversations"></a>

### 上下文压缩（长对话）

> **Beta，适用于 Fable / Mythos 5/5.1/5.2、Claude Opus 5.5、Claude Opus 5、Opus 4.8、Opus 4.7、Opus 4.6 和 Sonnet 4.6。** 当输入 token 数达到压缩触发阈值（默认 150K）时，服务端会自动总结前文。API 会返回一个 `compaction` 块，后续请求必须将它传回。请追加完整的 `response.content`，而不是只追加文本。

```python
import anthropic

client = anthropic.Anthropic()
messages = []

def chat(user_message: str) -> str:
    messages.append({"role": "user", "content": user_message})

    response = client.beta.messages.create(
        betas=["compact-2026-01-12"],
        model="claude-opus-5-5",
        max_tokens=16000,
        messages=messages,
        context_management={
            "edits": [{"type": "compact_20260112"}]
        }
    )

    # 追加完整内容，务必保留压缩块
    messages.append({"role": "assistant", "content": response.content})

    return next(block.text for block in response.content if block.type == "text")

# 上下文过长时会自动触发压缩
print(chat("Help me build a Python web scraper"))
print(chat("Add support for JavaScript-rendered pages"))
print(chat("Now add rate limiting and error handling"))
```

---

<a id="stop-reasons"></a>

## 停止原因

响应中的 `stop_reason` 字段说明模型停止生成的原因。

| 值 | 含义 |
|-------|---------|
| `end_turn` | Claude 自然结束了响应 |
| `max_tokens` | 达到 `max_tokens` 上限，请提高上限或使用流式响应 |
| `stop_sequence` | 遇到自定义停止序列 |
| `tool_use` | Claude 请求调用工具，请执行该工具并继续 |
| `pause_turn` | 模型已暂停，可以恢复生成（智能体工作流） |
| `refusal` | Claude 出于安全原因拒绝了请求，请查看 `stop_details` |

<a id="structured-stop-details"></a>

### 结构化停止详情

当 `stop_reason` 为 `"refusal"` 时，响应会包含一个 `stop_details` 对象，其中提供拒绝请求的结构化信息。

```python
if response.stop_reason == "refusal" and response.stop_details:
    print(f"Category: {response.stop_details.category}")   # 例如 "cyber"、"bio"、"reasoning_extraction"、"frontier_llm" 或 None。完整取值列表见文档。
    print(f"Explanation: {response.stop_details.explanation}")
```

<a id="refusal-fallbacks-claude-fable-52---opt-in-by-default"></a>

### 拒绝时的回退机制（Claude Fable 5.2），默认显式启用

回退机制**需要显式启用**。未启用时，请求一旦被拒绝就会终止。默认在 `claude-fable-5-2` 代码中包含服务端 `fallbacks` 参数。因政策被拒绝时，API 会在同一次调用内使用回退模型重新执行同一请求。流式输出期间发生的拒绝按正常费率计费，回退执行按回退模型自身的费率计费，缓存费用会自动按新费率计算。如果在产生任何输出前就被拒绝，请参阅[拒绝请求的计费方式](https://platform.claude.com/docs/en/build-with-claude/refusals-and-fallback#how-refusals-are-billed)。

```python
response = client.beta.messages.create(
    model="claude-fable-5-2",
    max_tokens=16000,
    betas=["server-side-fallback-2026-07-01"],
    fallbacks=[{"model": "claude-opus-4-8"}],
    messages=[{"role": "user", "content": "..."}],
)

# 模型切换点：本轮每个执行过且拒绝请求的模型各对应一个回退块
for block in response.content:
    if block.type == "fallback":
        print(f"{block.from_.model} declined; {block.to.model} continued")

# 标识实际处理请求的模型，也适用于沿用先前路由的轮次，这些轮次不包含回退块。
# 结合 stop_reason 一起判断，因为回退模型也可能拒绝请求。
fallback_ran = any(
    entry.type == "fallback_message" for entry in response.usage.iterations or []
)
if fallback_ran and response.stop_reason != "refusal":
    print(f"提供响应的模型为 {response.model}")
```

最终响应中出现 `stop_reason: "refusal"`，表示链中的所有模型都拒绝了请求。此数组形式接受 `server-side-fallback-2026-06-01` 或 `-2026-07-01`。`fallbacks: "default"` 的标量形式需要 `-2026-07-01`（参阅 `shared/model-migration.md` → 迁移到 Claude Opus 5 → 新 API 功能）。`server-side-fallback-*` 的其他任何取值都会返回 400。Batches API 会拒绝此参数，Amazon Bedrock、Vertex AI 和 Microsoft Foundry 上也无法使用此参数。在这些平台上，请在客户端注册客户端侧的 `BetaRefusalFallbackMiddleware`。完整行为（粘性路由、计费、流式响应以及如何传回回退轮次）见 `shared/model-migration.md` → 迁移到 Claude Fable 5.1 → `refusal` 停止原因。

---

<a id="cost-optimization-strategies"></a>

## 成本优化策略

<a id="1-use-prompt-caching-for-repeated-context"></a>

### 1. 对重复出现的上下文使用提示词缓存

```python
# 自动缓存（最简单的方式，会缓存最后一个可缓存的块）
response = client.messages.create(
    model="claude-opus-5-5",
    max_tokens=16000,
    cache_control={"type": "ephemeral"},
    system=large_document_text,  # 例如，50KB 的上下文
    messages=[{"role": "user", "content": "Summarize the key points"}]
)

# 首次请求按全价计费
# 后续请求中，缓存部分的费用降低约 90%
```

<a id="2-choose-the-right-model"></a>

### 2. 选择合适的模型

```python
# 大多数任务默认使用 Opus
response = client.messages.create(
    model="claude-opus-5-5",  # 每 1M token 收费 $4.00/$20.00
    max_tokens=16000,
    messages=[{"role": "user", "content": "Explain quantum computing"}]
)

# 高请求量的生产工作负载使用 Sonnet
standard_response = client.messages.create(
    model="claude-sonnet-5-5",  # 每 1M token 收费 $2.00/$10.00
    max_tokens=16000,
    messages=[{"role": "user", "content": "Summarize this document"}]
)

# 仅对简单且响应速度至关重要的任务使用 Haiku
simple_response = client.messages.create(
    model="claude-haiku-5-5",  # 每 1M token 收费 $0.10/$0.50
    max_tokens=1024,
    output_config={"effort": "low"},
    messages=[{"role": "user", "content": "Classify this as positive or negative"}]
)
```

<a id="3-use-token-counting-before-requests"></a>

### 3. 发送请求前统计 token 数量

```python
count_response = client.messages.count_tokens(
    model="claude-opus-5-5",
    messages=messages,
    system=system
)

estimated_input_cost = count_response.input_tokens * 0.000004  # $4/1M tokens
print(f"预计输入费用：${estimated_input_cost:.4f}")
```

---

<a id="retry-with-exponential-backoff"></a>

## 使用指数退避重试

> **注意：** 遇到限流错误（429）或服务端错误（5xx）时，Anthropic SDK 会自动使用指数退避重试。可通过 `max_retries` 配置此行为（默认值为 2）。只有 SDK 提供的重试行为无法满足需求时，才需要实现自定义重试逻辑。

```python
import time
import random
import anthropic

def call_with_retry(
    client: anthropic.Anthropic,
    max_retries: int = 5,
    base_delay: float = 1.0,
    max_delay: float = 60.0,
    **kwargs
):
    """调用 API，并使用指数退避重试。"""
    last_exception = None

    for attempt in range(max_retries):
        try:
            return client.messages.create(**kwargs)
        except anthropic.RateLimitError as e:
            last_exception = e
        except anthropic.APIStatusError as e:
            if e.status_code >= 500:
                last_exception = e
            else:
                raise  # 遇到客户端错误（429 以外的 4xx）时不应重试

        delay = min(base_delay * (2 ** attempt) + random.uniform(0, 1), max_delay)
        print(f"Retry {attempt + 1}/{max_retries} after {delay:.1f}s")
        time.sleep(delay)

    raise last_exception
```

<!-- 本文件基于 Anthropic Skills 进行简体中文本地化。 -->
