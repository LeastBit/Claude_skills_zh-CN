<a id="managed-agents---memory-stores"></a>

# Managed Agents - Memory Stores

> **公开测试版。** Memory stores 随 `agent-memory-2026-07-22` beta header 发布；SDK 会在所有 `client.beta.memory_stores.*` 调用中自动设置它。不要在这些调用中添加 `managed-agents-2026-04-01`——在 memory store 请求中同时发送两个 header 会返回 400。将 store 附加到 session 属于 session 调用，仍使用 `managed-agents-2026-04-01`。如果缺少 `client.beta.memory_stores`，请升级到最新的 SDK 版本。

默认情况下，session 无法看到 agent 在先前 session 中学到的内容。**memory store** 是一个以 workspace 为作用域的小型文本文档集合，可跨 session 持久保存。当 store 附加到 session（通过 `resources[]`）时，它会以文件系统目录的形式挂载到容器中；agent 使用普通文件工具读写它，系统提示词中的一条说明会告诉 agent 该挂载点存在。

对 memory 的每次变更都会产生一个不可变的 **memory version**（`memver_...`），为你提供审计轨迹以及按时间点回滚/修订的能力。

> 警告：**切勿在 memory store 中存储凭据、API key 或 token。** Memory 会跨 session 持久存在，并会被原样返回到未来上下文中——写入一次 key，它就会被重放到之后每一个挂载该 store 的 session 中。请改用 vault `environment_variable` 凭据（`shared/managed-agents-tools.md` -> Vaults）。如果已经写入了密钥，请删除该 memory 并修订受影响的版本（参见下文“修订某个版本”）。

<a id="object-model"></a>

## 对象模型

| 对象 | ID 前缀 | 作用域 | 说明 |
| --- | --- | --- | --- |
| Memory store | `memstore_...` | Workspace | 通过 `resources[]` 附加到 session |
| Memory | `mem_...` | Store | 一个文本文件，通过 `path` 寻址（每个 <= 100KB——建议使用多个小文件） |
| Memory version | `memver_...` | Memory | 每次变更生成不可变快照；`operation` 位于 `created` / `modified` / `deleted` 中 |

<a id="create-a-store"></a>

## 创建 store

`description` 会传递给 agent，让它知道 store 中包含什么内容——请面向模型来写，而不是面向人类。

```python
store = client.beta.memory_stores.create(
    name="User Preferences",
    description="Per-user preferences and project context.",
)
print(store.id)  # memstore_01Hx...
```

其他 SDK：TypeScript `client.beta.memoryStores.create({...})`；Go `client.Beta.MemoryStores.New(ctx, ...)`。完整的各语言对照表见 `shared/managed-agents-api-reference.md` -> SDK Method Reference。

Store 支持 `retrieve` / `update` / `list`（配合 `include_archived`、`created_at_{gte,lte}` 过滤条件）/ `delete` / **`archive`**。已归档的 store 无法附加到新 session，无法在其中创建或更新 memory，store 自身也无法更新；且不支持取消归档。通过 API，你仍然可以读取和删除其 memory、修订历史版本以及删除该 store。已有的 session 附加关系会继续保留，但该 store 会拒绝新的 memory 写入。

<a id="seed-with-content-optional"></a>

### 预置内容（可选）

在任何 session 运行之前预先加载参考资料。`memories.create` 会在给定的 `path` 处创建 memory；如果该位置已存在 memory，该调用会返回 `409`（`memory_path_conflict_error`，带有 `conflicting_memory_id`）。store ID 是第一个位置参数。

```python
client.beta.memory_stores.memories.create(
    store.id,
    path="/formatting_standards.md",
    content="All reports use GAAP formatting. Dates are ISO-8601...",
)
```

<a id="attach-to-a-session"></a>

## 附加到 session

Memory store 放在 session 的 `resources[]` 数组中，与 `file` 和 `github_repository` 资源并列（参见 `shared/managed-agents-environments.md` -> Resources）。Memory store **只能在创建 session 时**附加——`sessions.resources.add()` 不接受 `memory_store`。**自托管**环境上的 session 也以相同方式附加（且 `memory_store` 是这些环境*唯一*接受的资源类型）——参见下文的自托管说明。

