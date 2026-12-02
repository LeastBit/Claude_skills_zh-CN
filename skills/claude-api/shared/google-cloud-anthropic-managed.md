<a id="claude-models-on-google-cloud-anthropic-managed"></a>

# Claude Models on Google Cloud (Anthropic managed)

**由 Anthropic 运营**的 Claude API，通过 Google Cloud 项目访问——使用 Google 凭证、Google Cloud IAM 访问控制和 Google Cloud Marketplace 计费。请求体、流式传输、响应以及 `anthropic-version` / `anthropic-beta` 请求头都是 Claude API 的。URL 则不是：见“必需配置”。模型 ID 也是 Claude API 的（`claude-opus-5-5`、`claude-sonnet-5-5`）——**没有前缀，也没有 `@` 日期分隔符**。各功能的可用性见 `shared/platform-availability.md`。

> **与 Google Vertex AI 不是一回事。** Vertex AI 由 Google 运营，文档现在把那里的 Claude 称为“Claude Models on Google Cloud (Google managed)”，它属于 Google Cloud 的 Agent Platform。它有独立的端点、请求格式和功能集，其客户端是 `AnthropicVertex`。

---

<a id="which-one-is-the-user-on"></a>

## 用户用的是哪一个？

| 检查项 | 本平台 | Vertex AI |
|---|---|---|
| 代码中的 SDK 客户端 | 名称包含 `GoogleCloud`（Go 中为 `googlecloud`） | 名称包含 `Vertex`（Go 中为 `vertex`） |
| 请求 URL 中的主机 | `claude.googleapis.com` | 包含 `aiplatform` 的主机，例如 `aiplatform.googleapis.com` |
| IAM 角色 | `roles/claude.admin`、`roles/claude.user`、`roles/claude.viewer` | Google 为 Vertex AI 自有的角色 |

不带括号的“Claude Models on Google Cloud”同时涵盖这两种形态。如果用户只说了这个，或只说“Google Cloud”，而以上各项都无法确定，就问清楚他们用的是哪一种。

---

<a id="client--install"></a>

## 客户端与安装

首次设置（Marketplace 订阅、需要启用的两项服务，以及一个 Anthropic 组织）见 `shared/live-sources.md` 中的文档页面。请使用各 SDK 的最新版本。最新的主版本会发送 API 版本 `2026-10-21`，该版本会拒绝旧代码发出的一些请求：见 `shared/api-version-migration.md`。这些客户端均处于 beta 阶段。

| 语言 | 安装 | 客户端 |
|---|---|---|
| Python | `pip install -U "anthropic[google_cloud]"` | `from anthropic import AnthropicGoogleCloud` -> `AnthropicGoogleCloud()` |
| TypeScript | `npm install @anthropic-ai/google-cloud-sdk` | `import { AnthropicGoogleCloud } from "@anthropic-ai/google-cloud-sdk"` -> `new AnthropicGoogleCloud()` |
| Go | `go get github.com/anthropics/anthropic-sdk-go/v2`；对于仍在裸模块路径上的项目，用 `go get github.com/anthropics/anthropic-sdk-go`（v1.83.0 或更高版本）。所有 import 都使用同一条路径：混用会导致编译失败 | `import "github.com/anthropics/anthropic-sdk-go/v2/googlecloud"`（在裸路径上为 `import "github.com/anthropics/anthropic-sdk-go/googlecloud"`）-> `googlecloud.NewClient(ctx, googlecloud.ClientConfig{})`（返回 `*googlecloud.Client` 和一个错误） |
| C# | `dotnet add package Anthropic.GoogleCloud` | `using Anthropic.GoogleCloud;` -> `new AnthropicGoogleCloudClient()` |
| Java | `com.anthropic:anthropic-java` 加 `com.anthropic:anthropic-java-google-cloud`，两者都用同一个最新版本 | `AnthropicOkHttpClient.builder().backend(GoogleCloudBackend.fromEnv()).build()`（来自 `com.anthropic.googlecloud.backends`） |
| PHP | `composer require anthropic-ai/sdk google/auth` | `use Anthropic\GoogleCloud\Client;` -> `new Client()` |
| Ruby | `gem install anthropic googleauth` | `Anthropic::GoogleCloudClient.new` |
| `ant` CLI | 见下文的 `ant` CLI | 无需构造客户端 |

