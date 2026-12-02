<a id="managed-agents---endpoint-reference"></a>

# Managed Agents - 端点参考

所有端点都需要 `anthropic-version` 请求头（例如 `2026-10-21`）和 API key，API key 通过 `x-api-key` 请求头或作为 `Authorization: Bearer <key>` 发送（发送 `2026-10-21` 的 SDK 版本使用 Bearer）。Managed Agents 端点还额外需要 `anthropic-beta` 请求头。

> 大多数用户应将 agent 和环境定义为受版本控制、并通过 `ant apply` 同步的文件——参见 `shared/anthropic-cli.md`。下面的端点是 CLI 和 SDK 所驱动的底层 API。

<a id="beta-headers"></a>

## Beta 请求头

```
anthropic-beta: managed-agents-2026-04-01
```

对于所有 `client.beta.{agents,environments,sessions,vaults,deployments,deployment_runs}.*` 调用，SDK 都会自动添加此请求头。Memory store 端点（`client.beta.memory_stores.*`）改用 `agent-memory-2026-07-22`，SDK 也会设置该请求头；在 memory store 请求中同时发送这两个请求头会返回 400。Files 和 Skills API 已脱离 beta，无需 beta 请求头。

---

<a id="sdk-method-reference"></a>

## SDK 方法参考

所有资源都位于 `beta` 命名空间下。Python 和 TypeScript 的方法名完全相同。

| 资源 | Python / TypeScript（`client.beta.*`） | Go（`client.Beta.*`） |
| --- | --- | --- |
| Agents | `agents.create` / `retrieve` / `update` / `list` / `archive` | `Agents.New` / `Get` / `Update` / `List` / `Archive` |
| Agent Versions | `agents.versions.list` | `Agents.Versions.List` |
| Environments | `environments.create` / `retrieve` / `update` / `list` / `delete` / `archive` | `Environments.New` / `Get` / `Update` / `List` / `Delete` / `Archive` |
| Environment Work（自托管） | `environments.work.poller` / `stats` / `stop` | 参见 `shared/managed-agents-self-hosted-sandboxes.md` |
| Sessions | `sessions.create` / `retrieve` / `update` / `list` / `delete` / `archive` | `Sessions.New` / `Get` / `Update` / `List` / `Delete` / `Archive` |
| Session Events | `sessions.events.list` / `send` / `stream` | `Sessions.Events.List` / `Send` / `StreamEvents` |
| Session Threads | `sessions.threads.list` / `retrieve` / `archive`；`sessions.threads.events.list` / `stream` | `Sessions.Threads.List` / `Get` / `Archive`；`Sessions.Threads.Events.List` / `StreamEvents` |
| Session Resources | `sessions.resources.add` / `retrieve` / `update` / `list` / `delete` | `Sessions.Resources.Add` / `Get` / `Update` / `List` / `Delete` |
| Deployments | `deployments.create` / `update` / `pause` / `unpause` / `archive` / `run` | 尚未记录——请获取 SDK 仓库（`shared/live-sources.md`） |
| Deployment Runs | `deployment_runs.list` / `retrieve`（TS：`deploymentRuns.*`） | 尚未记录——请获取 SDK 仓库（`shared/live-sources.md`） |
| Vaults | `vaults.create` / `retrieve` / `update` / `list` / `delete` / `archive` | `Vaults.New` / `Get` / `Update` / `List` / `Delete` / `Archive` |
| Credentials | `vaults.credentials.create` / `retrieve` / `update` / `list` / `delete` / `archive` / `mcp_oauth_validate` | `Vaults.Credentials.New` / `Get` / `Update` / `List` / `Delete` / `Archive` / `McpOauthValidate` |
| Memory Stores | `memory_stores.create` / `retrieve` / `update` / `list` / `delete` / `archive` | `MemoryStores.New` / `Get` / `Update` / `List` / `Delete` / `Archive` |
| Memories | `memory_stores.memories.create` / `retrieve` / `update` / `list` / `delete` | `MemoryStores.Memories.New` / `Get` / `Update` / `List` / `Delete` |
| Memory Versions | `memory_stores.memory_versions.list` / `retrieve` / `redact` | `MemoryStores.MemoryVersions.List` / `Get` / `Redact` |

