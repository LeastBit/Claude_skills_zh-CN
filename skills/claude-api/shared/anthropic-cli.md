<a id="anthropic-cli-ant"></a>

# Anthropic CLI (`ant`)

`ant` CLI 将每个 Claude API 资源都暴露为 shell 子命令。与 `curl` 相比：请求体由类型化标志或管道传入的 YAML 构建，而不是手写 JSON；`@path` 会将文件内容内联到管道请求体和结构化标志值中；`--transform` 用 GJSON 路径提取字段（无需 `jq`）；列表端点会自动分页（用 `--max-items N` 限制结果总数；`--limit` 只设置服务端分页大小）；`beta:` 前缀会自动设置正确的 `anthropic-beta` 头。

<a id="when-to-use-the-cli-vs-the-sdk"></a>

## 何时使用 CLI、何时使用 SDK

**控制平面用 CLI，数据平面用 SDK。** Agent 和环境是相对静态的资源，你用 `ant` 定义、配置和调试它们——把它们作为文件保存在仓库中，用 `ant apply` 同步（手动或从 CI），并在终端中查看。会话是动态的，由你的应用通过 SDK 驱动——按任务创建、流式传输事件、对工具调用做出反应、集成到你的产品中。两者访问同一个 API；这种划分关乎调用所处的位置，而非能做什么。

| | 控制平面 -> `ant` | 数据平面 -> SDK |
|---|---|---|
| 资源 | agents、environments、skills、vaults、files | sessions、events |
| 节奏 | 每次部署一次 / 临时 | 每个任务 / 每一轮 |
| 所在位置 | 仓库中的 `agents/`、`environments/`、`claude-lock.json` + CI + 终端 | 应用代码 |
| 典型调用 | `ant apply`、`list`、`retrieve`、`archive`、`--debug` | `sessions.create()`、`events.stream()`、`events.send()` |

<a id="install-and-auth"></a>

## 安装与认证

```sh
# macOS
brew install anthropics/tap/ant

# Linux / WSL - 从 github.com/anthropics/anthropic-cli/releases 选择对应发行版
curl -fsSL "https://github.com/anthropics/anthropic-cli/releases/download/v${VERSION}/ant_${VERSION}_$(uname -s | tr A-Z a-z)_$(uname -m | sed -e s/x86_64/amd64/ -e s/aarch64/arm64/).tar.gz" \
  | sudo tar -xz -C /usr/local/bin ant

# 或从源码安装（Go 1.25+）
go install github.com/anthropics/anthropic-cli/v2/cmd/ant@latest
```

**认证** - CLI 按以下顺序解析凭证（先匹配者胜出）：`ANTHROPIC_API_KEY` 或 `--api-key-stdin`，然后是 `ANTHROPIC_AUTH_TOKEN` 或 `--auth-token-stdin`，然后是由 `--profile` 或 `ANTHROPIC_PROFILE` 命名的配置文件，然后是 Workload Identity Federation 环境变量，然后是 Claude Models on Google Cloud（Anthropic 托管）设置，然后是 Claude Platform on AWS 设置（两者见下文），最后是磁盘上的活动或默认配置文件。用 `ANTHROPIC_BASE_URL` 或 `--base-url` 覆盖主机。

