<a id="claude-platform-on-aws"></a>

# Claude Platform on AWS

通过 AWS 基础设施**由 Anthropic 运营**的 Claude Developer Platform 访问方式——SigV4 认证、AWS IAM 访问控制和 AWS Marketplace 计费。由于由 Anthropic 运营，**API 表面与第一方一致，且当日对齐**——各功能的例外情况请参见 `shared/platform-availability.md`（唯一的权威来源；不要依赖此处内联的例外列表）。模型 ID 为第一方裸字符串（`claude-opus-5-5`、`claude-sonnet-5-5`）——**不带提供商前缀**。

> **与 Amazon Bedrock 并不相同。** Bedrock 由合作伙伴运营（由 AWS 运行该服务；发布节奏不同、功能为子集、模型 ID 带 `anthropic.` 前缀）。Claude Platform on AWS 与 Bedrock 并存；选择依据在于你需要具备完整 Anthropic API 一致性的 AWS 原生 IAM/计费（本页），还是 Bedrock 自有的生态系统。

---

<a id="client--install"></a>

## 客户端与安装

| 语言 | 安装 | 客户端 |
|---|---|---|
| Python | `pip install -U "anthropic[aws]"` | `from anthropic import AnthropicAWS` -> `AnthropicAWS()` |
| TypeScript | `npm install @anthropic-ai/aws-sdk` | `import AnthropicAws from "@anthropic-ai/aws-sdk"` -> `new AnthropicAws()` |
| Go | `go get github.com/anthropics/anthropic-sdk-go/v2` | `import anthropicaws "github.com/anthropics/anthropic-sdk-go/v2/aws"` -> `anthropicaws.NewClient(ctx, anthropicaws.ClientConfig{})` |
| C# | `dotnet add package Anthropic.Aws` | `new AnthropicAwsClient()` |
| Java | 参见 `shared/live-sources.md` 中的 SDK 仓库 | 参见 `shared/live-sources.md` 中的 SDK 仓库 |
| Ruby | `gem install anthropic aws-sdk-core` | 参见 `shared/live-sources.md` 中的 SDK 仓库 |
| PHP | `composer require anthropic-ai/sdk aws/aws-sdk-php` | 参见 `shared/live-sources.md` 中的 SDK 仓库 |
| `ant` CLI | 参见 `shared/anthropic-cli.md` -> Install and auth | 无需构造客户端：设置下面两个值后，除 `ant beta:worker` 之外的 `ant` 命令都会发往 Claude Platform on AWS。缺少 workspace ID 不会抛出错误，因此请用 `ant auth status` 确认 |

创建客户端之后，**完全按照使用 `Anthropic()` 的方式使用该客户端**——如 `client.messages.create(...)`、`client.beta.sessions.*` 等，并使用裸模型 ID。

```python
from anthropic import AnthropicAWS

client = AnthropicAWS()  # region 与 workspace_id 来自环境变量；见下文
client.messages.create(
    model="claude-opus-5-5",
    max_tokens=1024,
    messages=[{"role": "user", "content": "Hello"}],
)
```

---

<a id="required-configuration"></a>

## 必需配置

必须提供两个值（构造函数参数或环境变量）——**两者都没有默认回退值**：

| 值 | 环境变量 | 说明 |
|---|---|---|
| AWS 区域 | `AWS_REGION` | 必填。与 `AnthropicBedrock` 不同，没有 `us-east-1` 回退。 |
| Workspace ID | `ANTHROPIC_AWS_WORKSPACE_ID` | 必填。将请求路由到你的 Claude 工作区。 |

端点模式：`https://aws-external-anthropic.{region}.api.aws/v1/...`。请求使用服务名 `aws-external-anthropic` 进行 SigV4 签名。

<a id="authentication"></a>

## 认证

客户端按标准优先级链解析 AWS 凭证：显式构造函数参数 -> 环境变量（`AWS_ACCESS_KEY_ID`/`AWS_SECRET_ACCESS_KEY`/`AWS_SESSION_TOKEN`）-> 共享配置文件 -> 代入角色 / 实例元数据。

对于 SigV4 不实用的场景（例如浏览器、简单脚本），也支持**短期 API 密钥**。可使用各语言的 token-generator 包生成一个，并在客户端上以 `api_key` 传入。有效期为所请求时长、底层凭证到期时间与 **12 小时**三者中的**最小值**。包名和 IAM 细节请获取 `shared/live-sources.md` 中的 Claude Platform on AWS 页面。

---

<a id="what-to-tell-users"></a>

## 向用户说明的要点

- 将其视为第一方服务：本 skill 的每一节都原样适用。**不要**套用 Bedrock 的功能可用性掩码。只有三处 Managed Agents 差异：(1) 会话可自主运行（无用户事件）最多 **6 小时**，之后需要重新认证——发送任意 user 角色的 event 即可继续；(2) **自托管**环境上的会话**无法挂载 memory store**（在创建会话时被拒绝）——云环境则照常挂载；(3) 自托管 worker 使用 IAM/SigV4 或 AWS 控制台 API key 加上 `AnthropicSelfHostedEnvironmentAccess` 托管策略进行认证——控制台生成的环境密钥无法用于 AWS 端点。
- 模型 ID 为裸字符串（`claude-opus-5-5`）。**不要**添加 `anthropic.` 前缀。
- 缺少区域或 `workspace_id` 会在构造客户端时抛出错误（不会发送请求）。**403** 表示请求已到达服务器——请检查 `workspace_id` 是否**有误**，或主体上是否缺少某个 IAM 操作。参见 `shared/live-sources.md` 中的 IAM 操作参考。

<!-- 本文件基于 Anthropic Skills 进行简体中文本地化。 -->