**需要注意的命名差异：**
- Agents 和 Session Threads **没有 delete**——只有 `archive`。Archive 是**永久性的**：agent 变为只读，新会话无法引用它，且没有取消归档操作。Environments、Sessions、Vaults、Credentials 和 Memory Stores 同时具有 `delete` 和 `archive`；Session Resources、Files、Skills 和 Memories 只有 `delete`；Memory Versions 两者都没有——只有 `redact`。
- Session 资源使用 `add`（而非 `create`）。
- Go 的事件流是 `StreamEvents`（而非 `Stream`）。
- 自托管 worker 类是来自 `anthropic.lib.environments` / `@anthropic-ai/sdk/helpers/beta/environments` / `anthropic-sdk-go/v2/lib/environments` 的 `EnvironmentWorker`；`client.beta.environments.work.worker(...)` 是一个工厂，返回同一个类，此外还有 `environments.work.poller/stats/stop` 客户端方法。

**Agent 简写：** 会话创建时的 `agent` 接受三种形式——裸字符串（`agent="agent_abc123"`，最新版本）、固定引用 `{type: "agent", id, version}`，或 `{type: "agent_with_overrides", id, version?, model?, system?, tools?, mcp_servers?, skills?}` 以仅为此会话覆盖这些字段（参见 `shared/managed-agents-core.md` -> Override agent configuration for a session）。

**模型简写：** agent 创建时的 `model` 接受裸字符串（`model="claude-opus-5-5"`——使用 `standard` 速度）或完整配置对象，后者除 `id` 外还接受 `speed`、`effort` 和 `inference_geo`：`{id: "claude-opus-5-5", speed: "fast"}`、`{id: "claude-opus-5-5", effort: "high"}`、`{id: "claude-opus-5-5", inference_geo: "us"}`。`effort` 接受级别字符串（`low`/`medium`/`high`/`xhigh`/`max`）或 `{type: "<level>"}`，在按会话的 `model` 覆盖中，它会设置会话的 effort 级别（agent 自身的 `effort` 不会被沿用，不带 `effort` 的 `model` 覆盖会按该模型的默认 effort 级别运行）。`inference_geo`（`"us"` | `"global"`）固定为 agent 模型请求提供服务的地理区域，也会在按会话的 `model` 覆盖中应用。参见 `shared/managed-agents-core.md` -> Effort on the agent model / Pinning inference geography。注意：在 Managed Agents 中，`speed: "fast"` 适用于 Claude Opus 5.5（Claude API 和 Claude Models on Google Cloud (Anthropic managed)）以及 Claude Opus 5（仅 Claude API）；对于 Messages API 请求和其他平台，参见 SKILL.md -> Fast Mode。Opus 4.7 和 Opus 4.8 的快速模式已被移除；对两者使用 `speed: "fast"` 都会返回错误。

---

<a id="agents"></a>

## Agents

**每个流程的第一步。** 会话需要预先创建好的 agent。

| 方法 | 路径 | 操作 | 描述 |
| -------- | ------------------------------------------------ | ---------------- | ---------------------------------------- |
| `GET` | `/v1/agents` | ListAgents | 列出 agent |
| `POST` | `/v1/agents` | CreateAgent | 创建已保存的 agent 配置 |
| `GET` | `/v1/agents/{agent_id}` | GetAgent | 获取 agent 详情 |
| `POST` | `/v1/agents/{agent_id}` | UpdateAgent | 更新 agent 配置。`version` 是**可选的**：提供它（>= 1）可实现乐观并发控制——不匹配会返回 409——或者省略它以进行无条件的最后写入获胜更新。 |
| `POST` | `/v1/agents/{agent_id}/archive` | ArchiveAgent | 归档 agent。使其变为**只读**；现有会话继续运行，新会话无法引用它。没有取消归档——这是终态。 |
| `GET` | `/v1/agents/{agent_id}/versions` | ListAgentVersions | 列出 agent 版本 |

<a id="sessions"></a>

## Sessions

| 方法 | 路径 | 操作 | 描述 |
| -------- | ------------------------------------------------ | ---------------- | ---------------------------------------- |
| `GET` | `/v1/sessions` | ListSessions | 列出会话（分页） |
| `POST` | `/v1/sessions` | CreateSession | 创建新会话 |
| `GET` | `/v1/sessions/{session_id}` | GetSession | 获取会话详情 |
| `POST` | `/v1/sessions/{session_id}` | UpdateSession | 更新会话的 `metadata`/`title`、`agent.tools`/`agent.mcp_servers`（会话本地覆盖；会话必须为 `idle`），或 `budget`——更改上限（调高或调低；新值必须超过已消耗的列表成本），或用 `null` 将其移除；移除是单向的，创建后永远无法再添加预算。`vault_ids` 仅在创建时可用（更新时会被拒绝）。参见 `shared/managed-agents-core.md` -> Updating the agent configuration mid-session / Session budgets。 |
| `DELETE` | `/v1/sessions/{session_id}` | DeleteSession | 删除会话 |
| `POST` | `/v1/sessions/{session_id}/archive` | ArchiveSession | 归档会话 |

