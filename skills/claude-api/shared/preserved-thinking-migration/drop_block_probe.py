#!/usr/bin/env python3
# 本文件基于 Anthropic Skills 进行简体中文本地化。
"""drop_block_probe.py -- 在启用保留思考控制的情况下，通过 Messages API 重放捕获的对话，
并报告 API 丢弃了哪些内容以及丢弃的原因。

无需额外依赖（Python 3.8+，仅使用 urllib）。凭据从环境变量中读取：
ANTHROPIC_API_KEY（作为 x-api-key 发送）或 ANTHROPIC_AUTH_TOKEN（作为 "Authorization: Bearer ..." 发送，
例如通过 OAuth 登录获得的短期令牌）。如果两者均已设置，则仅发送令牌，
因为 API 要求每个请求只提供一个凭据。此脚本不会打印凭据
本身。如果响应原样返回了发送时长度为 8 个字符或以上的凭据，
脚本会用 "[credential not shown]" 替换它。更短的副本、部分副本或重新编码后的副本仍可能出现在
终端和 --json 文件中。

    python3 drop_block_probe.py capture.jsonl --yes            # 以 drop_block 模式重放（省略 --yes 时仅生成计划）
    python3 drop_block_probe.py capture.jsonl --yes --mode error   # 显式报错模式（预计返回 HTTP 400）
    python3 drop_block_probe.py captures/ --yes                # 每个 *.jsonl 文件包含一段对话
    python3 drop_block_probe.py captures/ --yes --count-tokens # 先通过 token 计数端点免费检查一遍
    python3 drop_block_probe.py capture.jsonl --dry-run        # 验证捕获记录，不发送请求
    python3 drop_block_probe.py capture.jsonl --json out.json  # 同时输出机器可读的结果
    python3 drop_block_probe.py --self-test --model <model-id> --yes # 发送三个极小的实际请求（费用为几美分）。如果检查未运行，则以状态码 1 退出

仅支持第一方 API。探测脚本调用 Claude API（POST /v1/messages）。
在 Amazon Bedrock 或 Google Cloud Vertex AI 上获取的捕获记录无法在此重放，因为这些平台的请求结构、
身份验证方式以及各模型对这些控制的支持情况有所不同。请在相应平台上运行该账户自己的客户端，
并从其响应中读取 input_transformations。

请使用捕获记录所属的同一组织的密钥（可以使用专用密钥或工作区。使用其他组织的密钥
重放捕获记录时，无法获得诊断结果）。捕获记录包含最终用户的
内容，应放在代码仓库之外。分享 --json 的输出前，
请先在其中搜索密钥或令牌的片段（服务端可能会返回其中一部分）。请勿分享捕获记录，并在
工作完成后删除这些记录。默认跳过不重放任何思考块的请求
（这类请求不会在检查中失败）。使用 --include-no-thinking 也会发送这类请求。

捕获格式如下。每份文件记录一段
对话，按测试框架发送请求的顺序，每行存放一个请求体（目录中每段对话各占一个文件）。每行也可以采用封装格式
{"conversation_id": "...", "headers": {"anthropic-beta": "..."}, "request": {...}}，这样多个
对话可以共用一个文件，捕获记录也会保留自身的 beta 值（这些值会合并到
探测脚本发送的 anthropic-beta 值中）。
助手轮次必须包含 API 原样返回的思考块（包括
签名），因为 API 会检查这些数据。来自其他组织流量的捕获记录
无法通过重放获得有意义的结果，因为 API 只诊断由你所在组织创建的块。

探测脚本会在每个请求中将 thinking-binding-controls-2026-08-01 纳入 anthropic-beta 的值
（同时纳入 --beta 的值及捕获记录自身的值），并设置 thinking.block_binding.prefix_mismatch_behavior = --mode、
max_tokens = --max-tokens（默认值为 16。API 会在输出第一个 token 之前作出判定，因此
无需生成回复，重放成本也较低），并关闭 stream，除非指定了 --stream。如果
捕获记录的 block_binding 下出现了表示不匹配行为的字段的其他拼写，脚本会将其移除，
以确保只发送文档中规定的字段名。如果请求没有思考配置，脚本会在发送时添加 {type: adaptive}（在支持保留思考的模型上，
API 本来就会采用这种配置，而且思考配置位于比较的前缀之外）。如果请求
使用了 {type: enabled}、{type: between_tools} 或 {type: disabled}，脚本也会出于同样的原因将其改写为 adaptive（即使请求关闭了思考，
检查仍会覆盖对话历史中已有的思考块）。对于每个
声明了工具的请求，探测脚本都会将 tool_choice 设为 none（该字段位于比较的前缀之外），以确保
重放期间服务端工具和测试框架自己的工具均不会运行。脚本始终保留
捕获记录中的工具，因为工具集合本身也会参与比较。脚本将 temperature 设为 1，并移除 top_p / top_k（启用
思考的请求不接受这两个参数）。每项此类更改都会以 "shaped:" 注记打印出来。省略
--yes 时，脚本不会发送任何请求。--count-tokens 通过 /v1/messages/count_tokens 重放请求，该端点会免费执行相同的对话检查
（在 --mode error 模式下，HTTP 400 表示检查失败。HTTP 200 响应不包含 input_transformations，因此由
模型切换或其他账户的块引起且未触发错误的丢弃不会在此显示）。

各轮次的状态包括 BREAK（前缀检查导致丢弃或拒绝）、ok（已重放思考块，未丢弃任何块）、
none（请求未重放任何思考块，因此不会在检查中失败）、model（仅发生模型检查导致的丢弃，原因是
模型切换而非前缀修改）、WARN（探测脚本未归类的丢弃原因）、HTTP nnn / N/A
（未评估）。退出状态码 0 表示没有检查失败，1 表示无法得出结论，2 表示至少有一次检查失败。这些状态码不按严重程度排序。

脚本为每个请求记录 HTTP 状态、input_transformations 中的每个条目、
anthropic-thinking-prefix-mismatch 响应头（如果 API 返回了该响应头）、请求 ID、usage，以及
客户端为参与比较的三个部分计算的摘要（system、tools，以及每个
重放的思考块之前的 messages），因此即使没有该响应头，也能找到摘要发生变化的请求。
model_binding_mismatch 条目表示当前模型无法读取其他模型生成的块，原因是模型
切换而非前缀修改。此类条目与前缀检查失败分别计数，各轮次记为 model_drops，各对话
记为 model_drop_turns。在两种模式下，这类条目都不会导致请求失败。

按对话记录：首次因 prefix_binding_mismatch 丢弃块的请求（轮次）、每个请求中新
丢弃的块数（以被丢弃块的 signature 或脱敏块的 data 为键，
从实际发送的请求体中查找，因为截断历史记录时路径会变化。路径
仍保留在记录中）、去重后的丢弃块总数（丢失的推理轮次数），以及
观察到的诊断模式。状态码既非 200，也非带有“bound to a
different conversation”提示的 400 时，该请求不予评测（例如 401、重试耗尽后仍返回的 429、网络
错误等）。报告会注明该请求未评测。只要有任何请求未评测，整个对话就会被标记为
无法得出结论，并且不计入中断比例。状态码为 200 但响应体中完全没有 input_transformations
键时，也不予评测，因为检查从未接收到该请求（例如网关移除了 beta
请求头，或所用接口不具备相关控制功能）。带有 thinking_mismatch_allowed
条目的 200 响应也不予评测。探针在每次重放时都会设置 thinking.block_binding，而设置了该字段的请求
绝不会收到这种条目。这说明该字段在传输途中被移除（例如网关或代理重建了
请求体），检查因而只记录结果。若 200 响应中所有块都仅因 organization_binding_mismatch 被丢弃，也不予评测。
这些块由另一个账户生成，因此在前缀检查之前就已被丢弃（例如使用了另一个账户的重放密钥，
或测试框架在不同账户之间转移了同一对话）。退出状态码：0 表示未发现中断，1 表示无法得出结论或发生错误，
2 表示发现中断。--json 会在首次请求前验证，并在每次请求后写入，因此
路径无效时不会产生费用，程序崩溃时也不会丢失任何结果。

重放会产生实际费用。每个重放请求都会计费（按输入 token 计费，回复长度设有上限）。请使用
一小部分数据。--max-requests 限制重放规模，--dry-run 输出输入 token 估算值供审批。
重放不会运行应用程序自己的工具（采集记录中已有这些工具的结果），而且
服务端工具（网页搜索、代码执行、MCP 连接器）也无法运行，因为
探针会对每个声明了工具的重放请求将 tool_choice 设为 none。切勿为达到同样的目的而从
采集记录中移除工具，因为工具集合也会参与比较。
"""
import argparse
import glob
import hashlib
import http.client
import json
import os
import re
import socket
import sys
import time
import urllib.error
import urllib.parse
import urllib.request

