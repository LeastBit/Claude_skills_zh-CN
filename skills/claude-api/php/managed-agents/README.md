<a id="managed-agents---php"></a>

# Managed Agents - PHP

> **此处未展示的绑定：** 本 README 介绍在 PHP 中使用 Managed Agents 的最常见流程。如果需要此处未展示的类、方法、命名空间、字段或行为，请从 `shared/live-sources.md` 获取 PHP SDK 仓库**或相关文档页面**，不要猜测。不要根据 cURL 请求结构或其他语言的 SDK 进行推断。

> **Agent 会持久保留，只需创建一次，之后通过 ID 引用。** 保存 `$client->beta->agents->create` 返回的 Agent ID，并在后续每次调用 `->sessions->create` 时传入该 ID。不要在处理请求时调用 `agents->create`。**推荐做法：** 在纳入版本控制的文件中定义 Agent 和环境，并使用 `ant apply` 同步。参见 `shared/anthropic-cli.md`（其在线文档 URL 位于 `shared/live-sources.md`）。CLI 负责控制平面（创建和更新），你的代码负责数据平面（使用已保存的 ID 创建会话）。下方示例演示如何在必须以编程方式预配时通过代码创建 Agent。在生产环境中，应在初始化阶段执行创建调用，避免在处理请求时调用。

<a id="installation"></a>

## 安装

```bash
composer require "anthropic-ai/sdk" "guzzlehttp/guzzle:^7"
```

本页示例需要 PHP SDK 1.0.0+。在更早的版本中，大多数 `::with()` 调用都需要传入 `type:` 参数。

<a id="client-initialization"></a>

## 客户端初始化

```php
use Anthropic\Client;

// 默认方式（使用 ANTHROPIC_API_KEY 环境变量）
$client = new Client();

// 显式提供 API 密钥
$client = new Client(apiKey: 'your-api-key');
```

---

<a id="create-an-environment"></a>

## 创建环境

```php
$environment = $client->beta->environments->create(
    name: 'my-dev-env',
    config: ['type' => 'cloud', 'networking' => ['type' => 'limited', 'allow_package_managers' => true, 'allow_mcp_servers' => true]],
);
echo "Environment ID: {$environment->id}\n"; // env_...
```

---

<a id="create-an-agent-required-first-step"></a>

## 创建 Agent（必需的第一步）

> 警告：**会话需要引用已存在的 Agent。** `model`、`system` 和 `tools` 均在 Agent 对象上设置。会话可以使用 `agent` 的 `agent_with_overrides` 形式覆盖这些设置，覆盖仅对当前会话生效（参见 `shared/managed-agents-core.md` 的 Override agent configuration for a session 一节）。务必从 `$client->beta->agents->create()` 开始。会话接受 `agent: $agent->id` 或带类型的 `BetaManagedAgentsAgentParams::with(id: $agent->id, version: $agent->version)`。

<a id="minimal"></a>

### 最简示例

本页示例关闭了两种 Web 工具。只有任务描述明确表明需要访问 Web 时，才将 `web_fetch` 或 `web_search` 上的 `enabled` 设为 true。对于通用或开放式任务，请保持关闭，并告知用户如何开启。参见 `shared/managed-agents-tools.md` 的 Agent Toolset 一节。这些示例还设置了 `auto` 权限策略。在此策略下，调用可能会暂停以等待你的批准，由「流式接收事件」一节中的事件循环作出响应。无人监看运行过程时，请回复 `deny`。切勿对每个暂停的调用都回复 `allow`。

```php
use Anthropic\Beta\Agents\BetaManagedAgentsAgentToolset20260401Params;
use Anthropic\Beta\Agents\BetaManagedAgentsAgentToolsetDefaultConfigParams;
use Anthropic\Beta\Agents\BetaManagedAgentsAutoPolicy;
use Anthropic\Beta\Agents\BetaManagedAgentsWebFetchToolConfigParams;
use Anthropic\Beta\Agents\BetaManagedAgentsWebSearchToolConfigParams;

// 1. 创建 Agent（可重复使用，支持版本管理）
$agent = $client->beta->agents->create(
    name: 'Coding Assistant',
    model: 'claude-opus-5-5',
    system: 'You are a helpful coding assistant.',
    tools: [
        BetaManagedAgentsAgentToolset20260401Params::with(
            defaultConfig: BetaManagedAgentsAgentToolsetDefaultConfigParams::with(
                permissionPolicy: BetaManagedAgentsAutoPolicy::with(),
            ),
            configs: [
                BetaManagedAgentsWebFetchToolConfigParams::with(enabled: false),
                BetaManagedAgentsWebSearchToolConfigParams::with(enabled: false),
            ],
        ),
    ],
);

// 2. 启动会话
$session = $client->beta->sessions->create(
    agent: ['type' => 'agent', 'id' => $agent->id, 'version' => $agent->version],
    environmentID: $environment->id,
    title: 'Quickstart session',
);
echo "Session ID: {$session->id}\n";
echo "Trace: https://platform.claude.com/workspaces/default/sessions/{$session->id}\n"; // swap 'default' for your workspace ID if the API key is not in the Default workspace
```