```python
session = client.beta.sessions.create(
    agent=agent.id,
    environment_id=environment.id,
    resources=[
        {
            "type": "memory_store",
            "memory_store_id": store.id,
            "access": "read_write",  # 或 "read_only"；默认为 "read_write"
            "instructions": "User preferences and project context. Check before starting any task.",
        }
    ],
)
```

| 字段 | 必填 | 说明 |
| --- | --- | --- |
| `type` | 是 | `"memory_store"` |
| `memory_store_id` | 是 | `memstore_...` |
| `access` | - | `"read_write"`（默认）或 `"read_only"`——在云端挂载上由文件系统层面强制执行；在自托管 sandbox 上由 worker 的 `write`/`edit` 工具以及上传路径强制执行（见下文） |
| `instructions` | - | 针对此 store 的 session 专属指引，是在 store 的 `name`/`description` 之外的补充。<= 4,096 字符。 |

**每个 session 最多 8 个 memory store。** 当不同的 memory 分片有不同的归属者或生命周期时，可附加多个——例如一个只读的共享参考 store 加一个读写的每用户 store，或为共享同一 agent 配置的每个最终用户/团队/项目各用一个 store。

<a id="how-the-agent-sees-it-fuse-mount"></a>

### agent 看到的形式（FUSE 挂载）

每个附加的 store 都会挂载到 session 容器中的 `/mnt/memory/<store-name>/`。agent 使用标准文件工具（`bash`、`read`、`write`、`edit`、`glob`、`grep`）与其交互——没有专门的 memory 工具。在云端 sandbox 上，`access: "read_only"` 会在文件系统层面使该挂载点只读（在自托管 sandbox 上，则由 worker 的 `write`/`edit` 工具和上传路径强制执行——见下文）；`"read_write"` 允许 agent 在其下创建、编辑和删除文件。每个挂载点的简短说明（名称、路径、`instructions`、访问权限）会自动注入系统提示词，因此 agent 无需你提及也能知道该 store 存在。

agent 在该挂载点下所做的写入会持久化回 store，并像主机侧的 `memories.update` 调用一样生成 memory version。

**自托管 sandbox：是同步的本地副本，而非实时挂载。** 在 `self_hosted` 环境上，SDK worker（`EnvironmentWorker`——Python、TypeScript、Go；`ant` CLI worker 不挂载 store）会将每个附加的 store 下载到相同的 `/mnt/memory/<store-name>/` 路径，并按固定间隔与 store 进行核对，因此写入只有在同步之后才对其他 session 可见，冲突解决时以 store 为准，且 `read_only` 由 worker 的工具而非文件系统强制执行（`bash` 仍可改动本地副本）。其余内容——同步间隔、每个 session 的 `secret`、主机准备、故障排查——见 `shared/managed-agents-self-hosted-sandboxes.md` § Memory stores。在 Claude Platform on AWS 或 Claude Models on Google Cloud（Anthropic managed）的自托管环境中不可用。

<a id="manage-memories-directly-host-side"></a>

## 直接管理 memory（主机侧）

用于审核流程、修正有问题的 memory，或带外预置 store。

<a id="list"></a>

### 列出

返回 `Memory | MemoryPrefix` 个条目——在分层列举时，`MemoryPrefix`（`type: "memory_prefix"`，即一个 `path`）是类似目录的节点。使用 `path_prefix` 限定范围（带上结尾斜杠：`"/notes/"` 匹配 `/notes/a.md` 但不匹配 `/notes_backup/old.md`），使用 `depth` 限制树遍历的深度。传入 `view="full"` 可在每个条目中包含 `content`；默认的 `"basic"` 仅返回元数据。

```python
for m in client.beta.memory_stores.memories.list(store.id, path_prefix="/"):
    if m.type == "memory":
        print(f"{m.path}  ({m.content_size_bytes} 字节，sha={m.content_sha256[:8]})")
    else:  # "memory_prefix"
        print(f"{m.path}/")
```

<a id="read"></a>

### 读取

```python
mem = client.beta.memory_stores.memories.retrieve(memory_id, memory_store_id=store.id)
print(mem.content)
```

`retrieve` 默认为 `view="full"`（包含内容）；`view` 主要在 list 接口上有意义。

<a id="create-vs-update"></a>

### 创建与更新的区别

