<a id="files-api---go"></a>

# Files API - Go

<a id="files-api"></a>

## Files API

> **已结束 beta 测试。** 在当前 SDK 中，`client.Beta.Files` 的结构较早期版本有不兼容的变更，现已与稳定版 `client.Files` 保持一致。请按照 `shared/live-sources.md` 中 Files API 所在行的说明迁移。下方示例编写于此次变更之前。

位于 `client.Beta.Files` 下。方法为 **`Upload`**（而非 `New` 或 `Create`），参数结构体为 `BetaFileUploadParams`。`File` 字段接受一个 `io.Reader`。使用 `anthropic.File()` 为 multipart 编码附加文件名和 content-type。

```go
f, _ := os.Open("./upload_me.txt")
defer f.Close()

meta, err := client.Beta.Files.Upload(ctx, anthropic.BetaFileUploadParams{
    File:  anthropic.File(f, "upload_me.txt", "text/plain"),
    Betas: []anthropic.AnthropicBeta{anthropic.AnthropicBetaFilesAPI2025_04_14},
})
// meta.ID 是后续消息请求中要引用的 file_id
```

`Beta.Files` 的其他方法包括 `List`、`Delete`、`Download` 和 `GetMetadata`。

---

<!-- 本文件基于 Anthropic Skills 进行简体中文本地化。 -->
