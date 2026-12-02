<a id="managed-agents---environments--resources"></a>

# Managed Agents - 环境与资源

<a id="environments"></a>

## 环境

创建会话需要一个 `environment_id`。环境是用于在 Anthropic 基础设施中启动容器的**可复用配置模板**——你可以针对不同的用例创建不同的环境（例如数据可视化与 Web 开发，使用不同的包集合）。Anthropic 负责扩缩容、容器生命周期和工作编排。

<a id="networking"></a>

### 网络

| 网络策略 | 说明 |
| ---------------- | ------------------------------------------------------------- |
| `unrestricted` | 完全出站访问（通用安全阻止列表除外） |
| `limited` | 默认拒绝；通过 `allowed_hosts` / `allow_package_managers` / `allow_mcp_servers` 选择性开启 |

```json
{
  "networking": {
    "type": "limited",
    "allow_package_managers": true,
    "allow_mcp_servers": true,
    "allowed_hosts": ["api.example.com"]
  }
}
```

三个 `limited` 字段都是可选的。`allow_package_managers`（默认 `false`）允许访问 PyPI/npm 等；`allow_mcp_servers`（默认 `false`）允许访问 agent 已配置的 MCP 服务器端点，无需在 `allowed_hosts` 中列出它们。在 `allowed_hosts` 中，裸主机名只匹配该确切主机：`example.com` 不匹配 `www.example.com`。`*.example.com` 匹配 `example.com` 的所有子域，但不匹配 `example.com` 本身。

**MCP 注意事项：**在 `limited` 网络策略下，要么设置 `allow_mcp_servers: true`，要么将每个 MCP 服务器域名添加到 `allowed_hosts`。否则，为声明了这些服务器的 agent 创建会话会失败并返回 400，并指出被阻止的主机。

**软件包注意事项：**在 `limited` 网络策略下，`packages` 要求设置 `allow_package_managers: true`；否则请求会失败并返回 400。仅在 `allowed_hosts` 中列出该 registry 是不够的。

**在使用 `limited` 网络策略时，`allowed_hosts` 也适用于 `web_search` / `web_fetch`**，这两个工具运行在 Anthropic 的服务器上。对于某个 URL，若其主机与 `allowed_hosts` 不匹配，`web_fetch` 调用会向 agent 返回错误结果；`web_search` 会省略来自不匹配主机的结果；`allow_package_managers` 和 `allow_mcp_servers` 不会为这些工具添加任何主机。当 `allowed_hosts` 未列出任何主机时，`web_fetch` 或 `web_search` 调用都不会返回页面或搜索结果。你为这些工具添加到 `allowed_hosts` 的主机也会对沙箱开放。`unrestricted` 网络策略和自托管环境不会限制这些工具。除非任务需要访问网络，否则应关闭它们（`enabled: false`）；若确实需要，请在 `allowed_hosts` 中列出这些站点，并在工具的 `allowed_domains` 中也列出（或设置 `blocked_domains` 将部分站点排除）。`enabled` 和这两个域名列表要放在 agent 工具集中该工具的 `configs` 条目上——参见 `shared/managed-agents-tools.md` 的 § Agent Toolset 和 § Web search & web fetch settings。

<a id="creating-an-environment"></a>

### 创建环境

SDK 会自动添加 `managed-agents-2026-04-01`。TypeScript：

```ts
const env = await client.beta.environments.create({
  name: "my_env",
  config: {
    type: "cloud",
    networking: { type: "limited", allow_package_managers: true, allow_mcp_servers: true },
  },
});
```

<a id="self-hosted-sandboxes"></a>

### 自托管沙箱

要在**你自己的基础设施**中而非 Anthropic 的基础设施中执行工具，请设置 `config: {type: "self_hosted"}`——agent 循环仍留在 Anthropic 一侧，但 `bash` / 文件操作 / 代码会在你通过出站轮询 worker 控制的容器中执行。`networking` 块不适用（出站访问由你控制）。资源挂载（`file`、`github_repository`）和记忆存储的行为有所不同——关于 worker、凭证以及云端与自托管的对比，参见 `shared/managed-agents-self-hosted-sandboxes.md`。

<a id="environment-crud"></a>

### 环境 CRUD

| 操作 | 方法 | 路径 | 说明 |
| ---------------- | -------- | ------------------------------------------ | ----- |
| 创建 | `POST` | `/v1/environments` | |
| 列表 | `GET` | `/v1/environments` | 分页（`limit`、`after_id`、`before_id`） |
| 获取 | `GET` | `/v1/environments/{id}` | |
| 更新 | `POST` | `/v1/environments/{id}` | 更改仅应用于**新**容器；现有会话保留其原有配置 |
| 删除 | `DELETE` | `/v1/environments/{id}` | 返回 204。 |
| 归档 | `POST` | `/v1/environments/{id}/archive` | 使其变为**只读**；现有会话继续运行，新会话无法引用它。不支持取消归档——这是终态。 |

---

<a id="resources"></a>

## 资源

