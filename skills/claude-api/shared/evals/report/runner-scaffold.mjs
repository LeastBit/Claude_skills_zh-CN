#!/usr/bin/env node
// 本文件基于 Anthropic Skills 进行简体中文本地化。
// 用于构建、评测和爬山优化循环的 runner 脚手架。将此文件复制到
// 用户的仓库中，并补全下方的 loadCases / runCase / gradeCase。输入输出
// 结构、文件命名、断点续跑和 CLI 接口均已适配爬山优化流程，
// 因此添加 v2、v3 等版本只需 `--variant v3`，无需重构。
//
//   node run-eval.mjs --flow .claude/hillclimb/<name> --variant baseline --reps 2
//
// 此脚手架已内置以下结构特性，无需逐项记忆。
//   - 通过 --variant / --model / --reps 参数化（不硬编码 A/B 配对）
//   - 文件名包含重复运行的编号，并支持断点续跑（traces/<id>_rep<k>.json）
//   - 读取 _state.json，从不写入（循环状态由 orchestrator 管理）。
//     唯一的例外是 --approve-harness 会记录 `harness_sha`（见下文）
//   - 如果评测框架（此文件及 _state.json.harness_paths）相较于
//     人工上次通过 --approve-harness 批准的 SHA 已发生变化，则拒绝运行。因此，
//     修改了 runner 的轮次在未经审核时，无法凭会话中持续有效的
//     允许列表执行
//   - 成对评分器以磁盘上冻结的 baseline/ref/<id>.* 为参照进行评判
//   - 每完成一个用例就写入一行（可防止崩溃造成数据丢失）
//   - 遇到暂时性的 429、过载或 5xx 错误时，采用带随机抖动的指数退避
//   - 每个用例都有严格的实际耗时上限（--timeout-s，流式保活信号不会重置计时）
//   - 校验实际提供服务的模型（响应中的模型必须与 --model 匹配，允许文档列出的别名到快照
//     映射形式：'foo-latest'/'foo-0'/'foo' -> 'foo-20250101' / 'foo@20250101' / 'foo-2025-01-01'）
//   - 失败的尝试写入 errors.jsonl，并记录失败类别。如果调用
//     已完成，还会记录计费所用的模型和用量（失败的尝试绝不会写入 results.jsonl）
//   - 行 ID、跟踪文件名和冻结的参考项共用同一个可安全用于路径的 ID
//     （如果清理操作修改了 ID，则在 meta.original_id 中保留原始 ID）

import { createHash } from 'node:crypto';
import { closeSync, constants as FS, existsSync, fstatSync, ftruncateSync, lstatSync, mkdirSync, openSync, readFileSync, realpathSync, writeFileSync, writeSync } from 'node:fs';
import { dirname, isAbsolute, join, relative, resolve } from 'node:path';
import { fileURLToPath } from 'node:url';

