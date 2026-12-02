<a id="token-counting"></a>

# Token 计数

使用 `count_tokens` 端点（`POST /v1/messages/count_tokens`）可以准确统计 Claude 模型的 token 数量。Token 数量**因模型而异**，请传入与推理时相同的模型 ID。

**不要使用 `tiktoken`。** 它是 OpenAI 的分词器。用它统计常见文本时，所得的 Claude token 数量会比实际值低约 15-20%，而对于代码或非英语输入，低估幅度会大得多。使用 `tiktoken`、`gpt-tokenizer` 或类似工具得出的估算值对 Claude 都不准确。

<a id="count-a-file-or-string"></a>

## 统计文件或字符串的 token 数量

```python
from anthropic import Anthropic

client = Anthropic()
resp = client.messages.count_tokens(
    model="claude-opus-5-5",
    messages=[{"role": "user", "content": open("CLAUDE.md").read()}],
)
print(resp.input_tokens)
```

TypeScript: `await client.messages.countTokens({model, messages})` -> `.input_tokens`。有关其他 SDK，请参阅 `{lang}/claude-api/README.md`。

<a id="cli"></a>

## CLI

```sh
ant messages count-tokens --model claude-opus-5-5 \
  --message '{role: user, content: "@./CLAUDE.md"}' \
  --transform input_tokens -r
```

<a id="diffing-a-file-across-two-versions"></a>

## 比较同一文件两个版本的 token 数量

该端点是无状态的。分别统计每个版本的 token 数量，然后将两者相减：

```python
from anthropic import Anthropic
import subprocess

client = Anthropic()
def count(text: str) -> int:
    return client.messages.count_tokens(
        model="claude-opus-5-5",
        messages=[{"role": "user", "content": text}],
    ).input_tokens

before = subprocess.check_output(["git", "show", "HEAD:CLAUDE.md"], text=True)
after = open("CLAUDE.md").read()
print(count(after) - count(before))
```

如需查阅完整文档，请参阅 `shared/live-sources.md` 中的 Token 计数条目。

<!-- 本文件基于 Anthropic Skills 进行简体中文本地化。 -->
