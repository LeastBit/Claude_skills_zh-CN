<a id="admin-api-organization-management"></a>

# Admin API（组织管理）

当用户希望通过编程方式管理其 Anthropic 组织时，请阅读本文件：成员与角色、邀请、工作区与工作区成员、API 密钥、限流报告、用量与成本报告、服务账号、工作负载身份联合（WIF），或客户管理的加密密钥（CMEK）。

Admin API 位于 `https://api.anthropic.com/v1/organizations/*` 之下。它管理组织本身——不发送消息。截至 **2026 年 8 月 26 日**，它在全部七个 SDK（Python、TypeScript、C#、Go、Java、PHP、Ruby）中通过 `client.beta.organization` 提供，在 `ant` CLI 中通过 `ant beta:organization` 提供。当前的 SDK 版本还提供了面向 Claude Enterprise 组织的端点：Claude Enterprise Analytics API（`.analytics`）、RBAC 组与角色（`.rbac_groups`、`.rbac_roles`）以及支出限额（`.spend_limits`）。Claude Enterprise 组织使用由主所有者在 claude.ai 中创建、带匹配作用域的范围化密钥来调用它们（自定义角色读取使用 `read:members`），而不是 `sk-ant-admin` 密钥。一项早期访问预览允许部分 Console 组织在调用这些端点时改用其管理员凭证，以设置、读取、列出和删除其组织与工作区的支出限额。Usage and Cost Analytics API（`.analytics.usage`、`.analytics.cost`）虽与 Claude Enterprise Analytics API 相互独立，但共用 `.analytics` 访问器，它同样服务于 Console 组织和 Claude Enterprise 组织：请参阅下文的用量与成本分析。Admin API 较旧的用量与成本报告（`GET /v1/organizations/usage_report/messages`、`GET /v1/organizations/cost_report`）属于旧版但仍受支持，且**不在** SDK 中——这些需用原始 HTTP 调用。

<a id="authentication"></a>

## 身份验证

两种凭证，默认 SDK 客户端和 CLI 都会自动读取：

| 凭证 | 环境变量 | HTTP 头 | 覆盖范围 |
| --- | --- | --- | --- |
| Admin API 密钥（`sk-ant-admin...`），或关联到用户或服务账号的组织级 API 密钥 | `ANTHROPIC_API_KEY` | `x-api-key` 或 `authorization: Bearer` | 大多数端点 |
| `org:admin` OAuth 令牌 | `ANTHROPIC_AUTH_TOKEN` | `authorization: Bearer` | 所有内容，包括仅支持 OAuth 的端点 |

- **API 密钥请求头：** API 接受在任一请求头中传入 API 密钥；发送 API 版本 `2026-10-21` 的 SDK 和 CLI 版本会以 `authorization: Bearer` 发送。
- **仅支持 OAuth 的端点：** 服务账号、联合身份颁发者和联合规则会拒绝 API 密钥——它们需要 `org:admin` OAuth 令牌。
- **优先级陷阱：** 当两个环境变量都设置时，部分客户端会优先使用 API 密钥。使用 bearer 令牌时，请在该 shell 中不要设置 `ANTHROPIC_API_KEY`。
- Admin API 密钥由组织管理员在 Claude Console 中创建。
- 工作区级 API 密钥无法用于这些端点（`GET /v1/organizations/me` 除外），管理员凭证也无法用于 Messages API。
- `org:admin` 令牌可授予对整个组织的访问权限，不受任何工作区绑定的限制。

**交互式 OAuth 令牌**——使用 `ant` CLI 在专用配置文件下登录（可避免日常命令以提权后的权限运行），然后导出令牌。令牌有效期很短；遇到 401 时，请重新运行导出。配置文件与作用域机制（为什么 `org:admin` 需要显式的 `--scope`、切换配置文件）：`shared/anthropic-cli.md`。