# 当 stdout/stderr 重定向到管道时（例如由工具运行器启动时），Windows 上的 CPython 使用
# ANSI 代码页和 errors="strict" 进行编码，因此只要出现一个该代码页无法表示的字符（例如摘录中的表情符号），
# 运行就会在报告输出到一半时中止。输出时绝不能抛出异常。
for _stream in (sys.stdout, sys.stderr):
    try:
        _stream.reconfigure(errors="backslashreplace")
    except (AttributeError, ValueError):  # 替代对象并非 TextIOWrapper，无需配置
        pass

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
try:
    import prefix_diff  # 可选的同级模块，提供用于摘要计算和 --dry-run 成对比较的规范形式
except Exception:  # pragma: no cover
    prefix_diff = None

BINDING_BETA = "thinking-binding-controls-2026-08-01"
# create 请求中 token 计数端点不接受的字段（该端点会拒绝未知字段）。
COUNT_TOKENS_EXCLUDED = ("max_tokens", "stream", "temperature", "top_p", "top_k", "stop_sequences", "metadata",
                         "service_tier")   # 计数端点会拒绝仅适用于 create 的字段，其余内容按捕获时的原样发送
# input_transformations 中公开的条目类型，写法与传输格式示例一致。
# 当 beta 请求头存在但
# thinking.block_binding 未设置时，会写入仅用于记录的条目（thinking_mismatch_allowed）。设置了该字段的请求绝不会收到这类条目，而探针
# 会在每次重放时设置该字段，因此如果重放收到这类条目，就证明该字段在到达检查环节前已被移除。
DROPPED_ENTRY = {"type": "thinking_dropped"}
ALLOWED_ENTRY = {"type": "thinking_mismatch_allowed"}
PREFIX_HEADER = "anthropic-thinking-prefix-mismatch"
DEFAULT_BASE_URL = os.environ.get("ANTHROPIC_BASE_URL", "").strip() or "https://api.anthropic.com"
RETRY_STATUSES = {408, 409, 429, 529, 500, 502, 503, 504}
NOT_SHOWN = "[credential not shown]"
# 跳过较短的值，因为如果将 "x" 之类的占位密钥发送给会添加真实密钥的网关，
# 该占位值就可能匹配响应 JSON 中的内容。
MIN_HIDDEN_LENGTH = 8
REDIRECTS = (301, 302, 303, 307, 308)
REDIRECT_HINT = "a redirect, which this script does not follow: set --base-url to the final address"
# 各个有文档说明的流内 SSE 错误类型所对应的 HTTP 状态码。流式请求可以
# 先返回 200，再在 message_start 之前以错误事件失败（即
# 429/529 的流式形式），重试循环和错误处理都必须将其视为失败。
STREAM_ERROR_STATUSES = {"invalid_request_error": 400, "authentication_error": 401, "permission_error": 403,
                         "not_found_error": 404, "request_too_large": 413, "rate_limit_error": 429,
                         "api_error": 500, "overloaded_error": 529}


# ----------------------------------------------------------------------------- 捕获数据加载


def iter_lines(path):
    with open(path, "r", encoding="utf-8") as f:
        for n, line in enumerate(f, 1):
            line = line.strip()
            if line:
                try:
                    yield n, json.loads(line)
                except ValueError as e:
                    raise SystemExit("%s:%d: not valid JSON (%s)" % (path, n, e))


def load_capture(path):
    """返回一个有序字典，将 conversation_id 映射到由 (label, body) 组成的列表。"""
    convs, skipped_compaction = {}, []
    files = sorted(glob.glob(os.path.join(path, "*.jsonl"))) if os.path.isdir(path) else [path]
    if not files:
        raise SystemExit("no *.jsonl files under %s" % path)
    for fpath in files:
        base = os.path.splitext(os.path.basename(fpath))[0]
        for n, obj in iter_lines(fpath):
            hdrs = {}
            if isinstance(obj, dict) and "request" in obj and isinstance(obj["request"], dict):
                # 仅使用文档中说明的 conversation_id 进行分组（规则与
                # prefix_diff.load_requests 相同）。在某些捕获数据中，外层对象的 id 是每个请求的标记，在另一些
                # 捕获数据中则是关联键，因此它始终不参与分组。
                cid = str(obj["conversation_id"]) if obj.get("conversation_id") else base
                body = obj["request"]
                hdrs = {k.lower(): v for k, v in (obj.get("headers") or {}).items()} if isinstance(obj.get("headers"), dict) else {}
            else:
                cid, body = base, obj
            if not isinstance(body, dict) or "messages" not in body:
                raise SystemExit("%s:%d is not a Messages API request body" % (fpath, n))
            if isinstance(body.get("compaction"), dict):
                # 这是一个压缩请求（beta compact-2026-09-04，判断方式与 prefix_diff.is_compaction_request 相同）。
                # 重放它会付费生成一份摘要，无法测试对话轮次，而它返回的 200 会被计为该轮通过。
                skipped_compaction.append("%s:%d" % (os.path.basename(fpath), n))
                continue
            convs.setdefault(cid, []).append(("%s:%d" % (os.path.basename(fpath), n), body, hdrs))
    if skipped_compaction:
        sys.stderr.write("skipped %d compaction request(s) (top-level compaction field), not conversation turns: %s\n"
                         % (len(skipped_compaction), ", ".join(skipped_compaction)))
    return convs


def count_thinking(body):
    n = 0
    for m in body.get("messages", []):
        c = m.get("content")
        if isinstance(c, list):
            n += sum(1 for b in c if isinstance(b, dict) and b.get("type") in ("thinking", "redacted_thinking"))
    return n


def estimate_input_tokens(body):
    """供审批参考的输入 token 粗略估算值为 JSON 字节数 / 4（不含图像）。"""
    slim = json.loads(json.dumps(body))
    for m in slim.get("messages", []):
        if isinstance(m.get("content"), list):
            for b in m["content"]:
                if isinstance(b, dict) and b.get("type") in ("image", "document") and isinstance(b.get("source"), dict):
                    b["source"] = {"type": b["source"].get("type")}
    return len(json.dumps(slim)) // 4


def resolve_block(body, path):
    """messages.{i}.content.{j} 指向实际发送的请求体中的块。找不到该块时返回 None。"""
    try:
        parts = path.split(".")
        if parts[0] != "messages" or parts[2] != "content":
            return None
        m = body["messages"][int(parts[1])]
        c = m.get("content")
        return c[int(parts[3])] if isinstance(c, list) else None
    except (KeyError, IndexError, ValueError, TypeError):
        return None


def block_key(block, path):
    """用于跨请求稳定识别 thinking 块的标识是其 signature（thinking）或 data
    （redacted_thinking）。只有在别无选择时才使用路径。"""
    h = lambda s: hashlib.sha256(s.encode("utf-8")).hexdigest()[:16]
    if isinstance(block, dict):
        if block.get("type") == "thinking" and block.get("signature"):
            return "sig:" + h(block["signature"])
        if block.get("type") == "redacted_thinking" and block.get("data"):
            return "data:" + h(block["data"])
    return "path:" + path


def digests(body):
    """在客户端计算参与比较的各部分的摘要，包括 system、tools 以及每个重放的
    thinking 块之前的 messages。若可用，则采用 prefix_diff 的规范形式。"""
    h = lambda s: hashlib.sha256(s.encode("utf-8")).hexdigest()[:16]
    if prefix_diff is not None:
        sysd = h(prefix_diff.fp(prefix_diff.canon_system(body.get("system"))))
        inline, deferred, refd = prefix_diff.canon_tools(body.get("tools"), body.get("messages"))
        toolsd = h(prefix_diff.fp(inline))
        raw_msgs, start = prefix_diff.from_compaction(body.get("messages"))   # 检查从最后一个压缩块重新开始
        msgs = prefix_diff.canon_messages(raw_msgs)
        before = []
        acc = []
        for i, x in enumerate(msgs):
            if x["sigs"]:
                before.append({"path": "messages.%d" % (i + (start or 0)), "digest": h(prefix_diff.fp(acc))})
            acc.append(x["msg"])
        return {"system": sysd, "tools": toolsd, "messages_before_thinking": before}
    j = lambda o: json.dumps(o, sort_keys=True, separators=(",", ":"))
    return {"system": h(j(body.get("system"))), "tools": h(j(body.get("tools"))), "messages_before_thinking": []}