// 每次写入输出时都拒绝符号链接。流程目录会受到模型影响，
// 受提示词注入影响的轮次可以植入 `results.jsonl -> ~/.bashrc`，植入的位置是下一
// 无人值守运行时会追加写入。POSIX 使用 O_NOFOLLOW 打开文件（如果路径指向符号链接，打开操作会失败，错误为
// ELOOP）。在 Windows 上，Node 未定义 O_NOFOLLOW，而 Bun 为它定义了一个
// 没有实际作用的值，因此先用 lstat 检查并拒绝符号链接。父目录中的符号链接也
// 按同样的方式拒绝。报告生成器读取文件时也遵循同样的规则。
const WIN = process.platform === 'win32';
const NOFOLLOW = WIN ? 0 : FS.O_NOFOLLOW;
// 如果检查无法确定状态，就必须拒绝。只有返回“不存在此条目”时，才视为条目不存在。
// lstat 的其他任何错误（EACCES、ENAMETOOLONG 等）都直接重新抛出，绝不会视为条目不存在。
const lstatOrNull = p => { try { return lstatSync(p); } catch (e) { if (e?.code === 'ENOENT') return null; throw e; } };
const isSymlink = p => lstatOrNull(p)?.isSymbolicLink() === true;
// 写入 stderr 的各行会插入受模型影响的字节（用例 ID、可能包含模型输出的错误文本、
// 可能回显模型输出和 JSON.parse 的消息）。移除转义序列，并
// 控制字符，就像 build-report-lite.mjs 的 eprint 所做的那样，因此，植入的
// OSC/CSI 序列修改终端标题或伪造输出行。
const ESC_SEQ = /\x1b\[[0-?]*[ -\/]*[@-~]|\x1b\][^\x07\x1b]*(?:\x07|\x1b\\)?|\x1b[@-_]/g;
const CONTROL = /[\x00-\x1f\x7f-\x9f]/g;
const termSafe = s => String(s).replace(ESC_SEQ, '').replace(CONTROL, '');
const eprint = (...a) => console.error(...a.map(termSafe));
// 上述对路径末尾组件的检查无法发现中间组件上的符号链接
// （lstat 和 open 都会自动解析这类链接），因此每次打开文件也都受限于
// 流程根目录。main() 只调用一次 realpathSync(flow) 来记录根目录，任何路径
// 的父目录解析后如果位于该根目录之外，例如 `vdir` 或流程目录本身
// 被替换成指向目录的符号链接，检查发现时就会拒绝打开。
// 所有平台上都仍有一个风险。检查和打开文件分别执行路径查找
// （Node 的同步 fs API 没有 openat 风格的调用），因此如果目录在两次操作之间被替换为
// 符号链接，打开文件时仍会跟随该链接。这一机制可以拦截预先植入的链接，但无法阻止
// 与运行过程争抢时机的写入方。
let flowRealRoot = null;
function assertInFlow(dir, what) {
  if (flowRealRoot == null) throw new Error(`refusing to ${what}: flow root not resolved yet`);
  const dirReal = realpathSync(dir);
  if (dirReal !== flowRealRoot && !dirReal.startsWith(flowRealRoot + (WIN ? '\\' : '/')))
    throw new Error(`refusing to ${what}: ${dir} resolves outside the flow directory`);
}
function openNoFollow(p, flags) {
  if (isSymlink(dirname(p))) throw new Error(`refusing to open through symlinked directory: ${dirname(p)}`);
  assertInFlow(dirname(p), 'open');
  if (WIN && isSymlink(p)) throw new Error(`refusing to open through symlink: ${p}`);
  const fd = openSync(p, flags | NOFOLLOW, 0o644);
  try {
    const st = fstatSync(fd);
    if (!st.isFile()) throw new Error(`refusing to use non-regular file: ${p}`);
    // O_NOFOLLOW 和 lstat 无法识别硬链接。流程目录之外的文件如果还有另一个名称，
    // 通过该名称打开时会被当作普通文件。runner 创建的
    // 文件都只有一个硬链接，因此应拒绝硬链接数大于 1 的文件。
    if (st.nlink > 1) throw new Error(`refusing to use ${p}: it has a second hard link (another name for the same file); replace it with a plain copy if it is yours`);
  } catch (e) { closeSync(fd); throw e; }
  return fd;
}
// 对文件描述符调用 writeFileSync 会循环写入，直至写完所有字节（直接调用一次 writeSync
// 只会执行一次 write(2)，遇到 ENOSPC 时可能只写入部分字节，导致
// 结果行或跟踪文件在没有提示的情况下被截断）。
// 打开文件时不使用 O_TRUNC，只有通过 openNoFollow 的检查后才截断文件，因此
// 被拒绝的文件会保留原有内容。
function writeFileNoFollow(p, data) {
  const fd = openNoFollow(p, FS.O_WRONLY | FS.O_CREAT);
  try { ftruncateSync(fd, 0); writeFileSync(fd, data); } finally { closeSync(fd); }
}
// 在 POSIX 上，使用 O_APPEND 且不指定写入位置时，追加操作是原子的。在 Windows 上，Bun
// 对以 O_APPEND 打开的句柄写入时，如果未指定位置，就会从偏移量 0 写入。因此在 Windows 上，
// 从文件当前大小对应的位置开始写入，如果只写入了部分数据，就继续写入剩余数据。
function appendFileNoFollow(p, data) {
  const fd = openNoFollow(p, FS.O_WRONLY | FS.O_CREAT | FS.O_APPEND);
  try {
    if (!WIN) { writeFileSync(fd, data); return; }
    const buf = Buffer.from(data);
    const start = fstatSync(fd).size;
    for (let off = 0; off < buf.length;) {
      const n = writeSync(fd, buf, off, buf.length - off, start + off);
      if (n <= 0) throw new Error(`append to ${p} made no progress`);
      off += n;
    }
  } finally { closeSync(fd); }
}
// 读取冻结的成对评测参考项时遵循与写入相同的规则（使用同一套
// 文件打开检查）。流程目录会受到模型影响，因此，启动预检后植入的 `baseline/ref/<id> ->
// ~/.ssh/id_rsa` 所指向的内容绝不能读入
// 评判提示词。lexists 通过 lstat 探测，所以即使是植入的符号链接，
// 冻结前的检查也会将其视为“已存在”（既不会覆盖，也不会跟随）。
const lexists = p => lstatOrNull(p) != null;
function readFileNoFollow(p) {
  const fd = openNoFollow(p, FS.O_RDONLY);
  try { return readFileSync(fd, 'utf8'); } finally { closeSync(fd); }
}
// 文件不存在时返回 null，其他任何错误都会抛出，包括因植入链接而触发的错误。
function readIfPresent(p) {
  try { return readFileNoFollow(p); } catch (e) { if (e?.code === 'ENOENT') return null; throw e; }
}
function mkdirNoFollow(dir) {
  if (isSymlink(dir)) throw new Error(`refusing to use symlinked directory: ${dir}`);
  mkdirSync(dir, { recursive: true });
  // 创建目录后再检查。mkdirSync(recursive) 会跟随上级目录中的符号链接，
  // 因此，若通过这种链接创建目录，其解析后的路径会落在流程根目录之外，
  // 此处会在写入任何文件之前拒绝使用该目录。
  assertInFlow(dir, 'create directory');
}
// 冻结的成对评测参考项可能带有扩展名。读取逻辑和冻结前的检查使用
// 同一份候选列表，确保已有带扩展名的参考项时，不会再创建同名的无扩展名参考项。
const REF_EXTS = ['', '.html', '.txt', '.json'];

