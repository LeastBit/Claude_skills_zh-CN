<a id="files-api---php"></a>

# Files API - PHP

<a id="files-api"></a>

## Files API

> **已结束 beta 阶段。** 在当前的 SDK 中，`$client->beta->files` 的结构与旧版本相比有不兼容的变更，现与稳定版 `$client->files` 一致。请按照 `shared/live-sources.md` 中 Files API 一行的说明进行迁移。下方示例早于此次变更。

```php
$file = $client->beta->files->upload(
    file: fopen('upload_me.txt', 'r'),
    betas: ['files-api-2025-04-14'],
);
// 在调用 ->beta->messages->create() 时，将 $file->id 作为文件内容块引用。
```

<!-- 本文件基于 Anthropic Skills 进行简体中文本地化。 -->