def validate(convs):
    """执行结构检查，返回问题列表（每项为字符串）。"""
    problems = []
    for cid, reqs in convs.items():
        for label, body, hdrs in reqs:
            for name in hdrs:
                low = str(name).lower()
                if any(w in low for w in ("key", "authorization", "token", "secret", "cookie")):
                    problems.append("%s: the capture wrapper carries a %s header that looks like a credential -- remove credentials "
                                    "from captures (the probe never sends or prints them; only anthropic-beta is read)" % (label, name))
            if not body.get("model"):
                problems.append("%s: no model" % label)
            for srv in body.get("mcp_servers") or []:
                if isinstance(srv, dict) and srv.get("authorization_token"):
                    problems.append("%s: mcp_servers[%s] carries an authorization_token -- the probe sends it as the harness did (the "
                                    "connector's tool list is part of what the check compares, so it cannot be removed); use a "
                                    "test-scoped token in the capture and rotate it afterwards" % (label, srv.get("name")))
                    break
            for i, m in enumerate(body.get("messages", [])):
                c = m.get("content")
                if isinstance(c, list):
                    for j, b in enumerate(c):
                        if isinstance(b, dict) and b.get("type") == "thinking" and not b.get("signature"):
                            problems.append("%s: messages.%d.content.%d thinking block has no signature (the API needs the signature it returned)" % (label, i, j))
        if prefix_diff is not None:
            for (la, a, _ha), (lb, b, _hb) in zip(reqs, reqs[1:]):
                r = prefix_diff.diff_pair(a, b)
                if r["verdict"] == "chain-warning":
                    problems.append("%s -> %s: %s" % (la, lb, "; ".join(r.get("thinking_notes", []))))
                if r["verdict"] == "mismatch":
                    problems.append("%s -> %s: prefix edit in the capture itself (%s) -- expected if this is the harness under test, "
                                    "but a capture that was hand-edited will be diagnosed as such" % (la, lb, prefix_diff.header_line(r)))
    return problems


# ----------------------------------------------------------------------------- 请求构造


def prepare(body, mode, model=None, stream=False, max_tokens=16):
    """返回（调整后的请求体，说明）。仅修改参与比较的前缀以外的字段，
    包括 model（按需修改）、thinking 配置、block_binding、max_tokens、stream、tool_choice 以及
    thinking 请求不接受的采样参数。system、tools 和 messages 按采集时的原样发送。"""
    notes = []
    b = json.loads(json.dumps(body))  # 深拷贝
    if model:
        b["model"] = model
    th = b.get("thinking")
    if not isinstance(th, dict):
        # 在支持保留思考的模型上，没有 thinking 键的请求本身就会使用自适应思考，
        # 而且 thinking 配置位于参与比较的前缀之外，因此添加该配置不会影响任何判定结果。
        th = {"type": "adaptive"}
        notes.append("no thinking configuration in the capture: sent with {type: adaptive} (outside the compared prefix)")
    bb = th.get("block_binding")
    if th.get("type") == "enabled":
        # 仅接受自适应思考的模型会拒绝指定预算的配置形式。所有运行该
        # 检查的环境都接受 adaptive，而且该配置位于参与比较的前缀之外。
        th = {"type": "adaptive"}
        notes.append("thinking {type: enabled} rewritten to {type: adaptive} (budget_tokens dropped; outside the compared prefix)")
    if th.get("type") == "between_tools":
        # 将 block_binding 与这种 thinking 类型搭配使用会返回 400（只有与 adaptive 搭配才会被接受），而且 thinking
        # 配置位于参与比较的前缀之外，因此重放请求会使用 adaptive 发送。
        th = {"type": "adaptive"}
        notes.append("thinking {type: between_tools} rewritten to {type: adaptive} (block_binding is a 400 with between_tools; outside the compared prefix)")
    if th.get("type") == "disabled":
        # 请求关闭思考时，检查仍会覆盖历史记录中已有的思考块，
        # 而这种类型与 block_binding 搭配使用也会返回 400，因此重放请求会使用 adaptive 发送。对于未重放
        # 任何思考块的请求，无论 thinking 类型是什么，调用方都会跳过。
        th = {"type": "adaptive"}
        notes.append("thinking {type: disabled} rewritten to {type: adaptive} (block_binding is a 400 with disabled; outside the compared prefix)")
    if not isinstance(bb, dict):
        bb = {}
    removed = [k for k in bb if k != "prefix_mismatch_behavior"]
    for k in removed:
        bb.pop(k)                               # 仅发送文档中说明的键
    if removed:
        notes.append("removed undocumented block_binding key(s) %s" % removed)
    bb["prefix_mismatch_behavior"] = mode
    th["block_binding"] = bb
    b["thinking"] = th
    # 启用思考的请求会拒绝 temperature != 1、top_p 和 top_k，这些参数均不属于参与比较的前缀。
    if b.get("temperature") not in (None, 1, 1.0):
        b["temperature"] = 1
        notes.append("temperature set to 1 (required with a thinking configuration)")
    for k in ("top_p", "top_k"):
        if k in b:
            b.pop(k)
            notes.append("%s removed (rejected with a thinking configuration)" % k)
    # 重放期间不得运行任何工具，包括服务端工具和测试框架自身的工具。tool_choice 位于参与比较的
    # 前缀之外，因此可以在每个声明了工具或 MCP 服务器的请求中将其安全地设为 "none"。切勿从捕获数据中移除工具
    # （工具集合确实会参与比较，移除其中一个就会导致请求因 tool_set_changed 而中断）。
    if b.get("tools") or b.get("mcp_servers"):   # 连接器工具在服务端声明，因此仅声明 mcp_servers 也算声明了工具
        prior = b.get("tool_choice")
        b["tool_choice"] = {"type": "none"}
        if isinstance(prior, dict) and prior.get("type") in ("any", "tool"):
            notes.append("forced tool_choice %s replaced by none (no tool runs during a replay)" % prior.get("type"))
    # mcp_servers 保持捕获时的原样。API 会在服务端获取连接器的工具列表，这些工具
    # 属于用于比较的工具集，因此移除该条目会被判定为一次 tool_set_changed 中断，尽管测试框架
    # 从未造成这种中断。如果该条目带有 authorization_token，validate() 会发出警告（该值会按测试框架
    # 发送时的原样发出）。将 tool_choice 设为 none 可阻止调用连接器的工具。
    if max_tokens:
        b["max_tokens"] = max_tokens
    b["stream"] = bool(stream)
    return b, notes



def stream_error(body, status, raw):
    """返回状态码为 200 的流式响应中在任何
    message_start 之前收到的带内 SSE 错误事件的 error 对象，否则返回 None。message_start 之后出现错误，说明流在检查已接收到
    请求后中断，因此交由 parse_body 处理。"""
    if status != 200 or not (isinstance(body, dict) and body.get("stream")):
        return None
    for line in raw.decode("utf-8", errors="replace").split("\n"):
        if not line.startswith("data:"):
            continue
        try:
            ev = json.loads(line[5:].strip())
        except ValueError:
            continue
        if not isinstance(ev, dict):
            continue
        if ev.get("type") == "message_start":
            return None
        if ev.get("type") == "error":
            err = ev.get("error")
            return err if isinstance(err, dict) else {}
    return None


def hide_credentials(raw, headers, sent):
    """替换 raw 和 headers 中每一处已发送凭据，无论它以发送时的原样出现，还是以 JSON 转义形式出现。
    每个响应都会先经过此处处理，然后才读取其中的任何字段。"""
    for value in sent.values():
        secret = value.split(" ")[-1]   # 缺少 "Bearer " 前缀的令牌
        if len(secret) >= MIN_HIDDEN_LENGTH:
            escaped = json.dumps(secret)[1:-1]
            for form in (secret, escaped, escaped.replace("/", "\\/")):
                raw = raw.replace(form.encode("ascii"), NOT_SHOWN.encode("ascii"))
                headers = {k: v.replace(form, NOT_SHOWN) for k, v in headers.items()}
    return raw, headers


def post_with_retries(base_url, path, body, betas, api_key, timeout, retries=3, backoff=5.0):
    """调用 post()，遇到 408/409/429/529/5xx 时重试同一请求（x-should-retry: false 除外）。
    状态码为 200 的流式响应中的带内 SSE 错误事件会按其代表的状态码呈现
    （STREAM_ERROR_STATUSES），因此遇到 overloaded_error 时会重试并报告该错误，绝不会将其误判
    为缺少 input_transformations 键的响应。"""
    attempt = 0
    while True:
        status, headers, raw, secs = post(base_url, path, body, betas, api_key, timeout)
        raw, headers = hide_credentials(raw, headers, api_key)
        err = stream_error(body, status, raw)
        if err is not None:
            kind = err.get("type")
            status = STREAM_ERROR_STATUSES.get(kind, 500) if isinstance(kind, str) else 500
            raw = json.dumps({"type": "error", "error": err}).encode("utf-8")
        should = headers.get("x-should-retry", "").lower()
        if (status is None or status in RETRY_STATUSES) and should != "false" and attempt < retries:
            attempt += 1
            wait = backoff * attempt
            try:
                wait = float(headers.get("retry-after", wait))
            except ValueError:
                pass
            time.sleep(wait if 0 <= wait <= 3600 else backoff * attempt)   # 服务器可以发送任意 Retry-After 值
            continue
        if attempt:
            headers = dict(headers)
            headers["x-probe-retries"] = str(attempt)
        return status, headers, raw, secs


def header_safe(name, value):
    """如果值仅包含可打印的 ASCII 字符且没有空格，则返回该值。否则退出，只指出变量名，不显示变量值。"""
    if not re.fullmatch(r"[\x21-\x7e]+", value):
        raise SystemExit("%s cannot be sent: it has a space, line break or other character a credential can't"
                         " contain. Set it again without that character. Its value is not shown." % name)
    return value