- **API 密钥**：在环境中设置 `ANTHROPIC_API_KEY`。
- **OAuth 配置文件**（无需管理静态密钥）：`ant auth login` 会打开浏览器，换取一个短期令牌，并将配置文件存储在 `$ANTHROPIC_CONFIG_DIR` 下（Linux/macOS 上默认为 `~/.config/anthropic/`，Windows 上为 `%APPDATA%\Anthropic`——`configs/<profile>.json` 用于设置，`credentials/<profile>.json` 用于令牌）。后续的 `ant`（以及 SDK）调用会自动读取它——登录后一个裸 `Anthropic()` 客户端即可工作，但直接读取 `ANTHROPIC_API_KEY` 的脚本则不行。Claude Code 和 Claude Agent SDK 遵循相同的配置文件解析规则。`ant auth status` 显示哪个凭证来源和配置文件胜出（它只报告状态——不要以它的退出码作为健康检查来编写脚本）；`ant auth logout` 清除活动配置文件（`--all` 清除所有配置文件）。在没有浏览器的远程主机上，`ant auth login --no-browser` 会打印授权 URL，并在终端中接收返回的代码。
- **非交互式工作负载**（CI、服务器、容器）：交互式登录适用于你自己机器上的开发——请改用 Workload Identity Federation（通过 `shared/live-sources.md` 查看认证文档）。
- **Claude Platform on AWS**（需要 `ant` 1.42.0 或更高版本）：设置 `AWS_REGION` 和 `ANTHROPIC_AWS_WORKSPACE_ID`，或传入 `--aws-region` 和 `--aws-workspace-id`。之后每个命令（包括 `ant apply`）都会发往 AWS 网关，并使用 AWS 默认凭证链找到的任何凭证进行 SigV4 签名（`AWS_PROFILE`、SSO、环境密钥、角色）。若要改用 AWS 控制台中生成的 API 密钥，请设置 `ANTHROPIC_AWS_API_KEY` 或将其通过管道传给 `--aws-api-key-stdin`。工作区 ID、`--aws-region` 或 AWS API 密钥会选择 AWS；仅 `AWS_REGION` 不行。`ant auth login` 在那里不适用。取消设置 `ANTHROPIC_API_KEY`、`ANTHROPIC_AUTH_TOKEN` 和 `ANTHROPIC_PROFILE`，不要提供 `--profile`，也不要设置任何联邦变量、`ANTHROPIC_GOOGLE_CLOUD_PROJECT`、`ANTHROPIC_GOOGLE_CLOUD_WORKSPACE_ID` 或 `ANTHROPIC_GOOGLE_CLOUD_LOCATION`，因为每一项的优先级都高于这些设置，然后用 `ant auth status` 确认 AWS 是活动的凭证。`--base-url` 和 `ANTHROPIC_BASE_URL` 不会被使用（`--aws-base-url` 或 `ANTHROPIC_AWS_BASE_URL` 会覆盖网关 URL），并且 `ant beta:worker` 不会读取这些设置。平台详情：`shared/claude-platform-on-aws.md`。
- **Claude Models on Google Cloud（Anthropic 托管）**：设置 `ANTHROPIC_GOOGLE_CLOUD_PROJECT` 和 `ANTHROPIC_GOOGLE_CLOUD_WORKSPACE_ID`，或传入 `--google-cloud-project` 和 `--google-cloud-workspace-id`。`ant auth login` 在那里不适用，且其他凭证的优先级可能高于这些设置：请遵循 `shared/google-cloud-anthropic-managed.md` -> `ant` CLI。

> **头号认证陷阱：** 一个残留的已导出 `ANTHROPIC_API_KEY` 或 `ANTHROPIC_AUTH_TOKEN` 会覆盖所有配置文件。`ant` 会在 stderr 的提示中说明这一点，`ant auth status` 会显示哪个来源胜出。要使用配置文件，请**取消设置**该变量（针对单条命令：`env -u ANTHROPIC_API_KEY -u ANTHROPIC_AUTH_TOKEN ant ...`）——空的 `ANTHROPIC_API_KEY=""` 仍会占据其优先级位置，并用空密钥进行认证。

**命名配置文件** - 交互式登录令牌绑定到单个组织+工作区，API 只显示属于该工作区的资源。如果你创建的 agent、会话或文件“消失了”，通常的原因是令牌的作用域与创建它的工作区不同（`ant auth status` 显示活动工作区）。多工作区工作意味着每个工作区一个配置文件：

```sh
ant auth login --profile <name>                  # 若配置文件不存在则创建；在浏览器中选择组织/工作区
ant auth login --profile <name> --workspace-id wrkspc_01...   # 直接绑定，跳过选择器
ant profile activate <name>                      # 切换默认配置文件
ant --profile <name> models list                 # 一次性；等价于：ANTHROPIC_PROFILE=<name> ant models list
ant profile list                                 # inspect
ant profile set workspace_id wrkspc_01... --profile <name>    # 编辑配置键（workspace_id、base_url、organization_id 等）
```

