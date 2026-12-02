<a id="managed-agents---go"></a>

# Managed Agents - Go

> **此处未列出的绑定：** 本 README 介绍 Go 中最常见的 Managed Agents 工作流程。如果需要查找此处未展示的类、方法、命名空间、字段或行为，请通过 `shared/live-sources.md` 查阅 Go SDK 仓库**或相关文档页面**，以获得准确信息。请勿根据 cURL 请求的结构或其他语言的 SDK 进行推断。

> **Agent 会持久保存，只需创建一次，之后即可通过 ID 引用。** 保存 `agents.New` 返回的 Agent ID，并在之后每次调用 `sessions.New` 时传入该 ID。请勿在请求处理路径中调用 `agents.New`。**建议：** 使用受版本控制的文件定义 Agent 和环境，并通过 `ant apply` 同步。参见 `shared/anthropic-cli.md`（其在线文档 URL 位于 `shared/live-sources.md`）。CLI 负责控制平面（创建和更新），你的代码负责数据平面（使用已保存的 ID 建立会话）。下面的示例演示了必须以编程方式预配资源时如何在代码中创建 Agent。在生产环境中，请在初始化阶段调用创建方法，并将该调用置于请求处理路径之外。

<a id="installation"></a>

## 安装

```bash
go get github.com/anthropics/anthropic-sdk-go/v2
```

<a id="client-initialization"></a>

## 客户端初始化

```go
import (
    "context"

    "github.com/anthropics/anthropic-sdk-go/v2"
    "github.com/anthropics/anthropic-sdk-go/v2/option"
)

// 默认方式（使用 ANTHROPIC_API_KEY 环境变量）
client := anthropic.NewClient()

// 显式指定 API 密钥
client := anthropic.NewClient(
    option.WithAPIKey("your-api-key"),
)

ctx := context.Background()
```

---

<a id="create-an-environment"></a>

## 创建环境

```go
environment, err := client.Beta.Environments.New(ctx, anthropic.BetaEnvironmentNewParams{
    Name: "my-dev-env",
    Config: anthropic.BetaEnvironmentNewParamsConfigUnion{
        OfCloud: &anthropic.BetaCloudConfigParams{
            Networking: anthropic.BetaCloudConfigParamsNetworkingUnion{
                OfLimited: &anthropic.BetaLimitedNetworkParams{
                    AllowPackageManagers: anthropic.Bool(true),
                    AllowMCPServers:      anthropic.Bool(true),
                },
            },
        },
    },
})
if err != nil {
    panic(err)
}
fmt.Println(environment.ID) // env_...
```

---

<a id="create-an-agent-required-first-step"></a>

## 创建 Agent（必需的第一步）

> 警告：**会话需要使用已经存在的 Agent。** `Model`/`System`/`Tools` 在 Agent 对象上设置。使用 `agent` 的 `agent_with_overrides` 形式可以覆盖这些设置，且覆盖仅对当前会话生效（参见 `shared/managed-agents-core.md` § 覆盖会话的 Agent 配置）。始终从 `Beta.Agents.New()` 开始。会话接受 `Agent: anthropic.BetaSessionNewParamsAgentUnion{OfString: anthropic.String(agent.ID)}`（需要指定版本时，可使用带类型的 `OfBetaManagedAgentsAgent` 变体，该变体在 v2.17.0 之前的版本中名为 `OfBetaManagedAgentsAgents`）。

<a id="minimal"></a>

### 最简示例

本页示例关闭了两个网页工具。仅当任务描述表明需要访问网页时，才将 `web_fetch` / `web_search` 上的 `enabled` 设为 true（对于通用或开放式任务，保持关闭，并告诉用户如何开启）。参见 `shared/managed-agents-tools.md` § Agent 工具集。示例还设置了 `auto` 权限策略（Go SDK 1.72.0+）。在此策略下，调用可以暂停以等待你的批准，由“流式接收事件”一节中的事件循环作答。运行无人值守时，回复 `deny`。切勿对每个暂停的调用都回复 `allow`。