def read_credentials():
    """从环境变量中获取凭据请求头。如果两个变量都没有值，则返回 None。发送的请求头有且仅有
    一个，因为 API 要求每个请求提供一项凭据。因此，当
    两个变量都已设置时，只发送 token。值首尾的空白字符会被去除。如果处理后的值
    仍无法安全发送，则终止运行。"""
    # 如果 .env 文件使用 Windows 换行符，通过 source 加载时，值的末尾会残留一个 CR。
    key = os.environ.get("ANTHROPIC_API_KEY", "").strip()
    token = os.environ.get("ANTHROPIC_AUTH_TOKEN", "").strip()
    if token:
        if key:
            sys.stderr.write("both ANTHROPIC_API_KEY and ANTHROPIC_AUTH_TOKEN are set; sending only the token"
                             " (the API expects one credential for each request)\n")
        return {"authorization": "Bearer " + header_safe("ANTHROPIC_AUTH_TOKEN", token)}
    if key:
        return {"x-api-key": header_safe("ANTHROPIC_API_KEY", key)}
    return None


CREDENTIALS_HINT = "no credentials, nothing sent: set ANTHROPIC_API_KEY or ANTHROPIC_AUTH_TOKEN (this script does not print them)"


class NoRedirect(urllib.request.HTTPRedirectHandler):
    """遇到 3xx 响应时，报告其状态码。urllib 会将凭据发送到 301、302 或 303 重定向的目标地址，使用
    GET 请求。Location 无效时，urllib 会抛出 ValueError。"""
    http_error_301 = http_error_302 = http_error_303 = http_error_307 = http_error_308 = lambda self, *args: None


def post(base_url, path, body, betas, api_key, timeout):
    data = json.dumps(body).encode("utf-8")
    t0 = time.time()
    try:
        req = urllib.request.Request(base_url.rstrip("/") + path, data=data, method="POST")
        req.add_header("content-type", "application/json")
        for name, value in api_key.items():
            req.add_header(name, value)
        # 继续使用 2023-06-01，因为它接受 2026-10-21 接受的所有请求体，
        # 也接受捕获的请求体中包含 2026-10-21 所拒绝字段的那些请求体。
        req.add_header("anthropic-version", "2023-06-01")
        req.add_header("anthropic-beta", ",".join(betas))
        with urllib.request.build_opener(NoRedirect).open(req, timeout=timeout) as resp:
            raw = resp.read()
            return resp.status, dict((k.lower(), v) for k, v in resp.headers.items()), raw, time.time() - t0
    except urllib.error.HTTPError as e:
        try:
            raw = e.read()
        except (OSError, http.client.HTTPException):
            raw = b""   # 响应体被截断，状态码仍然有效
        return e.code, dict((k.lower(), v) for k, v in e.headers.items()), raw, time.time() - t0
    except (ValueError, http.client.InvalidURL) as e:
        # Request()、http.client 和代理处理程序会用引号括起它们拒绝的值，该值可能是
        # 代理密码，因此只显示错误类型。重试也会以同样的方式失败。
        raise SystemExit("request failed (%s): a value is malformed. Check --beta, the capture's anthropic-beta"
                         " value, --base-url or ANTHROPIC_BASE_URL, and the proxy variables (HTTP_PROXY, HTTPS_PROXY"
                         " or their lowercase forms). The value is not shown." % type(e).__name__) from None
    except (urllib.error.URLError, socket.timeout, OSError, http.client.HTTPException) as e:
        # HTTPException 涵盖响应体在读取过程中被截断的情况（IncompleteRead、BadStatusLine）。它不属于
        # OSError。如果没有这个分支，它就会中止整个运行过程，无法按
        # 重试逻辑和未评测状态记录逻辑已能处理的网络错误来计入。
        err = json.dumps({"type": "error", "error": {"type": "network_error", "message": "%s: %s" % (type(e).__name__, e)}}).encode("utf-8")
        return None, {"x-probe-network-error": str(e)}, err, time.time() - t0


def plain_url(url):
    """返回要打印的 base URL，并进行百分号编码。如果该 URL 被拒绝，则返回 None。查询参数或片段会吞掉
    API 的路径，@ 可能是密码的一部分，而 urllib 和 IDNA 会改写主机名中的 % 或非 ASCII 字符，
    因此打印出来的主机名可能与实际访问的主机名不同。路径中的机密信息仍会被打印。"""
    if not re.fullmatch(r"https?://(\[[0-9a-f:.]+\]|[^/?#@:%\s\[\]\x80-\U0010ffff]+)(:\d+)?(/[^?#@\s]*)?", url, re.IGNORECASE | re.ASCII):
        return None
    try:
        parts = urllib.parse.urlsplit(url)
        host, port = urllib.parse.quote(parts.hostname, safe=":"), parts.port
        path = urllib.parse.quote(parts.path, safe="/%:;=,+")
    except ValueError:   # urlsplit、.port 或 quote() 拒绝了该值
        return None
    return "%s://%s%s%s" % (parts.scheme, "[%s]" % host if ":" in host else host, "" if port is None else ":%d" % port, path)


def printable(text):
    """返回供终端显示的服务端文本，将每个控制字符替换为空格。"""
    return "".join(c if c.isprintable() else " " for c in text)


def error_message(msg):
    """返回错误响应体中的 message，或在 error 为普通字符串时返回 error（网关可能返回这种格式）。否则返回 None。"""
    err = msg.get("error") if isinstance(msg, dict) else None
    text = err.get("message") if isinstance(err, dict) else err
    return text if isinstance(text, str) else None


def parse_body(status, raw, streamed):
    """返回 (message_json_or_error, input_transformations)。如果
    响应包含该键，第二个值就是列表（可以为空）。如果 200 响应完全不含该键，则第二个值为 None。
    指南约定，每个经过检查的响应都包含该键，因此缺少该键说明检查从未
    接收到该请求，调用方不得将该轮次判为无中断。如果响应体不是 JSON 对象，
    则视为无法解析。"""
    text = raw.decode("utf-8", errors="replace")
    if streamed and status == 200:
        # 先从 message_start 读取 input_transformations，再从 message_delta 读取（如果其中也有该字段）
        msg, transformations = None, None
        for line in text.split("\n"):
            if not line.startswith("data:"):
                continue
            try:
                ev = json.loads(line[5:].strip())
            except ValueError:
                continue
            if not isinstance(ev, dict):
                continue
            if ev.get("type") == "message_start":
                msg = ev.get("message") if isinstance(ev.get("message"), dict) else {}
                if "input_transformations" in msg:
                    transformations = msg.get("input_transformations") or []
            elif ev.get("type") == "message_delta" and "input_transformations" in ev:
                transformations = ev.get("input_transformations") or []
        return msg or {"type": "stream", "raw_head": text[:200]}, transformations
    try:
        obj = json.loads(text)
    except ValueError:
        obj = None
    if not isinstance(obj, dict):
        return {"type": "unparsable", "raw_head": text[:300]}, (None if status == 200 else [])
    if status != 200:
        return obj, []
    if "input_transformations" not in obj:
        return obj, None
    return obj, (obj.get("input_transformations") or [])


def parse_header(value):
    out = {}
    for part in (value or "").split(";"):
        if "=" in part:
            k, v = part.strip().split("=", 1)
            out[k.strip()] = v.strip()
    return out


# ----------------------------------------------------------------------------- 本次运行


# 会话检查自身返回的 400 错误具有固定格式，先是出错块的路径，
# 再是固定措辞。绑定类错误按文档中明确给出的
# 原文精确匹配（错误代码参考中列出了这段措辞），
# 路径和这段措辞之间不允许出现任意文本。修改类错误的原始响应文本并未完整公开，
# 因此对其中间部分限制长度，并禁止出现引号。API 验证消息会在引号内回显
# 请求值，因此，即使回显的捕获值包含相同的措辞，
# 也无法借此通过匹配。中间部分仍允许使用反引号，因为 API 自身的
# 错误措辞会用反引号括起字段名（见绑定类错误的措辞）。禁止反引号
# 会导致所有真实的修改类 400 错误都无法匹配，而由无引号的回显文本
# 伪造的匹配最多只会导致这一个会话被错误归类。无论是哪种情况，存储的文本
# 始终由通过验证的片段重建，绝不会直接复制。对于
# 未能匹配锚点的会话检查 400 错误，按失败处理。该轮
# 不予评测，其错误信息会被精简，且绝不会共享原文。块路径中的两个
# 索引与 shareable_field_path 和
# FIRST_CHANGE_RE 一样，最多允许六位数字。实际索引很短，更长的连续数字是
# 来自捕获数据并被回显到文本中的数字，因此前瞻断言会拒绝
# 整个匹配，不会截断数字。这样，伪造的开头就会进入
# 精简处理分支，无法进入重建结果。
_BLOCK_PATH = r"(messages\.\d{1,6}(?!\d)\.content\.\d{1,6}(?!\d))"
BINDING_400_RE = re.compile(
    _BLOCK_PATH + r": Invalid `signature` in `thinking` block\."
    r" The block is bound to a different conversation\.")
