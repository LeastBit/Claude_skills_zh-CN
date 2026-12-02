<a id="managed-agents---self-hosted-sandboxes"></a>

# Managed Agents - 自托管沙箱

使用 `config.type: "self_hosted"` 时，**agent 循环仍留在 Anthropic 的编排层**，但**工具执行转移到你掌控的基础设施**——bash、文件操作和代码都在你的容器内运行，因此文件系统内容和沙箱的网络出口流量都不会离开你的环境。（`web_search` / `web_fetch` 是例外：在两种环境类型下它们都运行在 Anthropic 的服务器上——可在 agent toolset 中关闭它们，或用 `allowed_domains` / `blocked_domains` 加以限制，见 `shared/managed-agents-tools.md` § Agent Toolset 与 § Web search & web fetch settings。）工具输入/输出仍会流向 Anthropic 的控制平面，以便模型看到结果；agent 的 skills 以及所挂载的任何 memory store 的内容由 Anthropic 存储，并在会话期间复制到你的沙箱（memory 变更会同步回去——见 § Memory stores）。与之相对，在 `config.type: "cloud"` 中容器由 Anthropic 运行。连接是**仅出站**的：你的 worker 对 Anthropic 的工作队列做长轮询；Anthropic 从不主动拨入你的网络。

<a id="flow"></a>

## 流程

```
1. Create environment:      config: {type: "self_hosted"}        -> env_...
2. Generate environment key (Console, on the environment page)   -> sk-ant-oat01-...  as ANTHROPIC_ENVIRONMENT_KEY
3. Run a worker:            EnvironmentWorker.run()  or  ant beta:worker poll
4. Sessions reference       environment_id=env_... exactly as for cloud
```

<a id="create-the-environment"></a>

## 创建环境

```python
client = anthropic.Anthropic()

environment = client.beta.environments.create(
    name="self-hosted", config={"type": "self_hosted"}
)
```

`{"type": "self_hosted"}` 就是全部配置——没有 pool、capacity 或 networking 之类的子字段；这些都由你在自己一侧掌控。

<a id="run-a-worker---sdk-primary-path"></a>

## 运行 worker - SDK（主要方式）

`EnvironmentWorker` 封装了 poll -> dispatch -> 执行工具 的循环。`.run()` 是常驻循环（一直循环直到被取消）。`.handle_item()` / `.handleItem()` / `.HandleItem()` 处理**一个已被认领的**工作项，不做轮询——ID 会回退到 `ANTHROPIC_WORK_ID` / `ANTHROPIC_ENVIRONMENT_ID` / `ANTHROPIC_SESSION_ID`，key 会回退到 worker 自身的 `environment_key`、再回退到 `ANTHROPIC_ENVIRONMENT_KEY`，每会话密钥回退到 `ANTHROPIC_WORK_SECRET`，因此在 `ant beta:worker poll --on-work` 容器内调用它无需任何参数。它会自行忽略（并强制停止）非会话类工作项。没有 `run_one()`；认领由 `.run()` 或（下文的）中层 poller 完成。

**Python - 常驻：**

```python
import asyncio
import contextlib
import os
import signal
from anthropic import AsyncAnthropic
from anthropic.lib.environments import EnvironmentWorker


async def main() -> None:
    environment_key = os.environ["ANTHROPIC_ENVIRONMENT_KEY"]
    environment_id = os.environ["ANTHROPIC_ENVIRONMENT_ID"]
    async with AsyncAnthropic(auth_token=environment_key) as client:
        worker = EnvironmentWorker(
            client,
            environment_id=environment_id,
            environment_key=environment_key,
            workdir="/workspace",
        )
        task = asyncio.create_task(worker.run())
        # 取消任务（不要杀掉进程）：worker 会停止正在处理的
        # 工作项，并在退出前上传已变更的 memory 文件。
        loop = asyncio.get_running_loop()
        for signum in (signal.SIGINT, signal.SIGTERM):
            loop.add_signal_handler(signum, task.cancel)
        with contextlib.suppress(asyncio.CancelledError):
            await task


asyncio.run(main())
```

**TypeScript - 常驻：**