```bash
ant auth login --profile admin --scope "org:admin"
export ANTHROPIC_AUTH_TOKEN=$(ant auth print-credentials --profile admin --access-token)
# 完成后：unset ANTHROPIC_AUTH_TOKEN && ant profile activate default
```

**自动化工作负载（CI）**——不要交互式登录。用 `oauth_scope: org:admin` 创建一条联合规则，指向 `organization_role` 为 `admin` 的服务账号（这一条规则必须由人工在 Claude Console 中创建），然后通过联合环境变量让客户端指向它，并在构造时不传任何参数——SDK/CLI 会自动执行令牌交换，并在到期前刷新：

```bash
export ANTHROPIC_FEDERATION_RULE_ID=fdrl_...       # org:admin 规则
export ANTHROPIC_ORGANIZATION_ID=<org-uuid>
export ANTHROPIC_SERVICE_ACCOUNT_ID=svac_...       # 可选：该规则的目标服务账号
export ANTHROPIC_IDENTITY_TOKEN_FILE=/path/to/jwt  # 或 ANTHROPIC_IDENTITY_TOKEN
```

**curl** 也需要在每个请求上带有 `anthropic-version` 请求头（例如 `2026-10-21`）。

<a id="fields-removed-in-api-version-2026-10-21"></a>

## 在 API 版本 `2026-10-21` 中移除的字段

SDK 和 CLI 在 `shared/api-version-migration.md` -> 默认发送的版本即为 API 版本 `2026-10-21`。在该版本上，下面的响应不再包含旧字段，也不会有任何错误提示说明这一点。请改为读取新字段。

| 端点 | 旧字段 | 新字段 |
| --- | --- | --- |
| RBAC 组：创建、列出、检索、更新 | `roles` | `role_ids` |
| RBAC 组成员：列出、添加、移除 | `group_id` | `rbac_group_id` |
| RBAC 角色：列出、检索 | `name` | `display_name` |
| 组织与工作区限流：列出，以及设置某个工作区的限流 | `group_type` | `group.type` |
| API 密钥：列出、检索、更新 | `workspace_id` | `scope`（取值不同，见下文） |
| Claude Enterprise Analytics 按用户的使用量与成本报告 | `actor.email` | `actor.email_address` |
| Claude Enterprise Analytics 活动摘要 | `summaries` | `data` |

在 `2023-06-01` 上，无论是 Default Workspace 中的密钥还是覆盖所有工作区的密钥，API 密钥的 `workspace_id` 都是 `null`。在 `2026-10-21` 上，`scope.workspace_id` 是该密钥所在工作区的真实 ID（包括 Default Workspace），而覆盖所有工作区的密钥具有 `scope: {"type": "organization"}`，没有 `workspace_id`。`group_type` 查询参数和 API 密钥列表的 `workspace_id` 过滤器保持不变。要迁移现有代码，请按照 `shared/api-version-migration.md` 中的变更 4 操作。

<a id="endpoint-coverage"></a>

## 端点覆盖范围

SDK 访问器以 Python 写法展示；命名约定见下文的按语言对照表。