MODIFIED_400_RE = re.compile(_BLOCK_PATH + r": [^\"'\n]{0,120}cannot be modified")
# 某些会话检查 400 错误末尾会附带一条诊断信息，指出首条发生变化的消息，
# 其格式为固定措辞加上位数受限的索引。实际消息的索引很短，
# 更长的连续数字来自捕获数据，并被回显到文本中（shareable_field_path 的位数限制
# 也会拦截同类数字），因此前瞻断言会直接拒绝该数字，
# 不会将其截断，而且搜索只会在
# 匹配到的固定措辞之后进行，绝不会搜索中间允许自由变化的部分。
FIRST_CHANGE_RE = re.compile(r"starting at `?messages\.\d{1,6}(?!\d)`?")
# Messages API 的顶层请求字段是
# 精简形式的字段路径唯一起点，因此，即使消息开头出现回显值，
# 也不会将其作为“字段路径”复制到共享输出中。
REQUEST_FIELD_HEADS = frozenset((
    "model", "messages", "max_tokens", "system", "tools", "tool_choice",
    "thinking", "metadata", "stream", "temperature", "top_p", "top_k",
    "stop_sequences", "service_tier", "betas", "mcp_servers", "container",
))
# Messages API 请求结构中已知的子字段名，是
# 精简形式的字段路径在首段之后唯一允许出现的非数字路径段。遇到其他任何
# 路径段，输出的路径就到此为止。pydantic 的额外字段路径会直接使用未知键名，
# 而这里的未知键来自捕获数据。
STRUCTURAL_SUBFIELDS = frozenset((
    "role", "content", "type", "text", "source", "data", "media_type", "url",
    "file_id", "name", "input", "id", "tool_use_id", "is_error", "thinking",
    "signature", "description", "input_schema", "cache_control", "ttl",
    "budget_tokens", "user_id", "title", "context", "citations",
))
PATH_SEGMENT_RE = re.compile(r"([A-Za-z0-9_]+)(?:\[[0-9]{1,6}\])*\Z")


def shareable_field_path(path):
    """从开头起连续且可确认属于请求结构的 `path` 片段。
    首段是顶层请求字段，之后每个以点分隔的片段都是简短的
    数字索引或已知的结构子字段名（两者后面都可以带简短的方括号
    数字索引。实际的数组索引通常很小，较长的
    连续数字则可能是从捕获数据中提取的数字键，例如用作
    JSON 键的账号）。保留路径中的所有索引合计也最多只能有六位数字，
    因此，即使把一串长数字拆到多个路径段
    或多组方括号中，也无法超过单段可容纳的位数。遇到
    第一个不符合要求的路径段时截断，用一个 "*"
    路径段标记截断位置，并限制整条路径的长度。这样，
    即使验证路径（或形似验证路径的文本）中含有来自捕获数据的键名，
    该键名也绝不会被复制到共享输出中。如果连首段都不是请求字段，则返回 None。"""
    segments = path.split(".")
    kept = []
    digit_budget = 6
    for i, segment in enumerate(segments):
        m = PATH_SEGMENT_RE.match(segment)
        base = m.group(1) if m else None
        if i == 0:
            if base not in REQUEST_FIELD_HEADS:
                return None
        elif base is None or not ((base.isdigit() and len(base) <= 6) or base in STRUCTURAL_SUBFIELDS):
            kept.append("*")
            break
        digits = sum(c.isdigit() for c in segment)
        if digits > digit_budget:
            if i == 0:
                return None
            kept.append("*")
            break
        digit_budget -= digits
        kept.append(segment)
    out = ".".join(kept)
    return out[:120] + "..." if len(out) > 120 else out


def is_conversation_check_400(status, error_text):
    return bool(status == 400 and error_text and (BINDING_400_RE.match(error_text) or MODIFIED_400_RE.match(error_text)))


def shareable_error(status, msg, error_text, conversation_check):
    """--json 结果文件中保存的错误文本。对话
    检查自身产生的 400 错误仅使用通过验证的部分重建后保存，
    包括匹配到的块路径、本文件中的固定语句，以及
    末尾仅含数字的诊断信息。保存时绝不复制服务端返回的整行文本，因此
    即使某条 400 验证错误把捕获数据中的词回显到符合锚定格式的位置，
    共享文件中也不会出现来自捕获数据的任何字节。其他所有错误
    都只保留错误类型，以及开头处列入允许列表的字段路径（如有），因为 API
    验证消息可能回显请求值（此处的请求值来自
    捕获数据），而 --json 文件是供共享的。该分支
    会自行重新检查文本是否符合锚定的固定格式，因此调用方无法通过任何标志将
    回显文本传入该分支。完整文本仍会打印到终端，
    终端已经显示了捕获数据。"""
    if not error_text:
        return error_text
    if conversation_check and is_conversation_check_400(status, error_text):
        m = BINDING_400_RE.match(error_text)
        got = m or MODIFIED_400_RE.match(error_text)
        clause = ("Invalid `signature` in `thinking` block. The block is bound to a different conversation."
                  if m else "`thinking` block cannot be modified.")
        tail = FIRST_CHANGE_RE.search(error_text, got.end())
        return "%s: %s%s (reconstructed; the terminal output has the server text)" % (
            got.group(1), clause, (" " + tail.group(0)) if tail else "")
    err = msg.get("error") if isinstance(msg, dict) else None
    etype = err.get("type") if isinstance(err, dict) else None
    m = re.match(r"([A-Za-z0-9_]+(?:\.[A-Za-z0-9_\[\]]+)*)\s*:", error_text)
    where = ""
    if m:
        path = shareable_field_path(m.group(1))
        if path:
            where = " at " + path
    return "%s%s (message withheld from --json: not the conversation check; the terminal output has it)" % (etype or ("HTTP %s" % status), where)