```typescript
import Anthropic from "@anthropic-ai/sdk";
import { EnvironmentWorker } from "@anthropic-ai/sdk/helpers/beta/environments";

const environmentKey = process.env.ANTHROPIC_ENVIRONMENT_KEY!;
const environmentId = process.env.ANTHROPIC_ENVIRONMENT_ID!;
const client = new Anthropic({ authToken: environmentKey });
const ctrl = new AbortController();
process.once("SIGTERM", () => ctrl.abort());
process.once("SIGINT", () => ctrl.abort());

await new EnvironmentWorker({
  client,
  environmentId,
  environmentKey,
  workdir: "/workspace",
  signal: ctrl.signal
}).run();
```

**自定义工具。** `EnvironmentWorker` 默认运行内置 toolset。要新增或替换工具，请使用 `AgentToolContext(workdir=, client=, session_id=)` 配合 `beta_agent_toolset(env)` / `betaAgentToolset(env)`，并把得到的工具传给更低层的 `tool_runner()`。挂载到 agent 的 skills 会在工具调用开始前下载到 `{workdir}/skills/<name>/`（给定 `client` 和 `session_id` 时，`AgentToolContext` 会处理这一步）。下载的 skill 文件会由 CLI 和 SDK 自动标记为可执行；如果你自行实现 skills 下载，则需自行设置权限。

> **运行时依赖：** SDK 辅助工具要求 `/bin/bash` 位于该确切路径（不会通过 `PATH` 查找）。TypeScript SDK 还要求在 `PATH` 上提供 `unzip` 和 `tar`，且 Node.js 为 22+；Python 和 Go 使用各自的标准库解压归档。memory store 还需要 POSIX 主机（Linux 或 macOS——不是 Windows，worker 使用 `O_NOFOLLOW` 打开 memory 文件）以及可写的 `/mnt/memory`——见 § Memory stores。

**文件工具限制。** `AgentToolContext` 将 `read`/`write`/`edit`/`glob`/`grep` 限制在工作目录加上 `allowed_roots`（`allowedRoots` / `AllowedRoots`）之内；`write` 和 `edit` 还会拒绝 `read_only_roots` 下的路径（`readOnlyRoots` / `ReadOnlyRoots`）。`EnvironmentWorker` 会把该会话的 memory store 目录自行加入这些列表。这只是针对文件工具的护栏——它**不会**约束 `bash`。旧的 `unrestricted_paths` 选项不再被接受（传入会抛错）；请改为把目录加到 `allowed_roots`。

<a id="run-a-worker---ant-cli-fixed-tools"></a>

## 运行 worker - `ant` CLI（固定工具）

`ant` CLI 自带一个使用固定内置 toolset 的 worker（`bash`、`read`、`write`、`edit`、`glob`、`grep`）。按 `shared/anthropic-cli.md` 安装，然后：

```sh
export ANTHROPIC_ENVIRONMENT_KEY=sk-ant-oat01-...
ant beta:worker poll --environment-id env_... --workdir /workspace
```

- `--workdir` 是工具操作的目录（默认 `.`）；工具调用被沙箱限制在该目录内。
- `--environment-key` 会覆盖环境变量。
- `--on-work <script>` 会为每个工作项运行你的脚本（例如为每个会话启动一个全新容器——见下文 Container orchestration）。
- `--unrestricted-paths`、`--max-idle`（默认 `60s`）、`--log-format`——见 `ant beta:worker poll --help`。
- 命令行参数会回退到环境变量（`ANTHROPIC_ENVIRONMENT_ID`、`ANTHROPIC_ENVIRONMENT_KEY`）。
- 在排空进行中的工作后，收到 SIGTERM/SIGINT 时会干净退出。
- **固定 toolset**——如需自定义工具，请使用上面的 SDK worker。
- **不挂载 memory store。** 挂载了 memory store 的会话仍会运行，但 agent 在该 store 的 `/mnt/memory/<store-name>/` 目录下找不到任何内容，也不会有任何内容同步回去。要同时使用 CLI poller 和 memory store，请在主机上保留 `ant beta:worker poll --on-work`，并在每会话沙箱内运行 **SDK** worker（`EnvironmentWorker.handle_item()`）——见 § Memory stores -> Sandbox-per-session。