<a id="events"></a>

## Events

| 方法 | 路径 | 操作 | 描述 |
| -------- | ------------------------------------------------ | ---------------- | ---------------------------------------- |
| `GET` | `/v1/sessions/{session_id}/events` | ListEvents | 列出事件（轮询，分页） |
| `POST` | `/v1/sessions/{session_id}/events` | SendEvents | 发送事件（用户消息、工具结果） |
| `GET` | `/v1/sessions/{session_id}/events/stream` | StreamEvents | 通过 SSE 流式传输事件。可选的 `event_deltas[]=agent.message` / `agent.thinking` 会启用对 `event_start`/`event_delta` 事件的实时预览——参见 `shared/managed-agents-events.md` § Live previews。 |

<a id="session-threads"></a>

## Session Threads

多智能体会话中各子智能体的事件流。参见 `shared/managed-agents-multiagent.md`。

| 方法 | 路径 | 操作 | 描述 |
| -------- | ------------------------------------------------ | ---------------- | ---------------------------------------- |
| `GET` | `/v1/sessions/{session_id}/threads` | ListThreads | 列出线程（分页） |
| `GET` | `/v1/sessions/{session_id}/threads/{thread_id}` | GetThread | 获取单个线程（携带 `agent` 快照、`status`、`parent_thread_id`、`stats`、`usage`） |
| `POST` | `/v1/sessions/{session_id}/threads/{thread_id}/archive` | ArchiveThread | 归档线程 |
| `GET` | `/v1/sessions/{session_id}/threads/{thread_id}/events` | ListThreadEvents | 列出单个线程的历史事件（分页） |
| `GET` | `/v1/sessions/{session_id}/threads/{thread_id}/stream` | StreamThreadEvents | 通过 SSE 流式传输单个线程（SDK：`threads.events.stream`） |

<a id="session-resources"></a>

## 会话资源

| 方法 | 路径 | 操作 | 描述 |
| -------- | ------------------------------------------------------- | ---------------- | ---------------------------------------- |
| `GET` | `/v1/sessions/{session_id}/resources` | ListResources | 列出附加到会话的资源 |
| `POST` | `/v1/sessions/{session_id}/resources` | AddResource | 附加 `file` 或 `github_repository` 资源（SDK 方法：`add`，而非 `create`）。`memory_store` 资源仅在创建会话时附加。自托管环境**仅**接受 `memory_store`（在创建时）；`file` / `github_repository` 在该环境中会被拒绝。 |
| `GET` | `/v1/sessions/{session_id}/resources/{resource_id}` | GetResource | 获取单个资源 |
| `POST` | `/v1/sessions/{session_id}/resources/{resource_id}` | UpdateResource | 更新资源 |
| `DELETE` | `/v1/sessions/{session_id}/resources/{resource_id}` | DeleteResource | 从会话中移除资源 |

<a id="environments"></a>

## 环境

| 方法 | 路径 | 操作 | 描述 |
| -------- | ---------------------------------------------------------------- | -------------------- | ----------------------------------- |
| `POST` | `/v1/environments` | CreateEnvironment | 创建环境 |
| `GET` | `/v1/environments` | ListEnvironments | 列出环境 |
| `GET` | `/v1/environments/{environment_id}` | GetEnvironment | 获取环境详情 |
| `POST` | `/v1/environments/{environment_id}` | UpdateEnvironment | 更新环境 |
| `DELETE` | `/v1/environments/{environment_id}` | DeleteEnvironment | 删除环境。返回 204。 |
| `POST` | `/v1/environments/{environment_id}/archive` | ArchiveEnvironment | 归档环境。使其变为**只读**；现有会话继续运行，新会话无法引用它。不支持取消归档——这是终态。 |
| `GET` | `/v1/environments/{environment_id}/work/stats` | WorkQueueStats | 自托管工作队列深度/待处理数/工作线程数。`x-api-key` 认证。参见 `shared/managed-agents-self-hosted-sandboxes.md`。 |
| `POST` | `/v1/environments/{environment_id}/work/{work_id}/stop` | StopWork | 自托管：停止一个已认领的工作项。`x-api-key` 认证。 |

对于 `type: "self_hosted"`，`config` 就是裸 `{"type": "self_hosted"}`——`networking` 和 `packages` 不适用。（使用 `limited` 网络时，`allowed_hosts` 也适用于 `web_search` / `web_fetch`；`unrestricted` 网络和自托管环境不会限制它们。在两种环境类型中，它们都可以被关闭（`enabled: false`），或在 agent 工具集中通过 `allowed_domains` / `blocked_domains` 按工具限制；参见 `shared/managed-agents-tools.md`。）