def run_conversation(cid, reqs, args, api_key, betas, sink=None, flush=None):
    """sink/flush 是 main 的共享结果列表和 --json 写入器。每次请求后都会传入结果，因此即使程序在对话中途崩溃
    或因 Ctrl-C 中断，也能保留已计费的轮次。"""
    def record(rec):
        results.append(rec)
        if sink is not None:
            sink.append(rec)
        if flush:
            flush()
    results = []
    seen_keys = set()
    first_break = None
    patterns = []
    model_drop_turns = []
    skipped = 0
    unevaluated = []
    for turn, (label, body, hdrs) in enumerate(reqs, 1):
        if args.max_requests and turn > args.max_requests:
            break
        replayed = count_thinking(body)
        shaped, shaping_notes = prepare(body, args.mode, args.model, args.stream, args.max_tokens)
        if replayed == 0 and not args.include_no_thinking:
            skip = "replays no thinking block (nothing for the check to verify); --include-no-thinking to send it anyway"
            skipped += 1
            if not args.quiet:
                print("  turn %2d  SKIP   %s" % (turn, skip))
            record({"conversation": cid, "turn": turn, "label": label, "status": None, "skipped": skip,
                    "replayed_thinking_blocks": replayed})
            continue
        req_betas = list(betas)
        for v in (hdrs.get("anthropic-beta") or "").split(","):
            v = v.strip()
            if v and v not in req_betas:
                req_betas.append(v)
        if args.count_tokens:
            # 令牌计数端点免费执行同样的会话检查。在 error 模式下，400 是
            # 中断信号。200 响应不含 input_transformations，因此无法统计被丢弃的块。该端点只接受
            # 计数请求的参数，因此会省略仅用于创建请求的字段。
            for k in COUNT_TOKENS_EXCLUDED:
                shaped.pop(k, None)
        path = "/v1/messages/count_tokens" if args.count_tokens else "/v1/messages"
        status, headers, raw, secs = post_with_retries(args.base_url, path, shaped, req_betas, api_key,
                                                       args.timeout, args.retries, args.backoff)
        msg, transformations = parse_body(status, raw, args.stream and not args.count_tokens)
        # 如果 200 响应没有 input_transformations 键，则检查从未执行（计数端点除外，
        # 该端点按设计不返回此键）。将其视为通过会造成误判，因此该轮
        # 不予评测，整个会话也无法得出结论。
        not_json = isinstance(msg, dict) and msg.get("type") == "unparsable"
        missing_transformations = transformations is None and status == 200 and (not args.count_tokens or not_json)
        if transformations is None:
            transformations = []
        if not args.quiet and shaping_notes:
            for n in shaping_notes:
                print("           shaped: " + n)
        prefix_drops = [t for t in transformations if t.get("type") == DROPPED_ENTRY["type"] and t.get("reason") == "prefix_binding_mismatch"]
        # model_binding_mismatch 导致的块丢弃来自单独的模型检查（会话切换到了
        # 无法读取该块的模型）。这种情况并非前缀编辑，因此会与脚本测量的前缀
        # 中断分别计数，但仍会按轮次和会话报告。
        model_drops = [t for t in transformations if t.get("type") == DROPPED_ENTRY["type"] and t.get("reason") == "model_binding_mismatch"]
        # 重放时出现 thinking_mismatch_allowed 条目，表示 thinking.block_binding 从未传到
        # 检查逻辑（探针会在每次请求中设置该字段，设置了该字段的请求绝不会收到这种条目）。这次检查
        # 仅记录结果，因此该轮没有测到任何内容，将其视为通过会造成误判。
        allowed_entries = [t for t in transformations if t.get("type") == ALLOWED_ENTRY["type"]]
        # organization_binding_mismatch 导致的块丢弃意味着该块由另一个账户生成。它会在
        # 前缀检查对其作出判断前被移除，因此，如果一轮只有这种丢弃，就没有测到任何内容。将其视为通过会
        # 造成误判（重放用的密钥与捕获数据所属的账户不同，或测试框架切换了账户）。
        account_drops = [t for t in transformations if t.get("type") == DROPPED_ENTRY["type"] and t.get("reason") == "organization_binding_mismatch"]
        other_drops = [t for t in transformations if t not in prefix_drops and t not in model_drops and t not in allowed_entries and t not in account_drops]
        keys = {}
        for t in prefix_drops:
            keys[t.get("path")] = block_key(resolve_block(shaped, t.get("path") or ""), t.get("path") or "")
        new_keys = sorted(set(keys.values()) - seen_keys)
        new_paths = sorted(p for p, k in keys.items() if k in new_keys)
        seen_keys |= set(keys.values())
        hdr = headers.get(PREFIX_HEADER)
        diag = parse_header(hdr) if hdr else None
        error_text = None
        if status != 200:
            error_text = REDIRECT_HINT if status in REDIRECTS else error_message(msg)
        binding_m = BINDING_400_RE.match(error_text) if status == 400 and error_text else None
        rejected = bool(binding_m)
        # 文本被改动的 thinking 块会触发另一种 400 错误（“cannot be modified”）。这属于测试框架发现的问题，
        # 并非未评测的请求。绑定类错误的归类严格依据文档中的原文措辞，并且
        # 将修改后的版本限制为长度有限且不含引号的中间部分（参见 BINDING_400_RE），这样，回显的捕获文本就无法
        # 伪造 BREAK；无论哪种情况，共享记录都只保存重建后的文本，绝不保存服务端返回的原始行。
        modified_m = MODIFIED_400_RE.match(error_text) if status == 400 and error_text else None
        modified = bool(modified_m)
        if modified:
            rejected = True
            patterns.append("thinking_modified")
        if rejected:
            # 共享记录中持久化的块路径来自分类器
            # 匹配结果自身的有界捕获组，绝不会通过重新解析自由文本得出
            p = (binding_m or modified_m).group(1)
            kkey = block_key(resolve_block(shaped, p), p)
            keys[p] = kkey
            if kkey not in seen_keys:
                new_keys.append(kkey)
                new_paths.append(p)
            seen_keys.add(kkey)
        binding_field_stripped = bool(allowed_entries) and status == 200
        other_account = bool(account_drops) and status == 200 and not prefix_drops
        evaluated = (status == 200 and not missing_transformations and not binding_field_stripped and not other_account) or rejected
        if not evaluated:
            if missing_transformations:
                unevaluated.append((turn, status, "200 without the input_transformations key: the check never saw this"
                                    " request (a gateway stripping anthropic-beta, a surface without the controls, or a"
                                    " --base-url that isn't the API); run --self-test through the same path"))
            elif binding_field_stripped:
                unevaluated.append((turn, status, "200 with thinking_mismatch_allowed entries although the request set"
                                    " thinking.block_binding: the field was stripped before the check (a gateway or"
                                    " proxy rebuilding the body and dropping thinking.block_binding), so the check ran"
                                    " record-only; run --self-test through the same path"))
            elif other_account:
                unevaluated.append((turn, status, "200 with organization_binding_mismatch drops: another account produced"
                                    " those blocks, so they were dropped before the prefix check. If the replay key is from"
                                    " a different account than the capture, replay with a key from that account, or one"
                                    " linked to it; if the harness itself moves a conversation between accounts, that is"
                                    " the finding"))
            else:
                unevaluated.append((turn, status, (shareable_error(status, msg, error_text, False) or "")[:120]))
        is_break = bool(prefix_drops) or bool(rejected)
        if is_break and first_break is None:
            first_break = turn
        if model_drops:
            model_drop_turns.append(turn)
        if diag and diag.get("pattern"):
            patterns.append(diag["pattern"])
        usage = msg.get("usage") if isinstance(msg, dict) else None
        rec = {
            "conversation": cid, "turn": turn, "label": label, "status": status,
            "request_id": headers.get("request-id") or headers.get("x-request-id") or (msg.get("request_id") if isinstance(msg, dict) else None),
            "replayed_thinking_blocks": replayed,
            "input_transformations": transformations,
            "prefix_drops": len(prefix_drops), "new_dropped_blocks": len(new_keys), "new_dropped_paths": new_paths,
            "dropped_block_keys": sorted(set(keys.values())), "model_drops": len(model_drops),
            "model_dropped_paths": [t.get("path") for t in model_drops], "other_drops": other_drops,
            "mismatch_allowed": len(allowed_entries), "binding_field_stripped": binding_field_stripped,
            "account_drops": len(account_drops), "account_dropped_paths": [t.get("path") for t in account_drops],
            "client_digests": digests(shaped), "retries": int(headers.get("x-probe-retries", 0)),
            "prefix_mismatch_header": hdr, "diagnosis": diag,
            "error": shareable_error(status, msg, error_text, bool(rejected)),
            "shaping": shaping_notes, "endpoint": path,
            "missing_input_transformations": missing_transformations,
            "evaluated": evaluated, "seconds": round(secs, 2),
            "usage": {k: usage.get(k) for k in ("input_tokens", "output_tokens", "cache_read_input_tokens", "cache_creation_input_tokens")} if isinstance(usage, dict) else None,
        }
        record(rec)
        if not args.quiet:
            print_turn(rec, error_text)
        if status == 400 and args.mode == "error" and not args.continue_after_error:
            if not args.quiet:
                print('    （error 模式：遇到首个 400 响应时停止重放此会话；使用 --continue-after-error 可继续）')
            break
    sent = [r for r in results if "evaluated" in r]
    summary = {"conversation": cid, "requests_sent": len(sent), "requests_skipped": skipped, "first_break_turn": first_break,
               # 重放的块由哪个模型生成（未指定 --model 时，也在该模型上重放）：如果捕获来自
               # 不支持保留思考内容的模型，就无法显示前缀中断，因此必须让读者看到这些 ID
               "models": sorted({b.get("model") for _l, b, _h in reqs if b.get("model")}),
               "replayed_model": args.model or None,
               "distinct_dropped_blocks": len(seen_keys), "patterns": sorted(set(patterns)),
               "model_drop_turns": model_drop_turns,
               "replayed_thinking_blocks_max": max([r["replayed_thinking_blocks"] for r in results] or [0]),
               "statuses": sorted(set(str(r["status"]) for r in sent)),
               "unevaluated": [{"turn": t, "status": s, "error": e} for t, s, e in unevaluated],
               "inconclusive": bool(unevaluated) or not sent,
               "_results": sent}
    return results, summary


def print_turn(r, full_error=None):
    if not r.get("evaluated"):
        flag = "N/A  " if r["status"] is None else "HTTP %s" % r["status"]
    else:
        if r["prefix_drops"] or (r["status"] == 400 and r["error"] and ("different conversation" in r["error"] or "cannot be modified" in r["error"] or ("thinking" in r["error"] and "modified" in r["error"]))):
            flag = "BREAK"
        elif r["replayed_thinking_blocks"] == 0:
            flag = "none "      # 未重放任何内容：此请求不可能导致检查失败
        elif r.get("other_drops"):
            flag = "WARN "      # 此探针无法归类的丢弃原因：请查看各条记录
        elif r.get("model_drops"):
            flag = "model"      # 只有模型检查导致的丢弃：推理内容因路由而丢失，前缀未中断
        else:
            flag = "ok"
    line = "  turn %2d  %-5s  replayed_thinking=%d" % (r["turn"], flag, r["replayed_thinking_blocks"])
    if r["status"] == 200:
        line += "  dropped=%d new_blocks=%d new_paths=%s" % (r["prefix_drops"], r["new_dropped_blocks"], r["new_dropped_paths"] or "[]")
        if r.get("model_drops"):
            line += "  model_drops=%d paths=%s (model_binding_mismatch: this model cannot read those blocks -- a model switch, not a prefix edit)" % (r["model_drops"], r["model_dropped_paths"])
        if r["other_drops"]:
            line += "  other=%s" % [(t.get("type"), t.get("reason")) for t in r["other_drops"]]
        if r.get("account_drops"):
            line += "  account_drops=%d paths=%s" % (r["account_drops"], r["account_dropped_paths"])
    print(printable(line + "  (%s, %.1fs%s)" % (r["request_id"], r["seconds"], ", %d retr." % r["retries"] if r.get("retries") else "")))
    if r["diagnosis"]:
        d = r["diagnosis"]
        print(printable("           why: kind=%s pattern=%s sections=%s changed_validated=%s position=%s item=%s" % (
            d.get("kind"), d.get("pattern"), d.get("sections"), d.get("changed_validated"), d.get("position"), d.get("item"))))
    elif r["status"] == 200 and r["prefix_drops"]:
        print("           why: (no %s header on this response -- the header is best-effort; use the client-side diff)" % PREFIX_HEADER)
    err = full_error if full_error is not None else r["error"]
    if err:
        print("           error: %s" % printable(err[:400]))
    if r.get("missing_input_transformations"):
        print('           此 200 响应没有 input_transformations 字段：检查从未收到该请求（可能是网关移除了 anthropic-beta、所用接口不支持这些控制项，或 --base-url 指向的并非 API）——未评估')
    if r.get("binding_field_stripped"):
        print('           虽然请求设置了 thinking.block_binding，此 200 响应却出现了 thinking_mismatch_allowed：该字段在检查前已被移除（可能是网关或代理重建了请求体），因此检查仅以记录模式运行——未评估')
    if r.get("account_drops"):
        print("           organization_binding_mismatch: another account produced those blocks, so they were dropped"
              " before the prefix check -- if the replay key is from a different account than the capture, replay with"
              " a key from that account, or one linked to it; if the harness itself moves a conversation between"
              " accounts, that is the finding%s" % ("" if r.get("evaluated") else " -- not evaluated"))