在 `--on-work` 容器内，以 `ant beta:worker run --workdir <dir>` 作为 entrypoint 运行（如果会话需要 memory store，则运行 SDK worker）。

<a id="webhook-driven-wake-instead-of-always-on"></a>

## 由 webhook 触发的唤醒（替代常驻运行）

为 `session.status_run_started` 注册 webhook（见 `shared/managed-agents-webhooks.md`），验证投递，然后用 poller **排空**队列（`drain=True` 在队列为空时停止；`block_ms=None` 是非阻塞的；`auto_stop=False`，因为 `handle_item` 会自行强制停止该项），并把每个已认领的项交给 `handle_item()`。**不要在 HTTP handler 内 `await` 排空**——一次会话运行会长于 webhook 投递超时，因此应先确认投递，再把排空作为后台任务运行（`asyncio.create_task` / 一个分离的 promise / 一个从 `context.Background()` 起的 goroutine），并保持进程存活直到其完成：

```python
import asyncio
import os
import anthropic

environment_key = os.environ["ANTHROPIC_ENVIRONMENT_KEY"]
environment_id = os.environ["ANTHROPIC_ENVIRONMENT_ID"]
client = anthropic.AsyncAnthropic(
    auth_token=environment_key,
)  # 为 webhooks.unwrap() 从环境变量读取 ANTHROPIC_WEBHOOK_SIGNING_KEY


async def handle(raw: bytes, headers: dict[str, str]) -> dict:
    event = client.beta.webhooks.unwrap(raw.decode(), headers=headers)
    if event.data.type != "session.status_run_started":
        return {"status": "ignored"}
    asyncio.create_task(drain())  # 如果你的框架可能会 GC 它，请保留一个引用
    return {"status": "accepted"}


async def drain() -> None:
    async for work in client.beta.environments.work.poller(
        environment_id=environment_id,
        environment_key=environment_key,
        block_ms=None,
        reclaim_older_than_ms=2000,
        drain=True,
        auto_stop=False,
    ):
        await client.beta.environments.work.worker(workdir="/workspace").handle_item(
            work_id=work.id,
            environment_id=environment_id,
            session_id=work.data.id,
            environment_key=environment_key,
            work_secret=work.secret,  # 让 worker 能够挂载该会话的 memory store
        )
```

TypeScript：形态相同，使用 `client.beta.webhooks.unwrap(body, {headers})`、`client.beta.environments.work.poller({environmentId, environmentKey, blockMs: null, reclaimOlderThanMs: 2000, drain: true, autoStop: false})` 和 `client.beta.environments.work.worker({workdir}).handleItem({workId, environmentId, sessionId, environmentKey, workSecret: work.secret})`。Go：同样没有 `RunOne` 这类便利方法——先 `environments.NewWorkPoller(ctx, client, environments.WorkPollerOptions{EnvironmentID, EnvironmentKey, BlockMs: param.Null[int64](), ReclaimOlderThanMs: param.NewOpt[int64](2000), Drain: true, AutoStop: param.NewOpt(false)})`，再在从 `context.Background()` 起的 goroutine 中，对每个 `poller.Next()` 项执行 `worker.HandleItem(ctx, environments.HandleItemOptions{WorkID: item.ID, EnvironmentID: item.EnvironmentID, SessionID: item.Data.ID, EnvironmentKey, WorkSecret: item.Secret})`。务必把工作项的 `secret` 全程透传，否则带 memory store 的会话会在认领时失败。`handle_item` 会自行跳过非会话类工作项，因此排空循环无需做 `work.data.type` 检查。

<a id="container-orchestration-mid-level"></a>

## 容器编排（中层）