将文件、GitHub 仓库和记忆存储附加到会话。资源在创建会话期间解析，因此错误的 `file_id` 或无法访问的仓库会在创建调用时暴露出来，而不是在运行中途才出现。创建会话本身**不会**启动工作或预置沙箱——没有 `initial_events` 时，会话只是被注册，沙箱会在会话首次需要时启动（参见 `shared/managed-agents-core.md` -> Seeding a session with `initial_events`）。每个会话最多 **999 个文件资源**。支持每个会话使用多个 GitHub 仓库。关于 `type: "memory_store"` 资源（跨会话的持久记忆——每个会话最多 8 个），参见 `shared/managed-agents-memory.md`。

<a id="file-uploads-input---host---agent"></a>

### 文件上传（输入 - host -> agent）

先通过 Files API 上传文件，然后通过 `file_id`（可选再指定 `mount_path`）引用它：

```ts
// 1. Upload
const file = await client.beta.files.upload({
  file: fs.createReadStream("data.csv"),
});

// 2. 作为会话资源附加
const session = await client.beta.sessions.create({
  agent: agent.id,
  environment_id: envId,
  resources: [
    { type: "file", file_id: file.id, mount_path: "/data.csv" }
  ],
});
```

**文件的 `mount_path` 以 `/mnt/session/uploads/` 为根：**`mount_path: "/data.csv"` 会将文件放在 `/mnt/session/uploads/data.csv`，而不是 `/data.csv`。

`mount_path` 是可选的；设置时应为绝对路径。不设置时，文件会落在 `/mnt/session/uploads/<file_id>`。指引 agent 读取该文件的提示词应使用完整的 `/mnt/session/uploads/...` 路径。父目录会自动创建。agent 的工作目录默认为 `/workspace`。文件以只读方式挂载——agent 会将修改后的版本写入新路径。

<a id="session-outputs-output---agent---host"></a>

### 会话输出（输出 - agent -> host）

agent 在会话期间可以将文件写入 `/mnt/session/outputs/`。这些文件会被 Files API 自动捕获，之后可以列出并下载：

```ts
// 回合完成后，列出限定于该会话的输出文件：
for await (const f of client.beta.files.list({
  scope_id: session.id,
  betas: ["managed-agents-2026-04-01"],
})) {
  console.log(f.filename, f.size_bytes);
  const resp = await client.beta.files.download(f.id);
  const text = await resp.text();
}
```

**Requirements:**
- 必须启用 `write` 工具（或 `bash`），agent 才能创建输出文件。
- 按会话限定的 `files.list` / `files.download` 会捕获写入 `/mnt/session/outputs/` 的输出。
- 筛选参数是 **`scope_id`**（REST 查询参数为 `?scope_id=<session_id>`）。按 `scope_id` 筛选需要 `managed-agents-2026-04-01` 请求头，而 `client.beta.files` 不会添加该请求头，因此需显式传入 `betas: ["managed-agents-2026-04-01"]`（在原始 HTTP 中发送 `anthropic-beta: managed-agents-2026-04-01`）；列表调用使用 `beta` files 命名空间只是为了传入该请求头，上传和下载在 `client.files` 上同样可用。需要 `@anthropic-ai/sdk` >= 0.88.0 / `anthropic`（Python）>= 0.92.0——较旧版本不会为 `scope_id` 提供类型。在 `ant` CLI 中，使用 `ant beta:files list --scope-id <session_id> --beta managed-agents-2026-04-01`。
- 原样传入 `sessions.create()` 返回的会话 ID（例如 `sesn_011CZx...`）——API 会校验该前缀。
- 从 `session.status_idle` 到输出文件出现在 `files.list` 之间有短暂的索引延迟（约 1-3 秒）。如果结果为空，重试一两次。

> **当 `scope_id` 筛选不可用时的回退方案**（SDK 较旧，或端点返回错误）：发送一条后续 `user.message`，要求 agent 对 `/mnt/session/outputs/` 下的每个文件执行 `read` 并返回内容。agent 会以 `agent.message` 文本流式返回文件正文。这仅适用于文本文件，且会消耗输出 token——只用于解除阻塞，不要作为主要路径。

这样就形成了双向的文件通道：上传参考资料进去，下载 agent 产物出来。

<a id="github-repositories"></a>

### GitHub 仓库

在初始化期间、agent 开始执行之前，将 GitHub 仓库克隆到会话容器中。agent 可以通过 `bash`（`git`）读取、编辑、提交和推送。支持每个会话使用多个仓库——每个仓库添加一个 `resources` 条目。仓库会被缓存，因此之后使用同一仓库的会话启动更快。

挂载仓库还会加载存储在其根 `.claude/skills` 目录中的任何 skills——每个会话发现一次，基于会话启动时检出的仓库状态（仅限云沙箱）。参见 `shared/managed-agents-tools.md` -> Skills from a GitHub repository。

仓库在会话的整个生命周期内保持挂载——如需更改挂载的仓库，请创建新会话。你**可以**通过 `client.beta.sessions.resources.update(resource_id, {session_id, authorization_token})` 在运行中的会话上轮换仓库的 `authorization_token`；资源 `id` 会在创建会话时返回，也会由 `resources.list()` 返回。

**Fields:**