// --- 补全以下内容 ----------------------------------------------------------

/** Return the list of input cases. Each must have a stable `id`. */
async function loadCases() {
  // 例如，return JSON.parse(readFileSync('eval/cases.json', 'utf8'));
  throw new Error('TODO: loadCases');
}

/**
 * 使用一条输入运行应用。返回评分器和报告所需的全部信息。
 * `ctx.model` 和 `ctx.variant` 是 CLI 参数，用它们选择模型
 * 以及（对于 hillclimb）待测的评测框架或提示词。
 */
async function runCase(input, ctx) {
  // const res = await client.messages.create({ model: ctx.model, ... });
  // return {
  //   output: res.content.at(-1).text,      // 也可以是你写入的文件、HTML 页面等
  //   transcript: [...],                     // Turn[]，参见 SCHEMA.md
  //   model: res.model, usage: res.usage, stop_reason: res.stop_reason,
  //   // 可选，用于记录模型评分成本：judge_model, judge_usage
  //   // 可选，用于附加每轮产物：attachments: [{kind, ref, alt}]
  // };
  throw new Error('TODO: runCase');
}

/**
 * 对一项输出评分。进行成对比较时，`ref` 是从
 * 磁盘（baseline/ref/<id>.*）读取的已冻结基线输出，绝不能与待评输出一同现生成。
 * 返回 { grade: {metric_id: number, ...}, explanation?: {metric_id: string},
 *          judge_model?, judge_usage? }.
 * 如果评分模型调用成功，但评分仍然失败（解析错误、
 * schema 无效），请将 judge_model/judge_usage 附加到抛出的错误上。错误
 * 附属文件会读取这些字段，以便将失败尝试中评分模型已计费的开销纳入统计。
 */
async function gradeCase(input, run, ref, ctx) {
  // return { grade: { pass: run.output.includes(input.expected) ? 1 : 0 } };
  throw new Error('TODO: gradeCase');
}

/** Side-channel perf fields beyond the built-ins (latency_s etc.). */
function perfFrom(run) { return {}; }

// --- 评测框架（通常无需修改此行以下的内容）--------------

function parseArgs(argv) {
  const a = { flow: '.claude/hillclimb/flow', variant: 'baseline',
              model: undefined, reps: 1, concurrency: 4, timeoutS: 1800,
              approveHarness: false };
  // 否则，位于 argv 末尾的选项会把 undefined 当作参数值，而对于
  // --model，这与默认值相同，会在没有提示的情况下停用对实际提供服务的模型的检查。
  const val = (i) => { if (argv[i] === undefined) { eprint(`missing value for ${argv[i - 1]}`); usage(); process.exit(2); } return argv[i]; };
  for (let i = 0; i < argv.length; i++) {
    const k = argv[i];
    if (k === '--flow') a.flow = val(++i);
    else if (k === '--variant') a.variant = val(++i);
    else if (k === '--model') a.model = val(++i);
    else if (k === '--reps') a.reps = +val(++i);
    else if (k === '--concurrency') a.concurrency = +val(++i);
    else if (k === '--timeout-s') a.timeoutS = +val(++i);
    else if (k === '--approve-harness') a.approveHarness = true;
    else if (k === '-h' || k === '--help') { usage(); process.exit(0); }
    else { eprint(`unknown argument: ${k}`); usage(); process.exit(2); }
  }
  if (!/^(baseline|v[1-9]\d*)$/.test(a.variant)) {
    // 报告仅读取名为 'baseline' 或 'v<N>' 的目录。使用其他
    // 名称时，评测仍会运行完毕并产生开销，但结果会写入 Summary、
    // 评测轨迹和预算计算均不会读取的目录。
    eprint(`--variant must be 'baseline' or 'v<N>', got '${a.variant}'`);
    usage(); process.exit(2);
  }
  if (!Number.isFinite(a.timeoutS) || a.timeoutS < 0
      || a.timeoutS * 1000 > 2147483647 // setTimeout clamps >2^31-1 ms to 1 ms - the ceiling would fire instantly
      || !Number.isInteger(a.reps) || a.reps < 1
      || !Number.isInteger(a.concurrency) || a.concurrency < 1) { usage(); process.exit(2); }
  return a;
}
function usage() {
  eprint('usage: node run-eval.mjs --flow DIR --variant ID [--model ID] [--reps N] [--concurrency N] [--timeout-s N (0 = no ceiling)] [--approve-harness]');
}