`EnvironmentWorker.run()` 在同一进程内轮询并执行工具。要让每个会话运行在**自己的**容器中，请在一个轻量 orchestrator 中使用中层 poller——Python 用 `client.beta.environments.work.poller(environment_id=, environment_key=, drain=, block_ms=, reclaim_older_than_ms=, auto_stop=)`；TypeScript 从 `@anthropic-ai/sdk/helpers/beta/environments` 引入 `new WorkPoller({client, environmentId, environmentKey, autoStop})`——并对每个产出的 `work` 项，注入这些环境变量启动一个全新容器，其 entrypoint 运行 `ant beta:worker run` 或某个 `EnvironmentWorker(...).handle_item()`（如果会话挂载了 memory store 则必需）。`block_ms` 为 1-999（非阻塞时为 `None`）；`reclaim_older_than_ms` 会重新认领租给已死 worker 的项；`drain` 在队列为空后停止；`auto_stop` 在迭代器退出后发出停止信号（当由所启动的容器负责发起停止调用时，设置 `False`）。Go：使用 `environments.NewWorkPoller(ctx, client, environments.WorkPollerOptions{EnvironmentID, EnvironmentKey, BlockMs, ReclaimOlderThanMs, Drain, AutoStop: param.NewOpt(false)})` 配合 `poller.Next()` / `poller.Current()` / `poller.Err()`。

| 环境变量 | 值 |
|---|---|
| `ANTHROPIC_SESSION_ID` | `work.data.id` |
| `ANTHROPIC_WORK_ID` | `work.id` |
| `ANTHROPIC_ENVIRONMENT_ID` | `work.environment_id` |
| `ANTHROPIC_ENVIRONMENT_KEY` | 透传 |
| `ANTHROPIC_BASE_URL` | 透传 |
| `ANTHROPIC_WORK_SECRET` | `work.secret`——容器内 worker 挂载 memory store 所需的每会话凭证。`ant beta:worker poll --on-work` **不会**为所启动的脚本设置它；请从 stdin 上的工作项 JSON 中读取（`jq -r '.secret // empty'`）并传入。只传入为该会话提供服务的沙箱；切勿记录到日志。 |

当你自行分发容器时，跳过 `work.data.type != "session"` 的项（`handle_item` 会替你完成这项检查）。

<a id="memory-stores"></a>

## Memory stores

自托管环境上的会话挂载 memory store 的方式与云端会话完全相同——在创建会话时指定 `resources=[{"type": "memory_store", "memory_store_id": ..., "access": ...}]`，每个会话最多 8 个（见 `shared/managed-agents-memory.md`）。区别在于*由谁实际提供这些内容*：在云端，Anthropic 挂载实时的 FUSE 文件系统；在自托管环境，**SDK worker**（`EnvironmentWorker`，或其 `handle_item()` / `handleItem()` / `HandleItem()`）会下载一份工作副本并同步。需要 Python、TypeScript 或 Go SDK；`ant` CLI worker 以及 C#/Java/PHP/Ruby SDK 不挂载 store。Claude Platform on AWS 和 Claude Models on Google Cloud（Anthropic 托管）上不可用。

**当工作线程认领一个会话已附加存储的工作项时，其执行的操作如下：**

1. 将每个存储下载到其挂载路径 `/mnt/memory/` 下——该路径根据存储名称生成，并非可设置的字段（例如，名为“User Preferences”的存储对应 `/mnt/memory/user-preferences/`）；该路径与云端会话使用的路径相同，会话的系统提示词会向代理说明此路径。使用工作项的每会话 `secret` 进行身份验证。
2. 将这些目录添加到文件工具的 `allowed_roots` 中，并将 `access: "read_only"` 个存储添加到 `read_only_roots` 中，使代理使用常规的 `read`/`write`/`edit`/`glob`/`grep` 工具操作记忆。
3. 在工具调用后进行协调，每个同步间隔最多一次（默认为 15 秒）：将远程更改写入磁盘，并上传代理更改过的文件。
4. 会话结束时：执行最终同步，最多等待 30 秒以刷新待处理上传，然后移除目录。在会话中途被*取消*的工作线程会跳过最终同步，但仍会上传已更改的文件并移除目录；被*杀死*的工作线程则完全不执行清理。

Anthropic 端的存储仍是事实来源——记忆版本、脱敏处理以及通过 Console 查看和编辑的行为均与云端会话相同，代理对记忆的读取和写入也会作为常规工具事件出现在事件流中。由于同步按间隔进行，一个自托管会话写入的更改，只有在两个会话都完成同步后（通常远少于一分钟）才能被另一个正在运行的会话看到；云端会话几乎可以立即看到彼此的更改。每个存储目录都包含一个标记文件 `.anthropic-memory-store`——请勿对其进行修改；如果目录的标记缺失或已被改动，工作线程将不会同步该目录。

