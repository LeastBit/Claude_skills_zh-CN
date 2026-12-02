<a id="files-api---java"></a>

# Files API - Java

<a id="files-api"></a>

## Files API

> **已结束 beta 阶段。** 在当前的 SDK 中，`client.beta().files()` 的结构与早期版本相比有不兼容的变更，现与稳定版 `client.files()` 一致。请按照 `shared/live-sources.md` 中 Files API 所在行的说明迁移。以下示例早于此变更。

位于 `client.beta().files()` 下。此示例使用 beta 消息类型，在消息中引用该文件。

```java
import com.anthropic.models.beta.files.FileUploadParams;
import com.anthropic.models.beta.files.BetaFileMetadata;
import com.anthropic.models.beta.messages.BetaRequestDocumentBlock;
import com.anthropic.models.beta.messages.BetaFileDocumentSource;
import java.nio.file.Paths;

BetaFileMetadata meta = client.beta().files().upload(
    FileUploadParams.builder()
        .file(Paths.get("/path/to/doc.pdf"))  // 或 .file(InputStream) 或 .file(byte[])
        .build());

// 在 beta 消息中引用：
BetaRequestDocumentBlock doc = BetaRequestDocumentBlock.builder()
    .source(BetaFileDocumentSource.builder().fileId(meta.id()).build())
    .build();
```

其他方法：`.list()`、`.delete(String fileId)`、`.download(String fileId)`、`.retrieveMetadata(String fileId)`。

<!-- 本文件基于 Anthropic Skills 进行简体中文本地化。 -->