`ant profile set` 编辑现有配置文件的配置——它从不创建配置文件，也**不会**重新绑定已签发的凭证；请在该配置文件下再次运行 `ant auth login`，为新的目标生成令牌。在当前 SDK 中，将 `ANTHROPIC_PROFILE` 指向不存在的配置文件会报错，而不是继续往下回退（1.0 之前的 TypeScript 和 1.0 之前的 PHP 会跳过它）。`ant` 至少到 2.9.0 都不会停下：它会跳过该配置文件且不做任何提示，也不会尝试活动配置文件，因此在没有密钥、令牌、联邦或平台设置的情况下，请求会在不带任何凭证的情况下发出。当联邦规则需要工作区 ID 而你使用 `ant` 时，请在联邦配置文件中设置 `workspace_id`，并将 `ANTHROPIC_PROFILE` 设为其名称：没有配置文件时，`ant` 不会把 `ANTHROPIC_WORKSPACE_ID` 传入交换过程。刷新令牌最终会硬过期（不会随使用而滑动）——当原本可用的配置文件开始认证失败时，先重新运行 `ant auth login`，再排查其他问题。

**作用域** - 配置文件的 OAuth 作用域集在登录时请求（`--scope`），并保留在配置文件上（`scope` 也是一个 `profile set` 配置键；与其他配置编辑一样，修改它需要重新执行 `ant auth login` 才能生效）。特权作用域——例如用于组织管理端点的 `org:admin`——**不在**默认作用域集中：请显式传入你想要的完整集合（`ant auth login --profile admin --scope "... org:admin"`），只有当你的角色确实拥有某个特权作用域时，服务端才会授予它。由于作用域集会附加到该配置文件签发的每一个令牌上，请将特权工作放在专用配置文件上（`admin` 与 `default`），并在无特权的配置文件上进行日常推理，通过 `--profile`/`ANTHROPIC_PROFILE` 切换。查看 `ant auth login --help` 了解当前作用域列表，查看 `ant auth status` 了解活动令牌携带哪些作用域。

要将活动凭证交给子进程或原始 HTTP 脚本：

```sh
# 裸访问令牌 - 用于 curl 的 Authorization 头
curl https://api.anthropic.com/v1/messages \
  -H "Authorization: Bearer $(ant auth print-credentials --access-token)" \
  -H "anthropic-version: 2026-10-21" \
  -H "content-type: application/json" \
  -d '{"model": "claude-opus-5-5", "max_tokens": 1024, "messages": [{"role": "user", "content": "Hello"}]}'

# .env 格式 - 设置 ANTHROPIC_AUTH_TOKEN（如果配置文件有 ANTHROPIC_BASE_URL，也会设置它）。
# 输出是裸的 KEY=value（没有 `export`），因此用 `set -a` 为子进程自动导出：
set -a; eval "$(ant auth print-credentials --env)"; set +a
python my_script.py   # SDK 会读取 ANTHROPIC_AUTH_TOKEN
```

OAuth 令牌放在 `Authorization: Bearer` 中（不是 `x-api-key:`）——把原始的 curl/httpx 脚本从 API 密钥转换过来，是改请求头，而不是换密钥。文档中的 curl 示例用该令牌调用 `/v1/messages`，且不带 OAuth beta 头。Python 和 TypeScript SDK 在使用 OAuth 或联邦令牌时会添加 `anthropic-beta: oauth-2025-04-20`，因此如果原始 HTTP 调用返回 401，可以尝试加上它。该令牌是短期的，通过环境变量传入时不会自动刷新，因此对于长时间运行的脚本，要在它过期前重新运行 `print-credentials`（`print-credentials` 本身会在需要时刷新令牌）。如果 `ANTHROPIC_API_KEY` 和 `ANTHROPIC_AUTH_TOKEN` 同时设置，API 密钥优先于令牌，因此在 `eval` `--env` 输出之前先取消设置 `ANTHROPIC_API_KEY`。

**陷阱：**不加任何标志的 `ant auth print-credentials` 会打印完整的凭据 JSON，而不是裸 token——把它放进 `Authorization` 请求头会得到空响应或 HTTP/2 协议错误。用于请求头时始终使用 `--access-token`（它始终读取指定/活动 profile；设置 `ANTHROPIC_API_KEY` 不会覆盖凭据打印行为）。

<a id="command-structure"></a>

## 命令结构

```
ant <resource>[:<subresource>] <action> [flags]
```

Beta 资源（agents、sessions、environments、deployments、skills、vaults、memory stores）位于 `beta:` 下——CLI 会自动发送正确的 `anthropic-beta` 请求头，因此除非要用 `--beta <header>` 覆盖，否则不要自行传递。对于自托管环境，`ant beta:worker poll/run` 和 `ant beta:environments:work stats/stop` 用于驱动和监控工作队列——参见 `shared/managed-agents-self-hosted-sandboxes.md`。