**准备主机。**仅支持 POSIX（Linux/macOS）；建议使用区分大小写的文件系统。启动工作线程前：

```bash
sudo mkdir -p /mnt/memory && sudo chown "$USER" /mnt/memory
```

**不要**自行创建各个存储的目录——工作线程会在会话启动时创建每个存储的目录，**如果该路径上已经存在任何内容，则拒绝处理该工作项**，并在会话结束时将其移除。由此得出两条规则：(a) 两个会话不能在同一主机上同时挂载同一个存储（它们需要使用相同路径）——应为每个会话提供独立的沙箱；(b) 应平稳停止工作线程。`EnvironmentWorker` 不安装信号处理器：请自行将 SIGTERM/SIGINT 接入取消流程（在 TypeScript 中中止 `signal`，在 Go 中取消 context，在 Python 中取消运行 `run()`/`handle_item()` 的任务），发送 SIGTERM，并至少等待 30 秒后再进行任何强制终止。如果工作线程在清理前被杀死，请在下一次附加该存储的会话之前移除 `/mnt/memory/` 下遗留的目录——其中未同步的编辑将会丢失。

**每会话一个沙箱**（采用 § Container orchestration 中的模式）会自动满足规则 (a)。将 `ant beta:worker poll --on-work`（或 SDK 轮询器）保留在主机上；围绕 SDK 工作线程构建每会话镜像，而不是 `ant beta:worker run`——其入口点会构造 `EnvironmentWorker` 并调用 `handle_item()`，后者从 `ANTHROPIC_*` 环境变量读取会话、工作项和环境 ID，并从 `ANTHROPIC_WORK_SECRET` 读取每会话密钥（或显式传入 `work_secret=`/`workSecret`/`WorkSecret`）。`--on-work` 不会为启动脚本设置 `ANTHROPIC_WORK_SECRET`，因此请从 stdin 上的工作项 JSON 中读取：

```bash
#!/bin/bash
# spawn.sh——每个已认领的工作项调用一次；工作项以 JSON 形式通过 stdin 传入
ANTHROPIC_WORK_SECRET="$(jq -r '.secret // empty')"
export ANTHROPIC_WORK_SECRET
exec docker run --rm \
  -e ANTHROPIC_SESSION_ID -e ANTHROPIC_WORK_ID -e ANTHROPIC_ENVIRONMENT_ID \
  -e ANTHROPIC_ENVIRONMENT_KEY -e ANTHROPIC_BASE_URL -e ANTHROPIC_WORK_SECRET \
  my-sdk-worker-image
```

每会话入口点只需几行代码——无需参数，`handle_item()` 会读取转发的 `ANTHROPIC_*` 环境变量，包括 `ANTHROPIC_WORK_SECRET`；将信号接入取消流程，以便容器停止后仍能上传：

```python
import asyncio, contextlib, os, signal
from anthropic import AsyncAnthropic
from anthropic.lib.environments import EnvironmentWorker


async def main() -> None:
    async with AsyncAnthropic(auth_token=os.environ["ANTHROPIC_ENVIRONMENT_KEY"]) as client:
        task = asyncio.create_task(EnvironmentWorker(client, workdir="/workspace").handle_item())
        loop = asyncio.get_running_loop()
        for signum in (signal.SIGINT, signal.SIGTERM):
            loop.add_signal_handler(signum, task.cancel)
        with contextlib.suppress(asyncio.CancelledError):
            await task


asyncio.run(main())
```

TypeScript：`new EnvironmentWorker({ client, workdir: "/workspace", signal: controller.signal }).handleItem()`，搭配 `process.once("SIGTERM"/"SIGINT", () => controller.abort())`。Go：`signal.NotifyContext(ctx, os.Interrupt, syscall.SIGTERM)`，然后 `environments.NewEnvironmentWorker(client, environments.EnvironmentWorkerOptions{Workdir: "/workspace"}).HandleItem(ctx, environments.HandleItemOptions{})`。