// 评测框架完整性检查。hillclimb 循环会将此运行器命令加入当前会话的
// 允许列表，随后在无人值守的情况下运行多轮，而
// 每轮的变更由接收不可信交互记录的分析器提出，可能
// 合理地修改评测框架代码。如果没有这项检查，某一轮重写运行器后，
// 下一次无人值守运行就会凭借用户的一次性批准执行
// 攻击者选定的代码。因此，对此文件、
// 与此文件同目录或调用运行器所在目录中的所有锁文件（依赖项发生变化
// 也属于评测框架发生变化；如果两处都没有锁文件，则会给出提示），以及
// `_state.json.harness_paths` 中的每个路径（相对于
// 调用运行器所在的目录，即仓库根目录）计算 sha256，并将结果与
// `_state.json.harness_sha` 比较。如果记录缺失或校验值不匹配，则拒绝运行，除非有人手动传入
// --approve-harness，以记录新的 sha。此次写入是
// “绝不写入 _state.json”规则唯一允许的例外。
//
// 其作用范围很明确：这是一项变更检测机制，不是安全边界。
// sha、路径列表和此文件都位于循环 agent 可以写入的地方，
// 因此，如果 agent 已受到提示词注入的影响，就可以伪造记录，或者
// 自行传入 --approve-harness。它能发现一种常见情况：
// 某一轮对评测框架的修改未经审查便进入无人值守运行。真正
// 限制无人值守运行范围的是用户为运行器命令
// 授予的权限允许列表（授权范围应限定为这一条完整命令行，不能只限定到
// 命令前缀）。锁文件之外的已安装依赖项不在摘要的覆盖范围内。
function checkHarness(statePath, st, approve) {
  const self = fileURLToPath(import.meta.url);
  const listed = Array.isArray(st.harness_paths) ? st.harness_paths.map(String) : [];
  const lockfiles = [...new Set([dirname(self), process.cwd()].flatMap(d =>
    ['package-lock.json', 'bun.lock', 'bun.lockb', 'yarn.lock', 'pnpm-lock.yaml'].map(f => join(d, f))))]
    .filter(f => existsSync(f));
  const paths = [...new Set([self, ...lockfiles, ...listed.map(p => resolve(p))])].sort();
  const h = createHash('sha256');
  const hashed = [];
  for (const p of paths) {
    let buf;
    try { buf = readFileSync(p); }
    catch (e) {
      if (p === self) throw e;
      eprint(`warning: harness path '${relative(process.cwd(), p)}' not readable (${e?.code || 'error'}) - skipped`);
      continue;
    }
    h.update(relative(process.cwd(), p)).update('\0').update(buf).update('\0');
    hashed.push(relative(process.cwd(), p));
  }
  const sha = h.digest('hex');
  if (st.harness_sha === sha) return;
  // 只在这里说明，因为此处正是需要人工批准或向用户告知拒绝运行的地方。
  if (!lockfiles.length) eprint('note: no lockfile beside the runner or in the current directory - dependency changes are outside the harness sha');
  if (approve) {
    st.harness_sha = sha;
    writeFileNoFollow(statePath, JSON.stringify(st, null, 2) + '\n');
    eprint(`harness approved: sha256 ${sha.slice(0, 12)} over ${hashed.length} file(s) recorded in ${statePath}`);
    return;
  }
  if (st.harness_sha == null) {
    eprint(`no approved harness sha in ${statePath} (computed ${sha.slice(0, 12)} over: ${hashed.join(', ')}).`);
    eprint('Review the harness, then run once with --approve-harness to record it.');
  } else {
    eprint(`harness changed since last approved run (files: ${hashed.join(', ')}); `
      + `approved ${String(st.harness_sha).slice(0, 12)}, now ${sha.slice(0, 12)}.`);
    eprint('Re-run with --approve-harness after reviewing the diff.');
  }
  process.exit(2);
}