<a id="deployments"></a>

## 部署

定时部署（`depl_` ID）按周期性 cron 计划运行智能体——每次触发都会创建一个会话。概念指南（cron/DST 语义、失败行为、生命周期）参见 `shared/managed-agents-scheduled-deployments.md`。

| 方法 | 路径 | 操作 | 描述 |
| -------- | ------------------------------------------------ | ---------------- | ---------------------------------------- |
| `POST` | `/v1/deployments` | CreateDeployment | 创建定时部署 |
| `POST` | `/v1/deployments/{deployment_id}` | UpdateDeployment | 更新部署配置（参见 `shared/managed-agents-scheduled-deployments.md`） |
| `POST` | `/v1/deployments/{deployment_id}/pause` | PauseDeployment | 抑制定时触发（可逆；仍允许手动运行） |
| `POST` | `/v1/deployments/{deployment_id}/unpause` | UnpauseDeployment | 从下一次触发时间恢复（不补跑） |
| `POST` | `/v1/deployments/{deployment_id}/archive` | ArchiveDeployment | **终态**——计划停止，部署变为不可变 |
| `POST` | `/v1/deployments/{deployment_id}/run` | RunDeployment | 立即触发一次手动运行（`trigger_context.type: "manual"`）；暂停状态下也可用 |

<a id="deployment-runs"></a>

## 部署运行

每次触发尝试（定时或手动）都会写入一条 `deployment_run` 记录（`drun_` ID），其中携带所创建的 `session_id` 或一个 `error.type`（例如 `environment_archived_error`、`agent_archived_error`、`vault_not_found_error`、`session_rate_limited_error`）。

| 方法 | 路径 | 操作 | 描述 |
| -------- | ------------------------------------------------ | ---------------- | ---------------------------------------- |
| `GET` | `/v1/deployment_runs?deployment_id=...` | ListDeploymentRuns | 列出某个部署的运行记录（分页；可用 `has_error=true` 筛选失败项） |
| `GET` | `/v1/deployment_runs/{deployment_run_id}` | GetDeploymentRun | 按 ID 获取单次运行（`deployment_run.*` webhook 事件会将其作为 `data.id` 携带） |

<a id="vaults"></a>

## 保管库

保管库存储由 Anthropic 代为管理的凭据——MCP 凭据（带自动刷新的 OAuth，或静态 bearer token）以及在外发请求出口处替换进请求的 `environment_variable` 凭据。通过 `vault_ids` 附加到会话。概念指南和凭据结构参见 `managed-agents-tools.md` §Vaults。

| 方法 | 路径 | 操作 | 描述 |
| -------- | ------------------------------------------------ | ---------------- | ---------------------------------------- |
| `POST` | `/v1/vaults` | CreateVault | 创建保管库 |
| `GET` | `/v1/vaults` | ListVaults | 列出保管库 |
| `GET` | `/v1/vaults/{vault_id}` | GetVault | 获取保管库详情 |
| `POST` | `/v1/vaults/{vault_id}` | UpdateVault | 更新保管库 |
| `DELETE` | `/v1/vaults/{vault_id}` | DeleteVault | 删除保管库 |
| `POST` | `/v1/vaults/{vault_id}/archive` | ArchiveVault | 归档保管库 |

<a id="credentials"></a>

## 凭据

凭据是存放在保管库中的单个密钥。

| 方法 | 路径 | 操作 | 描述 |
| -------- | ----------------------------------------------------------------- | ------------------ | ---------------------------- |
| `POST` | `/v1/vaults/{vault_id}/credentials` | CreateCredential | 创建凭据 |
| `GET` | `/v1/vaults/{vault_id}/credentials` | ListCredentials | 列出保管库中的凭据 |
| `GET` | `/v1/vaults/{vault_id}/credentials/{credential_id}` | GetCredential | 获取凭据元数据 |
| `POST` | `/v1/vaults/{vault_id}/credentials/{credential_id}` | UpdateCredential | 更新凭据 |
| `DELETE` | `/v1/vaults/{vault_id}/credentials/{credential_id}` | DeleteCredential | 删除凭据 |
| `POST`   | `/v1/vaults/{vault_id}/credentials/{credential_id}/archive`       | ArchiveCredential  | 归档凭证           |
| `POST`   | `/v1/vaults/{vault_id}/credentials/{credential_id}/mcp_oauth_validate` | McpOauthValidate | 校验 MCP OAuth 凭证 |

<a id="memory-stores"></a>

## Memory Stores