镜像需要可写的 `/mnt/memory`；记忆目录**无需**绑定挂载到主机——工作线程会在沙箱退出前完成上传，而被丢弃的沙箱不会留下任何需要清理的内容。应使用入口点可转换为取消操作的信号提前停止容器，而不是使用强制终止信号，以确保上传仍会执行。

**配置同步**——有两种 `EnvironmentWorker` 选项（Python 中为构造函数或 `client.beta.environments.work.worker()` 工厂；TypeScript 中为选项对象；Go 中为 `environments.EnvironmentWorkerOptions`）：

| 选项 | Python / TypeScript / Go | 行为 |
|---|---|---|
| 同步间隔 | `memory_sync_interval`（秒）/ `memorySyncIntervalMs`（毫秒）/ `MemorySyncInterval`（duration） | 默认 15 秒，最小 5 秒。间隔越短，缩短陈旧窗口，但会增加内存存储请求。`None` / `null` / 负 duration 会**完全禁用记忆支持**——不会下载或同步存储，并且即使会话的系统提示词仍描述了这些存储，已附加存储的会话也会在运行时无法使用它们。仅应对会话从不附加存储的工作线程禁用记忆支持。启用后，如果某个已附加存储的会话收到不含 `secret` 的工作项，工作项将**失败**，而不是在没有记忆的情况下运行。 |
| 删除传播 | `memory_sync_deletes` / `memorySyncDeletes` / `MemorySyncDeletes` | `"enabled"`（默认——在后续同步确认文件仍然不存在后，从存储中删除）、`"log_only"`（执行相同检查，但仅记录将要删除的内容——可在信任 `enabled` 前用于审计）、`"disabled"`（绝不从存储中删除）。Go：`environments.MemorySyncDeletesEnabled`（零值）/ `LogOnly` / `Disabled`。上传和下载不受影响。 |

例如，每 10 秒同步一次，并且仅*记录*本应执行的删除：Python `EnvironmentWorker(client, environment_id=..., environment_key=..., workdir="/workspace", memory_sync_interval=10, memory_sync_deletes="log_only")`；TypeScript `new EnvironmentWorker({ client, environmentId, environmentKey, workdir: "/workspace", memorySyncIntervalMs: 10_000, memorySyncDeletes: "log_only" })`；Go `environments.EnvironmentWorkerOptions{..., MemorySyncInterval: 10 * time.Second, MemorySyncDeletes: environments.MemorySyncDeletesLogOnly}`。

**只读存储与冲突。**对于 `access: "read_only"`，`write`/`edit` 会拒绝目录下的更改（这是唯一会作为工具错误传递给代理的记忆错误），并且不会上传任何内容；记忆存储端点也会拒绝使用会话的 `secret` 所发起的写入。`bash` 编辑不会在本地被阻止——它们永远不会同步，并且下一次远程更改会将其覆盖。冲突**以存储版本为准**：如果代理更改的文件自上次同步以来也在远程发生了更改，工作线程会在下一次同步时保留存储中的版本，覆盖本地文件并记录警告——`write`/`edit` 仍会成功，且不会向代理传递错误；代理可以重新读取并重新应用更改。

**故障排查。**挂载和后台同步失败会被*记录*，而不会报告给会话。如果在认领时无法挂载某个存储，工作线程将处理失败——会话不会发出错误事件，而会处于 `idle` 状态（`requires_action` 停止原因）。

| 日志行 / 症状 | 原因 | 修复方法 |
|---|---|---|
| `the work item carried no sessions token`（Go：`ErrSessionMemoryNoToken`），工作项处理失败 | 每会话的 `secret` 未能传递到工作线程——你的组织尚未为自托管启用记忆，或者启动脚本未转发它 | 将 `ANTHROPIC_WORK_SECRET` 转发到沙箱中。如果进程内工作线程（在同一进程中轮询和运行）仍记录此错误，请联系支持团队 |
| `something already exists at the memory store's path` | 被杀死的工作线程留下了遗留目录 | 移除指定目录（未同步的编辑将会丢失） |
| `cannot create the memory store's folder` + `the worker host must make this mount path writable` | 工作线程用户无法在 `/mnt/memory` 下创建目录 | `mkdir -p /mnt/memory && chown <worker-user> /mnt/memory` |
| 会话 `idle`，伴随 `requires_action`，认领后不久即发生 | 工作线程因上述挂载错误而处理失败 | 修复主机，然后发送 `user.interrupt`——工作项会重新排队，下次认领时将重试挂载 |

