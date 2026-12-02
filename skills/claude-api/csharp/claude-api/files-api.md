<a id="files-api---c"></a>

# Files API - C#

<a id="files-api"></a>

## Files API

> **已结束 Beta 阶段。** 当前 SDK 中的 `client.Beta.Files` 相较于早期版本有破坏性的结构变更，与稳定版 `client.Files` 保持一致。请按照 `shared/live-sources.md` 中 Files API 所在行的说明进行迁移。下方示例编写于此次变更之前。

文件相关功能位于 `client.Beta.Files` 下（命名空间为 `Anthropic.Models.Beta.Files`）。`BinaryContent` 支持从 `Stream` 和 `byte[]` 隐式转换。

```csharp
using Anthropic.Models.Beta.Files;
using Anthropic.Models.Beta.Messages;

FileMetadata meta = await client.Beta.Files.Upload(
    new FileUploadParams { File = File.OpenRead("doc.pdf") });

// 引用已上传的文件需要使用 Beta 消息类型：
new BetaRequestDocumentBlock {
    Source = new BetaFileDocumentSource { FileID = meta.ID },
}
```

非 Beta 版的 `DocumentBlockParamSource` 联合类型没有文件 ID 变体，因此引用文件需要使用 `client.Beta.Messages.Create()`。

---

<!-- 本文件基于 Anthropic Skills 进行简体中文本地化。 -->
