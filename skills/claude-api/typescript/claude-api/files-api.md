<a id="files-api---typescript"></a>

# Files API - TypeScript

Files API 用于上传文件，供 Messages API 请求使用。在内容块中通过 `file_id` 引用文件，可避免在多次 API 调用中重复上传。

Files API 已结束 beta 测试。与旧版本相比，当前 SDK 中的 `client.beta.files` 存在破坏兼容性的结构变更，现已与稳定版 `client.files` 一致。请按照 `shared/live-sources.md` 中 Files API 一行的说明进行迁移。下方示例编写于此次变更之前。

<a id="key-facts"></a>

## 要点

- 单个文件大小上限为 500 MB
- 每个组织的总存储容量为 100 GB
- 文件会一直保留，直到被删除
- 文件操作（上传、列出和删除）免费。消息中使用的文件内容按输入 token 计费。
- Amazon Bedrock 和 Google Vertex AI 均不提供此功能

---

<a id="upload-a-file"></a>

## 上传文件

```typescript
import Anthropic, { toFile } from "@anthropic-ai/sdk";
import fs from "fs";

const client = new Anthropic();

const uploaded = await client.beta.files.upload({
  file: await toFile(fs.createReadStream("report.pdf"), undefined, {
    type: "application/pdf",
  }),
  betas: ["files-api-2025-04-14"],
});

console.log(`文件 ID： ${uploaded.id}`);
console.log(`Size: ${uploaded.size_bytes} bytes`);
```

---

<a id="use-a-file-in-messages"></a>

## 在消息中使用文件

<a id="pdf--text-document"></a>

### PDF / 文本文档

```typescript
const response = await client.beta.messages.create({
  model: "claude-opus-5-5",
  max_tokens: 16000,
  messages: [
    {
      role: "user",
      content: [
        { type: "text", text: "Summarize the key findings in this report." },
        {
          type: "document",
          source: { type: "file", file_id: uploaded.id },
          title: "Q4 Report",
          citations: { enabled: true },
        },
      ],
    },
  ],
  betas: ["files-api-2025-04-14"],
});

for (const block of response.content) {
  if (block.type === "text") console.log(block.text);
}
```

---

<a id="manage-files"></a>

## 管理文件

<a id="list-files"></a>

### 列出文件

```typescript
const files = await client.beta.files.list({
  betas: ["files-api-2025-04-14"],
});
for (const f of files.data) {
  console.log(`${f.id}: ${f.filename} (${f.size_bytes} bytes)`);
}
```

<a id="delete-a-file"></a>

### 删除文件

```typescript
await client.beta.files.delete("file_011CNha8iCJcU1wXNR6q4V8w", {
  betas: ["files-api-2025-04-14"],
});
```

<a id="download-a-file"></a>

### 下载文件

```typescript
const response = await client.beta.files.download(
  "file_011CNha8iCJcU1wXNR6q4V8w",
  { betas: ["files-api-2025-04-14"] },
);
const content = Buffer.from(await response.arrayBuffer());
await fs.promises.writeFile("output.txt", content);
```

<!-- 本文件基于 Anthropic Skills 进行简体中文本地化。 -->