<a id="updating-an-agent"></a>

### 更新 Agent

修改 Agent 的更新会创建一个新版本。每个版本的 Agent 对象均不可变。

```php
$updatedAgent = $client->beta->agents->update(
    $agent->id,
    version: $agent->version,
    system: 'You are a helpful coding agent. Always write tests.',
);
echo "New version: {$updatedAgent->version}\n";

// 列出所有版本
foreach ($client->beta->agents->versions->list($agent->id)->pagingEachItem() as $version) {
    echo "Version {$version->version}: {$version->updatedAt->format(DateTimeInterface::ATOM)}\n";
}

// 归档 Agent
$archived = $client->beta->agents->archive($agent->id);
echo "Archived at: {$archived->archivedAt->format(DateTimeInterface::ATOM)}\n";
```

---

<a id="send-a-user-message"></a>

## 发送用户消息

```php
$client->beta->sessions->events->send(
    $session->id,
    events: [
        [
            'type' => 'user.message',
            'content' => [['type' => 'text', 'text' => 'Review the auth module']],
        ],
    ],
);
```

> 提示：**优先打开流。** 在发送消息*之前*打开流，或与发送消息同时打开。流只会传递打开后发生的事件。如果先发送消息再打开流，早期事件会先被缓冲，然后一次性送达。参见 [转向模式](../../shared/managed-agents-events.md#steering-patterns)。

---

<a id="stream-events-sse"></a>

## 流式接收事件（SSE）

> 注意：**流式传输器。** PHP 默认的缓冲式 PSR-18 客户端在处理不会自行结束的会话事件流时始终不会返回。对 `streamStream()` 调用使用支持流式传输的 Guzzle 传输器，其他调用继续使用默认客户端。

```php
use Anthropic\Beta\Sessions\Events\ManagedAgentsUserToolConfirmationEventParams;

$streamingClient = new GuzzleHttp\Client(['stream' => true]);

// 先打开流，再发送用户消息
$stream = $client->beta->sessions->events->streamStream(
    $session->id,
    requestOptions: ['transporter' => $streamingClient],
);
$client->beta->sessions->events->send(
    $session->id,
    events: [
        [
            'type' => 'user.message',
            'content' => [['type' => 'text', 'text' => 'Summarize the repo README']],
        ],
    ],
);

foreach ($stream as $event) {
    match ($event->type) {
        'agent.message' => array_walk(
            $event->content,
            static fn($block) => $block->type === 'text' ? print($block->text) : null,
        ),
        'agent.tool_use' => print("\n[Using tool: {$event->name}]\n"),
        'session.error' => printf("\n[Error: %s]", $event->error?->message ?? 'unknown'),
        default => null,
    };
    if (in_array($event->type, ['agent.tool_use', 'agent.mcp_tool_use'], true) && $event->evaluatedPermission === 'ask') {
        // 已暂停，等待你作出决定（策略为 always_ask，或策略为 auto 但未得出判定）
        $client->beta->sessions->events->send(
            $session->id,
            events: [
                ManagedAgentsUserToolConfirmationEventParams::with(
                    // 自行实现 approve()：询问人员或应用自己的规则。无人值守时拒绝
                    result: approve($event) ? 'allow' : 'deny',
                    toolUseID: $event->id,
                ),
            ],
        );
    }
    // requires_action：正在等待你的响应，请继续接收流式事件
    if ($event->type === 'session.status_idle' && $event->stopReason->type !== 'requires_action') {
        break;
    }
    if ($event->type === 'session.error') {
        break;
    }
}
$stream->close();
```

<a id="reconnecting-and-tailing"></a>

### 重新连接并持续接收事件

在会话进行期间重新连接时，先列出历史事件以去重，再持续接收实时事件。按照上面的循环处理暂停的调用，包括历史记录中后续没有 `user.tool_confirmation` 的 `ask`。

```php
$stream = $client->beta->sessions->events->streamStream(
    $session->id,
    requestOptions: ['transporter' => $streamingClient],
);

// 流已打开，正在缓冲事件。先列出历史事件，再持续接收实时事件
$seenEventIds = [];
foreach ($client->beta->sessions->events->list($session->id)->pagingEachItem() as $event) {
    $seenEventIds[$event->id] = true;
}

// 持续接收实时事件，跳过已见过的事件
foreach ($stream as $event) {
    if (isset($seenEventIds[$event->id])) {
        continue;
    }
    $seenEventIds[$event->id] = true;
    match ($event->type) {
        'agent.message' => array_walk(
            $event->content,
            static fn($block) => $block->type === 'text' ? print($block->text) : null,
        ),
        default => null,
    };
    // requires_action：按照「流式接收事件」一节的方式响应暂停的调用，然后继续接收流式事件
    if ($event->type === 'session.status_idle' && $event->stopReason->type !== 'requires_action') {
        break;
    }
}
$stream->close();
```

---

<a id="provide-custom-tool-result"></a>

## 提供自定义工具结果

> 注意：此 Agent Skill 和应用源码示例尚未记录 `user.custom_tool_result` 在 PHP Managed Agents 中的绑定。有关传输格式，请参见 `shared/managed-agents-events.md`。有关相应参数，请参见 `anthropic-ai/sdk` PHP 仓库。

---

<a id="poll-events"></a>

## 轮询事件

```php
foreach ($client->beta->sessions->events->list($session->id)->pagingEachItem() as $event) {
    echo "{$event->type}: {$event->id}\n";
}
```

---

<a id="upload-a-file"></a>

## 上传文件

> 注意：**PHP 文件上传。** 应用源码示例未展示 PHP SDK 中处于 beta 阶段的 Managed Agents 文件上传绑定。PHP 标准示例直接使用 cURL 请求 `POST /v1/files`。如果你的代码库倾向于使用 SDK，请先获取 `anthropic-ai/sdk` PHP 仓库，查看最新绑定后再编写代码。

```php
use Anthropic\Beta\Sessions\BetaManagedAgentsFileResourceParams;

// 直接使用 cURL 上传（应用源码中的标准示例）
$csvPath = 'data.csv';
$ch = curl_init('https://api.anthropic.com/v1/files');
curl_setopt_array($ch, [
    CURLOPT_RETURNTRANSFER => true,
    CURLOPT_POST => true,
    CURLOPT_HTTPHEADER => [
        'x-api-key: ' . getenv('ANTHROPIC_API_KEY'),
        'anthropic-version: 2026-10-21',
        'anthropic-beta: files-api-2025-04-14',
    ],
    CURLOPT_POSTFIELDS => ['file' => new CURLFile($csvPath, 'text/csv', 'data.csv')],
]);
$file = json_decode(curl_exec($ch));
echo "File ID: {$file->id}\n";

// 挂载到会话中
$session = $client->beta->sessions->create(
    agent: $agent->id,
    environmentID: $environment->id,
    resources: [
        BetaManagedAgentsFileResourceParams::with(
            fileID: $file->id,
            mountPath: '/data.csv',
        ),
    ],
);
```

<a id="add-and-manage-resources-on-an-existing-session"></a>

### 在现有会话中添加和管理资源

```php
// 将额外的文件附加到已打开的会话
$resource = $client->beta->sessions->resources->add(
    $session->id,
    type: 'file',
    fileID: $file->id,
);
echo "{$resource->id}\n"; // "sesrsc_01ABC..."

// 列出会话中的资源
$listed = $client->beta->sessions->resources->list($session->id);
foreach ($listed->data as $entry) {
    echo "{$entry->id} {$entry->type}\n";
}

// 解除资源关联
$client->beta->sessions->resources->delete($resource->id, sessionID: $session->id);
```

---

<a id="list-and-download-session-files"></a>

## 列出并下载会话文件

```php
$files = $client->beta->files->list(
    scopeID: 'sesn_abc123',
    betas: ['managed-agents-2026-04-01'],
);
$content = $client->beta->files->download($files->data[0]->id);
file_put_contents('output.txt', $content);
```

---

<a id="session-management"></a>

## 会话管理

```php
// 列出环境
$environments = $client->beta->environments->list();

// 获取指定环境
$env = $client->beta->environments->retrieve($environment->id);

// 归档环境（环境变为只读，现有会话继续运行）
$client->beta->environments->archive($environment->id);

// 删除环境（仅当没有会话引用该环境时）
$client->beta->environments->delete($environment->id);

// 删除会话
$client->beta->sessions->delete($session->id);
```

---

<a id="mcp-server-integration"></a>

## MCP 服务器集成

```php
use Anthropic\Beta\Agents\BetaManagedAgentsAgentToolset20260401Params;
use Anthropic\Beta\Agents\BetaManagedAgentsAgentToolsetDefaultConfigParams;
use Anthropic\Beta\Agents\BetaManagedAgentsAutoPolicy;
use Anthropic\Beta\Agents\BetaManagedAgentsMCPToolsetParams;
use Anthropic\Beta\Agents\BetaManagedAgentsURLMCPServerParams;
use Anthropic\Beta\Agents\BetaManagedAgentsWebFetchToolConfigParams;
use Anthropic\Beta\Agents\BetaManagedAgentsWebSearchToolConfigParams;
use Anthropic\Beta\Sessions\BetaManagedAgentsAgentParams;

// Agent 声明 MCP 服务器（此处不配置身份验证，身份验证凭据存放在 Vault 中）
$agent = $client->beta->agents->create(
    name: 'GitHub Assistant',
    model: 'claude-opus-5-5',
    mcpServers: [
        BetaManagedAgentsURLMCPServerParams::with(
            name: 'github',
            url: 'https://api.githubcopilot.com/mcp/',
        ),
    ],
    tools: [
        BetaManagedAgentsAgentToolset20260401Params::with(
            defaultConfig: BetaManagedAgentsAgentToolsetDefaultConfigParams::with(
                permissionPolicy: BetaManagedAgentsAutoPolicy::with(),
            ),
            configs: [
                BetaManagedAgentsWebFetchToolConfigParams::with(enabled: false),
                BetaManagedAgentsWebSearchToolConfigParams::with(enabled: false),
            ],
        ),
        BetaManagedAgentsMCPToolsetParams::with(
            mcpServerName: 'github',
        ),
    ],
);

// 会话关联一个或多个 Vault，其中存放这些 MCP 服务器 URL 对应的凭据
$session = $client->beta->sessions->create(
    agent: BetaManagedAgentsAgentParams::with(
        id: $agent->id,
        version: $agent->version,
    ),
    environmentID: $environment->id,
    vaultIDs: [$vault->id],
);
```

有关如何创建 Vault 和添加凭据，请参见 `shared/managed-agents-tools.md` 的 Vaults 一节。

---

<a id="vaults"></a>

## Vaults

```php
// 创建 Vault
$vault = $client->beta->vaults->create(
    displayName: 'Alice',
    metadata: ['external_user_id' => 'usr_abc123'],
);
echo $vault->id . "\n"; // "vlt_01ABC..."

// 添加 OAuth 凭据
$credential = $client->beta->vaults->credentials->create(
    vaultID: $vault->id,
    displayName: "Alice's Slack",
    auth: [
        'type' => 'mcp_oauth',
        'mcp_server_url' => 'https://mcp.slack.com/mcp',
        'access_token' => 'xoxp-...',
        'expires_at' => '2026-04-15T00:00:00Z',
        'refresh' => [
            'token_endpoint' => 'https://slack.com/api/oauth.v2.access',
            'client_id' => '1234567890.0987654321',
            'scope' => 'channels:read chat:write',
            'refresh_token' => 'xoxe-1-...',
            'token_endpoint_auth' => [
                'type' => 'client_secret_post',
                'client_secret' => 'abc123...',
            ],
        ],
    ],
);

// 轮换凭据（例如，刷新令牌后）
$client->beta->vaults->credentials->update(
    $credential->id,
    vaultID: $vault->id,
    auth: [
        'type' => 'mcp_oauth',
        'access_token' => 'xoxp-new-...',
        'expires_at' => '2026-05-15T00:00:00Z',
        'refresh' => ['refresh_token' => 'xoxe-1-new-...'],
    ],
);

// 归档 Vault
$client->beta->vaults->archive($vault->id);
```

---

<a id="github-repository-integration"></a>

## GitHub 仓库集成

将 GitHub 仓库挂载为会话资源（Vault 中存放 GitHub MCP 凭据）：

```php
$session = $client->beta->sessions->create(
    agent: $agent->id,
    environmentID: $environment->id,
    vaultIDs: [$vault->id],
    resources: [
        [
            'type' => 'github_repository',
            'url' => 'https://github.com/org/repo',
            'mount_path' => '/workspace/repo',
            'authorization_token' => 'ghp_your_github_token',
        ],
    ],
);
```

在同一会话中挂载多个仓库：

```php
$resources = [
    [
        'type' => 'github_repository',
        'url' => 'https://github.com/org/frontend',
        'mount_path' => '/workspace/frontend',
        'authorization_token' => 'ghp_your_github_token',
    ],
    [
        'type' => 'github_repository',
        'url' => 'https://github.com/org/backend',
        'mount_path' => '/workspace/backend',
        'authorization_token' => 'ghp_your_github_token',
    ],
];
```

轮换仓库的授权令牌：

```php
$listed = $client->beta->sessions->resources->list($session->id);
$repoResourceId = $listed->data[0]->id;

$client->beta->sessions->resources->update(
    $repoResourceId,
    sessionID: $session->id,
    authorizationToken: 'ghp_your_new_github_token',
);
```

<!-- 本文件基于 Anthropic Skills 进行简体中文本地化。 -->