构造完成后，像使用 `Anthropic()` 那样调用该客户端——`client.messages.create(...)`、`client.beta.sessions.*` 等。功能限制见 `shared/platform-availability.md`。

---

<a id="required-configuration"></a>

## 必需配置

| 值 | 环境变量 | 说明 |
|---|---|---|
| 项目 ID | `ANTHROPIC_GOOGLE_CLOUD_PROJECT`，其次 `GOOGLE_CLOUD_PROJECT` | 如果两者都未设置，则使用 Application Default Credentials 报告的项目（前提是该凭证类型带有项目信息）。 |
| 工作区 ID | `ANTHROPIC_GOOGLE_CLOUD_WORKSPACE_ID` | 除非设置了 base URL（`ANTHROPIC_GOOGLE_CLOUD_BASE_URL`），否则为必需项：两者都没有时，客户端会抛出错误。组织级路由（以 `/v1/organizations/` 开头的路径）不需要它。以 `wrkspc_` 开头。在 Claude Console 中位于 Settings > Workspaces 下；没有 Console 访问权限的开发者必须请有权限的人代为获取。 |
| 位置 | `ANTHROPIC_GOOGLE_CLOUD_LOCATION` | 默认为 `global`。保持默认即可。 |

传给构造函数的值优先于环境变量：Python 和 Ruby 中是 `project` 和 `workspace_id`，TypeScript 和 PHP 中是 `project` 和 `workspaceId`，Go 中是 `Project` 和 `WorkspaceID`，Java 中是 `GoogleCloudBackend.builder().fromEnv()` 上的 `.project()` 和 `.workspaceId()`，C# 中是 `GoogleCloudClientOptions` 上的 `Project` 和 `WorkspaceId`。

**绝不要在 SDK 代码中手写端点**——客户端会用这些值构建端点。若使用原始 HTTP，请从 `shared/live-sources.md` 的文档页面获取 URL，发送 `Authorization: Bearer <Google access token>`，并且既不要发送 `x-api-key` 也不要发送 `anthropic-workspace-id`（工作区 ID 已在 URL 中）。

<a id="ant-cli"></a>

## `ant` CLI

请使用最新的 `ant`（1.43.0 或更高版本）：1.39.0 之前的版本会忽略这些设置，可能把请求发到 Claude API。按上面的方式设置项目和工作区 ID，或传入 `--google-cloud-project` 和 `--google-cloud-workspace-id`，并用 `gcloud auth application-default login` 登录；`ant auth login` 不适用。通过变量或标志设置项目、工作区 ID 或位置，会让 `ant` 使用本平台；只设置 `GOOGLE_CLOUD_PROJECT` 则不会。

取消设置 `ANTHROPIC_API_KEY`、`ANTHROPIC_AUTH_TOKEN`、`ANTHROPIC_PROFILE` 以及 Anthropic 的 Workload Identity Federation 环境变量（`ANTHROPIC_FEDERATION_RULE_ID`、`ANTHROPIC_ORGANIZATION_ID`、`ANTHROPIC_SERVICE_ACCOUNT_ID`、`ANTHROPIC_IDENTITY_TOKEN`、`ANTHROPIC_IDENTITY_TOKEN_FILE`），并且不要提供 `--profile`、`--api-key-stdin` 和 `--auth-token-stdin`，因为它们的优先级都高于这些设置。同时取消设置 `ANTHROPIC_WORKSPACE_ID` 且不要提供 `--workspace-id`，因为它们会发送本平台拒绝的请求头。然后用 `ant auth status` 确认 `Google Cloud` 是当前生效的凭证。`--base-url` 和 `ANTHROPIC_BASE_URL` 不会被使用（`--google-cloud-base-url` 或 `ANTHROPIC_GOOGLE_CLOUD_BASE_URL` 会覆盖 URL 并接收 Google 令牌，因此要清除遗留的那一个），`ant beta:worker` 不受支持。