// 遇到服务提供商的暂时性错误（429 / 过载 / 5xx）时，采用带随机抖动的
// 指数退避策略重试。触发限流时，零延迟重试循环会在不易察觉的情况下成倍增加开销，
// 并可能让一次暂时性的 429 错误导致整批任务被终止。
// 尝试次数会写入该行的 meta（或错误附属文件），因此反复重试的情况
// 不仅会反映在账单上，也能在数据中看到。
async function withBackoff(fn, retry, deadline = Infinity, tries = 5) {
  for (let attempt = 0; ; attempt++) {
    // 每次尝试前都会检查，而非只在等待前检查。一旦用例达到
    // 时间上限，已放弃的调用链就不得再发起调用
    // （例如，应用调用已经用完整个时限后，不得再调用评分模型）。
    if (Date.now() >= deadline) {
      const e = new Error('wall-clock ceiling exceeded before attempt');
      e.failure_class = 'timeout';
      throw e;
    }
    try { return await fn(); } catch (e) {
      const status = e?.status ?? e?.response?.status;
      const transient = status === 429 || status === 529 || (status >= 500 && status < 600)
        || /overloaded|rate.?limit/i.test(String(e?.message ?? ''));
      if (!transient || attempt >= tries - 1) throw e;
      const delay = Math.min(60_000, 1000 * 2 ** attempt) * (0.5 + Math.random());
      // 如果重试会超出用例的实际耗时上限，绝不能启动该次重试，
      // 否则，已放弃的调用链会在用例失败后继续发起 API 调用。
      if (Date.now() + delay >= deadline) throw e;
      retry.count++;
      await new Promise(r => setTimeout(r, delay));
    }
  }
}

// 每个用例都有严格的实际耗时上限，与流是否仍然活跃无关。卡住的
// SSE 流可以一直发送保活消息，使基于空闲时长的计时器失效。
// 底层调用可能仍在运行，但用例会被判定为失败，并释放其执行槽位。
function withTimeout(promise, seconds, label) {
  if (!(seconds > 0)) return promise;
  let timer;
  const ceiling = new Promise((_, reject) => {
    timer = setTimeout(() => {
      const e = new Error(`${label}: exceeded ${seconds}s wall-clock ceiling`);
      e.failure_class = 'timeout';
      reject(e);
    }, seconds * 1000);
  });
  return Promise.race([promise, ceiling]).finally(() => clearTimeout(timer));
}

// 用例 ID 既出现在文件路径中，也是报告关联数据行与文件的键，
// 因此，数据行、跟踪文件名和已冻结的参考输出都使用同一个适合文件路径的 ID。
// 如果清理操作改变了 ID，就用一个简短的内容哈希避免不同 ID 发生冲突
// （如 'case/1' 与 'case_1'）。原始 ID 保存在 meta.original_id 中。
function pathSafeId(id) {
  const raw = String(id);
  const cleaned = raw.replace(/[^\w.-]/g, '_');
  // 此设计保证幂等性：任何已适合用作路径且符合
  // 长度限制的 ID，包括此函数自身截断并添加后缀后生成的 ID，
  // 都会原样保留。对于较长的 ID（如 URL 或用作 ID 的提示词文本），将其截断为
  // 120 个字符，再附上根据完整原始 ID 生成的 8 位十六进制哈希值。这样，相关失败会在此处发生，
  // 而不会等到产生开销后写入跟踪文件时才发生，同时不同的 ID 仍然可以区分。
  if (cleaned === raw && raw.length <= 129) return raw;
  return `${cleaned.slice(0, 120)}-${createHash('sha256').update(raw).digest('hex').slice(0, 8)}`;
}