工作区级持久记忆，可跨会话存续。通过 `resources[]` 中的 `{"type": "memory_store", "memory_store_id": ...}` 条目挂载到会话（仅限创建会话时）。概念指南、FUSE 挂载的 agent 接口、前置条件和版本管理见 `shared/managed-agents-memory.md`。

| 方法   | 路径                                             | 操作          | 说明                              |
| -------- | ------------------------------------------------ | ------------------ | ---------------------------------------- |
| `POST`   | `/v1/memory_stores`                              | CreateMemoryStore  | 创建存储（`name`、`description`、`metadata`） |
| `GET`    | `/v1/memory_stores`                              | ListMemoryStores   | 列出存储（`include_archived`、`created_at_{gte,lte}`） |
| `GET`    | `/v1/memory_stores/{memory_store_id}`            | GetMemoryStore     | 获取存储详情                        |
| `POST`   | `/v1/memory_stores/{memory_store_id}`            | UpdateMemoryStore  | 更新存储                             |
| `DELETE` | `/v1/memory_stores/{memory_store_id}`            | DeleteMemoryStore  | 删除存储                             |
| `POST`   | `/v1/memory_stores/{memory_store_id}/archive`    | ArchiveMemoryStore | 归档存储。已归档的存储无法挂载到新会话，也无法写入；API 读取、删除和脱敏仍可正常工作。不支持取消归档。见 `shared/managed-agents-memory.md`。 |

<a id="memories"></a>

## Memories

存储中的单篇文本文档（每篇 <= 100KB）。若路径已被占用，`create` 会在 `path` 处创建并返回 `409`（`memory_path_conflict_error`，附带 `conflicting_memory_id`）；`update` 按 `mem_...` ID 进行变更（重命名和/或内容）。只有 `update` 接受 `precondition`（`{"type": "content_sha256", "content_sha256": ...}`）——不匹配时返回 `409`（`memory_precondition_failed_error`）。列表端点接受 `view: "basic"|"full"`（控制是否填充 `content`；`retrieve` 默认为 `full`）。

| 方法   | 路径                                                              | 操作      | 说明                              |
| -------- | ----------------------------------------------------------------- | -------------- | ---------------------------------------- |
| `GET`    | `/v1/memory_stores/{memory_store_id}/memories`                    | ListMemories   | 返回 `Memory \| MemoryPrefix`；可按 `path_prefix`、`depth` 筛选 |
| `POST`   | `/v1/memory_stores/{memory_store_id}/memories`                    | CreateMemory   | 在 `path` 处创建（SDK：`memories.create`）；若已占用则返回 `409 memory_path_conflict_error` |
| `GET`    | `/v1/memory_stores/{memory_store_id}/memories/{memory_id}`        | GetMemory      | 读取单条记忆（默认为 `view="full"`） |
| `PATCH`  | `/v1/memory_stores/{memory_store_id}/memories/{memory_id}`        | UpdateMemory   | 按 ID 修改 `content`、`path` 或两者；可选 `precondition` |
| `DELETE` | `/v1/memory_stores/{memory_store_id}/memories/{memory_id}`        | DeleteMemory   | 删除（可选 `expected_content_sha256`） |

<a id="memory-versions"></a>

## Memory Versions

每次变更产生的不可变快照（`memver_...`）——审计与回滚的操作面。`operation` 出现在 `created` / `modified` / `deleted` 中。

| 方法   | 路径                                                                          | 操作             | 说明                              |
| -------- | ----------------------------------------------------------------------------- | --------------------- | ---------------------------------------- |
| `GET`    | `/v1/memory_stores/{memory_store_id}/memory_versions`                         | ListMemoryVersions    | 按从新到旧排序；可按 `memory_id`、`operation`、`session_id`、`api_key_id`、`created_at_{gte,lte}` 筛选 |
| `GET`    | `/v1/memory_stores/{memory_store_id}/memory_versions/{version_id}`            | GetMemoryVersion      | 列表字段 + 完整的 `content`             |
| `POST`   | `/v1/memory_stores/{memory_store_id}/memory_versions/{version_id}/redact`     | RedactMemoryVersion   | 清除 `content`/`content_sha256`/`content_size_bytes`/`path`；保留操作者与时间戳 |

<a id="files"></a>

## Files

| 方法   | 路径                                             | 操作        | 说明                              |
| -------- | ------------------------------------------------ | ---------------- | ---------------------------------------- |
| `POST`   | `/v1/files`                            | UploadFile       | 上传文件                            |
| `GET`    | `/v1/files`                            | ListFiles        | 列出文件                               |
| `GET`    | `/v1/files/{file_id}`                  | GetFile          | 获取文件元数据（SDK 方法：`retrieve_metadata`） |
| `GET`    | `/v1/files/{file_id}/content`          | DownloadFile     | 下载文件内容                    |
| `DELETE` | `/v1/files/{file_id}`                  | DeleteFile       | 删除文件                            |