```go
// 1. 创建 Agent（可复用，支持版本管理）
agent, err := client.Beta.Agents.New(ctx, anthropic.BetaAgentNewParams{
    Name: "Coding Assistant",
    Model: anthropic.BetaManagedAgentsModelConfigParams{
        ID: "claude-opus-5-5",
    },
    System: anthropic.String("You are a helpful coding assistant."),
    Tools: []anthropic.BetaAgentNewParamsToolUnion{{
        OfAgentToolset20260401: &anthropic.BetaManagedAgentsAgentToolset20260401Params{
            DefaultConfig: anthropic.BetaManagedAgentsAgentToolsetDefaultConfigParams{
                PermissionPolicy: anthropic.BetaManagedAgentsAgentToolsetDefaultConfigParamsPermissionPolicyUnion{
                    OfAuto: &anthropic.BetaManagedAgentsAutoPolicyParam{},
                },
            },
            Configs: []anthropic.BetaManagedAgentsAgentToolConfigParamsUnion{
                {OfWebFetch: &anthropic.BetaManagedAgentsWebFetchToolConfigParams{Enabled: anthropic.Bool(false)}},
                {OfWebSearch: &anthropic.BetaManagedAgentsWebSearchToolConfigParams{Enabled: anthropic.Bool(false)}},
            },
        },
    }},
})
if err != nil {
    panic(err)
}

// 2. 启动会话
session, err := client.Beta.Sessions.New(ctx, anthropic.BetaSessionNewParams{
    Agent: anthropic.BetaSessionNewParamsAgentUnion{
        OfBetaManagedAgentsAgent: &anthropic.BetaManagedAgentsAgentParams{
            ID:      agent.ID,
            Version: anthropic.Int(agent.Version),
        },
    },
    EnvironmentID: environment.ID,
    Title:         anthropic.String("Quickstart session"),
})
if err != nil {
    panic(err)
}
fmt.Printf("Session ID: %s, status: %s\n", session.ID, session.Status)
fmt.Printf("Trace: https://platform.claude.com/workspaces/default/sessions/%s\n", session.ID) // swap 'default' for your workspace ID if the API key is not in the Default workspace
```

<a id="updating-an-agent"></a>

### 更新 Agent

改变 Agent 的更新会创建新版本。每个版本的 Agent 对象均不可变。

```go
updatedAgent, err := client.Beta.Agents.Update(ctx, agent.ID, anthropic.BetaAgentUpdateParams{
    Version: anthropic.Int(agent.Version),
    System:  anthropic.String("You are a helpful coding agent. Always write tests."),
})
if err != nil {
    panic(err)
}
fmt.Printf("New version: %d\n", updatedAgent.Version)

// 列出所有版本
iter := client.Beta.Agents.Versions.ListAutoPaging(ctx, agent.ID, anthropic.BetaAgentVersionListParams{})
for iter.Next() {
    version := iter.Current()
    fmt.Printf("Version %d: %s\n", version.Version, version.UpdatedAt.Format(time.RFC3339))
}
if err := iter.Err(); err != nil {
    panic(err)
}

// 归档 Agent
_, err = client.Beta.Agents.Archive(ctx, agent.ID, anthropic.BetaAgentArchiveParams{})
if err != nil {
    panic(err)
}
```

---

<a id="send-a-user-message"></a>

## 发送用户消息

```go
_, err = client.Beta.Sessions.Events.Send(ctx, session.ID, anthropic.BetaSessionEventSendParams{
    Events: []anthropic.BetaManagedAgentsEventParamsUnion{{
        OfUserMessage: &anthropic.BetaManagedAgentsUserMessageEventParams{
            Content: []anthropic.BetaManagedAgentsUserMessageEventParamsContentUnion{{
                OfText: &anthropic.BetaManagedAgentsTextBlockParam{
                    Text: "Review the auth module",
                },
            }},
        },
    }},
})
if err != nil {
    panic(err)
}
```