def print_summary(summaries):
    print('\n== 按会话 ==')
    for s in summaries:
        print(printable("  %-24s requests=%d%s  first_break_turn=%s  dropped_blocks=%d  max_replayed_thinking=%d  patterns=%s  statuses=%s%s%s%s" % (
            s["conversation"][:24], s["requests_sent"], (" (+%d skipped)" % s["requests_skipped"]) if s["requests_skipped"] else "",
            s["first_break_turn"], s["distinct_dropped_blocks"],
            s["replayed_thinking_blocks_max"], ",".join(s["patterns"]) or "-", s["statuses"],
            ("  models=%s" % ",".join(s["models"])) if s.get("models") else "",
            ("  model_drop_turns=%s" % s["model_drop_turns"]) if s.get("model_drop_turns") else "",
            "  INCONCLUSIVE" if s["inconclusive"] else "")))
    conclusive = [s for s in summaries if not s["inconclusive"]]
    nothing_sent = [s for s in summaries if s["inconclusive"] and not s["unevaluated"]]
    n = len(conclusive)
    broken = sum(1 for s in conclusive if s["first_break_turn"] is not None)
    never_replayed = sum(1 for s in conclusive if s["replayed_thinking_blocks_max"] == 0)
    lost = sum(s["distinct_dropped_blocks"] for s in conclusive)
    unevald = [u for s in summaries for u in s["unevaluated"]]
    print("\n%d conversation(s) evaluated: %d with a prefix break (%.0f%%); %d distinct thinking block(s) dropped in total (turns of reasoning lost)" % (n, broken, 100.0 * broken / n if n else 0, lost))
    unclassified = sum(1 for s in summaries for r in s.get("_results", []) if r.get("other_drops"))
    if unclassified:
        print("%d request(s) reported a drop reason this probe does not classify -- read their input_transformations entries" % unclassified)
    model_switched = sum(1 for s in conclusive if s.get("model_drop_turns"))
    if model_switched:
        print("%d conversation(s) also had model_binding_mismatch drops (a model that cannot read earlier blocks) -- counted apart from prefix breaks; see each turn's model_drops" % model_switched)
    if unevald:
        by = {}
        for u in unevald:
            by[u["status"]] = by.get(u["status"], 0) + 1
        print("!! %d request(s) not evaluated (%s) -- %d conversation(s) marked inconclusive and left out of the share" % (
            len(unevald), ", ".join("HTTP %s x%d" % (k, v) if k is not None else "network error x%d" % v for k, v in by.items()),
            len(summaries) - n))
    if nothing_sent:
        print("!! %d conversation(s) had no request to send (every request was skipped: no replayed thinking) -- inconclusive, left out of the share" % len(nothing_sent))
    if never_replayed:
        print("!! %d conversation(s) never replayed a thinking block -- a clean result on those proves nothing about binding" % never_replayed)