<a id="skills"></a>

## Skills

| 方法   | 路径                                                            | 操作          | 说明                  |
| -------- | --------------------------------------------------------------- | ------------------ | ---------------------------- |
| `POST`   | `/v1/skills`                                          | CreateSkill        | 创建 skill               |
| `GET`    | `/v1/skills`                                          | ListSkills         | 列出 skill                  |
| `GET`    | `/v1/skills/{skill_id}`                               | GetSkill           | 获取 skill 详情            |
| `DELETE` | `/v1/skills/{skill_id}`                               | DeleteSkill        | 删除 skill               |
| `POST`   | `/v1/skills/{skill_id}/versions`                      | CreateVersion      | 创建 skill 版本         |
| `GET`    | `/v1/skills/{skill_id}/versions`                      | ListVersions       | 列出 skill 版本          |
| `GET`    | `/v1/skills/{skill_id}/versions/{version}`            | GetVersion         | 获取 skill 版本            |
| `DELETE` | `/v1/skills/{skill_id}/versions/{version}`            | DeleteVersion      | 删除 skill 版本         |

---

<a id="requestresponse-schema-quick-reference"></a>

## Request/Response Schema 速查

<a id="createagent-request-body"></a>

### CreateAgent 请求体

**始终从这里开始。** `model`、`system`、`tools`、`mcp_servers`、`skills` 是该对象的顶层字段。

```json
{
  "name": "string (required, 1-256 chars)",
  "model": "claude-opus-5-5 (required - bare string, or {id, speed?, effort?, inference_geo?} object)",
  "description": "string (optional, up to 2048 chars)",
  "system": "string (optional, up to 100,000 chars)",
  "tools": [
    {
      "type": "agent_toolset_20260401",
      "default_config": { "permission_policy": { "type": "auto" } },
      "configs": [
        { "name": "web_fetch", "enabled": false },
        { "name": "web_search", "enabled": false }
      ]
    }
  ],
  "skills": [
    { "type": "anthropic", "skill_id": "xlsx" },
    { "type": "custom", "skill_id": "skill_abc123", "version": "1" }
  ],
  "mcp_servers": [
    {
      "type": "url",
      "name": "github",
      "url": "https://api.githubcopilot.com/mcp/"
    }
  ],
  "multiagent": {
    "type": "multiagent_20261001",
    "subagents": {
      "type": "enabled",
      "predefined_agents": [
        "agent_abc123",
        { "type": "agent", "id": "agent_def456", "version": 4 },
        { "type": "self" }
      ]
    },
    "workflows": { "type": "enabled" }
  },
  "metadata": {
    "key": "value (max 16 pairs, keys <=64 chars, values <=512 chars)"
  }
}
```

> 限制：`tools` 最多 256 个，`skills` 最多 500 个，`mcp_servers` 最多 20 个（名称唯一）。`multiagent` 为 `{type:"multiagent_20261001", workflows?, subagents?, advisor?}`——见 `shared/managed-agents-multiagent.md`（已有 agent 可能使用较旧的 `coordinator` 类型：§ Declare the roster on the coordinator -> Moving off the `coordinator` type）。每个成员为 `{type:"enabled"}` 或 `{type:"disabled"}`；启用的 `workflows` 和 `subagents` 各自接受可选的 `predefined_agents`（最多 20 项：字符串 ID | `{type:"agent",id,version?}` | `{type:"self"}`）和 `inline_agents`（`{type:"enabled"}` 或 `{type:"disabled"}`，默认启用；禁用且列表为空会返回 400），启用 `advisor` 需要 `model`；`workflows` 和 `subagents` 默认启用，`advisor` 默认禁用（§ Dynamic workflows）。

<a id="createsession-request-body"></a>

### CreateSession 请求体

```json
{
  "agent": "agent_abc123 (required - string shorthand for latest version, or {type: \"agent\", id, version} object)",
  "environment_id": "env_abc123 (required)",
  "title": "string (optional)",
  "resources": [
    {
      "type": "github_repository",
      "url": "https://github.com/owner/repo (required)",
      "authorization_token": "ghp_... (required)",
      "mount_path": "/workspace/repo (optional - defaults to /workspace/<repo-name>)",
      "checkout": { "type": "branch", "name": "main" }
    }
  ],
  "initial_events": [
    { "type": "user.message", "content": [{ "type": "text", "text": "Review the auth module." }] }
  ],
  "vault_ids": ["vlt_abc123 (optional - vault credentials: MCP auth + environment variables)"],
  "budget": {
    "type": "limit",
    "max_list_cost": { "amount": "2500", "currency": "USD" }
  },
  "metadata": {
    "key": "value"
  }
}
```