> 提示：**优先打开流：** 在发送消息*之前*打开流，或在发送消息的同时打开流。流只会传递打开后发生的事件。如果先发送消息再打开流，较早的事件会先被缓冲，再一次性批量到达。参见 [引导模式](../../shared/managed-agents-events.md#steering-patterns)。

---

<a id="stream-events-sse"></a>

## 流式接收事件（SSE）

```go
// 先打开流，再发送用户消息
stream := client.Beta.Sessions.Events.StreamEvents(ctx, session.ID, anthropic.BetaSessionEventStreamParams{})
defer stream.Close()

if _, err := client.Beta.Sessions.Events.Send(ctx, session.ID, anthropic.BetaSessionEventSendParams{
    Events: []anthropic.BetaManagedAgentsEventParamsUnion{{
        OfUserMessage: &anthropic.BetaManagedAgentsUserMessageEventParams{
            Content: []anthropic.BetaManagedAgentsUserMessageEventParamsContentUnion{{
                OfText: &anthropic.BetaManagedAgentsTextBlockParam{
                    Text: "Summarize the repo README",
                },
            }},
        },
    }},
}); err != nil {
    panic(err)
}

events:
for stream.Next() {
    current := stream.Current()
    if current.EvaluatedPermission == anthropic.BetaManagedAgentsAgentEvaluatedPermissionAsk {
        // 工具调用已暂停，等待你作出决定（always_ask，或 auto 未能作出判断）
        result := anthropic.BetaManagedAgentsUserToolConfirmationEventParamsResultDeny
        // 自行编写 approve(e anthropic.BetaManagedAgentsStreamSessionEventsUnion) bool：询问人工审批人或应用自己的规则，无人值守时拒绝
        if approve(current) {
            result = anthropic.BetaManagedAgentsUserToolConfirmationEventParamsResultAllow
        }
        if _, err := client.Beta.Sessions.Events.Send(ctx, session.ID, anthropic.BetaSessionEventSendParams{
            Events: []anthropic.BetaManagedAgentsEventParamsUnion{{
                OfUserToolConfirmation: &anthropic.BetaManagedAgentsUserToolConfirmationEventParams{
                    ToolUseID: current.ID,
                    Result:    result,
                },
            }},
        }); err != nil {
            panic(err)
        }
    }
    switch event := current.AsAny().(type) {
    case anthropic.BetaManagedAgentsAgentMessageEvent:
        for _, block := range event.Content {
            fmt.Print(block.Text)
        }
    case anthropic.BetaManagedAgentsAgentToolUseEvent:
        fmt.Printf("\n[Using tool: %s]\n", event.Name)
    case anthropic.BetaManagedAgentsSessionStatusIdleEvent:
        if event.StopReason.Type != "requires_action" { // requires_action: waiting on you, keep streaming
            break events
        }
    case anthropic.BetaManagedAgentsSessionErrorEvent:
        fmt.Printf("\n[Error: %s]\n", event.Error.Message)
        break events
    }
}
if err := stream.Err(); err != nil {
    panic(err)
}
```

<a id="reconnecting-and-tailing"></a>

### 重新连接并持续接收事件

在会话中途重新连接时，先列出历史事件以去重，再持续接收实时事件。按上面的循环处理暂停的调用，包括历史记录中后面没有 `user.tool_confirmation` 的 `ask`。

```go
stream := client.Beta.Sessions.Events.StreamEvents(ctx, session.ID, anthropic.BetaSessionEventStreamParams{})
defer stream.Close()

// 流已打开，正在缓冲事件。先列出历史事件，再持续接收实时事件。
seenEventIDs := map[string]struct{}{}
history := client.Beta.Sessions.Events.ListAutoPaging(ctx, session.ID, anthropic.BetaSessionEventListParams{})
for history.Next() {
    seenEventIDs[history.Current().ID] = struct{}{}
}
if err := history.Err(); err != nil {
    panic(err)
}

// 持续接收实时事件，跳过已处理的事件
tail:
for stream.Next() {
    event := stream.Current()
    if _, seen := seenEventIDs[event.ID]; seen {
        continue
    }
    seenEventIDs[event.ID] = struct{}{}
    switch event := event.AsAny().(type) {
    case anthropic.BetaManagedAgentsAgentMessageEvent:
        for _, block := range event.Content {
            fmt.Print(block.Text)
        }
    case anthropic.BetaManagedAgentsSessionStatusIdleEvent:
        if event.StopReason.Type != "requires_action" { // requires_action: answer the paused call as under Stream Events, then keep streaming
            break tail
        }
    }
}
if err := stream.Err(); err != nil {
    panic(err)
}
```

---

<a id="provide-custom-tool-result"></a>

## 提供自定义工具结果

> 说明：本技能和应用源码示例尚未记录 `user.custom_tool_result` 的 Managed Agents Go 绑定。有关线上传输格式，请参阅 `shared/managed-agents-events.md`。有关对应的 Go 参数类型，请参阅 `github.com/anthropics/anthropic-sdk-go` 仓库。

---

<a id="poll-events"></a>

## 轮询事件

```go
// 自动分页的迭代器
iter := client.Beta.Sessions.Events.ListAutoPaging(ctx, session.ID, anthropic.BetaSessionEventListParams{})
for iter.Next() {
    event := iter.Current()
    fmt.Printf("%s: %s\n", event.Type, event.ID)
}
if err := iter.Err(); err != nil {
    panic(err)
}
```

---

<a id="upload-a-file"></a>

## 上传文件

```go
csvFile, err := os.Open("data.csv")
if err != nil {
    panic(err)
}
defer csvFile.Close()

file, err := client.Beta.Files.Upload(ctx, anthropic.BetaFileUploadParams{
    File: csvFile,
})
if err != nil {
    panic(err)
}
fmt.Printf("File ID: %s\n", file.ID)

// 在会话中挂载
session, err := client.Beta.Sessions.New(ctx, anthropic.BetaSessionNewParams{
    Agent: anthropic.BetaSessionNewParamsAgentUnion{
        OfString: anthropic.String(agent.ID),
    },
    EnvironmentID: environment.ID,
    Resources: []anthropic.BetaSessionNewParamsResourceUnion{{
        OfFile: &anthropic.BetaManagedAgentsFileResourceParams{
            FileID:    file.ID,
            MountPath: anthropic.String("/data.csv"),
        },
    }},
})
if err != nil {
    panic(err)
}
```

<a id="add-and-manage-resources-on-an-existing-session"></a>

### 在现有会话中添加和管理资源

```go
// 向已打开的会话附加另一个文件
resource, err := client.Beta.Sessions.Resources.Add(ctx, session.ID, anthropic.BetaSessionResourceAddParams{
    BetaManagedAgentsFileResourceParams: anthropic.BetaManagedAgentsFileResourceParams{
        FileID: file.ID,
    },
})
if err != nil {
    panic(err)
}
fmt.Println(resource.ID) // "sesrsc_01ABC..."

// 列出会话中的资源
listed, err := client.Beta.Sessions.Resources.List(ctx, session.ID, anthropic.BetaSessionResourceListParams{})
if err != nil {
    panic(err)
}
for _, entry := range listed.Data {
    fmt.Println(entry.ID, entry.Type)
}

// 解除资源关联
if _, err := client.Beta.Sessions.Resources.Delete(ctx, resource.ID, anthropic.BetaSessionResourceDeleteParams{
    SessionID: session.ID,
}); err != nil {
    panic(err)
}
```

---

<a id="list-and-download-session-files"></a>

## 列出并下载会话文件

> 说明：本技能和应用源码示例尚未记录如何在 Go 中列出并下载 Agent 在会话期间写入的文件。有关 `Beta.Files.List` 和 `Beta.Files.Download` 的 Go 参数类型，请参阅 `shared/managed-agents-events.md` 和 `github.com/anthropics/anthropic-sdk-go` 仓库。

---

<a id="session-management"></a>

## 会话管理

```go
// 列出环境
environments, err := client.Beta.Environments.List(ctx, anthropic.BetaEnvironmentListParams{})
if err != nil {
    panic(err)
}

// 获取指定环境
env, err := client.Beta.Environments.Get(ctx, environment.ID, anthropic.BetaEnvironmentGetParams{})
if err != nil {
    panic(err)
}

// 归档环境（环境变为只读，现有会话继续运行）
_, err = client.Beta.Environments.Archive(ctx, environment.ID, anthropic.BetaEnvironmentArchiveParams{})
if err != nil {
    panic(err)
}

// 删除环境（仅当没有会话引用该环境时）
_, err = client.Beta.Environments.Delete(ctx, environment.ID, anthropic.BetaEnvironmentDeleteParams{})
if err != nil {
    panic(err)
}

// 删除会话
_, err = client.Beta.Sessions.Delete(ctx, session.ID, anthropic.BetaSessionDeleteParams{})
if err != nil {
    panic(err)
}
```

---

<a id="mcp-server-integration"></a>

## MCP 服务端集成

```go
// 由 Agent 声明 MCP 服务端（此处无需配置身份验证，身份验证凭据存放在 vault 中）
agent, err := client.Beta.Agents.New(ctx, anthropic.BetaAgentNewParams{
    Name: "GitHub Assistant",
    Model: anthropic.BetaManagedAgentsModelConfigParams{
        ID: "claude-opus-5-5",
    },
    MCPServers: []anthropic.BetaManagedAgentsURLMCPServerParams{{
        Name: "github",
        URL:  "https://api.githubcopilot.com/mcp/",
    }},
    Tools: []anthropic.BetaAgentNewParamsToolUnion{
        {
            OfAgentToolset20260401: &anthropic.BetaManagedAgentsAgentToolset20260401Params{
                DefaultConfig: anthropic.BetaManagedAgentsAgentToolsetDefaultConfigParams{
                    PermissionPolicy: anthropic.BetaManagedAgentsAgentToolsetDefaultConfigParamsPermissionPolicyUnion{
                        OfAuto: &anthropic.BetaManagedAgentsAutoPolicyParam{},
                    },
                },
                Configs: []anthropic.BetaManagedAgentsAgentToolConfigParamsUnion{
                    {OfWebFetch: &anthropic.BetaManagedAgentsWebFetchToolConfigParams{Enabled: anthropic.Bool(false)}},
                    {OfWebSearch: &anthropic.BetaManagedAgentsWebSearchToolConfigParams{Enabled: anthropic.Bool(false)}},
                },
            },
        },
        {
            OfMCPToolset: &anthropic.BetaManagedAgentsMCPToolsetParams{
                MCPServerName: "github",
            },
        },
    },
})
if err != nil {
    panic(err)
}

// 为会话关联一个或多个 vault，其中包含这些 MCP 服务端 URL 对应的凭据
session, err := client.Beta.Sessions.New(ctx, anthropic.BetaSessionNewParams{
    Agent: anthropic.BetaSessionNewParamsAgentUnion{
        OfBetaManagedAgentsAgent: &anthropic.BetaManagedAgentsAgentParams{
            ID:      agent.ID,
            Version: anthropic.Int(agent.Version),
        },
    },
    EnvironmentID: environment.ID,
    VaultIDs:      []string{vault.ID},
})
if err != nil {
    panic(err)
}
```

有关创建 vault 和添加凭据的方法，请参见 `shared/managed-agents-tools.md` §Vaults。

---

<a id="vaults"></a>

## Vaults

```go
// 创建 vault
vault, err := client.Beta.Vaults.New(ctx, anthropic.BetaVaultNewParams{
    DisplayName: "Alice",
    Metadata:    map[string]string{"external_user_id": "usr_abc123"},
})
if err != nil {
    panic(err)
}

// 添加 OAuth 凭据
credential, err := client.Beta.Vaults.Credentials.New(ctx, vault.ID, anthropic.BetaVaultCredentialNewParams{
    DisplayName: anthropic.String("Alice's Slack"),
    Auth: anthropic.BetaVaultCredentialNewParamsAuthUnion{
        OfMCPOAuth: &anthropic.BetaManagedAgentsMCPOAuthCreateParams{
            MCPServerURL: "https://mcp.slack.com/mcp",
            AccessToken:  "xoxp-...",
            ExpiresAt:    anthropic.Time(time.Date(2026, time.April, 15, 0, 0, 0, 0, time.UTC)),
            Refresh: anthropic.BetaManagedAgentsMCPOAuthRefreshParams{
                TokenEndpoint: "https://slack.com/api/oauth.v2.access",
                ClientID:      "1234567890.0987654321",
                Scope:         anthropic.String("channels:read chat:write"),
                RefreshToken:  "xoxe-1-...",
                TokenEndpointAuth: anthropic.BetaManagedAgentsMCPOAuthRefreshParamsTokenEndpointAuthUnion{
                    OfClientSecretPost: &anthropic.BetaManagedAgentsTokenEndpointAuthPostParam{
                        ClientSecret: "abc123...",
                    },
                },
            },
        },
    },
})
if err != nil {
    panic(err)
}

// 轮换凭据（例如在刷新令牌后）
_, err = client.Beta.Vaults.Credentials.Update(ctx, credential.ID, anthropic.BetaVaultCredentialUpdateParams{
    VaultID: vault.ID,
    Auth: anthropic.BetaVaultCredentialUpdateParamsAuthUnion{
        OfMCPOAuth: &anthropic.BetaManagedAgentsMCPOAuthUpdateParams{
            AccessToken: anthropic.String("xoxp-new-..."),
            ExpiresAt:   anthropic.Time(time.Date(2026, time.May, 15, 0, 0, 0, 0, time.UTC)),
            Refresh: anthropic.BetaManagedAgentsMCPOAuthRefreshUpdateParams{
                RefreshToken: anthropic.String("xoxe-1-new-..."),
            },
        },
    },
})
if err != nil {
    panic(err)
}

// 归档 vault
_, err = client.Beta.Vaults.Archive(ctx, vault.ID, anthropic.BetaVaultArchiveParams{})
if err != nil {
    panic(err)
}
```

---

<a id="github-repository-integration"></a>

## GitHub 仓库集成

将 GitHub 仓库挂载为会话资源，并在 vault 中保存 GitHub MCP 凭据。

```go
session, err := client.Beta.Sessions.New(ctx, anthropic.BetaSessionNewParams{
    Agent:         anthropic.BetaSessionNewParamsAgentUnion{OfString: anthropic.String(agent.ID)},
    EnvironmentID: environment.ID,
    VaultIDs:      []string{vault.ID},
    Resources: []anthropic.BetaSessionNewParamsResourceUnion{
        {
            OfGitHubRepository: &anthropic.BetaManagedAgentsGitHubRepositoryResourceParams{
                URL:                "https://github.com/org/repo",
                MountPath:          anthropic.String("/workspace/repo"),
                AuthorizationToken: "ghp_your_github_token",
            },
        },
    },
})
if err != nil {
    panic(err)
}
```

在同一会话中挂载多个仓库。

```go
resources := []anthropic.BetaSessionNewParamsResourceUnion{
    {
        OfGitHubRepository: &anthropic.BetaManagedAgentsGitHubRepositoryResourceParams{
            URL:                "https://github.com/org/frontend",
            MountPath:          anthropic.String("/workspace/frontend"),
            AuthorizationToken: "ghp_your_github_token",
        },
    },
    {
        OfGitHubRepository: &anthropic.BetaManagedAgentsGitHubRepositoryResourceParams{
            URL:                "https://github.com/org/backend",
            MountPath:          anthropic.String("/workspace/backend"),
            AuthorizationToken: "ghp_your_github_token",
        },
    },
}
```

轮换仓库的授权令牌。

```go
listed, err := client.Beta.Sessions.Resources.List(ctx, session.ID, anthropic.BetaSessionResourceListParams{})
if err != nil {
    panic(err)
}
repoResourceID := listed.Data[0].ID

_, err = client.Beta.Sessions.Resources.Update(ctx, repoResourceID, anthropic.BetaSessionResourceUpdateParams{
    SessionID:          session.ID,
    AuthorizationToken: "ghp_your_new_github_token",
})
if err != nil {
    panic(err)
}
```

<!-- 本文件基于 Anthropic Skills 进行简体中文本地化。 -->