<a id="authentication"></a>

## 身份验证

SDK 客户端从 Application Default Credentials 获取 Google 访问令牌：本地开发用 `gcloud auth application-default login`，Google Cloud 上使用所附加的服务账号，或用 `GOOGLE_APPLICATION_CREDENTIALS` 指定密钥文件。Google 的 Workload Identity Federation 和服务账号模拟也可通过 Application Default Credentials 生效。发起调用的身份需要在项目上具备 `roles/claude.user`。

**这里没有 API 密钥。** SDK 客户端会忽略 `ANTHROPIC_API_KEY`、`ANTHROPIC_AUTH_TOKEN` 和 `ANTHROPIC_BASE_URL`，Claude Console 也无法为该组织创建密钥。

---

<a id="what-to-tell-users"></a>

## 要告知用户的内容

- 将其视为 Claude API：本技能中关于 Claude API 的各节均适用，除非本文件或 `shared/platform-availability.md` 另有说明。**不要**套用 Vertex AI 的功能限制，也不要使用 `AnthropicVertex`。
- 设置过程会创建一个新的 Anthropic 组织，与公司已有的任何组织相互独立。工作区和 Console 设置不会迁移过来，文件、Skills、批处理和 Managed Agents 资源都留在旧组织中。零数据保留安排也不会延续，仅对特定组织开放的 beta 功能需要在新组织上获得同样的访问权限。
- Managed Agents 可通过上述客户端在此使用。访问权限在创建会话或部署时检查，运行时并不检查，因此撤销某个身份的访问权限不会停止这两者中的任何一个。要停止正在运行的会话，单独向它发送一个 `user.interrupt` 事件；一旦它变为 `idle`，就可以归档或删除它。要停止部署，请暂停或归档它：它不会在每次按计划运行时重新检查其创建者的访问权限。MCP 隧道不可用。对于自托管 worker（在此需要自行编写），见 `shared/managed-agents-self-hosted-sandboxes.md` -> 与 `cloud` 相比有哪些变化；该文件中关于环境密钥和预构建 worker 的步骤在这里不适用。
- Admin API 的大部分功能在此不提供（`shared/admin-api.md` -> Platform Restrictions）。在预定义角色中，只有 `roles/claude.admin` 能打开 Claude Console，而 Claude Console 是从 Google Cloud 控制台进入的。当某项任务既可以在 Console 中完成，也可以通过 API 或 `ant` 完成时，请使用 API 或 `ant`。
- 本技能不包含该平台按 token 计费的价格，SKILL.md 中的第一方价格是否适用尚不清楚。仅限美国境内推理（`inference_geo: "us"`）与 Claude API 一样，采用 1.1 倍系数。
- **403** 可能来自 Google：请检查项目上是否已启用 `claude.googleapis.com`，以及调用方是否具备 `roles/claude.user` 或 `roles/claude.admin`（组织级路由需要 `roles/claude.admin`）。如果两者都没问题，见 `shared/error-codes.md` -> 403 Forbidden。某个模型返回 404 `not_found_error` 表示该组织无权访问它，请改用其他模型。
- 从 Vertex AI 迁移：先完成首次设置并授予 `roles/claude.user`，然后替换客户端、设置项目和工作区 ID，并将旧模型 ID 中日期前的 `@` 替换为连字符。Vertex AI 的区域端点和多区域端点在这里没有对应项（位置固定为 `global`），因此请先确认数据位置需求。若仅需在美国境内推理，请在每次请求中设置 `inference_geo: "us"`。

<!-- 本文件基于 Anthropic Skills 进行简体中文本地化。 -->