> `agent` 字段接受字符串 ID、`{type: "agent", id, version}` 或 `{type: "agent_with_overrides", id, version?, ...}`，用于对 `model`/`system`/`tools`/`mcp_servers`/`skills` 做会话级覆盖。在覆盖形式之外，这些字段位于 agent 上，而不在这里。`model` 覆盖中的 `effort` 会被应用（agent 自身的 `effort` 不会随之带入，而不含 `effort` 的 `model` 覆盖会以该模型的默认 effort 级别运行）。`model` 覆盖中的 `inference_geo` **会**被应用（省略它则会清除 agent 为该会话设置的 pin）。
>
> **`budget`**（可选，仅创建时可用）是会话按标价计算支出的硬性美元上限；`amount` 是以最小货币单位（美分——`"2500"` = $25.00）表示的整数字符串，仅在 `USD` 时可用。之后可通过会话更新修改或移除，但永远无法新增。见 `shared/managed-agents-core.md` -> Session budgets。
>
> **`initial_events`**（可选，最多 50 个）在创建时发送事件，并在同一次调用中启动 agent 循环。只接受 `user.message` 和 `user.define_outcome`——不接受 `system.message`，也不接受任何工具结果类型。校验是全有或全无的。见 `shared/managed-agents-core.md` -> Seeding a session with `initial_events`。
>
> **`checkout`** 接受 `{type: "branch", name: "..."}` 或 `{type: "commit", sha: "..."}`。省略则使用仓库的默认分支。

<a id="createenvironment-request-body"></a>

### CreateEnvironment 请求体

```json
{
  "name": "string (required)",
  "description": "string (optional)",
  "config": {
    "type": "cloud | self_hosted",
    "networking": {
      "type": "unrestricted | limited (union - see SDK types)"
    },
    "packages": { }
  },
  "metadata": { "key": "value" }
}
```

<a id="createdeployment-request-body"></a>

### CreateDeployment 请求体

```json
{
  "name": "Weekly compliance scan",
  "agent": "agent_abc123 (required - same shapes as CreateSession)",
  "environment_id": "env_abc123 (required)",
  "initial_events": [
    { "type": "user.message", "content": [{ "type": "text", "text": "Run the weekly compliance scan." }] }
  ],
  "schedule": {
    "type": "cron",
    "expression": "0 20 * * 5",
    "timezone": "America/New_York"
  }
}
```

> 可选的会话配置（`resources`、`vault_ids` 等）的用法与 CreateSession 上相同，包括 `budget`——它会被复制到每个触发的会话上；与某个会话的配置不同，它可以在原本不存在的位置添加，并在清除后重新添加（参见 `shared/managed-agents-scheduled-deployments.md` § Deployment budgets）。响应包含 `status`、`paused_reason` 和 `schedule.upcoming_runs_at`（下次触发时间）。参见 `shared/managed-agents-scheduled-deployments.md`。

<a id="sendevents-request-body"></a>

### SendEvents 请求体

```json
{
  "events": [
    {
      "type": "user.message",
      "content": [
        {
          "type": "text",
          "text": "Hello"
        }
      ]
    }
  ]
}
```

> `system.message` 事件（为本轮及后续轮次追加系统级上下文）使用相同的信封，并配合 `type: "system.message"`——支持于 Claude Fable 5.2、Claude Mythos 5.2、Claude Fable 5.1、Claude Mythos 5.1、Claude Fable 5、Claude Mythos 5、Claude Opus 5.5、Claude Opus 5、Claude Opus 4.8、Claude Sonnet 5.5 和 Claude Haiku 5.5（不包括 Claude Sonnet 5），仅针对 agent 的*主*模型进行检查；参见 `shared/managed-agents-events.md` § Adding system context mid-session。

<a id="define-outcome-event"></a>

### Define Outcome Event

```json
{
  "type": "user.define_outcome",
  "description": "Build a DCF model for Costco in .xlsx",
  "rubric": { "type": "file", "file_id": "file_01..." },
  "max_iterations": 5
}
```

> `rubric` 为必填：`{type: "text", content}` 或 `{type: "file", file_id}`。`max_iterations` 默认为 3，最大为 20。会随 `outcome_id` + `processed_at` 回显。参见 `shared/managed-agents-outcomes.md`。

<a id="tool-result-event"></a>

### Tool Result Event