def self_test(args, api_key, betas):
    """发出三个很小的实际请求。先生成一个思考块，再重放该思考块两次，一次原样重放
    （预期返回 []），一次修改后重放（预期该块被丢弃）。"""
    if not args.model:
        raise SystemExit("--self-test needs --model <id of a model with preserved thinking>")
    q1 = "What is 17*23? Think it through, then answer with just the number."
    body1 = {"model": args.model, "max_tokens": 400, "thinking": {"type": "adaptive"},
             "output_config": {"effort": "max"},   # 采用默认 effort 的简短轮次通常不包含思考内容
             "messages": [{"role": "user", "content": q1}]}
    print('自检 1/3：正在生成思考块 ...')
    shaped, _n = prepare(body1, args.mode, None, False, max_tokens=0)   # 生成思考块需要一条真实的回复
    status, headers, raw, _ = post_with_retries(args.base_url, "/v1/messages", shaped, betas, api_key, args.timeout)
    msg, tr = parse_body(status, raw, False)
    if status != 200:
        what = "network error" if status is None else "HTTP %d" % status
        if status in REDIRECTS:
            what += " (%s)" % REDIRECT_HINT
        why = "" if status in REDIRECTS else error_message(msg) or raw[:200].decode("utf-8", "replace")
        raise SystemExit("turn 1 failed: %s" % (what + ": " + printable(why) if why else what))
    content = msg.get("content", [])
    if not any(b.get("type") == "thinking" for b in content):
        raise SystemExit("turn 1 returned no thinking block; pick a model that returns thinking with a signature")
    print(printable("   ok: %d content block(s), input_transformations=%s, request %s" % (len(content), tr, headers.get("request-id"))))
    follow = {"role": "user", "content": "Now add 9 to that. Just the number."}
    honest = {"model": args.model, "max_tokens": 200, "thinking": {"type": "adaptive"},
              "messages": [{"role": "user", "content": q1}, {"role": "assistant", "content": content}, follow]}
    edited = json.loads(json.dumps(honest))
    edited["messages"][0]["content"] = "What is 17*23? Answer with just the number."   # 这次修改
    outcomes = {}
    for name, body, expect in (("honest replay", honest, "[]"), ("edited first message", edited, "a dropped-block entry (or a 400 in --mode error)")):
        print("self-test: %s (expect %s) ..." % (name, expect))
        shaped, _n = prepare(body, args.mode, None, args.stream, args.max_tokens)
        status, headers, raw, secs = post_with_retries(args.base_url, "/v1/messages", shaped, betas, api_key, args.timeout)
        msg, tr = parse_body(status, raw, args.stream)
        hdr = headers.get(PREFIX_HEADER)
        if status is None:
            print('   网络错误  （未收到响应）')
        else:
            print("   HTTP %d  input_transformations=%s" % (status, json.dumps(tr)))
        print(printable("   %s: %s" % (PREFIX_HEADER, hdr or "(absent)")))
        err = "" if status == 200 else REDIRECT_HINT if status in REDIRECTS else error_message(msg) or ""
        if err:
            print("   error: %s" % printable(err[:400]))
        print(printable("   request %s, %.1fs" % (headers.get("request-id") or headers.get("x-request-id"), secs)))
        outcomes[name] = (status, tr, err)
    h_status, h_tr, _ = outcomes["honest replay"]
    e_status, e_tr, e_err = outcomes["edited first message"]
    honest_ok = h_status == 200 and h_tr == []
    if args.mode == "error":
        edited_ok = e_status == 400 and "bound to a different conversation" in e_err
    else:
        edited_ok = e_status == 200 and any(t.get("type") == DROPPED_ENTRY["type"] and t.get("reason") == "prefix_binding_mismatch" for t in (e_tr or []))
    if honest_ok and edited_ok:
        print("WIRED: the honest replay reported no drop and the edited replay was caught (%s)." % ("a 400, as the loud arm should" if args.mode == "error" else "reported as a dropped block"))
        return 0
    why = []
    if not honest_ok:
        if h_status is None or h_status in REDIRECTS:
            why.append("the honest replay got no answer from the API (see the error above)")
        elif h_status == 200 and h_tr is None:
            why.append("the honest replay's 200 carried no input_transformations key at all -- the beta header did not"
                       " reach the API (a gateway or proxy stripping anthropic-beta, a surface without the controls, or"
                       " a --base-url that isn't the API)")
        else:
            why.append("the honest replay did not come back 200 with an empty input_transformations (something in the path already edits the history)")
    if not edited_ok:
        if e_status is None or e_status in REDIRECTS:
            why.append("the edited replay got no answer from the API (see the error above)")
        elif e_status == 200 and any(t.get("type") == ALLOWED_ENTRY["type"] for t in (e_tr or [])):
            why.append("the edited replay came back 200 with thinking_mismatch_allowed entries although the request set"
                       " thinking.block_binding: anthropic-beta reached the API but the field did not (a gateway or"
                       " proxy rebuilding the body and dropping thinking.block_binding), so the check records instead"
                       " of enforcing")
        else:
            why.append("the edited replay was not caught (wrong model id, the header missing, a platform without the controls, or the field misspelled)")
    print(("NOT CHECKED (fix the connection and run --self-test again): " if {h_status, e_status} & {None, *REDIRECTS} else "NOT WIRED: ") + "; ".join(why))
    return 1


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("capture", nargs="?", help='capture.jsonl，或包含 *.jsonl 文件的目录（每个文件对应一个会话）')
    ap.add_argument("--mode", choices=["drop_block", "error"], default="drop_block")
    ap.add_argument("--model", help='覆盖每个请求中的模型 ID（默认使用捕获记录中的模型 ID）')
    ap.add_argument("--base-url", default=DEFAULT_BASE_URL)
    ap.add_argument("--beta", action="append", default=[], help="extra anthropic-beta value(s); %s is always sent" % BINDING_BETA)
    ap.add_argument("--stream", action="store_true", help='使用 stream:true 重放（从 message_start 读取 input_transformations）')
    ap.add_argument("--max-requests", type=int, default=0, help='每个会话的请求数上限（0 = 全部）')
    ap.add_argument("--max-conversations", type=int, default=0)
    ap.add_argument("--continue-after-error", action="store_true")
    ap.add_argument("--max-tokens", type=int, default=16, help='每个重放请求的 max_tokens（0 = 保留捕获记录中的值）；在首个输出 token 生成前即可得出判定结果')
    ap.add_argument("--count-tokens", action="store_true", help='向 /v1/messages/count_tokens 而非 /v1/messages 重放：免费，并执行相同的会话检查；此选项隐含启用 --mode error，因为 400 是该端点报告前缀中断的唯一信号（200 响应不含 input_transformations，因此无法统计丢弃的块数）')
    ap.add_argument("--yes", action="store_true", help='发送重放请求；未启用此选项时只打印计划，不发送任何内容（与 --dry-run 相同），因此实际运行始终需要显式选择')
    ap.add_argument("--include-no-thinking", action="store_true", help='也发送不重放任何思考块的请求（默认跳过，因为这些请求不可能导致检查失败，只会增加费用）')
    ap.add_argument("--retries", type=int, default=3, help='遇到 408/409/429/529/5xx 时重试同一请求的次数（遵循 x-should-retry: false）')
    ap.add_argument("--timeout", type=float, default=600)
    ap.add_argument("--backoff", type=float, default=5)
    ap.add_argument("--json", help='将每个请求的完整结果写入此文件')
    ap.add_argument("--dry-run", action="store_true", help='验证捕获记录（检查结构和签名，并通过 prefix_diff.py 比较相邻条目的差异），打印计划并附上估算的输入 token 数；不发送任何内容')
    ap.add_argument("--self-test", action="store_true", help='发送 3 个很小的实际请求，确认检查已正确接入（需要 --model 和 --yes）；如果检查未运行，则以状态码 1 退出')
    ap.add_argument("--quiet", action="store_true")
    args = ap.parse_args(argv)

    shown_url = plain_url(args.base_url)
    if not shown_url:
        raise SystemExit("--base-url or ANTHROPIC_BASE_URL must look like https://host or http://host:port/path, with"
                         " no spaces, user name, password, query, fragment or @, and no % or non-ASCII character in the"
                         " host. Its value is not shown.")
    if not 0 < args.timeout <= 86400:
        raise SystemExit("--timeout must be more than 0 and at most 86400 seconds.")
    if not 0 <= args.backoff <= 3600:
        raise SystemExit("--backoff must be from 0 to 3600 seconds.")
    betas = [BINDING_BETA] + [b for b in args.beta if b != BINDING_BETA]
    if args.count_tokens and args.mode != "error":
        # 在计数端点上，丢弃模式下的 200 响应不含 input_transformations，因此每个轮次都会显示为 "ok"
        # 导致本次运行被误判为无异常；该端点只能通过显式报错的分支报告问题
        print('--count-tokens 隐含启用 --mode error（计数端点仅通过 400 响应报告前缀中断）；将使用 error 模式。')
        args.mode = "error"
    if args.self_test:
        if not args.yes:
            # 所有实际发送请求的路径都必须启用 --yes，自检也一样：直接调用只会打印计划，然后停止
            print("self-test plan: three small live requests to %s on model=%s (one mint with a real reply, two replays"
                  " of its thinking block), billed at the model's normal rates; mode=%s; betas=%s"
                  % (shown_url, args.model or "<--model required>", args.mode, ",".join(betas)))
            print('未发送任何请求：如需发送，请加上 --yes 重新运行（这些请求会实际产生费用）。')
            return 0
        creds = read_credentials()
        if not creds:
            raise SystemExit(CREDENTIALS_HINT)
        return self_test(args, creds, betas)
    if not args.capture:
        ap.error('必须提供捕获记录路径（或指定 --self-test）')
    convs = load_capture(args.capture)
    if args.max_conversations:
        convs = dict(list(convs.items())[: args.max_conversations])
    n_req = sum(len(v) for v in convs.values())
    n_think = sum(count_thinking(b) for v in convs.values() for _, b, _h in v)
    n_tokens = sum(estimate_input_tokens(b) for v in convs.values() for _, b, _h in v)
    problems = validate(convs)
    # 计划使用 prepare()，因此“将发送”的请求数和请求调整说明与实际运行完全一致
    plan = []
    for v in convs.values():
        for label, b, _h in v:
            shaped, notes = prepare(b, args.mode, args.model, args.stream, args.max_tokens)
            skip = "replays no thinking block" if count_thinking(b) == 0 and not args.include_no_thinking else None
            plan.append((label, b, skip, notes))
    n_send = sum(1 for _l, _b, skip, _n in plan if not skip)
    n_tokens_send = sum(estimate_input_tokens(b) for _l, b, skip, _n in plan if not skip)
    shaping = {}
    for _l, _b, skip, notes in plan:
        if skip:
            continue
        for n in notes:
            shaping[n] = shaping.get(n, 0) + 1
    print("capture: %d conversation(s), %d request(s) of which %d replay thinking and will be sent, %d replayed thinking block(s) in total; mode=%s; betas=%s; base_url=%s"
          % (len(convs), n_req, n_send, n_think, args.mode, ",".join(betas), shown_url))
    capture_models = sorted({b.get("model") for v in convs.values() for _l, b, _h in v if b.get("model")})
    print("model(s) in the capture: %s%s -- a block is judged by the model that minted it, so a capture whose blocks were"
          " minted by a model without preserved thinking cannot show a prefix break (see 'Suspect the test slice' in the guide)"
          % (", ".join(capture_models) or "(none)", ("; every request replayed as %s" % args.model) if args.model else ""))
    print("estimated input tokens for the %d request(s) to be sent: about %s (JSON bytes / 4, images excluded; all %d requests would be about %s; output capped at max_tokens=%d) -- price it at the model's current input rate for the approval"
          % (n_send, "{:,}".format(n_tokens_send), n_req, "{:,}".format(n_tokens), args.max_tokens))
    for p in problems:
        print("  note: " + p)
    for n, c in sorted(shaping.items()):
        print("  shaping (%d request(s)): %s" % (c, n))
    skipped_plan = [(l, s) for l, _b, s, _n in plan if s]
    if skipped_plan and not args.quiet:
        print("  %d request(s) will be skipped: %s" % (len(skipped_plan), "; ".join("%s (%s)" % ls for ls in skipped_plan[:8]) + (" ..." if len(skipped_plan) > 8 else "")))
    if n_think == 0:
        print('!! 此捕获记录中没有任何请求重放思考块，前缀检查无内容可验证。请捕获首条助手回复之后的轮次，并包含该回复的思考块。')
    if args.dry_run or not args.yes:
        print("dry run: nothing sent." if args.dry_run else "nothing sent: re-run with --yes to send the replay above (it spends real money).")
        return 0
    creds = read_credentials()
    if not creds:
        raise SystemExit(CREDENTIALS_HINT)
    all_results, summaries = [], []

    def flush():
        if args.json:
            with open(args.json, "w") as f:
                json.dump({"mode": args.mode, "betas": betas, "results": all_results,
                           "summaries": [{k: v for k, v in s.items() if k != "_results"} for s in summaries]}, f, indent=2)

    if args.json:
        try:
            flush()   # 如果 --json 指定的路径不可写，必须在此处报错，此时首个请求尚未产生费用
        except OSError as e:
            raise SystemExit("--json %s: %s" % (args.json, e))
    try:
        for cid, reqs in convs.items():
            if not args.quiet:
                print("\nconversation %s (%d request(s))" % (cid, len(reqs)))
            _results, summary = run_conversation(cid, reqs, args, creds, betas, all_results, flush)
            summaries.append(summary)
            flush()
    finally:
        try:
            flush()
        except OSError:
            pass   # 逐请求写入磁盘的操作已保存了当时能保存的结果
    print_summary(summaries)
    if args.json:
        print("wrote %s" % args.json)
    if any(s["first_break_turn"] is not None for s in summaries):
        return 2
    if any(s["inconclusive"] for s in summaries) or not summaries:
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
