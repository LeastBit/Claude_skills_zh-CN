<a id="managed-agents---java"></a>

# Managed Agents - Java

> **本文未涵盖的绑定：** 本 README 涵盖 Java 中最常见的 Managed Agents 工作流程。如果需要本文未介绍的类、方法、命名空间、字段或行为，请从 `shared/live-sources.md` 获取 Java SDK 仓库**或相关文档页面**，切勿猜测。不要根据 cURL 请求的结构或其他语言的 SDK 进行推断。

> **Agent 会持久保存，只需创建一次，之后即可通过 ID 引用。** 保存 `client.beta().agents().create` 返回的 agent ID，并在后续每次调用 `client.beta().sessions().create` 时传入该 ID。不要在请求处理路径中调用 `agents().create`。**建议：** 将 agent 和环境定义为纳入版本控制的文件，并使用 `ant apply` 同步。参见 `shared/anthropic-cli.md`（其在线文档 URL 位于 `shared/live-sources.md`）。CLI 负责控制平面（创建和更新），你的代码负责数据平面（使用已保存的 ID 创建会话）。下面的示例演示了必须以编程方式预配资源时如何在代码中创建资源。在生产环境中，应在初始化阶段执行创建调用，避免在请求处理路径中执行。

<a id="installation"></a>

## 安装

```xml
<dependency>
    <groupId>com.anthropic</groupId>
    <artifactId>anthropic-java</artifactId>
    <version>3.3.0</version>
</dependency>
```

<a id="client-initialization"></a>

## 客户端初始化

```java
import com.anthropic.client.okhttp.AnthropicOkHttpClient;

// 默认方式（使用 ANTHROPIC_API_KEY 环境变量）
var client = AnthropicOkHttpClient.fromEnv();
```

---

<a id="create-an-environment"></a>

## 创建环境

```java
import com.anthropic.models.beta.environments.BetaCloudConfigParams;
import com.anthropic.models.beta.environments.BetaLimitedNetworkParams;
import com.anthropic.models.beta.environments.EnvironmentCreateParams;

var environment = client.beta().environments().create(EnvironmentCreateParams.builder()
    .name("my-dev-env")
    .config(BetaCloudConfigParams.builder()
        .networking(BetaLimitedNetworkParams.builder()
            .allowPackageManagers(true)
            .allowMcpServers(true)
            .build())
        .build())
    .build());
System.out.println("Environment ID: " + environment.id()); // env_...
```

---

<a id="create-an-agent-required-first-step"></a>

## 创建 agent（必需的第一步）

> 警告：**会话需要引用已存在的 agent。** model、system 和 tools 在 agent 对象上设置。会话可以使用 `agent` 的 `agent_with_overrides` 形式覆盖这些设置，覆盖仅对当前会话生效（参见 `shared/managed-agents-core.md` § 覆盖会话的 agent 配置）。始终先调用 `client.beta().agents().create()`。会话接受 `.agent(agent.id())` 或带类型的 `BetaManagedAgentsAgentParams.builder()...build()`。

<a id="minimal"></a>

### 最简示例

本页示例关闭了两种 Web 工具。仅当所描述的任务需要使用 Web 时，才在 `web_fetch` / `web_search` 上将 `enabled` 设为 true（对于通用或开放式任务，保持关闭，并告诉用户如何开启）。参见 `shared/managed-agents-tools.md` § Agent Toolset。示例还设置了 `auto` 权限策略（Java SDK 2.63.0+）。在此策略下，调用可以暂停以等待你批准，由“流式接收事件”一节中的事件循环作出应答。无人值守时，应答 `deny`。切勿对所有暂停的调用一律应答 `allow`。