| 资源 | REST 路径 | SDK 访问器（`client.beta.organization` +） | CLI（`ant beta:organization` +） |
| --- | --- | --- | --- |
| 组织信息 | `GET /v1/organizations/me` | `.retrieve()` | `retrieve` |
| 成员 | `/v1/organizations/users` | `.users` - `list`、`update`、`remove` | `:users list\|update\|remove` |
| 邀请 | `/v1/organizations/invites` | `.invites` - `create`、`list`、`delete` | `:invites create\|list\|delete` |
| 工作区 | `/v1/organizations/workspaces` | `.workspaces` - `create`、`retrieve`、`list`、`update`、`archive` | `:workspaces create\|list\|update\|archive` |
| 工作区成员 | `/v1/organizations/workspaces/{id}/members` | `.workspaces.members` - `add`、`list`、`update`、`remove` | `:workspaces:members add\|list\|update\|remove` |
| API 密钥 | `/v1/organizations/api_keys` | `.api_keys` - `list`、`update` | `:api-keys list\|update` |
| 组织限流 | `GET /v1/organizations/rate_limits` | `.rate_limits.list(model=..., group_type=...)` | `:rate-limits list` |
| 工作区限流 | `GET /v1/organizations/workspaces/{id}/rate_limits` | `.workspaces.rate_limits.list(workspace_id)` | `:workspaces:rate-limits list` |
| 服务账号（*） | `/v1/organizations/service_accounts` | `.service_accounts` - `create`、`list`、`archive` | `:service-accounts create\|list\|archive` |
| 联合身份颁发者（*） | `/v1/organizations/federation_issuers` | `.federation.issuers` - `create`、`list`、`archive` | `:federation:issuers create\|list\|archive` |
| 联合规则（*） | `/v1/organizations/federation_rules` | `.federation.rules` - `create`、`list`、`archive` | `:federation:rules create\|list\|archive` |
| CMEK 外部密钥 | `/v1/organizations/external_keys` | `.external_keys` - `create`、`validate` | - |
| 用量与成本分析（beta） | `/v1/organizations/analytics/usage`、`/v1/organizations/analytics/cost` | `.analytics.usage` - `list`；`.analytics.cost` - `list` | `:analytics:usage list`、`:analytics:cost list` |

（*）仅支持 OAuth：需要 `org:admin` bearer 令牌，而非 API 密钥。

将 CMEK 外部密钥附加到工作区属于工作区更新：`client.beta.organization.workspaces.update("<workspace-id>", external_key_id="ekey_...")`。

<a id="per-language-naming--pagination"></a>

## 按语言的命名与分页

| 语言 | 访问器风格（以列出成员为例） | 列表行为 |
| --- | --- | --- |
| Python | `client.beta.organization.users.list(limit=10)` | 迭代器会自动获取更多页；`limit` 表示每页大小，而非总数 |
| TypeScript | `client.beta.organization.users.list({ limit: 10 })` - 驼峰式子资源：`apiKeys`、`rateLimits`、`serviceAccounts`、`externalKeys` | `for await` 自动分页 |
| C# | `client.Beta.Organization.Users.List(new() { Limit = 10 })` | `await foreach (var u in page.Paginate())` 自动分页 |
| Go | `client.Beta.Organization.Users.ListAutoPaging(ctx, params)`；组织信息为 `Organization.Get(ctx)` | `.Next()` / `.Current()` 自动分页 |
| Java | `client.beta().organization().users().list(params)`，使用 builder 参数（`UserListParams.builder().limit(10).build()`） | `.autoPager()` 自动分页 |
| PHP | `$client->beta->organization->users->list(limit: 10)` | 原始单页数据调用——需遍历 `->getItems()`；SDK 的自动分页辅助函数尚未接入这些端点 |
| Ruby | `client.beta.organization.users.list(limit: 10)` | 原始单页数据调用——需遍历 `.data`；SDK 的自动分页辅助函数尚未接入这些端点 |
| CLI | `ant beta:organization:users list --limit 10` | 在成员、邀请、工作区、工作区成员和 API 密钥列表中，`--limit` 限制结果数量（不同于大多数 `ant` 列表命令：在那些命令中，`--limit` 设置页大小，`--max-items` 限制上限——见 `shared/anthropic-cli.md`） |
| curl | `GET /v1/organizations/users?limit=10` | 每个请求返回一页；按 Admin API 参考文档进行游标分页 |

限流列表（`rate_limits`、`workspaces.rate_limits`）自发布起也支持分页——请像其他列表端点一样对其进行分页，而不要假设只返回单个响应。

