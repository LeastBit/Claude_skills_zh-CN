<a id="streaming---ruby"></a>

# 流式传输 - Ruby

<a id="streaming"></a>

## 流式传输

```ruby
stream = client.messages.stream(
  model: :"claude-opus-5-5",
  max_tokens: 64000,
  messages: [{ role: "user", content: "Write a haiku" }]
)

stream.text.each { |text| print(text) }
```

---

<!-- 本文件基于 Anthropic Skills 进行简体中文本地化。 -->