| 操作 | 寻址方式 | 语义 |
| --- | --- | --- |
| `memories.create(store_id, path=..., content=...)` | **Path** | 在 `path` 处创建。如果该路径已被占用，则返回 `409`（`memory_path_conflict_error`，包含 `conflicting_memory_id`）。 |
| `memories.update(mem_id, memory_store_id=..., path=..., content=...)` | **`mem_...` ID** | 修改已有的 memory。可更改 `content`、`path`（重命名），或两者都改。重命名到已被占用的路径会返回相同的 `409 memory_path_conflict_error`。 |

```python
mem = client.beta.memory_stores.memories.create(
    store.id,
    path="/preferences/formatting.md",
    content="Always use tabs, not spaces.",
)

client.beta.memory_stores.memories.update(
    mem.id,
    memory_store_id=store.id,
    path="/archive/2026_q1_formatting.md",  # rename
)
```

<a id="optimistic-concurrency-precondition-on-update"></a>

### 乐观并发控制（`update` 上的前置条件）

`memories.update` 接受一个 `precondition`，因此你可以读取 -> 修改 -> 写回，而不会覆盖并发的写入者。唯一支持的类型是 `content_sha256`。不匹配时，API 会返回 `409`（`memory_precondition_failed_error`）——请重新读取最新状态后重试。

```python
client.beta.memory_stores.memories.update(
    mem.id,
    memory_store_id=store.id,
    content="CORRECTED: Always use 2-space indentation.",
    precondition={"type": "content_sha256", "content_sha256": mem.content_sha256},
)
```

<a id="delete"></a>

### 删除

```python
client.beta.memory_stores.memories.delete(mem.id, memory_store_id=store.id)
```

传入 `expected_content_sha256` 可执行条件删除。

<a id="audit-and-rollback---memory-versions"></a>

## 审计与回滚 - memory version

每次变更都会创建一个不可变的 `memver_...` 快照。版本会在父级记忆的整个生命周期内持续累积；`memories.retrieve` 始终返回当前 head，版本端点则提供历史记录。

| 触发该版本的操作 | 版本上的 `operation` 字段 |
| --- | --- |
| 在新路径 `memories.create` | `"created"` |
| `memories.update` 更改 `content`、`path` 或两者（或 agent 侧对挂载点的写入） | `"modified"` |
| `memories.delete` | `"deleted"` |

每个版本还会记录 `created_by` —— 一个 actor 对象，其中 `type` 位于 `session_actor` / `api_actor` / `user_actor` —— 以及在脱敏后记录 `redacted_at` + `redacted_by`。

<a id="list-versions"></a>

### 列出各版本

按最新优先排序，分页返回。可按 `memory_id`、`operation`、`session_id`、`api_key_id` 或 `created_at_gte` / `created_at_lte` 筛选。传入 `view="full"` 可包含 `content`；默认仅包含元数据。

```python
for v in client.beta.memory_stores.memory_versions.list(store.id, memory_id=mem.id):
    print(f"{v.id}: {v.operation}")
```

<a id="retrieve-a-version"></a>

### 获取某个版本

```python
version = client.beta.memory_stores.memory_versions.retrieve(
    version_id, memory_store_id=store.id
)
print(version.content)
```

<a id="redact-a-version"></a>

### 对某个版本进行脱敏

从历史版本中清除内容，同时保留审计线索（actor + 时间戳）。会清除 `content`、`content_sha256`、`content_size_bytes` 和 `path`；其余内容保持不变。适用于泄露的密钥、PII 或用户删除请求。

```python
client.beta.memory_stores.memory_versions.redact(version_id, memory_store_id=store.id)
```

<a id="endpoint-reference"></a>

## 端点参考

有关完整的 HTTP 方法与路径表格，请参见 `shared/managed-agents-api-reference.md` -> Memory Stores / Memories / Memory Versions。原始 HTTP 基础路径：

```
POST   /v1/memory_stores
POST   /v1/memory_stores/{memory_store_id}/archive
GET    /v1/memory_stores/{memory_store_id}/memories
PATCH  /v1/memory_stores/{memory_store_id}/memories/{memory_id}
GET    /v1/memory_stores/{memory_store_id}/memory_versions
POST   /v1/memory_stores/{memory_store_id}/memory_versions/{version_id}/redact
```

有关 cURL 示例和 CLI（`ant beta:memory-stores ...`），请获取 `shared/live-sources.md` -> Managed Agents 中的 Memory URL。

<!-- 本文件基于 Anthropic Skills 进行简体中文本地化。 -->