Go 参数类型遵循 `anthropic.BetaOrganizationUserListParams` 模式（`Limit` 用 `anthropic.Int(10)`）；Java 参数使用 `com.anthropic.models.beta.organization.*` 中的 builder（例如 `UserListParams.builder().limit(10).build()`）。Go 和 Java 的分页循环如下：

```go
users := client.Beta.Organization.Users.ListAutoPaging(ctx, anthropic.BetaOrganizationUserListParams{Limit: anthropic.Int(10)})
for users.Next() {
	user := users.Current() // ...
}
if err := users.Err(); err != nil { /* handle */ }
```

```java
for (var user : client.beta().organization().users().list(params).autoPager()) { /* ... */ }
```

<a id="examples"></a>

## 示例

常见操作（使用 Python 写法；参照上表映射到其他语言——每种操作在各语言中的形式都相同）：

```python
# 组织信息
org = client.beta.organization.retrieve()

# 列出成员（迭代器会自动获取更多页；limit = 页大小）
for user in client.beta.organization.users.list(limit=10):
    print(f"{user.id}: {user.email} ({user.role})")

# 更改成员角色 / 移除成员
client.beta.organization.users.update("user_...", role="developer")
client.beta.organization.users.remove("user_...")

# 邀请成员
client.beta.organization.invites.create(email="user@example.com", role="developer")

# 创建工作区并向其中添加成员
ws = client.beta.organization.workspaces.create(name="Production")
client.beta.organization.workspaces.members.add(
    ws.id, user_id="user_...", workspace_role="workspace_developer"
)

# 停用 / 重命名 API 密钥
client.beta.organization.api_keys.update("apikey_...", status="inactive", name="New Key Name")

# 限流报告（可选筛选条件：model=...，group_type=...）
client.beta.organization.rate_limits.list(model="claude-opus-5-5")
client.beta.organization.workspaces.rate_limits.list("wrkspc_...")

# 服务账号 + WIF（需要 org:admin OAuth token）
sa = client.beta.organization.service_accounts.create(name="inference-worker", organization_role="developer")
issuer = client.beta.organization.federation.issuers.create(
    name="github-actions",
    issuer_url="https://token.actions.githubusercontent.com",
    jwks={"type": "discovery"},
)
client.beta.organization.federation.rules.create(
    name="gha-deploy",
    issuer_id=issuer.id,
    match={"subject_prefix": "repo:my-org/my-repo:ref:refs/heads/main",
           "claims": {"repository_owner": "my-org"}},
    target={"type": "service_account", "service_account_id": sa.id},
    workspace_id="wrkspc_...",
    oauth_scope="workspace:developer",
    token_lifetime_seconds=600,
)

# CMEK：注册、验证，然后将外部密钥附加到工作区
# （在 Claude Platform on AWS 上，客户端不同且没有验证步骤：见平台限制）
key = client.beta.organization.external_keys.create(
    display_name="prod-key", geo="us",
    provider_config={"type": "aws", "kms_arn": "arn:aws:kms:..."},
)
client.beta.organization.external_keys.validate(key.id)
client.beta.organization.workspaces.update("wrkspc_...", external_key_id=key.id)
```

<a id="usage-and-cost-analytics-beta"></a>

## 用量与成本分析（beta）

`GET /v1/organizations/analytics/usage`（token 和请求数）和 `GET /v1/organizations/analytics/cost`（美元）按 `model`、`workspace_id`、`api_key_id`、`service_tier`、`product` 和 `actor` 等维度报告组织的历史记录。curl 需要在每个请求上携带 `anthropic-beta: analytics-usage-cost-2026-08-24`，并在参数名中使用 `[]` 时携带 `--globoff`；SDK 和 `ant` 会为你发送该请求头并获取后续页：PHP 通过 `pagingEachItem()`，Ruby 通过 `auto_paging_each`，尽管按语言表格为这两种语言给出的是单页调用。完整参数以及旧版报告的迁移表：见下方 Live Docs 中的用量与成本分析页面。首次查询前：

