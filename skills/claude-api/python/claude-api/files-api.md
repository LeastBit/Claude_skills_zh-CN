<a id="files-api---python"></a>

# Files API - Python

Files API 可上传文件，供 Messages API 请求使用。在内容块中通过 `file_id` 引用文件，即可在多次 API 调用中复用文件，避免重复上传。

Files API 已结束 beta 阶段。当前 SDK 中的 `client.beta.files` 相较于旧版本有不兼容的结构变更，现与稳定版 `client.files` 一致。请按照 `shared/live-sources.md` 中 Files API 所在行的说明进行迁移。下文示例早于此次变更。

<a id="key-facts"></a>

## 关键信息

- 文件大小上限为 500 MB
- 每个组织的存储总容量为 100 GB
- 文件会一直保留，直到被删除
- 上传、列出和删除文件均免费。消息中使用的文件内容按输入 token 计费。
- Amazon Bedrock 和 Google Vertex AI 均不支持此 API

---

<a id="upload-a-file"></a>

## 上传文件

`file` 参数接受 `(filename, content, content_type)` 元组、`pathlib.Path`（或任意 `PathLike`，由 SDK 代为读取，配合 `AsyncAnthropic` 可安全地进行异步读取），或已打开的二进制文件对象。

```python
import anthropic
from pathlib import Path

client = anthropic.Anthropic()

uploaded = client.beta.files.upload(
    file=("report.pdf", open("report.pdf", "rb"), "application/pdf"),
)
# 也可使用 client.beta.files.upload(file=Path("report.pdf"))
print(f"文件 ID: {uploaded.id}")
print(f"Size: {uploaded.size_bytes} bytes")
```

---

<a id="use-a-file-in-messages"></a>

## 在消息中使用文件

<a id="pdf--text-document"></a>

### PDF / 文本文档

```python
response = client.beta.messages.create(
    model="claude-opus-5-5",
    max_tokens=16000,
    messages=[{
        "role": "user",
        "content": [
            {"type": "text", "text": "Summarize the key findings in this report."},
            {
                "type": "document",
                "source": {"type": "file", "file_id": uploaded.id},
                "title": "Q4 Report",           # optional
                "citations": {"enabled": True}   # 可选，用于启用引文
            }
        ]
    }],
    betas=["files-api-2025-04-14"],
)
for block in response.content:
    if block.type == "text":
        print(block.text)
```

<a id="image"></a>

### 图像

```python
image_file = client.beta.files.upload(
    file=("photo.png", open("photo.png", "rb"), "image/png"),
)

response = client.beta.messages.create(
    model="claude-opus-5-5",
    max_tokens=16000,
    messages=[{
        "role": "user",
        "content": [
            {"type": "text", "text": "What's in this image?"},
            {
                "type": "image",
                "source": {"type": "file", "file_id": image_file.id}
            }
        ]
    }],
    betas=["files-api-2025-04-14"],
)
```

---

<a id="manage-files"></a>

## 管理文件

<a id="list-files"></a>

### 列出文件

直接迭代列表结果，SDK 会自动遍历所有分页。仅在只需要第一页时使用 `.data`。

```python
for f in client.beta.files.list():
    print(f"{f.id}: {f.filename} ({f.size_bytes} bytes)")
```

<a id="get-file-metadata"></a>

### 获取文件元数据

```python
file_info = client.beta.files.retrieve_metadata("file_011CNha8iCJcU1wXNR6q4V8w")
print(f"Filename: {file_info.filename}")
print(f"MIME 类型: {file_info.mime_type}")
```

<a id="delete-a-file"></a>

### 删除文件

```python
client.beta.files.delete("file_011CNha8iCJcU1wXNR6q4V8w")
```

<a id="download-a-file"></a>

### 下载文件

仅可下载由 code execution 工具或 Agent Skills 创建的文件（用户上传的文件无法下载）。

```python
file_content = client.beta.files.download("file_011CNha8iCJcU1wXNR6q4V8w")
file_content.write_to_file("output.txt")
```

---

<a id="full-end-to-end-example"></a>

## 完整的端到端示例

上传一次文档，就同一文档提出多个问题。

```python
import anthropic

client = anthropic.Anthropic()

# 1. 上传一次
uploaded = client.beta.files.upload(
    file=("contract.pdf", open("contract.pdf", "rb"), "application/pdf"),
)
print(f"Uploaded: {uploaded.id}")

# 2. 使用同一个 file_id 提出多个问题
questions = [
    "What are the key terms and conditions?",
    "What is the termination clause?",
    "Summarize the payment schedule.",
]

for question in questions:
    response = client.beta.messages.create(
        model="claude-opus-5-5",
        max_tokens=16000,
        messages=[{
            "role": "user",
            "content": [
                {"type": "text", "text": question},
                {
                    "type": "document",
                    "source": {"type": "file", "file_id": uploaded.id}
                }
            ]
        }],
        betas=["files-api-2025-04-14"],
    )
    print(f"\nQ: {question}")
    text = next((b.text for b in response.content if b.type == "text"), "")
    print(f"A: {text[:200]}")

# 3. 完成后清理
client.beta.files.delete(uploaded.id)
```

<!-- 本文件基于 Anthropic Skills 进行简体中文本地化。 -->