```java
import com.anthropic.models.beta.agents.AgentCreateParams;
import com.anthropic.models.beta.agents.BetaManagedAgentsAgentToolset20260401Params;
import com.anthropic.models.beta.agents.BetaManagedAgentsAgentToolsetDefaultConfigParams;
import com.anthropic.models.beta.agents.BetaManagedAgentsAutoPolicy;
import com.anthropic.models.beta.agents.BetaManagedAgentsModel;
import com.anthropic.models.beta.agents.BetaManagedAgentsWebFetchToolConfigParams;
import com.anthropic.models.beta.agents.BetaManagedAgentsWebSearchToolConfigParams;
import com.anthropic.models.beta.sessions.BetaManagedAgentsAgentParams;
import com.anthropic.models.beta.sessions.SessionCreateParams;

// 1. 创建 agent（可复用，具有版本）
var agent = client.beta().agents().create(AgentCreateParams.builder()
    .name("Coding Assistant")
    .model(BetaManagedAgentsModel.of("claude-opus-5-5"))
    .system("You are a helpful coding assistant.")
    .addTool(BetaManagedAgentsAgentToolset20260401Params.builder()
        .defaultConfig(BetaManagedAgentsAgentToolsetDefaultConfigParams.builder()
            .permissionPolicy(BetaManagedAgentsAutoPolicy.builder().build())
            .build())
        .addConfig(BetaManagedAgentsWebFetchToolConfigParams.builder().enabled(false).build())
        .addConfig(BetaManagedAgentsWebSearchToolConfigParams.builder().enabled(false).build())
        .build())
    .build());

// 2. 启动会话
var session = client.beta().sessions().create(SessionCreateParams.builder()
    .agent(BetaManagedAgentsAgentParams.builder()
        .id(agent.id())
        .version(agent.version())
        .build())
    .environmentId(environment.id())
    .title("Quickstart session")
    .build());
System.out.println("Session ID: " + session.id());
System.out.println("Trace: https://platform.claude.com/workspaces/default/sessions/" + session.id()); // swap 'default' for your workspace ID if the API key is not in the Default workspace
```

<a id="updating-an-agent"></a>

### 更新 agent

如果更新改变了 agent，就会创建新版本。每个版本的 agent 对象均不可变。

```java
import com.anthropic.models.beta.agents.AgentUpdateParams;

var updatedAgent = client.beta().agents().update(agent.id(), AgentUpdateParams.builder()
    .version(agent.version())
    .system("You are a helpful coding agent. Always write tests.")
    .build());
System.out.println("New version: " + updatedAgent.version());

// 列出所有版本
for (var version : client.beta().agents().versions().list(agent.id()).autoPager()) {
    System.out.println("Version " + version.version() + ": " + version.updatedAt());
}

// 归档 agent
var archived = client.beta().agents().archive(agent.id());
System.out.println("Archived at: " + archived.archivedAt().orElseThrow());
```

---

<a id="send-a-user-message"></a>

## 发送用户消息

```java
import com.anthropic.models.beta.sessions.events.BetaManagedAgentsUserMessageEventParams;
import com.anthropic.models.beta.sessions.events.EventSendParams;

client.beta().sessions().events().send(session.id(), EventSendParams.builder()
    .addEvent(BetaManagedAgentsUserMessageEventParams.builder()
        .addTextContent("Review the auth module")
        .build())
    .build());
```