```sh
ant models list
ant messages create --model claude-opus-5-5 --max-tokens 1024 --message '{role: user, content: "Hello"}'
ant beta:agents retrieve --agent-id agent_01...
ant beta:sessions:events list --session-id session_01...
```

`ant --help` 列出资源；在任何子命令后追加 `--help` 可查看其标志。

<a id="global-flags"></a>

## 全局标志

| 标志 | 用途 |
| --- | --- |
| `--format` | `auto`（默认：TTY 时为 pretty，管道时为 compact）、`json`、`jsonl`、`yaml`、`pretty`、`raw`、`explore`（交互式 TUI） |
| `--transform` | 应用于响应的 GJSON 路径（在列表端点上逐项应用）。使用 `--format raw` 时不应用。 |
| `-r`、`--raw-output` | 如果转换后的结果是字符串，则不带引号打印（jq 语义）。与 `--transform` 搭配以捕获标量。 |
| `--max-items` | 限制自动分页列表端点返回的总结果数（不同于 `--limit`，后者是服务端分页大小）。 |
| `--format-error` / `--transform-error` | 与 `--format`/`--transform` 相同，应用于错误响应。`-r` 不适用于错误路径——对于不带引号的错误标量，请使用 `--format-error yaml`。 |
| `--base-url` | 覆盖 API 主机 |
| `--debug` | 将完整的 HTTP 请求和响应打印到 stderr（API 密钥已脱敏） |

<a id="output-----transform----format"></a>

## 输出 - `--transform` + `--format`