<a id="monitoring--control"></a>

## 监控与控制

**追踪工具调用（OpenTelemetry，beta）。**API 不会为沙箱运行的工具发出工具 span；SDK 环境工作线程（Python、TypeScript、Go）会在自己的进程中发出这些 span，每个工作项对应一个 `anthropic.environment.work` span，前提是在该进程中注册了 tracer provider，并且沙箱能够访问你的后端。设置和 span 属性：`shared/opentelemetry.md` -> 追踪 Managed Agents 自托管沙箱。

这些是**控制平面**调用——使用 `x-api-key` 进行身份验证（而不是环境密钥）；`managed-agents-2026-04-01` beta 请求头。**请从工作线程主机之外调用它们**——在工作线程主机上设置 `ANTHROPIC_API_KEY` 会向代理工具调用暴露组织范围的凭据。

| SDK（`client.beta.environments.work.*`） | REST | CLI | 返回值 |
|---|---|---|---|
| `stats(environment_id)` | `GET /v1/environments/{id}/work/stats` | `ant beta:environments:work stats` | `{type:"work_queue_stats", depth, pending, oldest_queued_at, workers_polling}` |
| `stop(work_id, environment_id=)` | `POST /v1/environments/{id}/work/{work_id}/stop` | `ant beta:environments:work stop` | `work.state` |

<a id="what-changes-vs-cloud"></a>

## 与 `cloud` 相比的变化

| 关注事项 | `cloud` | `self_hosted` |
|---|---|---|
| 容器生命周期、加固、网络 | Anthropic | **你** - 以非 root 运行、根文件系统只读、丢弃 capabilities；出站流量由你的 VPC/防火墙允许的范围决定 - 但 `web_search` / `web_fetch` 除外，它们无论如何都运行在 Anthropic 的服务器上（关闭它们，或通过 `allowed_domains` / `blocked_domains` 按工具限制它们） |
| `file` / `github_repository` 资源挂载 | Anthropic 将其挂载到容器中 | **你** - 通过 `sessions.create(metadata={...})` 传递指针，并让你的编排器在派发前拉取/克隆 |
| `memory_store` 资源 | 由 Anthropic 在 `/mnt/memory/<name>/` 挂载（实时 FUSE 挂载） | **通过 SDK worker 支持**（Python / TypeScript / Go `EnvironmentWorker`），该 worker 会将每个存储下载到 `/mnt/memory/<store-name>/` 并按间隔同步——参见 § Memory stores。`ant` CLI worker 不会挂载它；C#、Java、PHP 或 Ruby SDK 中不可用。`memory_store` 是自托管环境接受的**唯一**资源类型——`file` / `github_repository` 仍会被拒绝，并返回 400 消息“Environment env_... is a self-hosted environment. `resources` are not supported with self-hosted environments.”（面向自托管环境的部署遵循相同规则；Console 部署表单不会为这些环境提供 memory stores——请使用 API/SDK）。 |
| Vault `environment_variable` 凭据 | 支持（在 Anthropic 管理的出口处替换） | **尚不支持**——出口由你掌控，因此没有可替换密钥的位置。请使用 MCP 凭据或主机侧自定义工具（`shared/managed-agents-client-patterns.md` Pattern 9） |
| 内置工具 | 通过 `agent_toolset_20260401` | 由你的 worker 提供（`EnvironmentWorker` 默认 / `beta_agent_toolset(env)` / `ant` CLI 固定集合） |
| Skills 下载 | 自动 | 通过 `EnvironmentWorker` / `AgentToolContext` 拉取到 `{workdir}/skills/`（需要 `client` + `session_id`） |
| Claude Platform on AWS | 支持 | 支持——worker 通过 AWS IAM (SigV4) 或由 AWS 控制台生成的 API 密钥进行身份验证（控制台生成的环境密钥无法用于 AWS 端点）；为 worker 的 principal 附加 `AnthropicSelfHostedEnvironmentAccess` 托管策略。在该平台上，自托管环境的会话**无法附加 Memory stores**（创建会话时会被拒绝）；cloud 环境则照常附加。 |
| Google Cloud 上的 Claude 模型（Anthropic 托管） | 支持 | 支持，但需要你自行编写 worker：预构建的 worker（`ant beta:worker` 以及 Python、TypeScript 和 Go SDK 辅助工具）不支持此平台，因此请直接调用 Environments Work 端点（`https://platform.claude.com/docs/en/api/beta/environments/work.md`）。Worker 使用 Google Cloud 凭证进行身份验证，并且需要在项目上具有 `roles/claude.user`（`roles/claude.admin` 也可以，但会增加组织级访问权限）。该角色涵盖项目中的每个工作区，因此请为需要单独访问权限的每个团队提供其自己的项目，这也意味着其自己的 Anthropic 组织。通过控制台生成的环境密钥不可用。在该平台上自托管环境中的会话**不支持记忆存储**；云环境则会照常挂载它们。 |
| SDK worker 辅助工具 | 所有 SDK | **仅 Python、TypeScript、Go**（`EnvironmentWorker` / poller 不在 Java、Ruby、PHP 或 C# 中）——请使用这三者之一或 `ant` CLI，但在 Claude Models on Google Cloud（Anthropic 托管）上除外（见上一行） |