```json
{
  "type": "user.custom_tool_result",
  "custom_tool_use_id": "sevt_abc123",
  "content": [{ "type": "text", "text": "Result data" }],
  "is_error": false
}
```

---

<a id="error-handling"></a>

## 错误处理

Managed Agents 端点使用标准的 Anthropic API 错误格式。错误返回时带有 HTTP 状态码，以及包含 `type`、`error` 和 `request_id` 的 JSON 响应体：

```json
{
  "type": "error",
  "error": {
    "type": "invalid_request_error",
    "message": "Description of what went wrong"
  },
  "request_id": "req_011CRv1W3XQ8XpFikNYG7RnE"
}
```

向 Anthropic 报告问题时请附上 `request_id`——它让我们能够端到端地追踪该请求。内层的 `error.type` 为以下之一：

| 状态码 | 错误类型 | 说明 |
|---|---|---|
| 400 | `invalid_request_error` | 请求格式错误或缺少必需参数 |
| 401 | `authentication_error` | API key 无效或缺失 |
| 403 | `permission_error` | 该 API key 没有执行此操作的权限 |
| 404 | `not_found_error` | 请求的资源不存在 |
| 409 | `invalid_request_error` | 请求与资源的当前状态冲突（例如向已归档的会话发送） |
| 413 | `request_too_large` | 请求体超过允许的最大大小 |
| 429 | `rate_limit_error` | 请求过多——请查看限流响应头了解重试时间 |
| 500 | `api_error` | 发生内部服务器错误 |
| 529 | `overloaded_error` | 服务暂时过载——请使用退避策略重试 |

请注意，`409 Conflict` 会携带 `error.type: "invalid_request_error"`（不存在单独的 `conflict_error` 类型）；请同时检查 HTTP 状态码和 `message`，以区分冲突与其他无效请求。

---

<a id="pagination"></a>

## 分页

大多数 Managed Agents 列表端点使用 `page` / `next_page` 游标方案：

| 字段 | 位置 | 说明 |
|---|---|---|
| `limit` | query | 每页最大条数 |
| `page` | query | 来自之前响应的不透明游标——在此处传入 `next_page` 或 `prev_page` 值 |
| `order` | query | 在支持排序的端点上为 `asc` / `desc`。游标会编码生成它的那次请求的 `order`——若配合不同的 `order` 复用该游标，会返回 400。其他参数（过滤器、`limit`）可以在各次分页请求之间改变。 |
| `next_page` | response | 下一页的游标；没有更多结果时为 `null` |
| `prev_page` | response | 在支持向后分页的端点上为上一页的游标——目前**仅 `GET /v1/sessions`**。第一页时为 `null`。在不支持该功能的端点上，该字段**不存在**（而非 `null`）。 |

每个 SDK 都提供会自动分页的迭代器，它会跟随 `next_page`。在 Python 和 TypeScript 中，直接迭代列表结果即可；其他 SDK 通过单独的方法提供该迭代器（迭代普通的列表结果只会返回一页）。SDK 自动分页是**仅向前的**——要返回上一页，请从响应中读取 `prev_page`，并自行将其作为 `page` 参数传回。

> 警告：某些端点使用**不同**的游标方案：Message Batches、Files、Models 以及若干 Admin API 端点接受 `after_id`/`before_id`，并返回 `has_more`/`first_id`/`last_id`，而不是 `page`/`next_page`。某些采用 `page` 方案的端点（例如 `GET /v1/skills`）还会在 `next_page` 之外返回一个 `has_more` 布尔值。请查看该端点的参考页面以了解其确切的分页字段。

---

<a id="rate-limits"></a>

## 限流

Managed Agents 端点有按组织计的每分钟请求数（RPM）限制，与你的 [Messages API token 限制](https://platform.claude.com/docs/en/api/rate-limits) 相互独立。会话内的模型推理仍会消耗你组织的标准 ITPM/OTPM 限制。

| 端点分组 | 范围 | RPM | 最大并发数 |
|---|---|---|---|
| 创建操作（Agents、Sessions、Vaults） | organization | 300 | - |
| 所有其他操作（Agents、Sessions、Vaults） | organization | 600 | - |
| 所有操作（Environments） | organization | 60 | 5 |

Files 和 Skills 端点使用标准的基于层级的 [限流](https://platform.claude.com/docs/en/api/rate-limits)。

当超过限制时，API 会返回 `429`，并带有 `rate_limit_error`（响应信封参见 [Error Handling](#error-handling)）以及一个 `retry-after` 响应头，指示重试前需等待多少秒。Anthropic SDK 会读取该响应头并自动重试。

<!-- 本文件基于 Anthropic Skills 进行简体中文本地化。 -->