> 提示：**优先打开流：** 在发送消息*之前*打开流，也可以同时执行这两项操作。流只实时交付打开后发生的事件。如果先发送消息再打开流，先前发生的事件会从缓冲区一次性送达。参见[引导模式](../../shared/managed-agents-events.md#steering-patterns)。

---

<a id="stream-events-sse"></a>

## 流式接收事件（SSE）

```java
import com.anthropic.models.beta.sessions.events.BetaManagedAgentsAgentEvaluatedPermission;
import com.anthropic.models.beta.sessions.events.BetaManagedAgentsUserToolConfirmationEventParams;
import java.util.Optional;
import java.util.function.BiConsumer;

// 应答因等待你作出决定而暂停的工具调用（always_ask，或 auto 未能作出决定时）
BiConsumer<String, Boolean> confirm = (toolUseId, allow) ->
    client.beta().sessions().events().send(session.id(), EventSendParams.builder()
        .addEvent(BetaManagedAgentsUserToolConfirmationEventParams.builder()
            .toolUseId(toolUseId)
            .result(allow
                ? BetaManagedAgentsUserToolConfirmationEventParams.Result.ALLOW
                : BetaManagedAgentsUserToolConfirmationEventParams.Result.DENY)
            .build())
        .build());
var ask = Optional.of(BetaManagedAgentsAgentEvaluatedPermission.ASK);

// 先打开流，再发送用户消息
try (var stream = client.beta().sessions().events().streamStreaming(session.id())) {
    client.beta().sessions().events().send(session.id(), EventSendParams.builder()
        .addEvent(BetaManagedAgentsUserMessageEventParams.builder()
            .addTextContent("Summarize the repo README")
            .build())
        .build());

    // 直接迭代流需要 Java SDK 3.3.0+
    for (var event : stream) {
        if (event.isAgentMessage()) {
            event.asAgentMessage().content().forEach(block -> block.text().ifPresent(textBlock -> System.out.print(textBlock.text())));
        } else if (event.isAgentToolUse()) {
            var call = event.asAgentToolUse();
            System.out.println("\n[Using tool: " + call.name() + "]");
            // 自行实现 approve()，可以询问相关人员或应用自己的规则。无人值守时拒绝
            if (call.evaluatedPermission().equals(ask)) confirm.accept(call.id(), approve(event));
        } else if (event.isAgentMcpToolUse()) {
            var call = event.asAgentMcpToolUse();
            if (call.evaluatedPermission().equals(ask)) confirm.accept(call.id(), approve(event));
        } else if (event.isSessionStatusIdle()) {
            // requires_action 表示正在等待你处理，此时继续读取流
            if (!event.asSessionStatusIdle().stopReason().isRequiresAction()) break;
        } else if (event.isSessionError()) {
            System.out.println("\n[Error]");
            break;
        }
    }
}
```

<a id="reconnecting-and-tailing"></a>

### 重新连接并持续接收事件

在会话中途重新连接时，先列出历史事件以便去重，再持续接收实时事件。按上方循环中的方式应答暂停的调用，包括历史记录中后续没有对应 `user.tool_confirmation` 的 `ask`。各变体共有的 `id` 字段从原始 `_json()` 值中读取：

```java
import com.anthropic.core.JsonValue;
import java.util.HashSet;
import java.util.Map;
import java.util.Optional;

try (var stream = client.beta().sessions().events().streamStreaming(session.id())) {
    // 流已打开，正在缓冲事件。先列出历史事件，再持续接收实时事件。
    var seenEventIds = new HashSet<String>();
    for (var past : client.beta().sessions().events().list(session.id()).autoPager()) {
        Optional<Map<String, JsonValue>> obj = past._json().orElseThrow().asObject();
        seenEventIds.add(obj.orElseThrow().get("id").asStringOrThrow());
    }

    // 持续接收实时事件，跳过已看到的事件
    for (var event : stream) {
        Optional<Map<String, JsonValue>> obj = event._json().orElseThrow().asObject();
        if (!seenEventIds.add(obj.orElseThrow().get("id").asStringOrThrow())) continue;
        if (event.isAgentMessage()) {
            event.asAgentMessage().content().forEach(block -> block.text().ifPresent(textBlock -> System.out.print(textBlock.text())));
        } else if (event.isSessionStatusIdle()) {
            // 出现 requires_action 时，按“流式接收事件”一节中的方式应答暂停的调用，然后继续读取流
            if (!event.asSessionStatusIdle().stopReason().isRequiresAction()) break;
        }
    }
}
```

---

<a id="provide-custom-tool-result"></a>

## 提供自定义工具结果

> 注意：此 Agent Skill 和应用源码示例目前都尚未记录 `user.custom_tool_result` 的 Java Managed Agents 绑定。有关传输格式，请参见 `shared/managed-agents-events.md`。有关对应的参数类型，请参见 `anthropic-java` 仓库。

---

<a id="poll-events"></a>

## 轮询事件

```java
for (var event : client.beta().sessions().events().list(session.id()).autoPager()) {
    System.out.println(event.type() + ": " + event);
}
```

---

<a id="upload-a-file"></a>

## 上传文件

```java
import com.anthropic.models.beta.files.FileUploadParams;
import com.anthropic.models.beta.sessions.BetaManagedAgentsFileResourceParams;
import java.nio.file.Path;

var dataCsv = Path.of("data.csv");

var file = client.beta().files().upload(FileUploadParams.builder()
    .file(dataCsv)
    .build());
System.out.println("File ID: " + file.id());

// 在会话中挂载
var session = client.beta().sessions().create(SessionCreateParams.builder()
    .agent(agent.id())
    .environmentId(environment.id())
    .addResource(BetaManagedAgentsFileResourceParams.builder()
        .fileId(file.id())
        .mountPath("/data.csv")
        .build())
    .build());
```

<a id="add-and-manage-resources-on-an-existing-session"></a>

### 在现有会话中添加和管理资源

```java
import com.anthropic.models.beta.sessions.resources.ResourceAddParams;
import com.anthropic.models.beta.sessions.resources.ResourceDeleteParams;

// 向仍处于打开状态的会话附加一个文件
var resource = client.beta().sessions().resources().add(session.id(), ResourceAddParams.builder()
    .betaManagedAgentsFileResourceParams(BetaManagedAgentsFileResourceParams.builder()
        .fileId(file.id())
        .build())
    .build());
System.out.println(resource.id()); // "sesrsc_01ABC..."

// 列出会话中的资源，条目采用可辨识联合类型
var listed = client.beta().sessions().resources().list(session.id());
for (var entry : listed.data()) {
    if (entry.isFile()) {
        var fileResource = entry.asFile();
        System.out.println(fileResource.id() + " " + fileResource._type());
    } else if (entry.isGitHubRepository()) {
        var repoResource = entry.asGitHubRepository();
        System.out.println(repoResource.id() + " " + repoResource._type());
    }
}

// 解除资源与会话的关联
client.beta().sessions().resources().delete(resource.id(), ResourceDeleteParams.builder()
    .sessionId(session.id())
    .build());
```

---

<a id="list-and-download-session-files"></a>

## 列出并下载会话文件

> 注意：对于 agent 在会话期间写入的文件，此 Agent Skill 和应用源码示例目前都尚未说明如何使用 Java 列出和下载这些文件。有关列出和下载文件的绑定，请参见 `shared/managed-agents-events.md` 和 `anthropic-java` 仓库。

---

<a id="session-management"></a>

## 会话管理

```java
// 列出环境
var environments = client.beta().environments().list();

// 获取指定环境
var env = client.beta().environments().retrieve(environment.id());

// 归档环境（环境变为只读，现有会话继续运行）
client.beta().environments().archive(environment.id());

// 删除环境（仅当没有会话引用该环境时）
client.beta().environments().delete(environment.id());

// 删除会话
client.beta().sessions().delete(session.id());
```

---

<a id="mcp-server-integration"></a>

## MCP Server 集成

```java
import com.anthropic.models.beta.agents.BetaManagedAgentsMcpToolsetParams;
import com.anthropic.models.beta.agents.BetaManagedAgentsUrlMcpServerParams;

// 由 agent 声明 MCP Server（身份验证信息存放在 vault 中，此处无需配置）
var agent = client.beta().agents().create(AgentCreateParams.builder()
    .name("GitHub Assistant")
    .model(BetaManagedAgentsModel.of("claude-opus-5-5"))
    .addMcpServer(BetaManagedAgentsUrlMcpServerParams.builder()
        .name("github")
        .url("https://api.githubcopilot.com/mcp/")
        .build())
    .addTool(BetaManagedAgentsAgentToolset20260401Params.builder()
        .defaultConfig(BetaManagedAgentsAgentToolsetDefaultConfigParams.builder()
            .permissionPolicy(BetaManagedAgentsAutoPolicy.builder().build())
            .build())
        .addConfig(BetaManagedAgentsWebFetchToolConfigParams.builder().enabled(false).build())
        .addConfig(BetaManagedAgentsWebSearchToolConfigParams.builder().enabled(false).build())
        .build())
    .addTool(BetaManagedAgentsMcpToolsetParams.builder()
        .mcpServerName("github")
        .build())
    .build());

// 为会话关联一个或多个 vault，其中存有这些 MCP Server URL 对应的凭据
var session = client.beta().sessions().create(SessionCreateParams.builder()
    .agent(BetaManagedAgentsAgentParams.builder()
        .id(agent.id())
        .version(agent.version())
        .build())
    .environmentId(environment.id())
    .addVaultId(vault.id())
    .build());
```

有关如何创建 vault 和添加凭据，请参见 `shared/managed-agents-tools.md` § Vaults。

---

<a id="vaults"></a>

## Vaults

```java
import com.anthropic.core.JsonValue;
import com.anthropic.models.beta.vaults.VaultCreateParams;
import com.anthropic.models.beta.vaults.credentials.BetaManagedAgentsMcpOAuthCreateParams;
import com.anthropic.models.beta.vaults.credentials.BetaManagedAgentsMcpOAuthRefreshParams;
import com.anthropic.models.beta.vaults.credentials.BetaManagedAgentsMcpOAuthRefreshUpdateParams;
import com.anthropic.models.beta.vaults.credentials.BetaManagedAgentsMcpOAuthUpdateParams;
import com.anthropic.models.beta.vaults.credentials.CredentialCreateParams;
import com.anthropic.models.beta.vaults.credentials.CredentialUpdateParams;
import java.time.OffsetDateTime;

// 创建 vault
var vault = client.beta().vaults().create(VaultCreateParams.builder()
    .displayName("Alice")
    .metadata(VaultCreateParams.Metadata.builder()
        .putAdditionalProperty("external_user_id", JsonValue.from("usr_abc123"))
        .build())
    .build());
System.out.println(vault.id()); // "vlt_01ABC..."

// 添加 OAuth 凭据
var credential = client.beta().vaults().credentials().create(vault.id(),
    CredentialCreateParams.builder()
        .displayName("Alice's Slack")
        .auth(BetaManagedAgentsMcpOAuthCreateParams.builder()
            .mcpServerUrl("https://mcp.slack.com/mcp")
            .accessToken("xoxp-...")
            .expiresAt(OffsetDateTime.parse("2026-04-15T00:00:00Z"))
            .refresh(BetaManagedAgentsMcpOAuthRefreshParams.builder()
                .tokenEndpoint("https://slack.com/api/oauth.v2.access")
                .clientId("1234567890.0987654321")
                .scope("channels:read chat:write")
                .refreshToken("xoxe-1-...")
                .clientSecretPostTokenEndpointAuth("abc123...")
                .build())
            .build())
        .build());

// 轮换凭据（例如在令牌刷新后）
client.beta().vaults().credentials().update(credential.id(),
    CredentialUpdateParams.builder()
        .vaultId(vault.id())
        .auth(BetaManagedAgentsMcpOAuthUpdateParams.builder()
            .accessToken("xoxp-new-...")
            .expiresAt(OffsetDateTime.parse("2026-05-15T00:00:00Z"))
            .refresh(BetaManagedAgentsMcpOAuthRefreshUpdateParams.builder()
                .refreshToken("xoxe-1-new-...")
                .build())
            .build())
        .build());

// 归档 vault
client.beta().vaults().archive(vault.id());
```

---

<a id="github-repository-integration"></a>

## GitHub 仓库集成

将 GitHub 仓库挂载为会话资源（GitHub MCP 凭据存放在 vault 中）：

```java
import com.anthropic.models.beta.sessions.BetaManagedAgentsGitHubRepositoryResourceParams;

var session = client.beta().sessions().create(SessionCreateParams.builder()
    .agent(agent.id())
    .environmentId(environment.id())
    .addVaultId(vault.id())
    .addResource(BetaManagedAgentsGitHubRepositoryResourceParams.builder()
        .url("https://github.com/org/repo")
        .mountPath("/workspace/repo")
        .authorizationToken("ghp_your_github_token")
        .build())
    .build());
```

在同一会话中挂载多个仓库：

```java
import java.util.List;

var resources = List.of(
    BetaManagedAgentsGitHubRepositoryResourceParams.builder()
        .url("https://github.com/org/frontend")
        .mountPath("/workspace/frontend")
        .authorizationToken("ghp_your_github_token")
        .build(),
    BetaManagedAgentsGitHubRepositoryResourceParams.builder()
        .url("https://github.com/org/backend")
        .mountPath("/workspace/backend")
        .authorizationToken("ghp_your_github_token")
        .build());
```

轮换仓库的授权令牌：

```java
import com.anthropic.models.beta.sessions.resources.ResourceUpdateParams;

var listed = client.beta().sessions().resources().list(session.id());
var repoResourceId = listed.data().get(0).asGitHubRepository().id();

client.beta().sessions().resources().update(repoResourceId, ResourceUpdateParams.builder()
    .sessionId(session.id())
    .authorizationToken("ghp_your_new_github_token")
    .build());
```

<!-- 本文件基于 Anthropic Skills 进行简体中文本地化。 -->