<a id="credentials"></a>

## 凭证

| 凭证 | 格式 | 范围 |
|---|---|---|
| `ANTHROPIC_ENVIRONMENT_KEY` | `sk-ant-oat01-...` | 单个环境的工作队列。在 Console 中生成（“Generate environment key”）。在客户端作为 `auth_token=` / `authToken` 传入，**并且**在 `EnvironmentWorker` 上作为 `environment_key=` / `environmentKey` 传入。存放在密钥管理器中；一旦泄露即轮换。 |
| `ANTHROPIC_WEBHOOK_SIGNING_KEY` | `whsec_...` | Webhook 签名验证（如果使用 webhook 驱动的唤醒）。SDK 会为 `client.beta.webhooks.unwrap()` 自动读取此环境变量。 |
| 工作项 `secret`（`ANTHROPIC_WORK_SECRET`） | 按会话发放，由 Anthropic 在已认领的工作项上签发 | 发布该会话的事件，并读写附加到该会话的 memory 存储。你无需生成它；进程内 worker 会从工作项中获取它，而在“每会话一个沙箱”模式中，你需要自行将其转发进沙箱（或显式传入 `work_secret=` / `workSecret` / `WorkSecret`）。应像对待环境密钥一样对待它：只能传入为该会话提供服务的沙箱，绝不能放进镜像、共享卷或日志中。 |

<a id="security---what-you-own"></a>

## 安全 —— 你负责的部分

容器加固；沙箱的出站限制（没有默认值；服务端的 `web_search` / `web_fetch` 由 agent 工具集（`enabled`、`allowed_domains` / `blocked_domains`）以及 Console 的 Capabilities 页面上的组织 Web 设置管控）；`ANTHROPIC_ENVIRONMENT_KEY` 的保管与轮换；运行不可信代码时，每个信任边界使用一个工作区 + 环境；工具进程的最小权限；日志保留与脱敏。**Anthropic 无法**：快速吊销泄露的环境密钥、验证你的镜像或供应链、在你的容器内对工具执行做沙箱隔离，或在工具输出到达你的基础设施后强制执行保留策略。**Memory 存储**仍由 Anthropic 托管（含版本历史），但 `/mnt/memory/` 下的工作副本在会话期间归你负责：worker 在拆除时会删除它，worker 被终止则会将其遗留，而共享同一文件系统的会话之间的权限/隔离由你负责。`read_only` 存储可防止*上传*，但无法防止本地修改——`bash` 仍可更改本地副本（该会话后续的工具调用会读到已更改的副本，直到该存储下次更改该 memory）；如果 agent 连自己的本地视图都不能改动，请禁用 `bash` 或将路径挂载为只读。完整检查清单见 `shared/live-sources.md` 中的 Self-Hosted Sandboxes Security 页面。

<!-- 本文件基于 Anthropic Skills 进行简体中文本地化。 -->