- **范围：** `starting_at` 为必填项，须不早于 2026-01-01 且在最近 365 天内；单个请求最多覆盖 31 天（使用 `1m` 桶时为 24 小时），因此更长的时间范围需要拆分。两端都向下取整到 UTC 桶边界；如果未设置桶宽度，则取整到小时。因此，若要比较两次读取，请将两端设在两次读取都不会移动的边界上，例如某次读取使用 `1d` 桶时使用 UTC 午夜。
- **按行而非按桶：** `time_bucket_width`（`1m`、`1h`、`1d`）没有默认值，设置它需要 `ending_at`；不设置时，`group_by[]` 值的每种组合都是一行，覆盖整个范围。行按 `order_by` 排序，从大到小；设置桶宽度时，`order_by=time` 给出时间序列，最新的桶在前（`order=asc` 为最旧的桶在前），空桶没有对应的行。
- **分页：** `limit` 按行计数（默认 20，最大 1,000）；按 `cost_type` 或 `token_type` 拆分 `/cost` 所增加的额外行不计入其中。使用 curl 时，在 `has_more` 为 true 期间，用相同参数和 `page=<next_page>` 重复请求。无论是 curl 还是 SDK 迭代器返回 HTTP 410，都表示数据刷新时游标已过期：请从第一页重新开始。
- **分组：** 最多五个 `group_by[]` 维度；未用于分组的维度为 `null`。`/cost` 还可以按 `cost_type` 和 `token_type` 拆分（不计入这五个维度）；旧版成本报告的 `description` 分组已移除。所有筛选条件在两个端点上均有效。
- **结果为空并不总是表示零支出：** 当范围内任何部分都还没有数据落地时，`data` 为空，并带有 `data_refreshed_at: null`。未知 ID 或拼写错误的 `models[]` 值不会匹配任何内容，也不会返回错误；在 Claude Enterprise 上对 `api_key_id`、`workspace_id` 或 `service_tier` 的筛选也是如此。
- **新鲜度：** 数据通常在 4 小时内落地，最长可能需要 24 小时。每个响应的 `data_refreshed_at` 标记完整数据的截止位置；要获得稳定结果，请将 `ending_at` 设为已见过的值或更早的值。已结束的月份仍可能被修订；计费金额请以发票为准。
- **成本字段：** `amount` 是折扣后、抵扣前的成本，`list_amount` 是标价，二者都是以美分为单位的十进制字符串。Priority Tier 承诺下的请求会出现在 `/usage`（`service_tier: "priority"`）上，但在 `/cost` 上增加的 token 成本为零；承诺费用不在此数据中。
- **凭证：** Console 组织使用 Admin API 密钥或 `org:admin` OAuth token；Claude Enterprise 组织使用 `read:analytics` 密钥。在 Claude Platform on AWS 上，IAM 操作 `ListAccountUsage` 和 `ListAccountCost` 授权这些调用，且每个请求仅覆盖其端点所在区域的工作区。在 Claude Models on Google Cloud（Anthropic managed）上，使用组织级 base URL，并具备 `usageAnalytics.list`（`/usage`）和 `costAnalytics.list`（`/cost`）权限。
- **旧版 Admin API 报告：** `GET /v1/organizations/usage_report/messages` 和 `GET /v1/organizations/cost_report` 没有日期下限：对于 2026-01-01 之前的日期或超过 365 天回溯的日期，请使用它们。Console 组织两者都有，Claude Models on Google Cloud（Anthropic managed）只有用量报告，而 Claude Platform on AWS 两者都没有。它们的 `limit` 按桶计数（默认 7、24 或 60；对于 `1d`、`1h` 或 `1m`，最多分别为 31、168 或 1,440），因此请在 `has_more` 为 true 期间遵循 `next_page`。分页可以更快，但重复轮询应保持约每分钟一次。要获取当天的 token，请使用 `usage_report/messages` 配合 `bucket_width=1h` 或 `1m`：它约滞后 30 分钟，且桶只有在结束后才会出现（使用 `1d` 时，它会停在最后一个 UTC 午夜）。`cost_report` 按天统计，停在最后一个 UTC 午夜，且与 `usage_report/messages` 不同，不包含 Priority Tier 成本。因此，当天的美元金额只能来自 `/analytics/cost`，直至其 `data_refreshed_at`。
- **旧版 Claude Enterprise 报告：** `/v1/organizations/analytics/` 下的 `usage_report`、`cost_report`、`user_usage_report` 和 `user_cost_report` 也属于旧版。它们与新端点一样，具有相同的最早日期、365 天回溯期和 4 至 24 小时的数据延迟，因此无助于当天或 2026 年之前的读取。