| 字段 | 必填 | 说明 |
|---|---|---|
| `type` | 是 | `"github_repository"` |
| `url` | 是 | GitHub 仓库 URL |
| `authorization_token` | 是 | 具有仓库访问权限的 GitHub Personal Access Token。**绝不会在 API 响应中回显。** |
| `mount_path` | 否 | 仓库将被克隆到的路径。默认为 `/workspace/<repo-name>`。 |
| `checkout` | 否 | `{type: "branch", name: "..."}` 或 `{type: "commit", sha: "..."}`。默认为仓库的默认分支。 |

**令牌权限级别**（细粒度 PAT）：
- `Contents: Read` - 仅克隆
- `Contents: Read and write` - 推送更改并创建拉取请求

**鉴权工作原理：** `authorization_token` 绝不会被放入容器内部。`git pull` / `git push` 以及针对所附加仓库的 GitHub REST 调用，都会经由 Anthropic 侧的 git 代理路由，该代理会在请求离开沙箱后注入令牌。容器中运行的代码——包括 agent 编写的任何内容——都无法读取或窃取它。

> 重要：**要生成拉取请求**，你还需要 GitHub **MCP server** 访问权限——`github_repository` 资源只提供文件系统 + git 访问。参见 `shared/managed-agents-tools.md` -> MCP Servers。PR 工作流为：在挂载的仓库中编辑文件 -> 通过 `bash` 推送分支（使用 `authorization_token` 经 git 代理完成鉴权）-> 通过 MCP 的 `create_pull_request` 工具创建 PR（通过 vault 完成鉴权）。

**TypeScript:**

```ts
// 1. 创建 agent——声明 GitHub MCP（此处不进行鉴权）
const agent = await client.beta.agents.create(
  {
    name: 'GitHub Agent',
    model: 'claude-opus-5-5',
    mcp_servers: [
      { type: 'url', name: 'github', url: 'https://api.githubcopilot.com/mcp/' },
    ],
    tools: [
      {
        type: 'agent_toolset_20260401',
        default_config: { enabled: true, permission_policy: { type: 'auto' } },
        configs: [
          { name: 'web_fetch', enabled: false },
          { name: 'web_search', enabled: false },
        ],
      },
      { type: 'mcp_toolset', mcp_server_name: 'github' },
    ],
  },
);

// 2. 启动会话 - 为 MCP 认证附加 vault，并挂载仓库
const session = await client.beta.sessions.create({
  agent: agent.id,
  environment_id: envId,
  vault_ids: [vaultId],  // vault 中包含 GitHub MCP OAuth 凭据
  resources: [
    {
      type: 'github_repository',
      url: 'https://github.com/owner/repo',
      authorization_token: process.env.GITHUB_TOKEN,  // 仓库克隆令牌（!= MCP 认证）
      checkout: { type: 'branch', name: 'main' },
    },
  ],
});
```

**Python:**

```python
import os

agent = client.beta.agents.create(
    name="GitHub Agent",
    model="claude-opus-5-5",
    mcp_servers=[{
        "type": "url",
        "name": "github",
        "url": "https://api.githubcopilot.com/mcp/",
    }],
    tools=[
        {
            "type": "agent_toolset_20260401",
            "default_config": {"enabled": True, "permission_policy": {"type": "auto"}},
            "configs": [
                {"name": "web_fetch", "enabled": False},
                {"name": "web_search", "enabled": False},
            ],
        },
        {"type": "mcp_toolset", "mcp_server_name": "github"},
    ],
)

session = client.beta.sessions.create(
    agent=agent.id,
    environment_id=env_id,
    vault_ids=[vault_id],  # vault 中包含 GitHub MCP OAuth 凭据
    resources=[{
        "type": "github_repository",
        "url": "https://github.com/owner/repo",
        "authorization_token": os.environ["GITHUB_TOKEN"],  # 仓库克隆令牌（!= MCP 认证）
        "checkout": {"type": "branch", "name": "main"},
    }],
)
```

---

<a id="files-api"></a>

## Files API

上传并管理文件以用作会话资源，并下载 agent 写入 `/mnt/session/outputs/` 的文件。

| 操作        | 方法   | 路径                                  | SDK |
| ---------------- | -------- | ------------------------------------- | --- |
| 上传           | `POST`   | `/v1/files`                           | `client.beta.files.upload({ file })` |
| 列表             | `GET`    | `/v1/files?scope_id=...`              | `client.beta.files.list({ scope_id, betas: ["managed-agents-2026-04-01"] })` |
| 获取元数据     | `GET`    | `/v1/files/{id}`                      | `client.beta.files.retrieveMetadata(id)` |
| 下载         | `GET`    | `/v1/files/{id}/content`              | `client.beta.files.download(id)` -> `Response` |
| 删除           | `DELETE` | `/v1/files/{id}`                      | `client.beta.files.delete(id)` |

List 上的 `scope_id` 过滤器将结果限定为该会话写入 `/mnt/session/outputs/` 的文件。不使用该过滤器时，会得到上传到你账户的所有文件。

<!-- 本文件基于 Anthropic Skills 进行简体中文本地化。 -->
