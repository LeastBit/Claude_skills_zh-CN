#!/usr/bin/env node
// 本文件基于 Anthropic Skills 进行简体中文本地化。
// 用于 build-eval / hillclimb 循环的轻量版报告生成器，生成一个静态的
// report.html，无需随附运行时、字体或 Markdown 引擎。
//
//   node build-report-lite.mjs .claude/hillclimb/<flow>/
//
// 读取与 build-report.mjs 相同的磁盘目录结构（baseline/、v<N>/、
// results.jsonl, errors.jsonl, change.md, summary.json, traces/, _state.json)
// 并计算相同的统计数据：各变体的主指标在
// 状态为 ok 的各行中的均值、各用例的均值、来自 _state.json 的数据集划分（train/val/test），
// 以及来自 errors.jsonl 的失败尝试次数。它还会写入
// trajectory/scores.tsv，写入方式与完整版生成器完全相同，因此 hillclimb 的
// 每轮记录在使用任一生成器时都完全一致。
//
// 它有意省略以下操作：渲染 Markdown、内嵌交互记录或
// 附件，以及执行数据中的任何内容。从磁盘读取的所有字符串都
// 经过 HTML 转义。跟踪记录仅通过相对路径链接。排序由
// 几行内联脚本实现，脚本仅操作已渲染的表格。
//
// 可在 node 或 bun 下运行。仅使用 Node 内置模块。

import { closeSync, constants as FS, fstatSync, ftruncateSync, lstatSync, mkdirSync, openSync, readdirSync, readFileSync, realpathSync, statSync, writeFileSync } from 'node:fs';
import { dirname, isAbsolute, join, resolve } from 'node:path';