<a id="organization-roles"></a>

## 组织角色

| 角色 | 权限 |
| --- | --- |
| `user` | Playground |
| `claude_code_user` | Playground + Claude Code |
| `developer` | Playground + 管理 API 密钥 |
| `billing` | Playground + 管理账单 |
| `admin` | 以上全部 + 管理用户 |

这些角色适用于 Claude Console 组织。Claude Enterprise 组织有一套不同的角色，API 在那里只能分配 `user` 和 `managed`。工作区角色为 `workspace_user`、`workspace_developer`、`workspace_admin` 和 `workspace_billing`。

<a id="platform-restrictions"></a>

## 平台限制

- **AWS 上的 Claude Platform：**只有工作区、CMEK 外部密钥、遥测目标以及用量与成本分析端点可用。请求经由 Amazon 的网关，并使用用户的 AWS 凭证签名（`shared/claude-platform-on-aws.md`；对于目标，使用 `shared/opentelemetry.md`）；Admin API 密钥和 OAuth 令牌在那里不可用。没有外部密钥验证端点：密钥在附加到工作区时才会被验证。密钥也可以在 Claude Console 中注册并附加。成员、工作区成员、邀请、API 密钥、限流报告以及旧版用量与成本报告不可用。
- **Google Cloud 上的 Claude Models（Anthropic 托管）：**这些端点大多不提供，Admin API 密钥在那里也不可用。用量与成本分析端点以及旧版用量报告（`GET /v1/organizations/usage_report/messages`）通过组织级 base URL（本平台的文档页面见 `shared/live-sources.md`）访问，需使用 Google Cloud 凭证和 `roles/claude.admin`，后者是唯一授予这些权限的预定义角色。没有旧版成本报告。在 Claude Console 中注册、验证并附加 CMEK 密钥，工作区也在那里管理。
- **Claude Enterprise（claude.ai 组织）：**成员与邀请、用量与成本分析，以及仅限 Enterprise 的端点（组与组成员，读写；自定义角色读取；支出限额；Claude Enterprise Analytics API），全部使用本文件顶部所述的作用域 claude.ai 密钥调用。当前 SDK 版本将它们放在 `client.beta.organization` 下。

<a id="live-docs"></a>

## 在线文档

| 主题 | URL |
| --- | --- |
| Admin API 指南 | `https://platform.claude.com/docs/en/manage-claude/admin-api.md` |
| Admin API 参考 | `https://platform.claude.com/docs/en/api/admin.md` |
| 工作区 | `https://platform.claude.com/docs/en/manage-claude/workspaces.md` |
| Rate limits API | `https://platform.claude.com/docs/en/manage-claude/rate-limits-api.md` |
| WIF 管理 | `https://platform.claude.com/docs/en/manage-claude/wif-admin-api.md` |
| 用量与成本分析 | `https://platform.claude.com/docs/en/manage-claude/usage-cost-analytics-api.md` |
| 旧版用量与成本报告（仅 curl） | `https://platform.claude.com/docs/en/manage-claude/usage-cost-api.md` |

<!-- 本文件基于 Anthropic Skills 进行简体中文本地化。 -->
