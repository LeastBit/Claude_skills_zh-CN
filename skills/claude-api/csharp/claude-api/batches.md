<a id="message-batches---c"></a>

# Message Batches - C#

<a id="message-batches-api"></a>

## Message Batches API

```csharp
var batch = await client.Messages.Batches.Create(new() {
    Requests = [
        new() { CustomID = "req-1", Params = new() { Model = "claude-opus-5-5", MaxTokens = 1024, Messages = [...] } },
    ],
});
// 轮询 client.Messages.Batches.Retrieve(batch.ID)，直到 ProcessingStatus == "ended"，
// 然后遍历 client.Messages.Batches.Results(batch.ID) 返回的结果。
```

<!-- 本文件基于 Anthropic Skills 进行简体中文本地化。 -->