const isNum = x => typeof x === 'number' && Number.isFinite(x);
// readText/readJSON 与完整版生成器的 lib/adapter.mjs 一样拒绝符号链接：
// 流程目录会受模型影响，遭到提示词注入的 Agent 可能在其中植入
// `summary.json -> ~/.ssh/id_rsa`；随后用户在
// 所有沙箱之外运行此生成器，链接目标的内容就会进入可分享的 report.html。打开文件时
// 使用 O_NOFOLLOW，并对 fd 调用 fstat（而非先 lstat 再读取），这样并发写入程序
// 就无法在检查与读取之间将文件替换为符号链接。
// O_NOFOLLOW 仅在 POSIX 上可靠：Node 在
// Windows 上不定义它，Bun 则在该平台上将其定义为一个没有实际意义的非零值，
// 导致每次打开文件都失败，因此按平台决定是否使用该标志，而
// Windows 改用 lstat 检查并拒绝符号链接。这会留下从检查到使用的时间窗口，但
// 另一种做法是完全省略符号链接检查。
const WIN = process.platform === 'win32';
const NOFOLLOW = WIN ? 0 : FS.O_NOFOLLOW;
// 防护检查无法判定时必须拒绝访问：只有“该条目不存在”才表示条目缺失；
// 其他任何 lstat 错误（EACCES、ENAMETOOLONG 等）都要重新抛出，绝不能当成“不存在”。
const isSymlink = p => {
  try { return lstatSync(p).isSymbolicLink(); } catch (e) { if (e?.code === 'ENOENT') return false; throw e; }
};
// 记录因存在第二个硬链接而跳过的文件，以便 build() 在报告文件缺失或为空时
// 也能说明跳过的原因。
const skippedHardLinks = [];
const readText = p => {
  let fd;
  try {
    if (WIN && isSymlink(p)) return '';
    fd = openSync(p, FS.O_RDONLY | NOFOLLOW);
    const st = fstatSync(fd);
    // O_NOFOLLOW 和 lstat 都无法识别硬链接（流程目录之外的文件
    // 在此目录中的第二个名称）。流程目录中的任何内容都无需使用硬链接，因此遇到此类文件时不读取任何内容。
    if (!st.isFile()) return '';
    if (st.nlink > 1) { skippedHardLinks.push(p); return ''; }
    return readFileSync(fd, 'utf8');
  } catch { return ''; }
  finally { if (fd !== undefined) closeSync(fd); }
};
// 写入输出时遵循与读取相同的规则：流程目录
// 受模型影响，因此，绝不能将放在那里的 `report.html -> ~/.bashrc`
// 跟随。POSIX 使用 O_NOFOLLOW 打开文件（遇到符号链接时，打开操作失败并返回 ELOOP）；Windows
// 先用 lstat 检查并拒绝符号链接。父目录是符号链接时也用同样的方法拒绝。
// 对直接父目录调用 lstat 无法发现路径中更上层的符号链接，因此
// 写入还必须限定在构建开始时仅解析一次的流程根目录内
// （见下文的 resolveOutputRoot）。
// 如果在这里重新解析调用方给出的路径，就会用同一个链接来确定校验基准：根目录和
// 目标都会经由同一个植入的链接解析，使检查
// 形同虚设地通过。
function assertContained(dir, root) {
  if (root == null) throw new Error('refusing to write: output root not resolved');
  const dirReal = realpathSync(dir);
  if (dirReal !== root && !dirReal.startsWith(root + (WIN ? '\\' : '/')))
    throw new Error('refusing to write outside ' + root + ': ' + dir);
}
// 如果流程路径本身是符号链接，则拒绝该路径，然后将解析结果固定下来，供
// 整个构建过程使用。按调用方给出的原始形式处理路径：如果根目录是相对路径，
// 先从 cwd 开始逐个路径组成部分调用 lstat（否则预先植入的
// 祖先目录链接会改变校验基准本身的位置），并移除末尾的
// 分隔符（lstat("link/") 会跟随最后一个符号链接）。
// 仍需注意：绝对根目录上层的祖先目录链接是否可信，由调用方自行
// 判断（这种链接可以是合法的，例如 macOS 上的 /tmp）。构建开始后发生替换时，
// 如果检查发现该替换，assertContained 就会失败。所有平台仍有以下局限：
// 检查和打开会分别查找路径（Node 的同步 fs API 没有
// openat 风格的调用），因此如果在两次查找之间将某个目录替换为符号链接，
// 打开时仍会跟随该链接。这能阻止预先植入的链接，但无法防住与构建过程竞争的并发写入程序。
function resolveOutputRoot(root) {
  // 只有 Windows 将 `\` 视为分隔符。在 POSIX 上，它是文件名中的一个字节，因此
  // 按它拆分路径会检查一些并非真正由路径组成部分构成的前缀。
  root = String(root).replace(WIN ? /(.)[\\/]+$/ : /(.)\/+$/, '$1');
  const segments = root.split(WIN ? /[\\/]/ : '/');
  // `.`/`..` 路径段（例如末尾的 `/.`）会让下文对路径末端执行的 lstat
  // 跟随植入流程根目录处的链接，而处理绝对路径的分支会跳过
  // 对祖先目录的逐级检查。因此直接拒绝含点路径段的路径。
  if (segments.some(seg => seg === '.' || seg === '..'))
    throw new Error('refusing to write into ' + root + ": '.'/'..' path segment");
  if (!isAbsolute(root)) {
    let walk = '';
    for (const part of segments.filter(Boolean).slice(0, -1)) {
      walk = walk ? join(walk, part) : part;
      if (isSymlink(walk)) throw new Error('refusing to write into ' + root + ': ancestor ' + walk + ' is a symlink');
    }
  }
  if (isSymlink(root)) throw new Error('refusing to write into ' + root + ': it is a symlink');
  return realpathSync(root);
}
function writeNoFollow(p, data, root) {
  if (isSymlink(dirname(p))) throw new Error('refusing to write through symlinked directory: ' + dirname(p));
  assertContained(dirname(p), root);
  if (WIN && isSymlink(p)) throw new Error('refusing to write through symlink: ' + p);
  // 打开文件时不使用 O_TRUNC，只有通过检查后才截断文件，因此被拒绝的
  // 文件会保留原有内容。
  const fd = openSync(p, FS.O_WRONLY | FS.O_CREAT | NOFOLLOW, 0o644);
  try {
    const st = fstatSync(fd);
    if (!st.isFile()) throw new Error('refusing to write to non-regular file: ' + p);
    if (st.nlink > 1) throw new Error('refusing to write to ' + p + ': it has a second hard link (another name for the same file); replace it with a plain copy if it is yours');
    ftruncateSync(fd, 0);
    // 对 fd 调用 writeFileSync 会循环写入，直到所有字节都已写入（单独调用 writeSync
    // 只会执行一次 write(2)，遇到 ENOSPC 时可能写入不足，导致数据被静默截断）。
    writeFileSync(fd, data);
  } finally { closeSync(fd); }
}
function mkdirNoFollow(dir, root) {
  if (isSymlink(dir)) throw new Error('refusing to use symlinked directory: ' + dir);
  mkdirSync(dir, { recursive: true });
  // 创建目录后再检查：mkdirSync(recursive) 会跟随作为祖先目录的符号链接。
  assertContained(dir, root);
}
const readJSON = (p, dflt) => { try { return JSON.parse(readText(p)); } catch { return dflt; } };
// 警告和错误消息会插入受模型影响的字节（目录名称、
// JSON.parse 消息）。在这些内容到达终端之前移除转义序列和控制字符，
// 以免植入的
// OSC/CSI 序列更改终端标题或伪造输出行。
const ESC_SEQ = /\x1b\[[0-?]*[ -\/]*[@-~]|\x1b\][^\x07\x1b]*(?:\x07|\x1b\\)?|\x1b[@-_]/g;
const CONTROL = /[\x00-\x1f\x7f-\x9f]/g;
const termSafe = s => String(s).replace(ESC_SEQ, '').replace(CONTROL, '');
const eprint = (...a) => console.error(...a.map(termSafe));
const esc = s => String(s ?? '').replace(/[&<>"']/g, c =>
  ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
const fmt = x => (x == null ? '' : x.toFixed(3));
// TSV 的 id 单元格来自不可信的 results.jsonl：移除会在
// trajectory/scores.tsv 中伪造行或列的分隔符，并让开头的
// 公式触发字符失效，防止电子表格应用执行 '=WEBSERVICE(...)'，无论何时
// 打开该文件。完整版生成器的 lib/adapter.mjs 采用同样的处理，使两个生成器输出的
// scores.tsv 逐字节一致。
const tsvCell = s => {
  const flat = String(s).replace(/[\t\n\r]/g, ' ');
  return /^[=+\-@]/.test(flat) ? "'" + flat : flat;
};

// 变体目录：恰好为 `baseline` 或 `v<N>`，按数字顺序排列。
function discoverVariants(flow) {
  const names = readdirSync(flow, { withFileTypes: true })
    .filter(e => e.isDirectory() && /^(baseline|v\d+)$/.test(e.name))
    .map(e => e.name);
  const rank = n => (n === 'baseline' ? -1 : +n.slice(1));
  return names.sort((a, b) => rank(a) - rank(b));
}

// 与完整适配器保持一致：由数值/布尔评分构成的对象、一个裸
// 布尔值，或一个裸数字（-> {score}）。
function coerceScores(g) {
  if (g && typeof g === 'object' && !Array.isArray(g)) {
    const out = {};
    for (const [k, v] of Object.entries(g)) if (isNum(v) || typeof v === 'boolean') out[k] = +v;
    return out;
  }
  if (typeof g === 'boolean') return { score: g ? 1 : 0 };
  if (isNum(g)) return { score: g };
  return {};
}

function loadRows(p, warnings, dir) {
  // 以数据提供的 id 为键：采用 null 原型，因此 '__proto__' 只是一个键，而不会导致崩溃。
  const byId = Object.create(null);
  readText(p).split('\n').forEach((line, i) => {
    line = line.trim();
    if (!line) return;
    let r;
    try { r = JSON.parse(line); } catch { warnings.push(dir + '/results.jsonl:' + (i + 1) + ': malformed JSON, skipped'); return; }
    const pid = String(r.prompt_id ?? r.id ?? r.case_id ?? '');
    if (!pid) { warnings.push(dir + '/results.jsonl:' + (i + 1) + ': no prompt_id, skipped'); return; }
    (byId[pid] ||= []).push(r);
  });
  return byId;
}

function countErrors(vdir) {
  let total = 0;
  const byClass = Object.create(null);
  for (const line of readText(join(vdir, 'errors.jsonl')).split('\n')) {
    if (!line.trim()) continue;
    let e; try { e = JSON.parse(line); } catch { continue; }
    total++;
    const c = String(e?.failure_class ?? 'error');
    byClass[c] = (byClass[c] || 0) + 1;
  }
  return { total, byClass };
}

// 推断出的指标，与完整构建器的 inferMetrics 保持一致：任何
// 带有 explanation 的键 -> judge，值全为 0/1 -> binary，否则为 float；
// 按首次出现顺序排列。
function inferMetrics(rows, variants) {
  const seen = new Map();
  for (const v of variants) for (const reps of Object.values(rows[v])) for (const r of reps) {
    const expl = r.explanation && typeof r.explanation === 'object' ? r.explanation : {};
    for (const [k, val] of Object.entries(coerceScores(r.grade))) {
      const m = seen.get(k) || { binary: true, judge: false };
      if (val !== 0 && val !== 1) m.binary = false;
      if (k in expl) m.judge = true;
      seen.set(k, m);
    }
  }
  return [...seen.entries()].map(([id, s]) => ({ id, kind: s.judge ? 'judge' : s.binary ? 'binary' : 'float' }));
}

function build(flowArg) {
  const flow = resolve(flowArg);
  if (!statSync(flow, { throwIfNoEntry: false })?.isDirectory()) throw new Error('not a directory: ' + flow);
  // 按调用方给出的路径原样固定，以便 resolveOutputRoot 中的相对祖先
  // 遍历能够生效（resolve() 会跳过它）。
  const flowRoot = resolveOutputRoot(flowArg);
  const variants = discoverVariants(flow);
  if (!variants.length) throw new Error('no variant directories (baseline/, v1/, ...) under ' + flow);
  const warnings = [];
  // 与完整构建器给出的警告相同：变体目录命名有误，通常是
  // 表头显示的变体数量比预期少一个的原因。
  const nonVariant = new Set(['trajectory', 'attachments', 'refs', 'ref', 'inputs', 'out', 'target', '__pycache__']);
  for (const e of readdirSync(flow, { withFileTypes: true }))
    if (e.isDirectory() && !variants.includes(e.name) && !nonVariant.has(e.name)
        && !e.name.startsWith('.') && !e.name.startsWith('_'))
      warnings.push("ignored directory '" + e.name + "/' - variant dirs must be named 'baseline' or 'v<N>'; put the descriptive name in change.md's first line instead");
  const state = readJSON(join(flow, '_state.json'), {}) || {};

  const splitOf = Object.create(null);
  for (const sp of ['train', 'val', 'test']) {
    const ids = state[sp + '_ids'];
    if (ids == null) continue;
    if (!Array.isArray(ids)) { warnings.push('_state.json ' + sp + '_ids is not a list - ignored'); continue; }
    for (const pid of ids) splitOf[String(pid)] = sp;
  }

  const rows = Object.create(null);
  for (const v of variants) rows[v] = loadRows(join(flow, v, 'results.jsonl'), warnings, v);

  // 仅当存在真实的 traces/ 目录，且其解析结果
  // 位于固定的 flow 根目录内时，才生成 trace 链接：下方逐文件执行的 lstat 会拒绝符号链接的
  // trace，但会静默解析符号链接的 traces/（或变体）目录，
  // 这会把它指向位置的文件链接进报告。
  const traceDirOk = Object.create(null);
  for (const v of variants) {
    const tdir = join(flow, v, 'traces');
    try {
      if (isSymlink(join(flow, v)) || isSymlink(tdir)) {
        warnings.push(v + '/traces is reached through a symlink - trace links omitted');
        traceDirOk[v] = false;
      } else {
        const real = realpathSync(tdir);
        traceDirOk[v] = real.startsWith(flowRoot + (WIN ? '\\' : '/'));
      }
    } catch { traceDirOk[v] = false; }
  }

  // 与完整构建器相同：丢弃结果行数为零的非基线变体
  // （在运行预热期间，仅包含 change.md 的 vN/ 会渲染出
  // 一个空白列），并且当第一个变体本身也没有结果行时拒绝构建，
  // 而不是用一个只有表头的文件覆盖掉完好的 trajectory/scores.tsv。
  for (let i = variants.length - 1; i > 0; i--) {
    const v = variants[i];
    if (Object.keys(rows[v]).length) continue;
    warnings.push(v + ': zero result rows - dropping (run not started or results.jsonl missing/empty)');
    variants.splice(i, 1);
  }
  if (!Object.keys(rows[variants[0]]).length)
    throw new Error(variants[0] + '/ has no result rows under ' + flow + ' - nothing to report'
      + (skippedHardLinks.length ? ' (not read, second hard link: ' + skippedHardLinks.map(p => p.slice(flow.length + 1)).join(', ') + ' - replace with plain copies if they are yours)' : ''));

  const header = Object.create(null);
  for (const v of variants) {
    const vdir = join(flow, v);
    const change = readText(join(vdir, 'change.md')).split('\n').find(l => l.trim()) || '';
    const summary = readJSON(join(vdir, 'summary.json'), {}) || {};
    // 模型：优先使用 summary.json，否则取最常见的 row.model（即应用调用时所用的模型）。
    const tally = Object.create(null);
    for (const reps of Object.values(rows[v])) for (const r of reps) if (typeof r.model === 'string') tally[r.model] = (tally[r.model] || 0) + 1;
    const rowModel = Object.entries(tally).sort((a, b) => b[1] - a[1])[0]?.[0] || '';
    header[v] = { change: change.replace(/^#+\s*/, ''), model: summary.model || rowModel, errors: countErrors(vdir) };
  }

  // 指标：优先使用 _state.json `metrics`（或旧版的 `criteria` 键），
  // 保留每个已声明的 `kind`；否则从评分键推断。primary 为
  // 第一个已声明或推断出的 binary 指标，否则取第一个——这与
  // 完整构建器的 lib/adapter.mjs 所做选择相同，因此两个构建器
  // 在同一 flow 上报告同一指标的数字。
  const metricsCfg = state.metrics || state.criteria;
  const declared = (Array.isArray(metricsCfg) ? metricsCfg : [])
    .map(m => (typeof m === 'string' ? { id: m } : { id: m?.id, kind: m?.kind }))
    .filter(m => m.id);
  const metrics = declared.length ? declared : inferMetrics(rows, variants);
  if (!metrics.length) metrics.push({ id: 'score', kind: 'float' });
  const primary = (metrics.find(m => m.kind === 'binary') || metrics[0]).id;

  // 用例：各变体 id 的并集，按首次出现顺序排列。
  const ids = [];
  const seenId = new Set();
  for (const v of variants) for (const pid of Object.keys(rows[v])) if (!seenId.has(pid)) { seenId.add(pid); ids.push(pid); }

  const okReps = reps => reps.filter(r => r.status == null || r.status === 'ok');
  const caseMean = (reps, m) => {
    const vals = okReps(reps).map(r => coerceScores(r.grade)[m]).filter(isNum);
    return vals.length ? vals.reduce((s, x) => s + x, 0) / vals.length : null;
  };
  const cases = ids.map(pid => {
    const first = variants.map(v => rows[v][pid]?.[0]).find(Boolean) || {};
    const tags = Array.isArray(first.tags) ? first.tags.map(String) : [];
    const per = {};
    for (const v of variants) {
      const reps = rows[v][pid] || [];
      per[v] = {
        mean: caseMean(reps, primary),
        reps: reps.length,
        truncated: reps.filter(r => r.status === 'truncated').length,
        traces: reps.map((r, k) => {
          // 仅链接到此变体 traces/ 目录下的直接文件：
          // id 和 rep 来自 results.jsonl（属于数据，不可信），因此
          // 拼接后的路径不得解析到其他位置，并且符号链接的
          // trace 不得变成指向树外的链接。保留 rep
          // 编号，以便链接标签与其指向的文件一致，即使
          // 更早的 rep 没有 trace。对于 rep 0，也接受扁平结构的
          // traces/<id>.json（单 rep 运行器可能会写入该文件，完整构建器
          // 也将其读作 rep 0）。
          // href 由浏览器按 URL 语义解析，而非
          // 文件系统语义：将 id 限制在脚手架路径安全的
          // 字符集内（使 `#`、`?`、`\\`、`%` 和分隔符永远不会进入
          // 链接），并要求 rep 为整数，此外还需满足上面的 traceDirOk
          // 解析路径检查和下面的词法检查。
          if (!traceDirOk[v]) return null;
          const rep = r.rep ?? k;
          if (!/^[A-Za-z0-9_.-]+$/.test(pid) || /^\.+$/.test(pid)) return null;
          if (!Number.isInteger(+rep) || +rep < 0) return null;
          const stems = +rep === 0 ? [pid + '_rep' + rep, pid] : [pid + '_rep' + rep];
          for (const stem of stems) {
            const rel = v + '/traces/' + stem + '.json';
            const abs = resolve(flow, rel);
            if (dirname(abs) !== join(flow, v, 'traces')) return null;
            // 硬链接的 trace 与符号链接的一样，都不属于我们。
            const ls = lstatSync(abs, { throwIfNoEntry: false });
            if (ls?.isFile() && !(ls.nlink > 1)) return { rep, rel };
          }
          return null;
        }).filter(Boolean),
      };
    }
    return { id: pid, split: splitOf[pid] || '', tags, prompt: String(first.prompt ?? ''), per };
  });

  // 各变体聚合：按 split 计算有值用例的均值。
  const agg = {};
  for (const v of variants) {
    const all = cases.map(c => c.per[v].mean).filter(isNum);
    const test = cases.filter(c => c.split === 'test').map(c => c.per[v].mean).filter(isNum);
    const m = xs => (xs.length ? xs.reduce((s, x) => s + x, 0) / xs.length : null);
    agg[v] = { all: m(all), n: all.length, test: m(test), nTest: test.length,
      truncated: cases.reduce((s, c) => s + c.per[v].truncated, 0) };
  }

  // trajectory/scores.tsv——与完整构建器的结构相同。
  mkdirNoFollow(join(flow, 'trajectory'), flowRoot);
  const tsv = [['id', 'split', ...variants].join('\t')];
  for (const c of cases) tsv.push([tsvCell(c.id), tsvCell(c.split || 'all'), ...variants.map(v => fmt(c.per[v].mean))].join('\t'));
  writeNoFollow(join(flow, 'trajectory', 'scores.tsv'), tsv.join('\n') + '\n', flowRoot);

  // _state.json 的 `best` 是 {round, test_score}；将该轮次映射为变体
  // 名称，方式与完整构建器相同（0 = baseline），并在
  // 命名变体不在磁盘上时将其丢弃。
  let best = null;
  if (Number.isInteger(state.best?.round)) {
    best = state.best.round === 0 ? 'baseline' : 'v' + state.best.round;
    if (!variants.includes(best)) best = null;
  }

  for (const p of new Set(skippedHardLinks))
    warnings.push(p.slice(flow.length + 1) + ' has a second hard link - not read; replace it with a plain copy if it is yours');
  const html = render({ flow, variants, header, agg, cases, primary, metrics: metrics.map(m => m.id), warnings, best });
  writeNoFollow(join(flow, 'report.html'), html, flowRoot);
  return { variants: variants.length, cases: cases.length, warnings };
}

function render({ flow, variants, header, agg, cases, primary, metrics, warnings, best }) {
  const hasSplit = cases.some(c => c.split);
  const hasTest = variants.some(v => agg[v].nTest > 0);
  const th = (label, key) => '<th data-k="' + esc(key) + '">' + esc(label) + '</th>';

  const variantRows = variants.map(v => {
    const h = header[v], a = agg[v];
    const err = h.errors.total
      ? h.errors.total + ' (' + Object.entries(h.errors.byClass).map(([k, n]) => esc(k) + ' ' + n).join(', ') + ')'
      : '0';
    return '<tr' + (best === v ? ' class="best"' : '') + '><td>' + esc(v) + (best === v ? ' <span class="pill">best</span>' : '') + '</td>'
      + '<td>' + esc(h.change) + '</td><td>' + esc(h.model) + '</td>'
      + '<td class="num">' + fmt(a.all) + '</td><td class="num">' + a.n + '</td>'
      + (hasTest ? '<td class="num">' + fmt(a.test) + '</td><td class="num">' + a.nTest + '</td>' : '')
      + '<td class="num">' + a.truncated + '</td><td>' + err + '</td></tr>';
  }).join('\n');

  const caseRows = cases.map(c => {
    const cells = variants.map(v => {
      const p = c.per[v];
      const links = p.traces.map(t => '<a href="' + esc(t.rel) + '">rep' + esc(t.rep) + '</a>').join(' ');
      return '<td class="num" data-v="' + fmt(p.mean) + '">' + fmt(p.mean)
        + (p.truncated ? ' <span class="pill warn">' + p.truncated + ' truncated</span>' : '')
        + (links ? '<div class="links">' + links + '</div>' : '') + '</td>';
    }).join('');
    const prompt = c.prompt.length > 600 ? c.prompt.slice(0, 600) + '...' : c.prompt;
    return '<tr><td class="id">' + esc(c.id) + '</td>'
      + (hasSplit ? '<td>' + esc(c.split) + '</td>' : '')
      + '<td>' + c.tags.map(t => '<span class="pill">' + esc(t) + '</span>').join(' ') + '</td>'
      + cells
      + '<td class="prompt"><details><summary>' + esc(prompt.split('\n')[0].slice(0, 80)) + '</summary><pre>' + esc(prompt) + '</pre></details></td></tr>';
  }).join('\n');

  const warn = warnings.length
    ? '<section class="warnings"><h2>Warnings</h2><ul>' + warnings.map(w => '<li>' + esc(w) + '</li>').join('') + '</ul></section>'
    : '';

  return '<!DOCTYPE html>\n<html lang="en"><head><meta charset="utf-8">'
    + '<meta name="viewport" content="width=device-width, initial-scale=1">'
    + '<title>' + esc(flow.split(/[\\/]/).pop()) + ' - eval report</title>'
    + '<style>' + CSS + '</style></head><body>'
    + '<header><h1>' + esc(flow.split(/[\\/]/).pop()) + '</h1>'
    + '<p class="meta">' + variants.length + ' variant' + (variants.length === 1 ? '' : 's') + ' &middot; ' + cases.length + ' cases'
    + ' &middot; primary metric <code>' + esc(primary) + '</code>'
    + (metrics.length > 1 ? ' (also: ' + metrics.filter(m => m !== primary).map(esc).join(', ') + ')' : '')
    + ' &middot; generated ' + new Date().toISOString().slice(0, 19).replace('T', ' ') + ' UTC'
    + ' &middot; lite report (no transcripts inlined; click rep links)</p></header>'
    + '<section><h2>Variants</h2><table><thead><tr>' + th('variant', 's') + th('change', 's') + th('model', 's')
    + th('mean ' + primary, 'n') + th('cases', 'n')
    + (hasTest ? th('test mean', 'n') + th('test cases', 'n') : '')
    + th('truncated', 'n') + th('failed attempts', 's') + '</tr></thead><tbody>' + variantRows + '</tbody></table></section>'
    + '<section><h2>Cases</h2><p class="hint">Click a column header to sort. Per-case values are the mean of <code>' + esc(primary) + '</code> over status-ok reps.</p>'
    + '<table id="cases"><thead><tr>' + th('id', 's') + (hasSplit ? th('split', 's') : '') + th('tags', 's')
    + variants.map(v => th(v, 'n')).join('') + th('prompt', 's') + '</tr></thead><tbody>' + caseRows + '</tbody></table></section>'
    + warn
    + '<script>' + SORT_JS + '</script></body></html>\n';
}

const CSS = [
  ':root{color-scheme:light dark;--fg:#1a1a1a;--bg:#fff;--muted:#666;--line:#ddd;--pill:#eee;--warn:#b45309;--best:#ecfdf5}',
  '@media(prefers-color-scheme:dark){:root{--fg:#e6e6e6;--bg:#121212;--muted:#9a9a9a;--line:#333;--pill:#2a2a2a;--warn:#f59e0b;--best:#0f2a1f}}',
  'body{font:14px/1.45 system-ui,-apple-system,Segoe UI,Roboto,sans-serif;color:var(--fg);background:var(--bg);margin:0;padding:24px;max-width:1400px}',
  'h1{font-size:22px;margin:0 0 4px}h2{font-size:16px;margin:28px 0 8px}.meta,.hint{color:var(--muted);margin:0 0 8px}',
  'table{border-collapse:collapse;width:100%}th,td{border-bottom:1px solid var(--line);padding:6px 8px;text-align:left;vertical-align:top}',
  'th{cursor:pointer;user-select:none;white-space:nowrap}th.asc:after{content:" \\25B4"}th.desc:after{content:" \\25BE"}',
  'td.num{text-align:right;font-variant-numeric:tabular-nums;white-space:nowrap}td.id{font-family:ui-monospace,SFMono-Regular,Menlo,monospace;white-space:nowrap}',
  '.pill{display:inline-block;background:var(--pill);border-radius:10px;padding:0 8px;font-size:12px}.pill.warn{color:var(--warn)}',
  'tr.best td{background:var(--best)}.links{font-size:12px}.links a{margin-right:6px}',
  'td.prompt{max-width:520px}details summary{cursor:pointer;color:var(--muted)}pre{white-space:pre-wrap;font-size:12px;margin:6px 0 0}',
  '.warnings{color:var(--warn)}code{font-family:ui-monospace,SFMono-Regular,Menlo,monospace}',
].join('');

const SORT_JS = [
  'document.querySelectorAll("th[data-k]").forEach(function(th){th.addEventListener("click",function(){',
  'var t=th.closest("table"),tb=t.tBodies[0],i=Array.prototype.indexOf.call(th.parentNode.children,th);',
  'var asc=!th.classList.contains("asc");t.querySelectorAll("th").forEach(function(h){h.classList.remove("asc","desc")});',
  'th.classList.add(asc?"asc":"desc");var num=th.dataset.k==="n";',
  'var rows=Array.prototype.slice.call(tb.rows);rows.sort(function(a,b){var x=a.cells[i],y=b.cells[i];',
  'var u=num?parseFloat("v" in x.dataset?x.dataset.v:x.textContent):x.textContent.trim().toLowerCase();',
  'var w=num?parseFloat("v" in y.dataset?y.dataset.v:y.textContent):y.textContent.trim().toLowerCase();',
  'if(num){if(isNaN(u))u=-Infinity;if(isNaN(w))w=-Infinity}return (u<w?-1:u>w?1:0)*(asc?1:-1)});',
  'rows.forEach(function(r){tb.appendChild(r)})})});',
].join('');

const arg = process.argv[2];
if (!arg || arg === '-h' || arg === '--help') {
  eprint('usage: node build-report-lite.mjs <flow-dir>   (e.g. .claude/hillclimb/<flow>/)');
  process.exit(arg ? 0 : 2);
}
try {
  const { variants, cases, warnings } = build(arg);
  for (const w of warnings) eprint('warning: ' + w);
  eprint('wrote ' + join(resolve(arg), 'report.html') + ' (' + variants + ' variants, ' + cases + ' cases) and trajectory/scores.tsv');
} catch (e) {
  eprint('build-report-lite: ' + (e?.message || e));
  process.exit(1);
}