`--transform` 接受一个 [GJSON 路径](https://github.com/tidwall/gjson/blob/master/SYNTAX.md)。在列表端点上，它**逐项**运行，而不是作用于外层结构。

```sh
ant beta:agents list --transform '{id,name,model}' --format jsonl
```

**提取标量供 shell 使用：**将 `--transform` 与 `-r` 搭配（`--raw-output`——以 jq 风格不带引号打印字符串）：

```sh
AGENT_ID=$(ant beta:agents create --name "My Agent" --model '{id: claude-sonnet-5-5}' \
  --transform id -r)
```

<a id="input---flags-stdin-file"></a>

## 输入 - 标志、stdin、`@file`

**标志**——标量字段直接映射。结构化字段接受宽松的 YAML 语法（不带引号的键）或严格的 JSON。可重复的标志会构建数组（每个 `--tool`、`--event`、`--message` 追加一个元素）：

```sh
# 研究型 agent 需要联网；否则将两者都设为 false
ant beta:agents create \
  --name "Research Agent" \
  --model '{id: claude-opus-5-5}' \
  --tool '{type: agent_toolset_20260401, default_config: {permission_policy: {type: auto}}, configs: [{name: web_fetch, enabled: true}, {name: web_search, enabled: true}]}' \
  --tool '{type: custom, name: search_docs, input_schema: {type: object, properties: {query: {type: string}}}}'
```

**Stdin**——通过管道传入完整的 JSON 或 YAML 正文。会与标志合并；冲突时标志优先（对于数组字段，任何标志都会**完全替换** stdin 数组——不会追加）。给 heredoc 定界符（`<<'YAML'`）加引号可禁用正文内的 shell 展开：

```sh
ant beta:agents create <<'YAML'
name: Research Agent
model: claude-opus-5-5
system: |
  You are a research assistant. Cite sources for every claim.
tools:
  - type: agent_toolset_20260401
    default_config: {permission_policy: {type: auto}}
    configs:   # 研究型 agent 需要联网；否则将两者都设为 false
      - {name: web_fetch, enabled: true}
      - {name: web_search, enabled: true}
YAML
```

**`@file` 引用**——在管道正文或结构化标志值中，以 `@` 开头的字符串会被替换为其所指文件的内容（要加引号：`system: "@./prompt.txt"`）。二进制文件会自动进行 base64 编码；可用 `@file://`（文本）或 `@data://`（base64）强制指定。在这两处，若要让开头的 `@` 作为字面量，请写成 `\@`，不带引号或用单引号。在普通标量标志上，`@path` 并不可靠：有些标志（例如 `beta:agents` 上的 `--system` 和 `beta:memory-stores:memories` 上的 `--content`）会按原样发送。要把文件加载到这些字段之一，请改为在管道正文中设置该字段：

```sh
ant beta:agents create --name "Researcher" --model '{id: claude-sonnet-5-5}' <<'YAML'
system: "@./prompts/researcher.txt"
YAML

ant messages create --model claude-opus-5-5 --max-tokens 1024 \
  --message '{role: user, content: [
    {type: document, source: {type: base64, media_type: application/pdf, data: "@./scan.pdf"}},
    {type: text, text: "Extract the text from this scanned document."}
  ]}' \
  --transform 'content.0.text' -r
```

原生接受文件路径的标志（例如 `beta:files upload` 上的 `--file`）接受不带 `@` 的裸路径。

<a id="version-controlled-managed-agents-resources-ant-apply"></a>

## 版本控制的 Managed Agents 资源（`ant apply`）

这是定义 agents、environments、skills、memory stores、vaults 和 deployments 的推荐流程：在仓库中为每个资源准备一个文件（或 skill 目录），用 `ant apply` 同步（需要 `ant` 1.30.0 或更高版本，vaults 需要 1.34.0，agent 的 `predefined_agents` 列表中的文件路径需要 1.40.0——用 `ant --version` 检查）。它会打印计划，创建或更新有差异的内容，并在 `claude-lock.json` 中记录每个资源的 ID。字段参考见 `shared/managed-agents-core.md`，`--force`、`--prune`、`--lock-file`、重命名或删除文件以及 CI 设置见 `shared/live-sources.md` 中的 `ant apply` 页面（面向在终端操作的人编写；下面的规则仍然适用）。

```
agents/summarizer.md          # YAML frontmatter = agent 配置，Markdown 正文 = 系统提示词
environments/cloud.yaml       # environment 创建请求正文
skills/pr-summary/SKILL.md    # skill 是一个目录，根目录下包含 SKILL.md
memory_stores/notes.yaml
vaults/team.yaml              # 仅 display_name（+ 元数据）——只是容器，绝不是凭据
deployments/nightly.md        # frontmatter = deployment 创建请求正文，Markdown 正文 = 启动每次运行的消息
claude-lock.json              # 由 ant apply 写入——请提交它
```

```markdown
---
# agents/summarizer.md
name: Summarizer
model: claude-sonnet-5-5
tools:
  - type: agent_toolset_20260401
    default_config: {permission_policy: {type: auto}}
    configs:
      - {name: web_fetch, enabled: false}
      - {name: web_search, enabled: false}
---

你是一个乐于助人的助手，负责撰写简洁的摘要。
```

```yaml
# environments/cloud.yaml
name: summarizer-env
config: {type: cloud, networking: {type: limited, allow_package_managers: true}}
```

```sh
ant apply --dry-run -v agents/summarizer.md environments/cloud.yaml   # 打印包含所有字段的计划，不做任何更改
ant apply agents/summarizer.md environments/cloud.yaml   # 打印计划，然后询问 (y)es / (n)o / (d)etails——需要终端
ant apply   # 之后：协调 claude-lock.json 已跟踪的每个文件
```

- **请指名你写入的文件；仅当用户要求处理整棵目录树时才传入 `.` 或目录。**目录会被遍历到任意深度，所有看起来像资源的内容都会被应用：任何具有顶层 `type:` 的文件、直接位于 `agents/`、`environments/`、`memory_stores/`、`vaults/` 或 `deployments/` 中的文件，或者文件名等于或以 `agent`、`environment`、`memory_store` 或 `deployment` 开头的文件（`agent.md`、`environment_staging.yaml`；类型必须位于开头，因此 `staging-environment.yaml` 不会被识别），以及任何包含 `SKILL.md` 的目录。文件名本身绝不会使其成为 vault：在 `vaults/` 之外，vault 文件需要 `type: vault`。Claude Code 插件、conda（`environment.yml`）和 Kubernetes（`deployments/`）使用相同的名称，而克隆的仓库可能包含用户从未读过的文件。
- **在没有终端的情况下（编码 agent 的 shell），`ant apply` 会打印计划并退出；只有加上 `--yes` 才会应用。**如果你是代表用户运行此命令的编码 agent，该标志代表的是用户的批准，而不是你的批准：向他们展示 dry-run 计划，只有当他们说可以继续后，才添加 `--yes`（或回答提示）。该计划还涵盖 `claude-lock.json` 已经跟踪的任何内容：如果它会创建或更改你没有写入的任何内容，或者你没有写入的文件位于你需要的路径上，请停下来询问；绝不要自行添加 `--force` 或 `--prune`。
- **通过路径而非 ID 引用其他资源**（相对于引用它的文件）：agent 上的 `skills: [../skills/pr-summary]`；deployment 上的 `agent: ../agents/summarizer.md` 和 `environment_id: ../environments/cloud.yaml`。`ant apply` 还会按依赖顺序应用你传入的文件所引用的资源，并填入 ID。对于这些文件不管理的资源，请写入其 ID（`agent_01...`、`env_01...`）；其他内容会按原样发送。
- **提交 `claude-lock.json`**（首次运行会将其写入你运行命令的位置——请使用仓库根目录）。下一次运行会用它更新相同的资源，而不是创建重复项。以任何其他方式（Console、`ant beta:agents create`、SDK）创建的资源都无法被接管：描述它的文件会创建第二个资源。
- **要更改资源，请编辑其文件并再次运行 `ant apply`**（agent 会获得新版本；引用它的内容会在同一次运行中更新）。
- **在用户自己的仓库中运行 CI：**从包含 `claude-lock.json` 的目录（通常是仓库根目录）运行，并指名项目拥有的资源目录，而不是 `.`（遍历 `.` 还会应用仓库其他位置看起来相似的文件）：在拉取请求上运行 `ant apply --dry-run agents environments`，仅在推送到默认分支时运行 `ant apply --yes agents environments`（此时合并即为批准），然后提交 `claude-lock.json`。
- **每个 agent 一个目录也可以：**`agents/<agent-name>/agent.md` 与 `environment.yaml`、`vault.yaml`（`type: vault`）和 `deployment-<name>.yaml` 放在同一目录下。仅以其类型命名的文件会采用目录名。完整布局：`shared/managed-agents-onboarding-from-url.md` §4。
- **Vault 仅作为容器管理。** 文件负责创建和重命名 vault；凭据需单独添加（`ant beta:vaults:credentials create` 或某个 SDK），且永远不会被读取或参与 diff。在部署上使用 `vault_ids` 时，它接收的是 `vlt_...` 的 ID，而非路径：先 apply vault，再从 `claude-lock.json` 复制它的 ID。用 `--prune` 删除 vault 会将其归档，同时清除其中的密钥。
- **不纳管：**凭据、上传的文件、会话。

**一次性配置**仍可使用 `ant beta:agents create <<'YAML'`（见上文 Input）和 `ant beta:agents update --agent-id ... --version N`；ID 由你自己跟踪。

用 `claude-lock.json` 中的 ID 启动会话（每个 `resources` 的键就是 plan 打印出的文件路径）：

```sh
AGENT_ID=$(jq -r '.resources["./agents/summarizer.md"].id' claude-lock.json)
ENV_ID=$(jq -r '.resources["./environments/cloud.yaml"].id' claude-lock.json)
SID=$(ant beta:sessions create --agent "$AGENT_ID" --environment-id "$ENV_ID" --title "Task" --transform id -r)
ant beta:sessions:events send --session-id "$SID" \
  --event '{type: user.message, content: [{type: text, text: "Summarize X"}]}'
ant beta:sessions:events list --session-id "$SID" --transform 'content.0.text' -r
ant beta:sessions:events stream --session-id "$SID"   # 实时事件流
```

<a id="attach-a-terminal-to-a-session-ant-betasessions-connect"></a>

### 将终端附加到会话（`ant beta:sessions connect`）

`ant beta:sessions connect <session-id>` 会将你的终端附加到一个已有会话：它加载会话记录并实时跟随，还允许你介入——发送消息、中断，或允许/拒绝一个正在等待审批的工具调用。按 Ctrl+C 可脱离；会话会继续运行，重新连接会重新加载完整历史。如果会话处于 `terminated` 或已归档状态，则为只读。

```sh
ant beta:sessions connect sesn_011CZkZAtmR3yMPDzynEDxu7          # 终端视图
ant beta:sessions connect sesn_011CZkZAtmR3yMPDzynEDxu7 --web    # Console 会话查看器，由本地服务提供
```

| 按键 | 操作 |
|---|---|
| Enter | 将输入作为 `user.message` 发送（Alt+Enter / Ctrl+J 换行） |
| Esc | 中断正在运行的 agent（`user.interrupt`） |
| Ctrl+O | 切换详情：工具输入/结果、token 用量、状态事件（`--verbose` / `-v` 初始为展开） |
| PgUp / PgDn | 滚动；向上滚动会暂停跟随，按 End 恢复 |
| Ctrl+C（或输入为空时按 Ctrl+D） | 脱离 |

当某个调用正在等待审批时（`always_ask`，或 `auto` 但尚无判定结果），输入行会变成 **Allow tool call?**，提供 **Yes** / **No** / **No, and tell the agent why**——CLI 会发送 `user.tool_confirmation`，并将你输入的理由作为 `deny_message`。在多 agent 会话中，终端视图只跟随主线程（其中包含 coordinator<->subagent 的消息）。

`--web` 在 `127.0.0.1` 上通过本地服务器提供 Console 的会话查看器，打印 URL 并打开浏览器（加 `--no-browser` 可跳过）。该 URL 只能使用一次，且在两分钟内有效（重新加载该标签页没问题；若要在别处打开，需重新运行命令）。页面只与本地 `ant` 进程通信，由该进程发起 API 调用，因此凭据始终不会离开 CLI；服务器会一直运行到按 Ctrl+C 为止。与终端视图不同，浏览器查看器会跟随多 agent 会话的每个线程。

需要交互式终端（`--web` 除外）——脚本请使用下方的 `ant beta:sessions:events stream` / `send`。

<a id="interactive-session-loop-stream-before-send"></a>

### 交互式会话循环（先开流再发送）

`ant beta:sessions:events stream` 只传递在流打开*之后*发出的事件——因此要在发送启动消息**之前**打开流，以免漏掉早期事件。使用进程替换把流挂在文件描述符上，先发送，再读取：

```sh
exec {stream}< <(ant beta:sessions:events stream --session-id "$SID" \
  --transform '{type,text:content.#(type=="text").text,err:error.message}' --format yaml)

ant beta:sessions:events send --session-id "$SID" > /dev/null <<'YAML'
events:
  - type: user.message
    content:
      - type: text
        text: Summarize the repo README
YAML

type=
while IFS= read -r -u "$stream" line; do
  case "$line" in
    type:\ session.status_idle) break ;;
    type:\ session.error)
      IFS= read -r -u "$stream" next || next=
      case "$next" in err:\ *) msg=${next#err: } ;; *) msg=unknown ;; esac
      printf '\n[Error: %s]\n' "$msg"; break ;;
    type:\ *) type=${line#type: } ;;
    text:*)
      [[ $type == agent.message ]] || continue
      val=${line#text: }
      case "$val" in '|-'|'|') ;; *) printf '%s' "$val" ;; esac ;;
    \ \ *)
      if [[ $type == agent.message ]]; then printf '%s\n' "${line#  }"; fi ;;
  esac
done
exec {stream}<&-
```

这适用于交互式探索和演示；它在第一个 `session.status_idle` 处就会停止，即使该事件正在等待你处理（`stop_reason.type: requires_action`，例如因等待审批而暂停的调用——用 `ant beta:sessions connect` 回答它）。对于需要对 `agent.tool_use` / `agent.custom_tool_use` 事件做出反应、在断连后重连，或对照 `events.list` 去重的应用代码，请使用 SDK——见 `shared/managed-agents-client-patterns.md`。

<a id="scripting-patterns"></a>

## 脚本编写模式

在 list 端点使用 `--transform id -r` 会每行输出一个裸 ID——可与 `xargs` 组合使用，或用 `--max-items N` 限定结果集，而无需通过管道传给 `head`：

```sh
FIRST=$(ant beta:agents list --transform id -r --max-items 1)
ant beta:agents:versions list --agent-id "$FIRST" --transform '{version,created_at}' --format jsonl
```

错误输出的整形方式与成功路径一致（注意：`-r` 不适用于错误输出——此处要用 `--format-error yaml` 得到不带引号的标量）：

```sh
ant beta:agents retrieve --agent-id bogus --transform-error error.message --format-error yaml 2>&1
```

Shell 补全：`ant @completion {zsh|bash|fish|powershell}`。

如需完整且始终最新的参考（包括各端点的标志），请获取 `shared/live-sources.md` 中的 **Anthropic CLI** URL。

<!-- 本文件基于 Anthropic Skills 进行简体中文本地化。 -->