async function main() {
  const args = parseArgs(process.argv.slice(2));
  // lstat("link/") 会跟随末尾的符号链接，因此如果
  // --flow 带有尾部分隔符，下方所有对末级路径组件的 isSymlink 检查都会失效，所以要先去掉它。
  // 只有 Windows 将 `\` 视为分隔符。在 POSIX 上，它是文件名中的一个字节，因此
  // 按它拆分路径会遍历到并非实际路径组件的前缀。
  args.flow = args.flow.replace(WIN ? /(.)[\\/]+$/ : /(.)\/+$/, '$1');
  const flowSegments = args.flow.split(WIN ? /[\\/]/ : '/');
  // `.`/`..` 路径段（例如末尾的 `/.`）会使下方的 isSymlink(args.flow)
  // 解析到的最终组件与所指定的目录不同，这是因为它会跟随一个
  // 在 flow 根目录预先放置的链接，而 join() 会折叠该路径，绝对路径
  // 分支则会跳过对祖先路径的逐级检查。直接拒绝点路径段
  // （仍支持绝对路径形式的 --flow）。
  if (flowSegments.some(seg => seg === '.' || seg === '..')) {
    eprint(`refusing to run: --flow must not contain '.' or '..' segments, got '${args.flow}'`);
    process.exit(2);
  }
  const vdir = join(args.flow, args.variant);
  // 在首次调用模型前预检每条输出路径，否则预先放置的
  // 符号链接会导致每个用例在运行并计费后失败。
  for (const p of [args.flow, join(args.flow, 'baseline'), vdir, join(vdir, 'traces'),
                   join(vdir, 'results.jsonl'), join(vdir, 'errors.jsonl'),
                   join(vdir, 'progress.txt'), join(args.flow, 'baseline', 'ref'), join(args.flow, '_state.json')])
    if (isSymlink(p)) { eprint(`refusing to run: ${p} is a symlink (the flow dir must hold regular files)`); process.exit(2); }
  // 相对路径形式的 --flow（文档所述的 `.claude/hillclimb/<name>` 布局）
  // 也会从当前工作目录开始，使用 lstat 逐个检查路径组件，否则预先放置在
  // 祖先路径（`.claude/hillclimb -> elsewhere`）上的链接会
  // 使下方记录的根目录（也就是用于限定路径范围的基准目录本身）指向
  // 攻击者指定的目标。对于绝对路径形式的 --flow，是否信任由调用方自行决定，
  // 因此不会逐级检查（绝对路径上的祖先链接可能是合法的，例如 /tmp 在
  // macOS).
  if (!isAbsolute(args.flow)) {
    let walk = '';
    for (const part of flowSegments.filter(Boolean).slice(0, -1)) {
      walk = walk ? join(walk, part) : part;
      if (isSymlink(walk)) { eprint(`refusing to run: ${walk} is a symlink (ancestor of --flow)`); process.exit(2); }
    }
  }
  // 后续每次 open/mkdir 操作都受这个解析后的根目录约束（参见 assertInFlow）。
  // 首次运行时创建 flow 目录（上面的预检已拒绝该目录上的链接，
  // 如果是相对路径，也已拒绝所有祖先路径上的链接），然后记录它
  // 实际解析到的位置。
  mkdirSync(args.flow, { recursive: true });
  flowRealRoot = realpathSync(args.flow);
  mkdirNoFollow(join(vdir, 'traces'));
  // _state.json 在这里是只读的，由编排器管理。文件可以不存在
  // （仅运行基线时还没有循环状态），但如果文件存在却无法解析，
  // 就必须阻止下方的 ID 空间检查因读不到有效数据而放行损坏的文件。
  const statePath = join(args.flow, '_state.json');
  let st = {};
  // 与 flow 目录中的其他文件一样，通过禁止跟随符号链接的方式打开并读取。
  // 解析错误消息不会原样输出，因为其中可能引用文件开头的几个字节。
  const stateText = readIfPresent(statePath);
  if (stateText != null) {
    try { st = JSON.parse(stateText) || {}; }
    catch { eprint(`${statePath} exists but is not valid JSON - fix it before spending a pass`); process.exit(2); }
  }
  checkHarness(statePath, st, args.approveHarness);
  const ctx = { ...args, state: st };

  // 恢复运行时，哪些 (id, rep) 组合已经有对应的记录行？
  const resultsPath = join(vdir, 'results.jsonl');
  const done = new Set();
  for (const ln of (readIfPresent(resultsPath) ?? '').split('\n')) {
    if (!ln.trim()) continue;
    try { const r = JSON.parse(ln); done.add(`${r.prompt_id}\0${r.rep}`); } catch {}
  }
  // 记录行以可安全用于路径的 ID 为键（参见 pathSafeId），恢复运行时也必须用同样的键。

  const cases = await loadCases();
  // 在产生任何费用前验证 ID 空间。重复的路径安全 ID，
  // 包括仅大小写不同、在 macOS/Windows 文件系统中会被视为相同的 ID，
  // 会悄无声息地覆盖跟踪记录和冻结的参考数据。此外，_state.json 中的划分 ID
  // 如果与任何用例都不匹配，就会悄无声息地缩小评分分母。
  const seen = new Map();
  for (const c of cases) {
    const k = pathSafeId(c.id).toLowerCase();
    if (seen.has(k)) {
      eprint(`duplicate case id after sanitization: '${c.id}' collides with '${seen.get(k)}'`);
      process.exit(2);
    }
    seen.set(k, c.id);
  }
  const safeIds = new Set(cases.map(c => pathSafeId(c.id)));
  for (const k of ['train_ids', 'val_ids', 'test_ids'])
    if (st[k] != null && !Array.isArray(st[k])) { eprint(`_state.json ${k} must be a list of ids`); process.exit(2); }
  for (const sid of [...(st.train_ids ?? []), ...(st.val_ids ?? []), ...(st.test_ids ?? [])]) {
    const s = String(sid); // the adapter joins with String() on both sides - numeric ids are fine
    if (safeIds.has(s)) continue; // matches a loaded case - definitionally valid
    if (s !== pathSafeId(s)) {
      // 它永远无法匹配任何记录行，因为记录行以路径安全 ID 为键。这就是
      // 分母悄然缩小的 bug，必须在产生任何费用前报错。
      eprint(`_state.json split id '${s}' is not a path-safe id - record split ids exactly as they appear in results.jsonl's prompt_id`);
      process.exit(2);
    }
    // 格式正确但没有对应记录是允许的，例如仅运行筛选出的前 K 个用例。记录这一情况即可，继续运行。
    eprint(`note: split id '${s}' matches no loaded case (expected for a trimmed subset run)`);
  }
  const refDir = join(args.flow, 'baseline', 'ref');
  const tasks = [];
  for (const c of cases) for (let rep = 0; rep < args.reps; rep++) {
    if (done.has(`${pathSafeId(c.id)}\0${rep}`)) continue;
    tasks.push({ c, rep });
  }
  eprint(`[${args.variant}] ${tasks.length} of ${cases.length * args.reps} (id,rep) to run`);

  let i = 0, ok = 0, fail = 0;
  const errorsPath = join(vdir, 'errors.jsonl');
  // 硬崩溃（断电、ENOSPC）可能留下只写了一部分的末行，
  // 且末尾没有换行符。下次追加时，两行会拼接成一行，
  // 导致该行永久无法解析。追加任何内容前，先隔离残缺行。
  for (const p of [resultsPath, errorsPath]) {
    const tail = readIfPresent(p);
    if (tail && !tail.endsWith('\n')) appendFileNoFollow(p, '\n');
  }
  async function worker() {
    while (i < tasks.length) {
      const { c, rep } = tasks[i++];
      const safeId = pathSafeId(c.id);
      const t0 = Date.now();
      let lastRun = null;    // 在进入 catch 后仍会保留，也就是失败尝试中已经计费的费用
      let rowWritten = false; // set once the results row lands - the attempt is scored
      const deadline = args.timeoutS > 0 ? t0 + args.timeoutS * 1000 : Infinity;
      const appRetry = { count: 0 }, judgeRetry = { count: 0 };
      try {
        // 整个用例共用一个时限，涵盖应用调用、身份校验和评分，
        // 因此评分模型的流式响应即使卡住，也无法一直占用执行名额。
        const { run, g, latency_s } = await withTimeout((async () => {
          let tAttempt = t0;
          const run = await withBackoff(() => { tAttempt = Date.now(); return runCase(c, ctx); },
            appRetry, deadline);
          lastRun = run;
          // latency_s 仅计入应用调用最后一次尝试的耗时，不计入退避等待、失败的
          // 尝试和评分模型用时（重试次数记录在 meta 中）。
          const latency_s = (Date.now() - tAttempt) / 1000;
          // 提供响应的模型身份校验：如果实际提供响应的模型
          // 与请求的模型不同，就明确报错。接受完全匹配，或文档中规定的
          // 别名到模型快照的解析，例如请求 'foo-latest'/'foo-0'/'foo' 时，实际提供响应的模型为
          // 'foo-20250101'、'foo@20250101' 或 'foo-2025-01-01'。其他情况都
          // 会使本次尝试失败，包括返回与请求中固定版本不同的快照、同系列的其他模型，或仅返回
          // 基础 ID（例如请求 'foo-latest' 时返回 'foo'，这种不带版本的回显可能
          // 掩盖各轮之间的快照变化）。Anthropic 之外的
          // ID 命名方案（例如 Bedrock 的 'anthropic.claude-...-v1:0'）需要在此处
          // 使用各自的规则。
          if (ctx.model && run.model && run.model !== ctx.model) {
            const base = ctx.model.replace(/-latest$|-0$/, '');
            const rest = String(run.model).startsWith(base)
              ? String(run.model).slice(base.length) : null;
            if (!(rest != null && /^[-@](\d{8}|\d{4}-\d{2}-\d{2})$/.test(rest))) {
              const e = new Error(`served model ${run.model} != requested ${ctx.model}`);
              e.failure_class = 'serving_substitution';
              throw e;
            }
          }
          // 冻结的成对比较参考输出（此后不再重新生成）：baseline/ref/<id>.*
          let ref = null;
          if (args.variant !== 'baseline') {
            const p = join(refDir, safeId);
            // 遇到预先放置的符号链接时会抛出 ELOOP，因此评分模型不会收到
            // 链接目标的内容。该用例会明确报错，从而避免泄露。
            for (const ext of REF_EXTS) {
              try { ref = readFileNoFollow(p + ext); break; }
              catch (e) { if (e?.code !== 'ENOENT') throw e; }
            }
          }
          const g = await withBackoff(() => gradeCase(c, run, ref, ctx), judgeRetry, deadline);
          return { run, g, latency_s };
        })(), args.timeoutS, `${c.id} rep${rep}`);
        const row = {
          prompt_id: safeId, rep, prompt: c.prompt ?? c.input ?? c.id,
          tags: c.tags, attachments: c.attachments,
          meta: safeId !== String(c.id) || appRetry.count || judgeRetry.count
            ? { ...(c.meta ?? {}),
                ...(safeId !== String(c.id) ? { original_id: String(c.id) } : {}),
                ...(appRetry.count ? { retries: appRetry.count } : {}),
                ...(judgeRetry.count ? { judge_retries: judgeRetry.count } : {}) }
            : c.meta,
          model: run.model, usage: run.usage, stop_reason: run.stop_reason,
          // 报告以 `status` 为准，忽略 stop_reason。被截断的回答
          // 会计数并显示，但不纳入平均值。runCase 可以设置
          // run.status 来覆盖 max_tokens 规则。
          status: run.status ?? (run.stop_reason === 'max_tokens' ? 'truncated' : 'ok'),
          judge_model: g.judge_model ?? run.judge_model,
          judge_usage: g.judge_usage ?? run.judge_usage,
          latency_s, ...perfFrom(run),
          grade: g.grade, explanation: g.explanation,
        };
        appendFileNoFollow(resultsPath, JSON.stringify(row) + '\n');
        rowWritten = true; // past this point the attempt is scored - a later throw (trace write, ref freeze) must not also append an error row
        if (run.transcript)
          writeFileNoFollow(join(vdir, 'traces', `${safeId}_rep${rep}.json`),
            JSON.stringify(run.transcript, null, 2));
        // 进行成对比较时，在基线运行期间冻结一次参考输出。
        if (args.variant === 'baseline' && run.output != null
            && !REF_EXTS.some(ext => lexists(join(refDir, safeId) + ext))) {
          mkdirNoFollow(refDir);
          writeFileNoFollow(join(refDir, safeId),
            typeof run.output === 'string' ? run.output : JSON.stringify(run.output));
        }
        ok++;
      } catch (e) {
        fail++;
        if (rowWritten) {
          // 本次尝试已完成评分，只有写入结果行之后的操作（写入跟踪记录或参考输出）失败了。在此处写入一条错误
          // 记录会导致预算规则重复统计已计费的用量。
          eprint(`  [${args.variant}] ${c.id} rep${rep} scored, but a post-row write failed: ${e?.message || e}`);
          continue;
        }
        // 失败的尝试也是数据，但必须将 results.jsonl 中对应 (case, rep) 的
        // 位置留空，否则恢复运行时永远不会重跑这些尝试。
        appendFileNoFollow(errorsPath, JSON.stringify({
          prompt_id: safeId, rep,
          ...(safeId !== String(c.id) ? { original_id: String(c.id) } : {}),
          failure_class: e?.failure_class ?? 'error',
          error: String(e?.message || e),
          retries: appRetry.count, judge_retries: judgeRetry.count,
          // 已计费的失败尝试仍可纳入费用统计。如果应用调用在
          // 出错前已完成（例如实际提供响应的模型不匹配，或评分阶段
          // 达到时限），就在错误行中记录该调用的模型身份和用量。
          model: lastRun?.model, usage: lastRun?.usage,
          judge_model: e?.judge_model ?? lastRun?.judge_model,
          judge_usage: e?.judge_usage ?? lastRun?.judge_usage,
          latency_s: (Date.now() - t0) / 1000,
        }) + '\n');
        eprint(`  [${args.variant}] ${c.id} rep${rep} FAILED: ${e?.message || e}`);
      }
    }
  }
  // 每 30s 输出一行进度（同时写入 <vdir>/progress.txt），这样要了解“
  // 进行到哪一步了？”，只需查看后台 shell 的输出或读取一次文件，
  // 编排器就无需在写入 results.jsonl 的过程中解析它。预计完成时间
  // 直接按本轮运行的处理速率外推得出。
  const t0 = Date.now();
  const progress = () => {
    const done = ok + fail, total = tasks.length;
    const el = (Date.now() - t0) / 1000;
    const eta = done ? Math.round((el / done) * (total - done)) : null;
    const line = `[${args.variant}] ${done}/${total} done (${ok} ok, ${fail} failed), `
      + `${Math.round(el)}s elapsed` + (eta != null ? `, ~${eta}s left` : '');
    eprint(line);
    try { writeFileNoFollow(join(vdir, 'progress.txt'), line + '\n'); } catch {}
  };
  const tick = setInterval(progress, 30_000);
  workersStarted = true;
  await Promise.all(Array.from({ length: Math.max(1, args.concurrency) }, worker));
  clearInterval(tick); progress();
  eprint(`[${args.variant}] done - ${ok} ok, ${fail} failed -> ${resultsPath}`);
  process.exit(fail ? 1 : 0);
}

// main() 抛出的任何异常都只打印一行经过清理的信息，省略原始堆栈。在
// 工作进程启动前，这类异常会被视为拒绝运行（例如 _state.json 或
// results.jsonl 上存在预先放置的链接、lstat 失败，或 loadCases 报错），并像
// 预检拒绝一样以状态码 2 退出。工作进程启动后，只有追加写入 errors.jsonl 失败
// 才会进入此处。可能已有记录行写入磁盘，因此应说明这一点，并以状态码 1 退出。
let workersStarted = false;
main().catch(e => {
  const m = String(e?.message || e);
  if (workersStarted) { eprint('stopped mid-run (rows already written are kept; re-run to resume): ' + m); process.exit(1); }
  eprint(m.startsWith('refusing to ') ? m : 'refusing to run: ' + m);
  process.exit(2);
});
