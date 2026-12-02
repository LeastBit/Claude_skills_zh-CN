# Node.js／TypeScript MCP 服务器实现指南（SDK v2）

本指南面向 MCP TypeScript SDK 当前稳定版 `@modelcontextprotocol/server`。项目已使用 `@modelcontextprotocol/sdk` 时参阅 [v1 指南](./node_mcp_server.md)，或按[迁移说明](#migrating-a-v1-server)升级。示例改编自 [MCP TypeScript SDK examples](https://github.com/modelcontextprotocol/typescript-sdk/tree/main/examples)。[v2 文档索引](https://ts.sdk.modelcontextprotocol.io/v2/llms.txt)中的文档也提供 `.md` 版本。

## 快速查阅

### 安装

```bash
npm install @modelcontextprotocol/server zod
npm install @modelcontextprotocol/express @modelcontextprotocol/node express   # 仅 Streamable HTTP 需要
npm install -D @modelcontextprotocol/client typescript tsx @types/node @types/express
```

### 最小服务器

```typescript
import { McpServer } from "@modelcontextprotocol/server";
import { serveStdio } from "@modelcontextprotocol/server/stdio";
import * as z from "zod/v4";

function createServer(): McpServer {
  const server = new McpServer({ name: "example-mcp-server", version: "1.0.0" });

  server.registerTool(
    "example_greet",
    {
      title: "Greet",
      description: "Greet someone by name",
      inputSchema: z.object({ name: z.string().describe("Who to greet") }),
      annotations: { readOnlyHint: true }
    },
    async ({ name }) => ({ content: [{ type: "text", text: `Hello, ${name}!` }] })
  );

  return server;
}

serveStdio(createServer);
console.error("example-mcp-server 正在通过 stdio 提供服务"); // 输出到 stderr，stdout 留给协议数据
```

### v1 到 v2 的对应关系

| v1（`@modelcontextprotocol/sdk`） | v2 |
|---|---|
| `import ... from "@modelcontextprotocol/sdk/server/mcp.js"` | `import ... from "@modelcontextprotocol/server"` |
| `import ... from "@modelcontextprotocol/sdk/server/stdio.js"` | `import ... from "@modelcontextprotocol/server/stdio"` |
| `zod ^3`、`import { z } from "zod"` | `zod ^4.2.0`、`import * as z from "zod/v4"` |
| `inputSchema: { q: z.string() }`（raw shape） | `inputSchema: z.object({ q: z.string() })` |
| `server.tool(...)`、`server.resource(...)`、`server.prompt(...)` | 改用 `registerTool`、`registerResource`、`registerPrompt` |
| `new StdioServerTransport()` 与 `server.connect(transport)` | `serveStdio(createServer)`，也可继续用 v2 的 `StdioServerTransport` |
| 每个请求用 `StreamableHTTPServerTransport` 与 `express.json()` | `createMcpHandler(createServer)`、`createMcpExpressApp()` 和 `toNodeHandler()` |
| 处理器使用 `extra.signal`、`extra.authInfo` | 改为 `ctx.mcpReq.signal`、`ctx.http?.authInfo` |
| `McpError`、`ErrorCode` | `ProtocolError`、`ProtocolErrorCode` |
| Node.js 18+ | Node.js 20+ |

v2 使用独立的服务器工厂和传输入口。避免混入 v1 的导入路径、raw shape Schema、Zod 3、手工连接的 `StreamableHTTPServerTransport`，也不要把一个模块级 `McpServer` 共享给多个 HTTP 请求。

## 搭建项目

```
{service}-mcp-server/
├── package.json
├── tsconfig.json
├── README.md
├── src/
│   ├── index.ts          # createServer() 工厂及传输方式选择
│   ├── api.ts            # 上游 API client 和错误信息
│   ├── tools/            # 每个业务域一个 registerXxxTools(server) 函数
│   └── constants.ts      # API_BASE_URL, CHARACTER_LIMIT
├── scripts/
│   └── smoke.ts          # 自检客户端，参见「验证服务器」
└── dist/                 # 构建产物，入口为 dist/index.js
```

用小写和连字符为包和服务器命名，格式为 `{service}-mcp-server`，例如 `github-mcp-server`、`jira-mcp-server`。

### package.json

```json
{
  "name": "{service}-mcp-server",
  "version": "1.0.0",
  "description": "MCP server for the {Service} API",
  "type": "module",
  "bin": { "{service}-mcp-server": "dist/index.js" },
  "files": ["dist"],
  "scripts": {
    "build": "tsc",
    "start": "node dist/index.js",
    "dev": "tsx watch src/index.ts",
    "smoke": "tsx scripts/smoke.ts"
  },
  "engines": { "node": ">=20.3" },
  "dependencies": {
    "@modelcontextprotocol/express": "^2.0.2",
    "@modelcontextprotocol/node": "^2.1.1",
    "@modelcontextprotocol/server": "^2.3.1",
    "express": "^5.1.0",
    "zod": "^4.2.0"
  },
  "devDependencies": {
    "@modelcontextprotocol/client": "^2.3.1",
    "@types/express": "^5.0.0",
    "@types/node": "^24.0.0",
    "tsx": "^4.19.2",
    "typescript": "^5.9.3"
  }
}
```

- `bin` 配合 `src/index.ts` 第一行的 `#!/usr/bin/env node`，使宿主能用 `npx -y {service}-mcp-server` 启动。
- 只有 stdio 时，可去掉 `express`、`@types/express` 与两个适配器包。
- `zod` 使用 `^4.2.0` 或以上。v2 不支持 Zod 3，4.0–4.1 的 Schema 在 `registerTool` 中也过不了类型检查。用 `tsx` 跳过类型检查时，SDK 会记下回退提示，4.1.13 之前还会丢掉 Schema 对外展示的 `.describe()` 文本。

### tsconfig.json

```json
{
  "compilerOptions": {
    "target": "ES2022",
    "module": "Node16",
    "moduleResolution": "Node16",
    "lib": ["ES2022"],
    "outDir": "./dist",
    "rootDir": "./src",
    "strict": true,
    "esModuleInterop": true,
    "skipLibCheck": true,
    "forceConsistentCasingInFileNames": true,
    "declaration": true,
    "sourceMap": true
  },
  "include": ["src/**/*"]
}
```

## 服务器工厂

编写 `createServer()`，每次创建新的 `McpServer`，在函数内注册所有工具、资源和提示模板。传输入口负责调用工厂。

- `serveStdio(createServer)` 对一条 stdio 连接调用一次。
- `createMcpHandler(createServer)` 每个 HTTP 请求调用一次。服务器不需跨请求保留状态，可直接水平扩容。
- 复用单例可能通过串行测试，但并发请求会失败，报出 `-32603`（Internal server error）。根因只传给处理器的 `onerror`。
- API client、连接池、缓存和配置在模块范围初始化一次，由工厂闭包引用，保持每次创建的开销较低。
- HTTP 工厂可用 `createMcpHandler(({ authInfo }) => ...)` 取得请求的鉴权信息。[完整示例](#complete-example)根据环境变量 `TRANSPORT` 选择入口。

## 请求上游 API

把 client 放在模块范围，通过所有工具共用的 `apiRequest` 发送请求。Node 20+ 内置 `fetch`。

```typescript
const response = await fetch(url, {
  headers: { Authorization: `Bearer ${API_KEY}`, Accept: "application/json" },
  // 客户端取消调用或超时 30 秒时终止请求
  signal: AbortSignal.any([signal, AbortSignal.timeout(30_000)])
});
if (!response.ok) throw new ApiError(response.status);
```

在此统一附加 API key、`User-Agent` 和版本 header。把工具的 `ctx.mcpReq.signal` 传进去，取消工具调用时也取消上游请求。按 HTTP 状态和超时返回明确的恢复措施，例如触发限流后等待一分钟再试。`ApiError` 保留状态码，方便区分 404、401 和 429。工具处理器抛出的错误会被 SDK 转为 `isError: true` 结果，错误的 `message` 会成为结果文本。

## 设计工具

### 名称和描述

使用带服务前缀的 snake_case 动词短语，例如 `slack_send_message`。模型依据 `description` 选择工具，说明用途、返回内容、何时换同类工具，并给一两个例子。JSDoc 不会自动作为描述提取。为工具设置显示名 `title`、`description`、`annotations`，有输入时加 `inputSchema`。

| Annotation | 置为 `true` 的条件 |
|---|---|
| `readOnlyHint` | 操作不会修改数据 |
| `destructiveHint` | 可能删除或覆盖数据 |
| `idempotentHint` | 用相同参数重复调用无额外影响 |
| `openWorldHint` | 与外部系统交互，如大多数 API 工具 |

Annotations 可供客户端判断是否自动批准只读工具或确认破坏性操作，对 SDK 的执行逻辑无影响。

### 输入 Schema

用 `z.object({...})` 定义，拒绝未知字段时改用 `z.strictObject({...})`。SDK 从中生成客户端可见的 JSON Schema，并在执行处理器前校验参数和推导参数类型。

```typescript
const SearchInput = z.strictObject({
  query: z.string().min(2).max(200).describe("Text to match against user names and emails"),
  limit: z.number().int().min(1).max(100).default(20).describe("Maximum number of users to return"),
  offset: z.number().int().min(0).default(0).describe("Number of matches to skip, for pagination"),
  response_format: z.enum(ResponseFormat).default(ResponseFormat.MARKDOWN)
    .describe("'markdown' for readable text, 'json' for structured data")
});
```

`.describe()` 成为 JSON Schema 的参数 `description`。`.default()` 允许调用时省略该字段，但处理器总会收到值。参数校验失败返回 `isError: true`，且处理器不会执行。Zod 4 改用 `z.strictObject({...})`、`z.enum(MyTsEnum)` 和 `z.email()`／`z.url()`／`z.uuid()`。

### Markdown、JSON 与 structuredContent

调用方通过 `response_format` 选择输出。默认 Markdown 用简洁标题、列表、可读日期和附带 ID 的显示名。JSON 使用稳定字段名，提供完整数据。

- JSON 模式同时返回 `structuredContent` 和同一数据的 `JSON.stringify` 文本。
- Markdown 模式只返回 Markdown 文本。
- 对始终输出 JSON 的工具才声明 `outputSchema`，每次成功必须提供匹配的 `structuredContent`。Schema 不接受额外字段，可用 `UserSchema.parse(raw)` 校验并构造数据。

### 分页

列表和搜索工具接受 `limit`、`offset` 并返回下一页起点。

```typescript
const nextOffset = offset + users.length;
const hasMore = data.total > nextOffset;
const page = {
  total: data.total,
  count: users.length,
  offset,
  users,
  has_more: hasMore,
  ...(hasMore ? { next_offset: nextOffset } : {})
};
```

Markdown 结尾给出下一次调用的参数，例如用 `offset=20` 获取后续结果。

### 字符数上限

将 `CHARACTER_LIMIT` 设为适当的值，例如 25,000。超长时减少返回条数，让 `next_offset` 指向首条未返回的数据。按工具实际输出计数，包括缩进和分页字段。JSON 文本与 `structuredContent` 应保持对应。

```typescript
let users = data.users;
let result = render(users);
while (users.length > 1 && result.text.length > CHARACTER_LIMIT) {
  users = users.slice(0, Math.ceil(users.length / 2));
  result = render(users);
}
```

`render(users)` 按请求格式构造分页数据和文本，见[完整示例](#complete-example)。

### 错误

工具错误用 `isError: true` 返回，或抛异常由 SDK 转换，文本应提供恢复办法。JSON-RPC 协议错误由客户端处理，模型不可见。resource 和 prompt 回调没有 `isError` 通道，使用 `ProtocolError`。

<a id="complete-example"></a>

## 完整示例

一个文件包含两个工具和两种传输。搜索工具展示分页、字数限制及两种输出格式，单项查询展示 `outputSchema`。

```typescript
#!/usr/bin/env node
/**
 * MCP server for the Example API.
 * Serves stdio by default, Streamable HTTP when TRANSPORT=http.
 */
import { createMcpExpressApp } from "@modelcontextprotocol/express";
import { toNodeHandler } from "@modelcontextprotocol/node";
import { createMcpHandler, McpServer } from "@modelcontextprotocol/server";
import { serveStdio } from "@modelcontextprotocol/server/stdio";
import * as z from "zod/v4";

const API_BASE_URL = "https://api.example.com/v1";
const API_KEY = process.env.EXAMPLE_API_KEY;
const CHARACTER_LIMIT = 25_000;

if (!API_KEY) {
  console.error("EXAMPLE_API_KEY environment variable is required");
  process.exit(1);
}

// ---- 上游 API client 位于模块范围，由所有服务器实例共享 ----

async function apiRequest<T>(
  path: string,
  params: Record<string, string | number>,
  signal: AbortSignal
): Promise<T> {
  const url = new URL(`${API_BASE_URL}/${path}`);
  for (const [key, value] of Object.entries(params)) url.searchParams.set(key, String(value));

  let response: Response;
  try {
    response = await fetch(url, {
      headers: { Authorization: `Bearer ${API_KEY}`, Accept: "application/json" },
      // 客户端取消调用或超时 30 秒时终止请求
      signal: AbortSignal.any([signal, AbortSignal.timeout(30_000)])
    });
  } catch (error) {
    if (error instanceof DOMException && error.name === "TimeoutError") {
      throw new Error("The Example API did not respond within 30 seconds. Try again, or narrow the query.");
    }
    throw error;
  }
  if (!response.ok) throw new ApiError(response.status);
  return (await response.json()) as T;
}

// 抛出的错误会作为工具结果文本交给模型，需说明如何恢复
function httpErrorMessage(status: number): string {
  switch (status) {
    case 401:
      return "The Example API rejected the API key. Check that EXAMPLE_API_KEY is valid.";
    case 403:
      return "Permission denied: this API key cannot access that resource.";
    case 404:
      return "Not found. Check the ID; example_search_users returns valid user IDs.";
    case 429:
      return "Rate limit exceeded. Wait a minute before making more requests.";
    default:
      return `The Example API returned HTTP ${status}.`;
  }
}

// 保留 HTTP 状态码，便于调用方区分 404 和其他错误
class ApiError extends Error {
  constructor(readonly status: number) {
    super(httpErrorMessage(status));
  }
}

// ---- Schema 和结果格式 ----

enum ResponseFormat {
  MARKDOWN = "markdown",
  JSON = "json"
}

const UserSchema = z.object({
  id: z.string(),
  name: z.string(),
  email: z.string(),
  team: z.string().optional(),
  active: z.boolean()
});

type User = z.infer<typeof UserSchema>;

const UserPageSchema = z.object({
  users: z.array(UserSchema),
  total: z.number()
});

function formatUser(user: User): string {
  const lines = [`## ${user.name} (${user.id})`, `- Email: ${user.email}`];
  if (user.team) lines.push(`- Team: ${user.team}`);
  if (!user.active) lines.push("- Inactive");
  return lines.join("\n");
}

// ---- serveStdio 按连接调用工厂，createMcpHandler 按 HTTP 请求调用 ----

function createServer(): McpServer {
  const server = new McpServer({ name: "example-mcp-server", version: "1.0.0" });

  server.registerTool(
    "example_search_users",
    {
      title: "Search Users",
      description: `Search Example users by name or email.

Returns one page of matches. When more matches exist, the result says so and gives next_offset; call again with that offset for the next page.

Examples:
  - "Find people on the marketing team" -> query="marketing"
  - "Look up john@acme.com" -> query="john@acme.com"
Use example_get_user instead when you already have a user ID.`,
      inputSchema: z.strictObject({
        query: z.string().min(2).max(200).describe("Text to match against user names and emails"),
        limit: z.number().int().min(1).max(100).default(20).describe("Maximum number of users to return"),
        offset: z.number().int().min(0).default(0).describe("Number of matches to skip, for pagination"),
        response_format: z.enum(ResponseFormat).default(ResponseFormat.MARKDOWN)
          .describe("'markdown' for readable text, 'json' for structured data")
      }),
      annotations: { readOnlyHint: true, destructiveHint: false, idempotentHint: true, openWorldHint: true }
    },
    async ({ query, limit, offset, response_format }, ctx) => {
      const raw = await apiRequest<unknown>("users/search", { q: query, limit, offset }, ctx.mcpReq.signal);
      const data = UserPageSchema.parse(raw); // 校验上游数据并丢弃 Schema 以外的字段

      // 构造当前用户分页，并按所选格式生成文本
      const render = (users: User[]) => {
        const nextOffset = offset + users.length;
        const hasMore = data.total > nextOffset;
        const page = {
          total: data.total,
          count: users.length,
          offset,
          users,
          has_more: hasMore,
          ...(hasMore ? { next_offset: nextOffset } : {})
        };
        if (response_format === ResponseFormat.JSON) return { page, text: JSON.stringify(page, null, 2) };
        const lines = [`# Users matching '${query}'`, `Showing ${users.length} of ${data.total}.`, ""];
        lines.push(users.map(formatUser).join("\n\n"));
        if (hasMore) lines.push("", `More results: call again with offset=${nextOffset}.`);
        return { page, text: lines.join("\n") };
      };

      // 超出 CHARACTER_LIMIT 时减少用户数，让 next_offset 指向首条未返回的数据
      let users = data.users;
      let result = render(users);
      while (users.length > 1 && result.text.length > CHARACTER_LIMIT) {
        users = users.slice(0, Math.ceil(users.length / 2));
        result = render(users);
      }

      if (response_format === ResponseFormat.JSON) {
        return { content: [{ type: "text", text: result.text }], structuredContent: result.page };
      }
      if (users.length === 0) {
        return { content: [{ type: "text", text: `No users match '${query}'. Try a shorter or different query.` }] };
      }
      return { content: [{ type: "text", text: result.text }] };
    }
  );

  server.registerTool(
    "example_get_user",
    {
      title: "Get User",
      description: "Get one Example user by ID. Use example_search_users to find IDs.",
      inputSchema: z.strictObject({
        user_id: z.string().min(1).describe("User ID, e.g. 'U123456789'")
      }),
      outputSchema: UserSchema,
      annotations: { readOnlyHint: true, destructiveHint: false, idempotentHint: true, openWorldHint: true }
    },
    async ({ user_id }, ctx) => {
      const raw = await apiRequest<unknown>(`users/${encodeURIComponent(user_id)}`, {}, ctx.mcpReq.signal);
      const user = UserSchema.parse(raw); // 校验上游数据并丢弃 Schema 以外的字段
      return {
        content: [{ type: "text", text: JSON.stringify(user, null, 2) }],
        structuredContent: user
      };
    }
  );

  return server;
}

// ---- 选择传输方式 ----

if (process.env.TRANSPORT === "http") {
  const handler = createMcpHandler(createServer);
  const app = createMcpExpressApp(); // 启用 express.json()，并在 localhost 检查 Host 和 Origin
  const nodeHandler = toNodeHandler(handler);
  app.all("/mcp", (req, res) => void nodeHandler(req, res, req.body));

  const port = Number(process.env.PORT ?? 3000);
  app.listen(port, "127.0.0.1", () => {
    console.error(`example-mcp-server listening on http://127.0.0.1:${port}/mcp`);
  });
} else {
  serveStdio(createServer);
  console.error("example-mcp-server 正在通过 stdio 提供服务");
}
```

## 提供服务

### stdio（本地）

用 `serveStdio(createServer)` 从 stdin 读取并向 stdout 写入 JSON-RPC。日志通过 `console.error` 写入 stderr。`console.log` 会污染协议流。

### Streamable HTTP（远程）

`createMcpHandler(createServer)` 返回 Web 标准处理器，`toNodeHandler` 将其适配为 Express 处理器。

```typescript
const handler = createMcpHandler(createServer);
const app = createMcpExpressApp();
const nodeHandler = toNodeHandler(handler);
app.all("/mcp", (req, res) => void nodeHandler(req, res, req.body));
app.listen(3000, "127.0.0.1");
```

同一工厂以无状态方式支持 2026-07-28 及 2025 年较早的协议版本。`createMcpExpressApp()` 安装 `express.json()`，绑定 localhost 时校验 `Host` 和 `Origin`，防止 DNS rebinding。绑定全部接口时显式列出允许的主机，如 `createMcpExpressApp({ host: "0.0.0.0", allowedHosts: ["mcp.example.com"] })`。Hono 和 Fastify 可用各自的 MCP 适配器。在 Cloudflare Workers、Deno 或 Bun 中用 `export default handler`，并按[说明](https://ts.sdk.modelcontextprotocol.io/v2/serving/web-standard.md)提前检查 Host／Origin。

### 鉴权

服务暴露到 localhost 以外时，在路由前用 `requireBearerAuth` 校验令牌。

```typescript
import { createMcpExpressApp, requireBearerAuth, type OAuthTokenVerifier } from "@modelcontextprotocol/express";
import { OAuthError, OAuthErrorCode, type AuthInfo } from "@modelcontextprotocol/server";

const serverUrl = new URL("https://mcp.example.com/mcp");

const verifier: OAuthTokenVerifier = {
  async verifyAccessToken(token): Promise<AuthInfo> {
    // 替换为对接你的授权服务器的 JWT 校验或 token introspection
    const claims = await verifyWithYourAuthServer(token);
    if (!claims) throw new OAuthError(OAuthErrorCode.InvalidToken, "Unknown or expired token");
    return {
      token,
      clientId: claims.clientId,
      scopes: claims.scopes,
      expiresAt: claims.exp, // 必填，缺少有效期的令牌会被拒绝
      resource: new URL(claims.aud) // 与下方的 expectedResource 核对
    };
  }
};

const app = createMcpExpressApp({ host: "0.0.0.0", allowedHosts: ["mcp.example.com"] });
const requireAuth = requireBearerAuth({ verifier, requiredScopes: ["mcp"], expectedResource: serverUrl });
app.all("/mcp", requireAuth, (req, res) => void nodeHandler(req, res, req.body));
```

`expectedResource` 限定令牌的目标服务。工厂用 `authInfo`、工具用 `ctx.http?.authInfo` 取得验证结果，stdio 中该值为 undefined。OAuth discovery 和逐工具 scope 见 [oauth](https://github.com/modelcontextprotocol/typescript-sdk/tree/main/examples/oauth)、[scoped-tools](https://github.com/modelcontextprotocol/typescript-sdk/tree/main/examples/scoped-tools)及[鉴权文档](https://ts.sdk.modelcontextprotocol.io/v2/serving/authorization.md)。

## Resources 和 Prompts

Resource 通过 URI 暴露只读上下文，由客户端读取。Prompt 是用户按名称调用的消息模板。供模型调用的操作通过 tool 提供，包括会产生副作用的操作。

```typescript
import { completable, ProtocolError, ProtocolErrorCode, ResourceNotFoundError, ResourceTemplate } from "@modelcontextprotocol/server";

// 固定 URI 的资源
server.registerResource(
  "example-teams",
  "example://teams",
  { title: "Teams", description: "Every team in the Example workspace", mimeType: "application/json" },
  async (uri, ctx) => {
    const teams = await apiRequest<unknown>("teams", {}, ctx.mcpReq.signal);
    return { contents: [{ uri: uri.href, mimeType: "application/json", text: JSON.stringify(teams) }] };
  }
);

// URI 模板匹配得到的变量作为第二个参数传入
server.registerResource(
  "example-user",
  new ResourceTemplate("example://users/{userId}", { list: undefined }),
  { title: "User profile", description: "One Example user by ID", mimeType: "application/json" },
  async (uri, { userId }, ctx) => {
    if (!/^U\d+$/.test(String(userId))) {
      throw new ProtocolError(ProtocolErrorCode.InvalidParams, `User IDs look like U123, got "${userId}"`);
    }
    const user = await apiRequest<unknown>(`users/${userId}`, {}, ctx.mcpReq.signal).catch((error: unknown) => {
      // 仅 404 表示资源不存在。401、429 和超时保留原错误
      if (error instanceof ApiError && error.status === 404) throw new ResourceNotFoundError(uri.href);
      throw error;
    });
    return { contents: [{ uri: uri.href, mimeType: "application/json", text: JSON.stringify(user) }] };
  }
);

// 用 completable() 为 Prompt 的参数提供输入补全
const TEAMS = ["engineering", "marketing", "sales"];

server.registerPrompt(
  "example_team_report",
  {
    title: "Team report",
    description: "Summarize who is on a team",
    argsSchema: z.object({
      team: completable(z.string().describe("Team name"), value => TEAMS.filter(team => team.startsWith(value)))
    })
  },
  async ({ team }) => ({
    messages: [
      {
        role: "user",
        content: { type: "text", text: `Use example_search_users to find everyone on the ${team} team, then summarize the team in a short table.` }
      }
    ]
  })
);
```

模板中的 `list` 返回 `{ resources: [...] }`，使实例出现在 `resources/list` 中。`{ list: undefined }` 允许读取但不列出。若模板变量映射为文件路径，先用 `realpath` 解析，读取前拒绝位于根目录外的路径。

## 通知

修改 `registerTool`、`registerResource`、`registerPrompt` 返回的句柄时，会发送对应的 `list_changed` 通知。

```typescript
const exportTool = server.registerTool(
  "example_export_data",
  { description: "Export workspace data (export-enabled plans only)" },
  async () => ({ content: [{ type: "text", text: "Export started" }] })
);
exportTool.disable(); // 发送 notifications/tools/list_changed
exportTool.enable(); // enable()、update()、remove() 同样会发送通知
```

HTTP 每个请求都有自己的实例。用 `handler.notify.toolsChanged()` 或 `handler.notify.resourcesChanged()` 发布通知，只在实际能力改变时发送。

<a id="verify-your-server"></a>

## 验证服务器

编写自检脚本启动构建产物，按客户端方式调用工具，失败时返回非零状态。每次改动后运行 `npm run build` 和自检，把调用和断言改成项目自己的工具。

```typescript
/**
 * Self-check: starts the built server over stdio, calls its tools, and exits non-zero on any failure.
 * Run with: npm run build && npm run smoke
 */
import { strict as assert } from "node:assert";
import { Client } from "@modelcontextprotocol/client";
import { getDefaultEnvironment, StdioClientTransport } from "@modelcontextprotocol/client/stdio";

const client = new Client({ name: "smoke-test", version: "1.0.0" });
await client.connect(
  new StdioClientTransport({
    command: "node",
    args: ["dist/index.js"],
    // The child gets only a safe default environment; pass the server's own variables explicitly
    env: { ...getDefaultEnvironment(), EXAMPLE_API_KEY: process.env.EXAMPLE_API_KEY ?? "" }
  })
);

const { tools } = await client.listTools();
assert.deepEqual(tools.map(tool => tool.name).sort(), ["example_get_user", "example_search_users"]);

const search = await client.callTool({
  name: "example_search_users",
  arguments: { query: "john", limit: 5, response_format: "json" }
});
assert.ok(!search.isError, `search failed: ${JSON.stringify(search.content)}`);
const page = search.structuredContent as { users: { id: string }[]; total: number };
assert.ok(Array.isArray(page.users), "search should return a users array");

if (page.users.length > 0) {
  const user = await client.callTool({ name: "example_get_user", arguments: { user_id: page.users[0].id } });
  assert.ok(!user.isError, `get_user failed: ${JSON.stringify(user.content)}`);
}

// Invalid arguments must come back as a tool error the model can read
const invalid = await client.callTool({ name: "example_search_users", arguments: { query: "j" } });
assert.equal(invalid.isError, true, "a one-character query should be rejected");

await client.close();
console.error("Smoke test passed");
```

使用实际参数调用只读工具，并确认无效输入被拒绝。`StdioClientTransport` 默认仅传递 `PATH`、`HOME` 等少量环境变量，API key 等需通过 `env` 提供。HTTP 服务可用 `TRANSPORT=http npm start` 启动，再用 `@modelcontextprotocol/client` 的 `StreamableHTTPClientTransport` 连接。手工调试可用 `npx @modelcontextprotocol/inspector node dist/index.js`。同进程测试见 [testing.md](https://ts.sdk.modelcontextprotocol.io/v2/testing.md)。

## 进阶示例

| 功能 | SDK 示例 |
|---|---|
| 进度、日志和取消 | [streaming](https://github.com/modelcontextprotocol/typescript-sdk/tree/main/examples/streaming) |
| 调用中向用户索取输入 | [elicitation](https://github.com/modelcontextprotocol/typescript-sdk/tree/main/examples/elicitation) |
| 订阅资源变更 | [subscriptions](https://github.com/modelcontextprotocol/typescript-sdk/tree/main/examples/subscriptions) |
| OAuth authorization code | [oauth](https://github.com/modelcontextprotocol/typescript-sdk/tree/main/examples/oauth) |
| OAuth client credentials | [oauth-client-credentials](https://github.com/modelcontextprotocol/typescript-sdk/tree/main/examples/oauth-client-credentials) |
| 逐工具 scopes | [scoped-tools](https://github.com/modelcontextprotocol/typescript-sdk/tree/main/examples/scoped-tools) |
| Hono 等 Web 标准运行时 | [hono](https://github.com/modelcontextprotocol/typescript-sdk/tree/main/examples/hono)、[bearer-auth-web](https://github.com/modelcontextprotocol/typescript-sdk/tree/main/examples/bearer-auth-web) |
| 保留会话的 2025 年 HTTP 版本 | [standalone-get](https://github.com/modelcontextprotocol/typescript-sdk/tree/main/examples/standalone-get)、[sse-polling](https://github.com/modelcontextprotocol/typescript-sdk/tree/main/examples/sse-polling) |
| 综合参考服务器 | [todos-server](https://github.com/modelcontextprotocol/typescript-sdk/tree/main/examples/todos-server) |

<a id="migrating-a-v1-server"></a>

## 迁移 v1 服务器

在项目根目录运行官方 codemod，按提示修复。

```bash
npx @modelcontextprotocol/codemod@latest v1-to-v2 .
grep -rn '@mcp-codemod-error' .   # Spots the codemod could not rewrite safely
npx tsc --noEmit
```

codemod 会调整 import、`package.json`、注册调用和处理器上下文。确认 `zod` 至少为 `^4.2.0` 后运行格式化和测试。完整步骤见[升级指南](https://ts.sdk.modelcontextprotocol.io/v2/migration/upgrade-to-v2.md)。

## 质量检查清单

- [ ] 工具能完成实际工作流，名称为带服务前缀的 snake_case。
- [ ] 每个工具具备准确的名称、描述和 annotations，输入 Schema 有约束及 `.describe()`，必要时拒绝未知参数。
- [ ] 列表和搜索支持 `limit`、`offset`、`next_offset`，超长时减少条数。
- [ ] 返回 `structuredContent` 时也提供相同的 JSON 文本。只有始终返回 JSON 才声明 `outputSchema`。
- [ ] 错误能解释原因和恢复办法，上游请求有超时并传递 `ctx.mcpReq.signal`。
- [ ] 工厂每次创建实例并注册能力。共享 client 位于模块范围。
- [ ] 使用严格的 TypeScript，避免 `any`，在构造结构化结果前校验上游数据。
- [ ] stdio 不额外向 stdout 写入。HTTP 校验 Host／Origin，暴露到 localhost 外时使用 bearer auth。
- [ ] `package.json` 使用 v2 和 Zod 4.2.0+，没有 v1 或 `zod/v3` 导入。
- [ ] `bin` 指向 `dist/index.js`，源码入口首行包含 Node shebang。
- [ ] 构建和自检均通过。

<!-- 本文件基于 Anthropic Skills 进行简体中文翻译及适配。 -->
