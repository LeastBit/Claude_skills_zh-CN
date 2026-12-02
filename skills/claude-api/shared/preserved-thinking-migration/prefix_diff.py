#!/usr/bin/env python3
# 本文件基于 Anthropic Skills 进行简体中文本地化。
"""prefix_diff.py -- 找出两次连续的 Messages API 请求之间发生的变化，
范围限于 thinking block 所绑定的部分（system、tools 和先前的消息），
并使用 API 自身的术语描述这些变化。

无依赖（Python 3.8+）。有两种模式：

  1. 比较同一对话中连续请求的请求体

       python3 prefix_diff.py capture.jsonl            # 每行一个请求体，按发送顺序排列
       python3 prefix_diff.py req_003.json req_004.json
       python3 prefix_diff.py captures/                # *.jsonl：每个文件对应一个对话（封装
                                                       #   行中的 conversation_id 可覆盖该归属），配对
                                                       #   始终限定在同一对话内
       python3 prefix_diff.py --json capture.jsonl     # 机器可读

     对于每一对 (N, N+1)，脚本会报告请求 N+1 是否原样保留了请求 N 的
     系统提示词、工具集合和消息。如有变化，则报告推测的 kind/pattern
     （用词与 API 的 anthropic-thinking-prefix-mismatch 标头一致）、
     首个发生变化的路径，以及一行 Claude Code 风格的变更说明，例如
         system[0] 在第 47 个字符处发生变化："...简洁作答。" -> "...简洁作答。当前时间：..."

  2. 扫描代码仓库，查找通常会导致这些改动的代码路径

       python3 prefix_diff.py --scan path/to/repo [--ext py,ts,js]

     按原因分组输出采用“文件:行号”格式的线索。这些线索来自正则表达式启发式规则，供进一步查阅，
     不能直接作为结论。证据来自 diff 模式的结果或 API 自身的响应。

比较时有意忽略以下内容（API 也会忽略）：
  出现在任意位置的 cache_control 标记；工具上显式设置的 strict: false / eager_input_streaming: false（默认值）；
  字符串形式的内容与单个 text block 之间的差异（两者等价）；
  text block 首尾的空白以及仅含空白的 text block；键的顺序；tools 数组中的工具顺序
  （工具按以名称为键的集合进行绑定）；尚未被任何 tool_reference（无论嵌套多深）、
  工具搜索结果或 tool_addition 按名称引用的 defer_loading 工具；thinking / redacted_thinking blocks 本身（这些块是验证对象，
  不属于被比较的前缀）。API 只要求从第二个保留的 thinking block 开始，每个块
  在生成时都紧接在如今位于它前面的保留块之后，因此原始序列中的任何
  连续片段都能正常重放（可以从开头删除、从
  末尾删除，或两端都删）。从中间移除块或重新排序会被单独标记，
  因为缺口之后的块无法通过链式校验；此外还会忽略
  system / tools / messages 以外的请求参数。比较以 URL 为来源的图像或文档时，会忽略
  URL 字符串本身。更换 URL 后若字节内容相同，本脚本和 API 都会判定为 MATCH；若
  同一 URL 提供的字节内容发生变化，API 能检测到这种不匹配，本脚本则无法察觉。

内部空白、tool_use.input 的字节内容、tool_result 的文本、图像的字节内容、工具的 strict /
eager_input_streaming 标志以及其他所有差异均计入比较。

如果一对请求中的后一条保留前一条的消息直到某个位置，再替换
该位置之后的所有内容，且从该位置起没有重放任何 thinking block（例如创建分支、
重新生成或重试最后一轮），则报告 MATCH 并附加“branch”备注，因为
API 会检查的内容均未发生变化。此判断假定两条请求在同一对话中连续发出。若采集记录
漏掉了中间的请求，实际发生的改动可能会被判为分支。

本脚本仅根据请求体推测 kind/pattern。若与 API 自身的响应不一致，
以 API 响应为准，具体包括 input_transformations 条目、HTTP 400 的响应文本
以及存在时的诊断标头。此处的比较模型有一个局限：逐对比较会将每条
请求与上一条请求比较，而 API 会根据生成各个重放块的请求
来判断该块。如果历史记录只追加内容或持续沿同一方向编辑，两者的结果一致。若
运行框架在不同模型之间切换时交替使用并恢复各自的提示词，结果会有差异（脚本已处理这种情况，此时会与
同一模型上的上一条请求比较）。某个工具后来才被引用，而在该工具进入
前缀之前生成的块也会造成差异（对应“至多”计数）。具体而言，API 统计的移除、插入和修改项数可能与本脚本不同，对
图像和文档字节内容的处理也可能变得比本脚本按整个来源比较的方式更细致。
"""
import argparse
import difflib
import glob
import json
import os
import re
import sys

# 将 stdout/stderr 重定向到管道时（例如由工具运行器执行时），Windows 上的 CPython 会使用
# ANSI 代码页进行编码，并采用 errors="strict"，因此只要有一个该代码页无法编码的字符（例如某个
# 已更改块的摘录中出现的表情符号），运行就会在报告输出到一半时中止。输出时绝不能抛出异常。
for _stream in (sys.stdout, sys.stderr):
    try:
        _stream.reconfigure(errors="backslashreplace")
    except (AttributeError, ValueError):  # 代用对象的类型不是 TextIOWrapper，无需配置
        pass

IGNORED_TOOL_KEYS = {"cache_control"}          # strict 和 eager_input_streaming 确实会参与比较
MEDIA_TYPES = {"image", "document", "image_url", "document_url"}
INT_LIMIT = 2 ** 63


def clean(obj):
    """递归删除值为 None 的键，将值为整数的浮点数转换为整数（1.0 -> 1），并且不执行排序
    （fp() 会对键排序）。此处理应用于每个参与比较的值。"""
    if isinstance(obj, dict):
        return {k: clean(v) for k, v in obj.items() if v is not None}
    if isinstance(obj, list):
        return [clean(v) for v in obj]
    if isinstance(obj, float) and obj.is_integer() and abs(obj) < INT_LIMIT:
        return int(obj)
    return obj


def canon_tool_entry(entry):
    """一个 tools[] 条目或按值提供的工具定义，采用 API 比较时使用的形式。API 会
    将保留默认值的字段存储为显式写出该值的形式，因此 `type: "custom"` 等同于
    省略 type，`description: ""` 等同于省略 description，`allowed_callers: ["direct"]`
    等同于省略 allowed_callers，而自定义条目的 strict / eager_input_streaming 默认
    为 False（比较时计入这两个字段的值，并忽略 cache_control）。"""
    entry = clean({k: v for k, v in entry.items() if k not in IGNORED_TOOL_KEYS})
    if entry.get("description") == "":
        entry.pop("description")
    if entry.get("allowed_callers") == ["direct"]:
        entry.pop("allowed_callers")
    if not entry.get("type") or entry.get("type") == "custom":
        entry.pop("type", None)
        entry.setdefault("strict", False)
        entry.setdefault("eager_input_streaming", False)
    return entry

# ----------------------------------------------------------------------------- loading


def load_requests(paths):
    """按顺序返回由 (label, body, conversation) 组成的列表。.jsonl 文件每
    行提供一个请求体，.json 文件提供一个请求体（或一个请求体列表），目录中的 *.json /
    *.jsonl 文件则按排序后的顺序读取。用于标识对话的键将配对限制在同一对话内（两个
    对话在被比较的部分原本就可能不同，因此跨对话配对会产生虚假的
    不匹配）。默认每个 .jsonl 文件对应一个对话，封装行中的 conversation_id 可以覆盖这一归属，
    所以多个对话可以共用一个文件，例如探测时就是如此。对于一起提供的未封装 .json 请求体，
    无论是在同一命令行上列出，还是放在同一目录内，都按排序后的顺序视为同一个对话
    （即 two-.json-files 用法）。"""
    out = []

    def add_file(p, default_conv):
        with open(p, "r", encoding="utf-8") as f:
            if p.endswith(".jsonl"):
                conv = os.path.splitext(p)[0]
                for i, line in enumerate(f, 1):
                    line = line.strip()
                    if not line:
                        continue
                    try:
                        out.append(("%s:%d" % (os.path.basename(p), i), json.loads(line), conv))
                    except ValueError as e:
                        raise SystemExit("%s:%d: not valid JSON (%s)" % (p, i, e))
            else:
                try:
                    data = json.load(f)
                except ValueError as e:
                    raise SystemExit("%s: not valid JSON (%s)" % (p, e))
                if isinstance(data, list):
                    for i, b in enumerate(data, 1):
                        out.append(("%s[%d]" % (os.path.basename(p), i), b, default_conv))
                else:
                    out.append((os.path.basename(p), data, default_conv))

    for p in paths:
        if os.path.isdir(p):
            for fp in sorted(glob.glob(os.path.join(p, "*.json")) + glob.glob(os.path.join(p, "*.jsonl"))):
                add_file(fp, p)
        else:
            add_file(p, "")
    bodies = []
    for label, b, conv in out:
        if isinstance(b, dict) and "request" in b and isinstance(b["request"], dict) and "messages" in b["request"]:
            # 一个捕获包装器 {request:..., conversation_id:..., headers:..., response:...}。
            # 只有文档中定义的 conversation_id 用于分组。包装器的 id 在某些捕获记录中是每个请求各自的标记，
            # 在其他捕获记录中则是关联键，因此始终不参与分组。
            if b.get("conversation_id"):
                conv = str(b["conversation_id"])
            b = b["request"]
        if not isinstance(b, dict) or "messages" not in b:
            raise SystemExit("%s: not a Messages API request body (no 'messages')" % label)
        bodies.append((label, b, conv))
    return bodies


def is_compaction_request(body):
    """如果请求体包含顶层 compaction 字段（beta compact-2026-09-04），则返回 True。这类请求用于生成摘要，其
    回复是签名块（也可能没有内容），而非一个对话轮次。drop_block_probe.py 沿用相同的判断条件。"""
    return isinstance(body, dict) and isinstance(body.get("compaction"), dict)


# ----------------------------------------------------------------------------- 规范化视图


def _text_block(text):
    return {"type": "text", "text": text}


def canon_blocks(content):
    """将 content 字段（字符串或块列表）规范化为用于绑定的形式，即一个
    块列表，其中已移除 cache_control，丢弃仅含空白字符的文本，并去除文本首尾的空白字符。
    返回 (blocks, thinking_signatures, thinking_text_by_signature)。"""
    if content is None:
        return [], [], {}
    if isinstance(content, str):
        content = [_text_block(content)]
    if not isinstance(content, list):
        content = [content]
    blocks, sigs, texts = [], [], {}
    for wire_idx, b in enumerate(content):
        if not isinstance(b, dict):
            blocks.append({"type": "_raw", "value": b, "_wire": wire_idx})
            continue
        t = b.get("type")
        if t in ("thinking", "redacted_thinking"):
            sig = b.get("signature") or b.get("data") or ""
            sigs.append((wire_idx, sig))
            if t == "thinking":
                texts[sig] = b.get("thinking")   # 保留下来以便比较后续请求中的文本（修改块会导致断裂）
            continue
        b = clean({k: v for k, v in b.items() if k != "cache_control"})
        tl = b.get("tool")
        if t == "tool_addition" and isinstance(tl, dict) and tl.get("type") == "tool_definition" \
                and isinstance(tl.get("definition"), dict):
            # 按 API 的规范形式比较，与 tools[] 条目的形式完全一致。重放时如果只是
            # 显式写出默认值（type "custom"、description ""），则不算编辑
            b["tool"] = dict(tl, definition=canon_tool_entry(tl["definition"]))
        if b.get("citations") in ([], None):
            b.pop("citations", None)
        if t == "text":
            txt = (b.get("text") or "")
            if txt.strip() == "":
                continue
            b["text"] = txt.strip()
        if t == "tool_result":
            if b.get("is_error") is False:
                b.pop("is_error")
            if isinstance(b.get("content"), str):
                b["content"] = [_text_block(b["content"])]
            if isinstance(b.get("content"), list):
                inner, _s, _t = canon_blocks(b["content"])
                b["content"] = inner
        if t in ("image", "document") and isinstance(b.get("source"), dict) and b["source"].get("type") == "url":
            # API 比较的是 URL 指向的内容字节，URL 字符串本身无需比较。移除 URL，保留其余部分
            b["source"] = {k: v for k, v in b["source"].items() if k != "url"}
            b["type"] = t + "_url"
        b["_wire"] = wire_idx
        blocks.append(b)
    return blocks, sigs, texts


def canon_system(system):
    blocks, _s, _t = canon_blocks(system if system is not None else [])
    return blocks


def _toolset_key(server):
    return "mcp_toolset:%s" % server if isinstance(server, str) and server else None


def canon_tools(tools, messages):
    """内联工具以名称为键存入映射。延迟加载的工具单独保存，只有在
    messages 中有内容提及其名称后才参与比较（见 walk）。服务端工具（type != custom）
    以 type+name 为键，MCP 工具集以服务器名称为键。compaction 块的 tool_changes 字段
    不会被读取。一旦 compaction 块替换了提及某个延迟加载工具的消息，
    该工具就视为未被提及，对它的修改也不会报告（如果该块包含 tool_changes 字段，diff_pair 会添加
    一条说明）。例外是首次携带该块的请求，
    比较时会使用较早的请求，而较早请求的消息中仍然提及
    该工具。"""
    referenced = set()

    def walk(blocks):
        # 延迟加载的工具一旦被按名称指定就会绑定。指定方式包括任意嵌套深度的 tool_reference（包括位于
        # tool_result 的 content 内部）、工具搜索结果中的 tool_references，或位于
        # 会话中途的 system 消息中的 tool_addition 块，后者可以按引用或按值指定（文档未说明
        # 按值提供的定义是否会绑定同名的延迟加载条目，谨慎起见，将这种情况也计入）
        for b in blocks or []:
            if not isinstance(b, dict):
                continue
            t = b.get("type")
            if t == "tool_reference":
                name = b.get("tool_name") or b.get("name")
                if isinstance(name, str) and name:
                    referenced.add(name)
            elif t == "tool_addition":
                tool = b.get("tool") if isinstance(b.get("tool"), dict) else b
                if tool.get("type") == "tool_definition" and isinstance(tool.get("definition"), dict):
                    tool = tool["definition"]   # inline-tools-2026-09-15 通过此包装器发送完整的 tools[] 条目
                name = tool.get("name") or tool.get("tool_name")
                if tool.get("type") in ("mcp_toolset", "mcp_toolset_reference"):
                    name = _toolset_key(tool.get("mcp_server_name") or tool.get("server_name"))
                elif tool.get("server_name") and name and not str(name).startswith(str(tool["server_name"])):
                    name = "%s_%s" % (tool["server_name"], name)
                if isinstance(name, str) and name:
                    referenced.add(name)
            inner = b.get("content")
            if isinstance(inner, list):
                walk(inner)
            elif isinstance(inner, dict):
                walk([inner])
            refs = b.get("tool_references")
            if isinstance(refs, list):
                walk(refs)
            if isinstance(inner, dict) and isinstance(inner.get("tool_references"), list):
                walk(inner["tool_references"])

    for m in messages or []:
        c = m.get("content")
        if isinstance(c, list):
            walk(c)
    inline, deferred, server_names = {}, {}, {}
    for t in tools or []:
        if not isinstance(t, dict):
            continue
        t = canon_tool_entry(t)
        name = t.get("name")
        if isinstance(name, str) and name:
            key = name
        elif not name:
            key = "%s" % t.get("type")
        else:
            key = fp(name)
        if t.get("type") == "mcp_toolset" and _toolset_key(t.get("mcp_server_name")):
            key = _toolset_key(t["mcp_server_name"])
        elif t.get("type") and t.get("type") != "custom" and isinstance(name, str) and name:
            key = "%s:%s" % (t["type"], name)
            server_names[key] = name
        if t.get("defer_loading"):
            d = {k: v for k, v in t.items() if k != "defer_loading"}
            deferred[key] = d
        else:
            inline[key] = t
    # 服务端工具以 type:name 为键，引用或按值提供的定义则仅用名称指定工具
    referenced |= {k for k, n in server_names.items() if n in referenced}
    return inline, deferred, referenced


def canon_messages(messages):
    out = []
    for m in messages or []:
        blocks, sigs, texts = canon_blocks(m.get("content"))
        entry = {"role": m.get("role"), "content": blocks}
        for k in ("clear_at", "output_config"):
            if m.get(k) is not None:
                entry[k] = m[k]
        out.append({"msg": entry, "sigs": sigs, "texts": texts})
    return out


def _strip_wire(obj):
    if isinstance(obj, dict):
        return {k: _strip_wire(v) for k, v in obj.items() if k != "_wire"}
    if isinstance(obj, list):
        return [_strip_wire(v) for v in obj]
    return obj


def fp(obj):
    return json.dumps(clean(_strip_wire(obj)), sort_keys=True, separators=(",", ":"), ensure_ascii=False)


def wire(block, fallback):
    return block.get("_wire", fallback) if isinstance(block, dict) else fallback


# ----------------------------------------------------------------------------- attribution


def first_diff_char(a, b):
    n = min(len(a), len(b))
    for i in range(n):
        if a[i] != b[i]:
            return i
    return n if len(a) != len(b) else -1


def excerpt(s, at, width=40):
    lo = max(0, at - 12)
    return ("..." if lo else "") + s[lo:at + width].replace("\n", "\\n") + ("..." if at + width < len(s) else "")


def attribute(label, old, new):
    """以 Claude Code 的风格用一行描述发生变更的标量或对象。"""
    so, sn = (old if isinstance(old, str) else fp(old)), (new if isinstance(new, str) else fp(new))
    at = first_diff_char(so, sn)
    if at < 0:
        return "%s changed (representation only)" % label
    return '%s changed at char %d: "%s" -> "%s"' % (label, at, excerpt(so, at), excerpt(sn, at))


# ----------------------------------------------------------------------------- 差异


def diff_system(a, b):
    """返回说明差异归因的字符串列表（相等时为空列表）。"""
    notes = []
    n = max(len(a), len(b))
    for i in range(n):
        if i >= len(a):
            notes.append("system[%d] added: %s" % (i, excerpt(fp(b[i]), 0)))
        elif i >= len(b):
            notes.append("system[%d] removed: %s" % (i, excerpt(fp(a[i]), 0)))
        elif fp(a[i]) != fp(b[i]):
            if a[i].get("type") == "text" and b[i].get("type") == "text":
                notes.append(attribute("system[%d]" % i, a[i]["text"], b[i]["text"]))
            else:
                notes.append(attribute("system[%d]" % i, a[i], b[i]))
    return notes


def diff_tools(ta, tb):
    ia, da, refa = ta
    ib, db, refb = tb
    notes, set_changed = [], False
    for name in sorted(set(ia) | set(ib)):
        if name not in ib:
            notes.append("tools: %s removed" % name); set_changed = True
        elif name not in ia:
            notes.append("tools: %s added" % name); set_changed = True
        elif fp(ia[name]) != fp(ib[name]):
            for field in sorted(set(ia[name]) | set(ib[name])):
                if fp(ia[name].get(field)) != fp(ib[name].get(field)):
                    notes.append(attribute("tools: %s %s" % (name, field), ia[name].get(field, ""), ib[name].get(field, "")))
    # 延迟加载的工具仅在请求 N 中被引用后才绑定（以生成时的请求为准）
    for name in sorted(refa | refb):
        if name in da or name in db:
            if name not in db:
                notes.append("tools: deferred %s (referenced) removed" % name); set_changed = True
            elif name not in da:
                pass  # 允许通过引用新加载工具
            elif fp(da[name]) != fp(db[name]):
                notes.append(attribute("tools: deferred %s (referenced)" % name, da[name], db[name]))
    return notes, set_changed


def block_type(b):
    return b.get("type") if isinstance(b, dict) else type(b).__name__


def _item_count(msgs):
    """按服务端的规则统计条目数，每条消息和每个 content 块各计一项。"""
    return sum(1 + len(x["msg"]["content"]) for x in msgs)


def _block_diffs(A, B, changed_idx):
    """对消息中的原位编辑生成块级操作码。返回 (mod, rem, ins, notes,
    first_path, first_pos)，其中 mod/rem/ins 均为由 (msg_index, block_type) 组成的列表。"""
    mod, rem, ins, notes = [], [], [], []
    first_path, first_pos, first_wire = None, None, None
    for i in changed_idx:
        ai, bi = A[i]["msg"], B[i]["msg"]
        ca, cb = ai["content"], bi["content"]
        if ai.get("role") != bi.get("role") or ai.get("clear_at") != bi.get("clear_at"):
            notes.append("messages[%d] role or clear_at changed" % i)
            mod.append((i, "message"))
            if first_path is None:
                first_path, first_pos, first_wire = "messages.%d" % i, "at", (i, -1)
        bsm = difflib.SequenceMatcher(a=[fp(x) for x in ca], b=[fp(x) for x in cb], autojunk=False)
        for bop, a1, a2, b1, b2 in bsm.get_opcodes():
            if bop == "equal":
                continue
            if first_path is None:
                if bop == "delete":
                    w = wire(ca[a1 - 1], a1 - 1) if a1 else 0
                    first_path, first_pos = ("messages.%d.content.%d" % (i, w), "after" if a1 else "before")
                    first_wire = (i, wire(ca[a1], a1))
                else:
                    first_path, first_pos = ("messages.%d.content.%d" % (i, wire(cb[b1], b1)), "at")
                    first_wire = (i, wire(cb[b1], b1))
            if bop == "replace" and (a2 - a1) == (b2 - b1):
                for q in range(a2 - a1):
                    ta, tb = block_type(ca[a1 + q]), block_type(cb[b1 + q])
                    mod.append((i, ta))   # API 根据已存储（旧）条目的 type 判定变更
                    label = "messages[%d] (%s) content[%d] (%s%s)" % (i, ai["role"], wire(ca[a1 + q], a1 + q), ta, "" if ta == tb else " -> " + tb)
                    notes.append(attribute(label, ca[a1 + q], cb[b1 + q]))
            elif bop == "replace":
                # 长度不等时，按顺序将同类型的新旧块配对，并将配对的块记为
                # 变更。只有未配对的块才记为移除或插入
                old_q, new_q = list(range(a1, a2)), list(range(b1, b2))
                paired = []
                for q in old_q:
                    for r in new_q:
                        if r not in [pr for _, pr in paired] and block_type(ca[q]) == block_type(cb[r]):
                            paired.append((q, r))
                            break
                for q, r in paired:
                    mod.append((i, block_type(ca[q])))
                    notes.append(attribute("messages[%d] (%s) content[%d] (%s)" % (i, ai["role"], wire(ca[q], q), block_type(ca[q])), ca[q], cb[r]))
                for q in old_q:
                    if q not in [pq for pq, _ in paired]:
                        rem.append((i, block_type(ca[q])))
                        notes.append("messages[%d] (%s) content[%d] (%s) removed: %s" % (i, ai["role"], wire(ca[q], q), block_type(ca[q]), excerpt(fp(ca[q]), 0)))
                for r in new_q:
                    if r not in [pr for _, pr in paired]:
                        ins.append((i, block_type(cb[r])))
                        notes.append("messages[%d] (%s) content[%d] (%s) inserted: %s" % (i, ai["role"], wire(cb[r], r), block_type(cb[r]), excerpt(fp(cb[r]), 0)))
            else:
                for q in range(a1, a2):
                    rem.append((i, block_type(ca[q])))
                    notes.append("messages[%d] (%s) content[%d] (%s) removed: %s" % (i, ai["role"], wire(ca[q], q), block_type(ca[q]), excerpt(fp(ca[q]), 0)))
                for q in range(b1, b2):
                    ins.append((i, block_type(cb[q])))
                    notes.append("messages[%d] (%s) content[%d] (%s) inserted: %s" % (i, ai["role"], wire(cb[q], q), block_type(cb[q]), excerpt(fp(cb[q]), 0)))
    return mod, rem, ins, notes, first_path, first_pos, first_wire


def _classify_in_place(A, B, changed_idx):
    mod, rem, ins, notes, first_path, first_pos, first_wire = _block_diffs(A, B, changed_idx)
    n_mod, n_rem, n_ins = len(mod), len(rem), len(ins)
    if n_mod and not n_rem and not n_ins:
        kind = "blocks_modified"
    elif n_rem and not n_mod and not n_ins:
        kind = "blocks_removed"
    elif n_ins and not n_mod and not n_rem:
        kind = "blocks_inserted"
    else:
        kind = "blocks_replaced"
    touched = sorted(set(i for i, _ in mod + rem + ins) | set(changed_idx))
    first_message_only = touched and max(touched) == 0
    types_changed = {t for _, t in mod} | {t for _, t in rem} | {t for _, t in ins}
    only_media = bool(types_changed) and types_changed <= MEDIA_TYPES
    blocks_carried = sum(len(x["msg"]["content"]) for x in A)
    roles_touched = {A[i]["msg"]["role"] for i in touched}

    def user_text_removed(entry):
        i, t = entry
        return t == "text" and A[i]["msg"]["role"] == "user"

    def later_user_turns(i):
        return sum(1 for x in A[i + 1:] if x["msg"]["role"] == "user")

    pattern = "unknown"
    if kind == "blocks_modified":
        if types_changed <= {"image_url", "document_url"}:
            pattern = "image_url_resigned"
        elif types_changed <= {"tool_result"}:
            pattern = "tool_results_rewritten"
        elif types_changed <= {"tool_use", "server_tool_use", "mcp_tool_use"}:
            pattern = "tool_use_rewritten"
        elif roles_touched == {"system"}:
            pattern = "system_block_rerendered"
        elif only_media:
            pattern = "media_stripped"
        elif n_mod >= 4 and ((n_mod * 2 >= blocks_carried and len(types_changed) > 1) or n_mod >= blocks_carried):
            pattern = "reserialized"
        elif first_message_only:
            pattern = "first_message_rewritten"
    elif kind == "blocks_removed":
        if n_rem == 1:
            i, t = rem[0]
            if user_text_removed(rem[0]) and later_user_turns(i) <= 1 and i != 0:
                pattern = "reminder_stripped"
            elif only_media:
                pattern = "media_stripped"
            elif first_message_only:
                pattern = "first_message_rewritten"
            elif user_text_removed(rem[0]):
                pattern = "history_block_stripped"
        else:
            if roles_touched == {"system"}:
                pattern = "system_blocks_stripped"
            elif only_media:
                pattern = "media_stripped"
            elif first_message_only:
                pattern = "first_message_rewritten"
    elif kind == "blocks_inserted":
        if n_ins == 1 and ins[0][1] in ("text",) and ins[0][0] != 0:
            pattern = "block_inserted"
        elif any(t == "compaction" for _, t in ins):
            pattern = "compaction_summary"
        elif first_message_only:
            pattern = "first_message_rewritten"
    else:
        if only_media:
            pattern = "media_stripped"
        elif first_message_only:
            pattern = "first_message_rewritten"
    return {"kind": kind, "pattern": pattern, "notes": notes, "changed_validated": first_path,
            "position": first_pos, "items_modified": n_mod, "items_removed": n_rem, "items_inserted": n_ins,
            "messages_delta": 0, "first_changed_msg": min(touched), "first_changed_wire": first_wire, "reading": "in-place"}


def _classify_runs(A, B, ops):
    notes = []
    deletes = [op for op in ops if op[0] == "delete"]
    replaces = [op for op in ops if op[0] == "replace"]
    inserts = [op for op in ops if op[0] == "insert"]
    first_i1 = min(op[1] for op in ops)
    for op, i1, i2, j1, j2 in ops:
        if op == "delete":
            notes.append("messages[%d..%d] removed (%s)" % (i1, i2 - 1, ", ".join(A[q]["msg"]["role"] for q in range(i1, i2))))
        elif op == "insert":
            notes.append("%d message(s) inserted before messages[%d] (%s)" % (j2 - j1, i1, ", ".join(B[q]["msg"]["role"] for q in range(j1, j2))))
        else:
            notes.append("messages[%d..%d] replaced by %d message(s): %s" % (i1, i2 - 1, j2 - j1, excerpt(fp(B[j1]["msg"]), 0, 60)))
    removed_msgs = sum(i2 - i1 for op, i1, i2, j1, j2 in ops if op != "insert")
    inserted_msgs = sum(j2 - j1 for op, i1, i2, j1, j2 in ops if op != "delete")
    items_removed = sum(1 + len(A[q]["msg"]["content"]) for op, i1, i2, j1, j2 in ops if op != "insert" for q in range(i1, i2))
    items_inserted = sum(1 + len(B[q]["msg"]["content"]) for op, i1, i2, j1, j2 in ops if op != "delete" for q in range(j1, j2))
    res = {"notes": notes, "items_removed": items_removed, "items_inserted": items_inserted, "items_modified": 0,
           "messages_delta": inserted_msgs - removed_msgs, "first_changed_msg": first_i1, "reading": "runs"}
    removed_types = {block_type(b) for op, i1, i2, j1, j2 in ops if op != "insert" for q in range(i1, i2) for b in A[q]["msg"]["content"]}
    only_media = bool(removed_types) and removed_types <= MEDIA_TYPES and not inserts
    if len(deletes) == 1 and not replaces and not inserts:
        op, i1, i2, j1, j2 = deletes[0]
        res["kind"] = "blocks_removed"
        if i1 == 0 and (i2 - i1) >= 1:
            res.update(pattern="rolling_truncation", changed_validated="messages.0", position="before")
        elif all(A[q]["msg"]["role"] == "system" for q in range(i1, i2)) and (i2 - i1) >= 2:
            res.update(pattern="system_blocks_stripped", changed_validated="messages.%d" % (i1 - 1), position="after")
        elif only_media:
            res.update(pattern="media_stripped", changed_validated="messages.%d" % (i1 - 1), position="after")
        elif (i2 - i1) >= 2 and (i2 - i1) >= 2 * i1:
            res.update(pattern="tail_kept", changed_validated="messages.%d" % (i1 - 1), position="after")
        else:
            res.update(pattern="unknown", changed_validated="messages.%d" % (i1 - 1), position="after")
        return res
    if len(replaces) == 1 and not deletes and not inserts:
        op, i1, i2, j1, j2 = replaces[0]
        has_compaction = any(isinstance(b, dict) and b.get("type") == "compaction" for q in range(j1, j2) for b in B[q]["msg"]["content"])
        res["kind"] = "blocks_replaced"
        if has_compaction or (items_removed >= 8 and items_removed >= 2 * items_inserted and (j2 - j1) < (i2 - i1)):
            res.update(pattern="compaction_summary", changed_validated="messages.%d" % j1, position="at")
        elif (j2 - j1) < (i2 - i1):
            res.update(pattern="unknown", changed_validated="messages.%d" % j1, position="at",
                       note="shorter run in place, but fewer than 8 items removed: the API names this compaction_summary only past that size")
            res["notes"].append(res.pop("note"))
        else:
            res.update(pattern="unknown", changed_validated="messages.%d" % j1, position="at")
        return res
    if inserts and not deletes and not replaces:
        res.update(kind="blocks_inserted", pattern="unknown", changed_validated="messages.%d" % inserts[0][3], position="at")
        return res
    res.update(kind="many_changes" if len(ops) > 2 else "blocks_replaced", pattern="unknown",
               changed_validated="messages.%d" % first_i1, position="at")
    return res


def diff_messages(A, B):
    """A 和 B 是规范化的消息列表（分别来自请求 N 和请求 N+1）。返回一个字典，用于描述
    messages 部分的比较结论。如果 A 是 B 中未改动的前缀，则返回 None（不计链路警告）。"""
    fa = [fp(x["msg"]) for x in A]
    fb = [fp(x["msg"]) for x in B]
    res = {"notes": [], "thinking_notes": []}

    # 在共有区段检查思考链。API 要求第一个保留的 thinking 块之后的每个保留块
    # 在生成时都紧接在如今位于它前面的那个保留块之后，因此
    # 保留的块必须是原始序列中任意一段连续的区间。若某个保留块的
    # 前驱块缺失，或者块的顺序发生变化，断点之后的块就无法通过检查。
    shared = min(len(A), len(B))
    seq_a = [(i, s) for i in range(shared) for _w, s in A[i]["sigs"] if fa[i] == fb[i]]
    seq_b = [(i, s) for i in range(shared) for _w, s in B[i]["sigs"] if fa[i] == fb[i]]
    sa = [s for _i, s in seq_a]
    sb = [s for _i, s in seq_b]
    later = [(i, s) for i in range(shared, len(B)) for _w, s in B[i]["sigs"]]   # 请求 N 之后生成的块
    if sb and sa != sb and later and [s for s in sb if s in sa] and [s for s in sb if s in sa][-1] != sa[-1]:
        res["thinking_notes"].append(
            "the newest already-sent thinking block (messages[%d]) was removed while a later block (messages[%d]) remains: "
            "that later block was minted right after the removed one, so its recorded predecessor is gone (predecessor_missing)"
            % (seq_a[-1][0], later[0][0]))
    elif sb and sa != sb:
        kept = [s for s in sb if s in sa]
        new_in_b = [s for s in sb if s not in sa]
        idx = [sa.index(s) for s in kept]
        ok = (not new_in_b) and idx == sorted(idx) and (not idx or idx == list(range(idx[0], idx[0] + len(idx))))
        if not ok:
            if idx != sorted(idx):
                what = "re-sent in a different order (predecessor_reordered)"
            elif new_in_b:
                what = "re-sent with thinking blocks that were not in the earlier request"
            else:
                gaps = [sa[q] for q in range(idx[0], idx[-1]) if q not in idx]
                first_gap = next((i for i, s in seq_a if s in gaps), None)
                what = "re-sent with a thinking block removed from the MIDDLE of the kept run (first gap in messages[%s]); the kept block after the gap fails the predecessor check (predecessor_missing)" % first_gap
            res["thinking_notes"].append(
                "thinking blocks in the already-sent turns %s: the API accepts any contiguous window of the original "
                "blocks (drop from the front, from the back, or both) and nothing else" % what)

    # 重放的 thinking 块与较早请求使用同一签名发送的块相比，文本有所不同
    texts_a = {s: t for x in A for s, t in x.get("texts", {}).items()}
    for i, x in enumerate(B):
        for s, t in x.get("texts", {}).items():
            if s in texts_a and texts_a[s] != t:
                res["thinking_notes"].append(
                    "the thinking text of the block in messages[%d] differs from the earlier request that carried the same signature: "
                    "the API rejects a modified thinking block with a 400 (truncated, summarized or re-wrapped thinking is an edit)" % i)
                break

    if len(B) >= len(A) and fb[:len(A)] == fa:
        return None if not res["thinking_notes"] else {"pattern": None, "kind": None, **res}

    # 分支、重新生成或重试时，共有前缀在分歧点之前保持完整，且没有重放的
    # thinking 块位于分歧点或其后，因此 API 检查的内容均未发生变化
    k = 0
    while k < min(len(A), len(B)) and fa[k] == fb[k]:
        k += 1
    if all(i < k for i, _w in thinking_positions(B)):
        res.update({"kind": None, "pattern": None, "branch": True, "divergence": k})
        res["notes"].append("tail replaced from messages[%d] on, after the last replayed thinking block -- "
                            "nothing the API checks has changed (a compaction that replays no earlier thinking, a branch, a regenerate, or a retry)" % k)
        return res

    # 有两种解读：原位修改（位置相同，部分消息不同），或移除或替换连续的消息段
    in_place = None
    if len(B) >= len(A):
        changed_idx = [i for i in range(len(A)) if fa[i] != fb[i]]
        in_place = _classify_in_place(A, B, changed_idx)
    sm = difflib.SequenceMatcher(a=fa, b=fb, autojunk=False)
    ops = [list(op) for op in sm.get_opcodes() if op[0] != "equal"]
    if ops and ops[-1][0] == "replace" and ops[-1][2] == len(fa) and (ops[-1][4] - ops[-1][3]) > (ops[-1][2] - ops[-1][1]):
        op, i1, i2, j1, j2 = ops[-1]          # 用 B 中更长的尾部替换 A 的尾部，相当于编辑并新增轮次
        ops[-1] = ["replace", i1, i2, j1, j1 + (i2 - i1)]
    if ops and ops[-1][0] == "insert" and ops[-1][2] == len(fa):
        ops = ops[:-1]                         # 新追加的轮次符合预期
    runs = _classify_runs(A, B, [tuple(op) for op in ops]) if ops else None
    if in_place is not None and runs is not None:
        # 按服务端的条目计数方式计算成本。一条有变更的消息计为一个条目，其中有变更的块另外计入
        cost_in_place = (in_place["items_modified"] + in_place["items_removed"] + in_place["items_inserted"]
                         + len([i for i in range(len(A)) if fa[i] != fb[i]]))
        cost_runs = runs["items_removed"] + runs["items_inserted"]
        chosen = in_place if cost_in_place <= cost_runs else runs
    else:
        chosen = in_place or runs
    if chosen is None:
        return None
    res.update(chosen)
    return res


def thinking_positions(B):
    """请求 N+1 中每个 thinking 块的 (msg_index, wire_block_index)。"""
    out = []
    for i, x in enumerate(B):
        for w, _s in x["sigs"]:
            out.append((i, w))
    return out


def _model_key(model):
    """同一模型带日期的别名（claude-x-5-1 和 claude-x-5-1-20260901，或 -latest）可以读取彼此生成的块。
    比较时使用不带日期的名称，因此这里将它们视为同一模型。"""
    return re.sub(r"-(\d{8}|latest)$", "", model or "")


def compaction_start(messages):
    """返回包含最后一个 content 非 null 的 compaction 块的消息索引，找不到时返回 0。API 会比较
    从该块开始的消息（进行服务端 compaction 时，受检前缀从这里重新开始）。
    该块之前的内容都不在检查范围内，因此客户端丢弃这些消息不算作修改。"""
    start = None
    for i, m in enumerate(messages or []):
        c = m.get("content") if isinstance(m, dict) else None
        if isinstance(c, list):
            for b in c:
                if isinstance(b, dict) and b.get("type") == "compaction" and b.get("content") is not None:
                    start = i
    return start


def _has_signed_block(message):
    """如果一条消息包含同时带有签名和摘要的 compaction 块（compact-2026-09-04 类型），则返回 True。"""
    c = message.get("content") if isinstance(message, dict) else None
    return isinstance(c, list) and any(isinstance(b, dict) and b.get("type") == "compaction" and b.get("signature")
                                       and b.get("content") is not None for b in c)


def _signed_block_alone(messages):
    """如果 messages[0] 是一个携带摘要、已签名且作为独立消息发送的 compaction 块（compact-2026-09-04 块），
    则返回 True。在该块之前，跳过 content 为 null 的 compaction 块和回退块。在该块之后，跳过固定的 MCP
    工具列表（一个 mcp_tool_listing 块）以及 content 为 null 的 compaction 块。遇到其他内容时返回 False，随后
    diff_pair 回退到以 compaction 块为边界的比较（该块之前的内容均不参与比较）。"""
    first = (messages or [None])[0]
    c = first.get("content") if isinstance(first, dict) else None
    if not isinstance(c, list) or not c or not all(isinstance(b, dict) for b in c):
        return False
    signed = next((i for i, b in enumerate(c) if b.get("type") == "compaction" and b.get("signature")
                   and b.get("content") is not None), None)
    if signed is None:
        return False
    ignored = lambda b: b.get("type") == "compaction" and b.get("content") is None
    return (all(ignored(b) or b.get("type") == "fallback" for b in c[:signed])
            and all(ignored(b) or b.get("type") == "mcp_tool_listing" for b in c[signed + 1:]))


def _signed_blocks(messages):
    """按发送顺序列出每个携带摘要的已签名 compaction 块的位置（"messages[i].content[j]"）。"""
    out = []
    for i, m in enumerate(messages or []):
        c = m.get("content") if isinstance(m, dict) else None
        for j, b in enumerate(c if isinstance(c, list) else []):
            if isinstance(b, dict) and b.get("type") == "compaction" and b.get("signature") and b.get("content") is not None:
                out.append("messages[%d].content[%d]" % (i, j))
    return out


def _carries_tool_changes(messages):
    first = (messages or [None])[0]
    c = first.get("content") if isinstance(first, dict) else None
    return any(isinstance(b, dict) and b.get("type") == "compaction" and "tool_changes" in b
               for b in (c if isinstance(c, list) else []))


def _kept_alignment(A_all, B_msgs):
    """如果较晚请求的 messages[0] 包含一个较早请求中没有的 compaction 块，则返回较早请求的
    messages 中与较晚请求的 messages[1] 对齐的索引，找不到时返回 None。对齐以 thinking
    签名为锚点：如果一条保留的 assistant 消息中的 thinking 块也出现在较早的请求中，就能确定偏移量（签名
    具有唯一性，因此不会像消息字节相同那样碰巧匹配，例如重复出现的 "continue"）。如果没有这样的
    锚点，就属于较早的形式（该块随回复返回，块之后的内容全是新增的），此时
    返回 None。有多个锚点时，选择能让最多保留消息逐字节匹配的偏移量。数量相同时，选择靠后的偏移量。
    保留的消息即使经过编辑，仍会按同样方式对齐，之后会报告该编辑。仅当已签名的块
    作为独立消息发送时，才调用此函数（_signed_block_alone）。"""
    fa = [fp(x["msg"]) for x in A_all]
    fb = [fp(x["msg"]) for x in B_msgs]
    sig_at = {}
    for j, x in enumerate(A_all):
        for _w, s in x["sigs"]:
            if s:   # 未签名的块无法用作对齐依据，因为 "" 并不唯一
                sig_at.setdefault(s, j)
    best, best_score = None, -1
    for k in range(1, len(B_msgs)):
        for _w, s in B_msgs[k]["sigs"]:
            j = sig_at.get(s) if s else None
            if j is None or j - (k - 1) < 0:
                continue
            offset = j - (k - 1)
            score = sum(1 for q in range(1, len(fb)) if offset + q - 1 < len(fa) and fa[offset + q - 1] == fb[q])
            if score > best_score or (score == best_score and offset > best):
                best, best_score = offset, score
    return best


def from_compaction(messages):
    """参与比较的消息范围从最后一个已应用的 compaction 块所在的消息开始。
    返回 (messages, 起始索引)，没有 compaction 块时用 None 作为起始索引。"""
    s = compaction_start(messages)
    return ((messages or [])[s:] if s is not None else (messages or [])), s


def _signed_signature(message):
    """返回规范化消息的 content 中第一个带有摘要的 compaction 块的签名，找不到时返回 None。"""
    c = message.get("content") if isinstance(message, dict) else None
    return next((b.get("signature") for b in (c if isinstance(c, list) else [])
                 if isinstance(b, dict) and b.get("type") == "compaction" and b.get("signature") and b.get("content") is not None), None)


def _pick_compaction_request(pending, A_all, kept_at):
    """确定采用该块的请求是从哪个待采用的 compaction 请求取得该块的。符合条件的请求，其消息必须与
    较早请求开头的消息一致（或者与较早请求的全部消息加上回复一致）。如果某个保留的 thinking
    块确定了被丢弃消息的范围（kept_at），该请求的消息条数还必须等于被丢弃的条数。选择符合条件的最新请求。返回
    (label, body, n) 或 (None, None, 0)。"""
    tied = []
    a_fp = [fp(x["msg"]) for x in A_all]
    for label, body in pending or []:
        C_msgs = canon_messages(body.get("messages")) if isinstance(body.get("messages"), list) else []
        n = len(C_msgs)
        c_fp = [fp(x["msg"]) for x in C_msgs]
        # 该请求包含较早请求的前 n 条消息，或者包含它的所有消息以及回复和
        # 发送压缩请求前添加的所有工具结果。无论哪种情况，该块都会替换较早请求的一个前缀
        # request
        if n and a_fp and (a_fp[:n] == c_fp or c_fp[:len(a_fp)] == a_fp):
            tied.append((label, body, n))
    if kept_at is not None:
        exact = [t for t in tied if t[2] == kept_at]
        if exact:
            return exact[-1]
    return tied[-1] if tied else (None, None, 0)


def diff_pair(reqA, reqB, mint_models=None, compaction_requests=None):
    """mint_models 是可选的 {signature: model id that produced the block}，由 run_diff 根据
    捕获顺序构建。仅用于区分本次调用的模型生成的块与
    其他模型生成的块。其他模型生成的块由模型检查判定，不参与此处的前缀比较。
    compaction_requests 是已捕获但尚未采用的 compaction 请求（beta compact-2026-09-04），以 (label, body) 表示，
    并按捕获顺序排列。当较晚的请求采用某个块时，API 会使用生成该块的 compaction 请求的系统提示词
    和工具来检查保留的轮次，而非使用上一轮的系统提示词和工具。因此，生成该块的请求会作为
    比较基准，采用该块的请求必须恰好丢弃该 compaction 请求所携带的消息。随后，结果中会包含
    adopted_compaction=True 和 reference_request=<label>（无法关联到已捕获的请求时为 None）。"""
    B_sys = canon_system(reqB.get("system"))
    B_tools = canon_tools(reqB.get("tools"), reqB.get("messages"))
    B_msgs = canon_messages(reqB.get("messages"))
    b_start = compaction_start(reqB.get("messages"))
    compaction_note = None
    boundary_notes, boundary_mismatch, adopted, reference, reference_label, block_altered = [], None, False, reqA, None, False
    if b_start is not None:
        # 检查从最后一个已应用的压缩块重新开始。该块之前的所有内容都不在比较范围内，因此
        # 较早请求中位于该块之前的消息会替换为较晚请求中对应的副本（这种构造方式确保两者
        # 完全相同），随后将较早请求对齐到这个前缀之后的同一条压缩消息。因此，索引
        # 仍沿用较晚请求发送时的索引，API 自身的诊断也使用这些索引。如果较早请求
        # 未包含该块（该压缩块是在对它的回复中返回的），则边界之后的内容此前均不存在，
        # 因此较早请求没有可供比较的前缀。
        A_all = canon_messages(reqA.get("messages"))
        signed_blocks = _signed_blocks(reqB.get("messages"))
        target = fp(B_msgs[b_start]["msg"])
        j = next((i for i, x in enumerate(A_all) if fp(x["msg"]) == target), None)
        if j is None:
            # 同一个已签名块的字节发生变化（经过领域对象来回转换时，其摘要被裁剪），属于
            # 对已签名块的编辑，API 会拒绝这种编辑。通过签名在较早请求中找到该块，较早请求曾将它
            # 作为独立消息发送，这样下面的比较就会报告字节差异，避免将该
            # 块当成新块。如果块的签名也发生了变化，且没有丢弃其他内容，后续检查会识别出这种情况。
            sig = _signed_signature(B_msgs[b_start]["msg"])
            j = next((i for i, x in enumerate(A_all) if sig and _signed_block_alone([x["msg"]]) and _signed_signature(x["msg"]) == sig), None)
            block_altered = j is not None
        kept_at = (_kept_alignment(A_all, B_msgs)
                   if j is None and b_start == 0 and _signed_block_alone(reqB.get("messages")) else None)
        if j is None and b_start == 0 and _signed_block_alone(reqB.get("messages")):
            label, creq, n = _pick_compaction_request(compaction_requests, A_all, kept_at)
            if kept_at == 1 and _signed_block_alone(reqA.get("messages")) and creq is None:
                # 较早请求已以一个单独发送的已签名块开头，较晚请求用
                # 另一个块替换了它，同时没有丢弃任何其他内容，捕获记录中也没有与该替换块关联的压缩请求。再次压缩
                # 会对旧块及其后的所有内容生成摘要，因此有效的新块会替换不止一条
                # 消息。这里是旧块在修改签名后被重新发送，这种编辑会被 API 拒绝。比较
                # 这两条各自包含一个块的消息。
                j, kept_at, block_altered = 0, None, True
        if j is None and b_start == 0 and _signed_block_alone(reqB.get("messages")):
            adopted = True
            if creq is not None:
                # API 会根据压缩请求当时使用的 system 提示词和工具检查保留的轮次，并且
                # 采用该压缩块的请求必须恰好丢弃压缩请求所包含的消息（如果丢弃得更少，模型会看到
                # 两次纳入这些消息；更进一步，保留的轮次不再接在已总结的消息之后，其中的 thinking 也无法通过校验）。
                reference, reference_label = creq, label
                if kept_at is None:
                    # 没有保留下来的 thinking 块可用来定位被移除的范围，因此根据 compaction 请求确定该范围：保留的
                    # 消息是先前请求中位于已总结消息之后的那些消息。
                    kept_at = n
                if kept_at > n:
                    boundary_mismatch = ("the adopting request dropped messages[0..%d] of the earlier request, but the compaction request "
                                         "(%s) carried only messages[0..%d]: the kept turns no longer directly follow the summarized "
                                         "messages, so their thinking fails the check" % (kept_at - 1, label, n - 1))
                elif kept_at < n:
                    boundary_notes.append("the adopting request dropped messages[0..%d] of the earlier request, but the compaction request "
                                          "(%s) carried messages[0..%d]: the summarized messages left behind the block are not rejected, "
                                          "the model sees them twice (summary, then verbatim), and whether the thinking inside them still "
                                          "verifies is not documented -- drop them" % (kept_at - 1, label, n - 1))
                if len(compaction_requests or []) > 1:
                    boundary_notes.append("%d compaction requests were pending; %s is the one whose messages tie to the dropped range"
                                          % (len(compaction_requests), label))
            elif compaction_requests:
                boundary_notes.append("no captured compaction request carries the first messages of the earlier request (%s pending), so "
                                      "the system prompt and tools the summary ran under, and the exact messages it summarized, were "
                                      "not verified" % ", ".join(l for l, _b in compaction_requests))
            else:
                boundary_notes.append("no compaction request was captured before this adoption, so the system prompt and tools it ran "
                                      "under, and the exact messages it summarized, were not verified")
        if j is None and kept_at is not None:
            # 将签名块放在开头，用它替换所总结的消息（compact-2026-09-04 的形式）：
            # 先前请求没有这个块，但块后面的消息就是先前请求中位置靠后的那些消息，
            # 仍以发送 compaction 请求时那些已总结消息的状态为基准进行校验。对齐
            # 先前请求中仍然存在的一个保留 thinking 块（或按捕获到的 compaction 请求的
            # 消息数对齐），这样就能报告对保留轮次所做的修改。
            A_msgs = B_msgs[:1] + A_all[kept_at:]
            if kept_at >= len(A_all):
                compaction_note = ("the leading compaction block (messages[0] of the later request, which the earlier request does not "
                                   "carry) stands in for every message of the earlier request: nothing of it is kept, and the messages "
                                   "behind the block are taken as new (no kept thinking ties them to the earlier request)")
            else:
                compaction_note = ("compared the kept messages behind a leading compaction block (messages[0] of the later request, "
                                   "which the earlier request does not carry) against messages[%d..] of the earlier request: the block "
                                   "stands in for everything before those messages" % kept_at)
            if reference is not reqA:
                compaction_note += ("; system and tools on this pair are compared against the compaction request %s, which is what "
                                    "the API checks the kept turns against, not against the earlier turn" % reference_label)
        elif j is None and b_start == 0 and _has_signed_block((reqB.get("messages") or [None])[0]):
            A_msgs = B_msgs[:b_start]
            # 有两个签名块时，下方的警告会说明为何未进行任何比较；这条说明会给出错误的原因
            compaction_note = None if len(signed_blocks) > 1 else ("the later request starts with a compaction block the earlier request does not carry, and no kept "
                               "thinking block behind it (in a message of its own, signed) ties the kept messages to the earlier "
                               "request: nothing was compared. The signed-block shape is checked only when the block is sent as a "
                               "message of its own and a kept turn's thinking, or a captured compaction request, ties it to the "
                               "earlier request")
        elif j is None:
            A_msgs = B_msgs[:b_start]
            compaction_note = ("compared from the compaction block in messages[%d] of the later request, which the earlier request "
                               "does not carry (it arrived in the reply): the check restarts there, so nothing before it is compared" % b_start)
        else:
            A_msgs = B_msgs[:b_start] + A_all[j:]
            compaction_note = ("compared from the compaction block in messages[%d] of the later request (messages[%d] of the earlier one): "
                               "the check restarts there, so earlier messages and thinking are outside it" % (b_start, j))
    else:
        A_msgs = canon_messages(reqA.get("messages"))
        signed_blocks = []
    A_sys = canon_system(reference.get("system"))
    A_tools = canon_tools(reference.get("tools"), reference.get("messages"))
    ambiguous_note = None
    if len(signed_blocks) > 1:
        # API 要求每个请求恰好包含一个有内容的签名块（重复的块会导致 400），因此此处
        # 比较的是 API 会直接拒绝的请求；与链断裂的情况一样，报告为警告。
        ambiguous_note = ("%d signed compaction blocks with content (%s): the API accepts one per request and rejects this "
                          "request with a 400 -- send only the block the last compaction returned"
                          % (len(signed_blocks), ", ".join(signed_blocks)))

    sys_notes = diff_system(A_sys, B_sys)
    tool_notes, set_changed = diff_tools(A_tools, B_tools)
    msg = diff_messages(A_msgs, B_msgs)
    if boundary_mismatch and not (msg and msg.get("kind")):
        # 采用 compaction 块时移除了过多消息：按 API 的做法，将其报告为保留轮次中的 thinking 无法通过校验
        msg = {"kind": "blocks_removed", "pattern": "tail_kept", "changed_validated": "messages.1", "notes": [boundary_mismatch],
               "first_changed_msg": 1, "thinking_notes": list((msg or {}).get("thinking_notes", []))}
    elif boundary_mismatch:
        # 无论如何修改保留轮次的内部内容，从该边界起，每个保留块都无法通过校验
        msg.setdefault("notes", []).append(boundary_mismatch)
        msg["first_changed_msg"], msg["first_changed_wire"] = 1, None
    if block_altered and msg and msg.get("kind"):
        msg.setdefault("notes", []).append("messages[0] is the signed compaction block of the earlier request with different bytes: the API "
                                           "rejects the whole request (a 400 whose error.details.error_code starts with compaction_) rather than dropping "
                                           "thinking, so the block counts on this row are what a corrected request would replay")

    in_check = [(i, w) for i, w in thinking_positions(B_msgs) if b_start is None or i >= b_start]   # 此项检查能够判定的块
    replayed = len(in_check)
    demoted = []
    if adopted and replayed == 0 and (sys_notes or tool_notes):
        # 该块位于开头，后面没有保留的 thinking（进行了完整的 compaction，或保留的轮次不含 thinking），
        # 因此更改系统提示词或工具集不会使任何块失效：这就是操作指南
        # 建议明确设定、且 API 接受的边界（先对所有消息执行 compaction，再进行更改）。报告为说明，不计作修改。
        demoted = ["%s changed at a compaction boundary with no kept thinking behind the block: accepted by the API, "
                   "nothing to fail (%s)" % (" and ".join(s for s, n in (("system", sys_notes), ("tools", tool_notes)) if n),
                                              "; ".join(sys_notes + tool_notes))]
        sys_notes, tool_notes = [], []

    sections = []
    if sys_notes:
        sections.append("system")
    if tool_notes:
        sections.append("tools")
    if msg and msg.get("kind"):
        sections.append("messages")

    result = {"replayed_thinking_blocks": replayed, "sections": sections, "notes": [], "thinking_notes": []}
    if b_start is not None:
        result["compaction_boundary"] = b_start
    if adopted:
        result["adopted_compaction"] = True
        result["reference_request"] = reference_label
    if msg:
        result["thinking_notes"] = list(msg.get("thinking_notes", []))
    if ambiguous_note:
        result["thinking_notes"].append(ambiguous_note)
    extra_notes = demoted + boundary_notes
    if B_tools[1] and _carries_tool_changes(reqB.get("messages")):
        extra_notes.append("the compaction block carries tool_changes, which this script does not read: an edit to a "
                           "deferred tool that only the summarized messages named is reported on the first request "
                           "that carries the block and not on later ones")
    # 模型不属于参与比较的前缀，因此更换模型不算前缀修改，也绝不会
    # 使匹配变为不匹配。模型变更会单独报告，因为 API 还会对每个重放的块执行模型
    # 校验；因该校验被丢弃的块会带有 model_binding_mismatch 原因。
    model_a, model_b = reqA.get("model"), reqB.get("model")
    if model_a and model_b and model_a != model_b:
        result["model_switch"] = {"from": model_a, "to": model_b}
        if replayed:
            model_note = (
                "model switch: %s -> %s with %d replayed thinking block(s). Not a prefix edit (the model is not part of what the "
                "signature binds), so this pair still reads as %s for the prefix check; the model check decides separately whether "
                "%s can read blocks produced by %s (a drop shows as reason=model_binding_mismatch, not prefix_binding_mismatch)."
                % (model_a, model_b, replayed, "MATCH" if not sections else "MISMATCH", model_b, model_a))
            if sections:
                model_note += (" If %s cannot read blocks produced by %s, the model check drops them as "
                               "model_binding_mismatch before the prefix check sees them, so this edit goes unreported on this request and "
                               "surfaces on the next request that runs on a model that can read them; if it can read them, the prefix "
                               "check applies now." % (model_b, model_a))
        else:
            model_note = "model switch: %s -> %s (no replayed thinking block, so nothing for the model check to read)" % (model_a, model_b)
    else:
        model_note = None

    if not sections:
        result["verdict"] = "match"
        if msg and msg.get("branch"):
            result["notes"] = msg.get("notes", [])
            result["branch"] = True
        if result["thinking_notes"]:
            result["verdict"] = "chain-warning"
        if model_note:
            result["notes"].append(model_note)
        if compaction_note:
            result["notes"].append(compaction_note)
        result["notes"].extend(extra_notes)
        return result

    result["verdict"] = "mismatch"
    result["notes"] = sys_notes + tool_notes + (msg.get("notes", []) if msg and msg.get("kind") else [])
    if model_note:
        result["notes"].append(model_note)
    if compaction_note:
        result["notes"].append(compaction_note)
    result["notes"].extend(extra_notes)
    # 用 API 的术语表示的类型 / 模式
    if len(sections) == 1:
        if sections == ["system"]:
            result.update(kind="system_changed", pattern="system_rerendered", changed_validated="system.%s" % next((n.split("[")[1].split("]")[0] for n in sys_notes if n.startswith("system[")), "0"))
        elif sections == ["tools"]:
            result.update(kind="tools_changed", pattern="tool_set_changed" if set_changed else "tool_schema_changed",
                          changed_validated="tools")
        else:
            result.update(kind=msg["kind"], pattern=msg["pattern"], changed_validated=msg.get("changed_validated"),
                          position=msg.get("position"))
    else:
        result["kind"] = "multiple"
        if "messages" in sections:
            result["pattern"] = msg["pattern"]
            result["changed_validated"] = msg.get("changed_validated")
            result["position"] = msg.get("position")
        else:
            result["pattern"] = "system_and_tools_changed"
            result["changed_validated"] = "system" if "system" in sections else "tools"
    for k in ("items_removed", "items_inserted", "items_modified", "messages_delta"):
        if msg and k in msg:
            result[k] = msg[k]
    # 哪些重放的 thinking 块会无法通过校验：如果系统提示词或工具发生变化，则所有块都会失败，
    # 否则，从第一条发生变化的消息开始（含该消息），所有块都会失败（索引按请求 N+1 计算）
    tp = in_check
    if "system" in sections or "tools" in sections:
        failing = tp
    else:
        fc = msg.get("first_changed_msg", 0)          # 请求 N+1 中的同一索引：后续消息前移至该位置
        fw = msg.get("first_changed_wire")             # 原位修改对应的（消息索引，传输格式中的块索引）
        if fw and fw[0] == fc and fw[1] >= 0:
            failing = [(i, w) for i, w in tp if i > fc or (i == fc and w > fw[1])]
        else:
            failing = [(i, w) for i, w in tp if i >= fc]
    # 由其他模型生成的块会由模型校验判定，这些块的
    # 前缀记录归属于生成它们的模型；单独统计这些块，以免高估预期数量
    if mint_models:
        sig_at = {(i, w): s for i, x in enumerate(B_msgs) for w, s in x["sigs"]}
        own, foreign = [], {}
        for pos in failing:
            m = mint_models.get(sig_at.get(pos))
            if m and reqB.get("model") and _model_key(m) != _model_key(reqB.get("model")):
                foreign[m] = foreign.get(m, 0) + 1
            else:
                own.append(pos)
        if foreign:
            result["thinking_blocks_minted_by_other_models"] = foreign
            result["notes"].append("%d replayed thinking block(s) minted by another model (%s) are not counted below: the model check "
                                   "decides whether %s reads them, and their prefix record belongs to the model that produced them."
                                   % (sum(foreign.values()), ", ".join("%s x%d" % kv for kv in sorted(foreign.items())), reqB.get("model")))
        failing = own
    result["thinking_blocks_that_would_fail"] = len(failing)
    result["first_failing_thinking_msg"] = failing[0][0] if failing else None
    return result



def diff_compaction_request(prev, creq):
    """将已捕获的 compaction 请求（beta compact-2026-09-04）与它之前的对话轮次进行比较。API
    仅在系统提示词和除 defer_loading 工具之外的工具均与 compaction 请求一致时，才验证保留轮次的 thinking。
    因此，如果该请求使用了专门用于生成摘要的提示词，或缩减了工具集，那么每个保留的块都会在
    采用时验证失败。由于不匹配源于此处，因此在此报告（如果请求对整个轮次生成摘要，则添加一条说明，因为
    其中的内容一概不保留）。它包含的消息应当是上一轮开头的若干条消息，或者是上一轮的全部消息，再加上
    回复和发送压缩请求前添加的所有工具结果（做法是只压缩某个
    已发送请求所包含的消息）。其他情况都会产生警告。模型不同只作提示。该块会被接受，至于
    保留的思考内容能否继续保留，则由模型检查决定。"""
    result = {"compaction_request": True, "replayed_thinking_blocks": 0, "sections": [], "notes": [], "thinking_notes": []}
    if not isinstance(creq.get("messages"), list) or not isinstance(prev.get("messages"), list):
        result["thinking_notes"].append("the compaction request or the turn before it has no messages list: not checked")
        result["verdict"] = "chain-warning"
        return result
    P_msgs, C_msgs = canon_messages(prev.get("messages")), canon_messages(creq.get("messages"))
    sys_notes = diff_system(canon_system(prev.get("system")), canon_system(creq.get("system")))
    tool_notes, set_changed = diff_tools(canon_tools(prev.get("tools"), prev.get("messages")),
                                         canon_tools(creq.get("tools"), creq.get("messages")))
    n = len(C_msgs)
    p_fp, c_fp = [fp(x["msg"]) for x in P_msgs], [fp(x["msg"]) for x in C_msgs]
    if n == 0:
        result["thinking_notes"].append("the compaction request carries no messages: the API rejects a request with nothing to summarize")
    elif n < len(P_msgs) and p_fp[:n] == c_fp:
        result["notes"].append("summarizes messages[0..%d] of the previous turn; messages[%d..] would be kept behind the block" % (n - 1, n))
    elif n == len(P_msgs) and p_fp == c_fp:
        result["notes"].append("summarizes every message of the previous turn; nothing of it is kept behind the block (turns taken "
                               "while the summary ran are kept, and are checked at adoption)")
    elif P_msgs and c_fp[:len(P_msgs)] == p_fp:
        result["notes"].append("summarizes every message of the previous turn and the %d message(s) that followed it (the reply and "
                               "any tool results): nothing of the previous turn is kept behind the block" % (n - len(P_msgs)))
    else:
        result["thinking_notes"].append("the compaction request's %d message(s) are neither the first messages of the previous turn "
                                        "(which has %d) nor all of them plus what followed: compact exactly the messages of a request "
                                        "already sent, so the kept turns directly follow the summarized ones" % (n, len(P_msgs)))
    if prev.get("model") and creq.get("model") and prev["model"] != creq["model"]:
        result["model_switch"] = {"from": prev["model"], "to": creq["model"]}
        result["notes"].append("the compaction request runs on %s, the conversation on %s: the API accepts the block on any model "
                               "that supports the beta, but thinking in the turns kept after the block stays valid only if every "
                               "compaction request since it was produced ran on a model with preserved thinking, and only on a "
                               "model that can read it. This script cannot check either, so a MATCH on the pair that follows does "
                               "not cover them -- if unsure, send compaction requests to the conversation's model"
                               % (creq["model"], prev["model"]))
    sections = [s for s, notes in (("system", sys_notes), ("tools", tool_notes)) if notes]
    if sections and P_msgs and n >= len(P_msgs) and c_fp[:len(P_msgs)] == p_fp:
        result["notes"].append("the %s on the compaction request %s from the conversation's, but nothing of the previous turn is kept "
                               "behind the block, so no kept thinking of this turn fails; thinking in turns taken while the summary "
                               "ran would fail (%s)" % (" and ".join(("system prompt" if s == "system" else "tool set") for s in sections),
                                                    "differ" if len(sections) > 1 else "differs", "; ".join(sys_notes + tool_notes)))
        sections = []
    if not sections:
        result["verdict"] = "chain-warning" if result["thinking_notes"] else "match"
        return result
    result["sections"] = sections
    result["verdict"] = "mismatch"
    result["notes"] = sys_notes + tool_notes + result["notes"] + [
        "the compaction request ran under a different %s than the conversation: the kept turns' thinking verifies only "
        "while system and the non-deferred tools match the compaction request, so every kept block fails at adoption. Send "
        "the conversation's own system and tools on the compaction request, and put a summarization prompt in "
        "compaction.instructions" % " and ".join(("system prompt" if s == "system" else "tool set") for s in sections)]
    if sections == ["system"]:
        result.update(kind="system_changed", pattern="system_rerendered",
                      changed_validated="system.%s" % next((x.split("[")[1].split("]")[0] for x in sys_notes if x.startswith("system[")), "0"))
    elif sections == ["tools"]:
        result.update(kind="tools_changed", pattern="tool_set_changed" if set_changed else "tool_schema_changed", changed_validated="tools")
    else:
        result.update(kind="multiple", pattern="system_and_tools_changed", changed_validated="system")
    kept = [i for i, _w in thinking_positions(P_msgs) if i >= n]
    result["thinking_blocks_that_would_fail"] = len(kept)
    result["first_failing_thinking_msg"] = (kept[0] - n + 1) if kept else None
    return result


# ----------------------------------------------------------------------------- output


def header_line(r):
    parts = ["kind=%s" % r.get("kind"), "pattern=%s" % r.get("pattern")]
    if r.get("sections"):
        parts.append("sections=%s" % ",".join(r["sections"]))
    if r.get("changed_validated"):
        parts.append("changed_validated=%s" % r["changed_validated"])
    if r.get("position"):
        parts.append("position=%s" % r["position"])
    if r.get("model_switch"):
        parts.append("model_switch=%s->%s" % (r["model_switch"]["from"], r["model_switch"]["to"]))
    for k in ("items_removed", "items_inserted", "items_modified"):
        if k in r:
            parts.append("%s=%d" % (k.replace("items_", ""), r[k]))
    if "messages_delta" in r:
        parts.append("messages_delta=%d" % r["messages_delta"])
    return "; ".join(parts)


def print_pair(la, lb, r):
    tag = {"match": "MATCH", "mismatch": "MISMATCH", "chain-warning": "CHAIN-BREAK"}[r["verdict"]]
    print("%s -> %s: %s" % (la, lb, tag + (" (compaction request)" if r.get("compaction_request") else "")))
    if r["verdict"] == "mismatch":
        print("    " + header_line(r))
    elif r.get("model_switch"):
        print("    model_switch=%s->%s" % (r["model_switch"]["from"], r["model_switch"]["to"]))
    if r.get("compaction_request"):
        if r["verdict"] == "mismatch":
            n = r.get("thinking_blocks_that_would_fail", 0)
            if n:
                print("    kept thinking blocks of the previous turn that fail at adoption: %d (first one at messages[%s] of the adopting "
                      "request); thinking in turns taken while the summary ran fails too" % (n, r.get("first_failing_thinking_msg")))
            else:
                print('    采用 compaction 块时，上一轮中保留下来的 thinking 块均可通过校验；在生成摘要期间发生的轮次中的 thinking 无法通过校验')
        for n in r.get("notes", []):
            print("    " + n)
        for n in r.get("thinking_notes", []):
            print("    ! " + n)
        return
    print("    replayed thinking blocks in the later request: %d" % r["replayed_thinking_blocks"]
          + ("  (a match proves nothing about binding when this is 0)" if r["replayed_thinking_blocks"] == 0 else ""))
    if r["verdict"] == "mismatch":
        n = r.get("thinking_blocks_that_would_fail", 0)
        if n:
            print("    thinking blocks that would be dropped/rejected: at most %d (first one in messages[%s]; a block minted before a later-referenced tool or tool_addition entered the prefix is not bound to it, so the API's count can be lower)" % (n, r.get("first_failing_thinking_msg")))
        else:
            print('    变更之后没有重放的 thinking 块，因此本次请求不会有块被丢弃，但该修改仍是一个缺陷')
    for n in r.get("notes", []):
        print("    " + n)
    for n in r.get("thinking_notes", []):
        print("    ! " + n)


def run_diff(args):
    loaded = load_requests(args.paths)
    convs = []
    for _l, _b, c in loaded:
        if c not in convs:
            convs.append(c)
    multi = len(convs) > 1
    results, compared = [], 0
    for conv in convs:
        captured = [(l, b) for l, b, c in loaded if c == conv]
        display = os.path.basename(conv) or conv or "(command line)"
        n_turns = sum(1 for _l, b in captured if not is_compaction_request(b))
        if multi and n_turns < 2:
            sys.stderr.write("%s: only %d conversation turn(s), nothing to compare within it (pairs never cross conversations)\n"
                             % (display, n_turns))
            continue
        if multi and not args.json:
            print("== conversation %s ==" % display)
        before = len(results)
        diff_conversation(captured, args, results)
        if multi:
            for r in results[before:]:
                r["conversation"] = display
        compared += 1
    if not compared:
        raise SystemExit("need at least two request bodies of one conversation (a .jsonl capture, two .json files, or a directory)")
    if args.json:
        print(json.dumps(results, indent=2))
    n_bad = sum(1 for r in results if r["verdict"] == "mismatch")
    n_chain = sum(1 for r in results if r["verdict"] == "chain-warning")
    if not args.json:
        print("\n%d pair(s) compared, %d mismatch(es), %d chain break(s)." % (len(results), n_bad, n_chain))
    return 1 if (n_bad or n_chain) else 0


def diff_conversation(captured, args, results):
    """按发送顺序对单个会话中的各轮（label, body）进行差异比较，每对追加一条记录
    到 results。配对不会跨会话，run_diff 对每个会话调用此函数一次。"""
    # 带有顶层 compaction 字段的请求体属于 compaction 请求（beta compact-2026-09-04），不属于
    # 对话轮次：其响应就是 compaction 块。先将该请求与前一轮进行比较（diff_compaction_request），
    # 再将其保留为采用该块的请求的比较基准；该请求本身始终不作为对话轮次参与配对。
    # 按发送顺序读取捕获记录：compaction 请求应出现在采用其块的请求之前。
    bodies, comp_after = [], {}
    for l, b in captured:
        if is_compaction_request(b):
            comp_after.setdefault(len(bodies) - 1, []).append((l, b))
        else:
            bodies.append((l, b))
    pending = list(comp_after.pop(-1, []))
    if pending:
        sys.stderr.write("%d compaction request(s) captured before any conversation turn, not checked against one: %s\n"
                         % (len(pending), ", ".join(l for l, _b in pending)))
    if len(bodies) < 2:
        raise SystemExit("need at least two request bodies (a .jsonl capture, two .json files, or a directory)")
    # 生成各个重放块的模型：首次在请求 N+1 中出现的签名由请求 N 使用的模型生成
    mint_models, seen = {}, set()
    for _l, body in bodies:
        for m in body.get("messages") or []:
            for blk in (m.get("content") if isinstance(m.get("content"), list) else []):
                if isinstance(blk, dict) and blk.get("type") == "thinking" and blk.get("signature"):
                    seen.add(blk["signature"])
    seen_so_far = set()
    for idx, (_l, body) in enumerate(bodies):
        for m in body.get("messages") or []:
            for blk in (m.get("content") if isinstance(m.get("content"), list) else []):
                if isinstance(blk, dict) and blk.get("type") == "thinking" and blk.get("signature") and blk["signature"] not in seen_so_far:
                    seen_so_far.add(blk["signature"])
                    if idx > 0 and bodies[idx - 1][1].get("model"):
                        mint_models[blk["signature"]] = bodies[idx - 1][1]["model"]
    last_on_model = {}
    for idx, ((la, a), (lb, b)) in enumerate(zip(bodies, bodies[1:])):
        for lc, c in comp_after.get(idx, []):
            rc = diff_compaction_request(a, c)
            results.append({"from": la, "to": lc, **rc})
            if not args.json:
                print_pair(la, lc, rc)
            pending.append((lc, c))
        r = diff_pair(a, b, mint_models, compaction_requests=pending)
        pending_here = list(pending)
        if r.get("adopted_compaction"):
            # 生成已采用块的请求和任何更早的请求均已处理完毕；在其之后捕获的请求仍处于待处理状态。如果没有
            # 与本次采用操作对应的捕获请求，则所有待处理请求都早于该块，也一并丢弃。
            used = r.get("reference_request")
            cut = next((i for i, (l, _c) in enumerate(pending) if l == used), len(pending) - 1)
            pending = pending[cut + 1:]
        if a.get("model"):
            last_on_model[_model_key(a["model"])] = idx
        # 如果一对请求既切换了模型又存在修改，还需与上一次使用当前
        # 模型的请求进行比较：前缀校验以生成该块时的前缀为基准，因此，如果某个模型的各次请求始终使用相同的提示词或工具集，
        # 即使当前这对请求在这方面存在差异，API 也不会报告该差异
        if (r.get("model_switch") and r["verdict"] == "mismatch" and _model_key(b.get("model")) in last_on_model
                and not r.get("reference_request")):
            # （当这对请求的比较基准是 compaction 请求时，系统提示词或工具的差异是相对于该请求得出的，
            # 而非相对于前一轮，因此下方针对各模型提示词的判定降级规则不适用）
            k = last_on_model[_model_key(b["model"])]
            same = diff_pair(bodies[k][1], b, mint_models, compaction_requests=pending_here)
            if not same.get("sections") and not same.get("thinking_notes"):
                # API 以生成该块的请求为基准校验每个块，而不是以紧邻的上一条请求为基准。
                # 上一次使用此模型的请求构成当前请求中未经改动的前缀，因此此模型生成的每个块
                # 都在生成时所用的前缀下重放，API 在这里不会报告任何问题。降低判定级别，
                # 并将与上一条请求的差异保留为说明。
                r["same_model_prefix_unchanged"] = bodies[k][0]
                r["previous_request_diff"] = header_line(r)
                r["verdict"] = "match"
                r["thinking_blocks_that_would_fail"] = 0
                r["first_failing_thinking_msg"] = None
                r["notes"] = [n for n in r["notes"] if not n.startswith("model switch:")] + [
                    "differs from the previous request (%s), but that request ran on another model: against %s, the last request "
                    "that ran on %s, nothing the check compares has changed, so the blocks this model produced are replayed under the "
                    "prefix they were minted with and the API reports nothing on this request (the other model's turns still lose "
                    "this model's blocks through the model check, and blocks the other model produced are judged against its own "
                    "requests, where that model records a prefix at all). A prompt or tool set that is a pure function of the model called "
                    "is stable on each model's own turns; confirm with the probe." % (r["previous_request_diff"], bodies[k][0], b["model"])]
        results.append({"from": la, "to": lb, **r})
        if not args.json:
            print_pair(la, lb, r)
    for lc, c in comp_after.get(len(bodies) - 1, []):
        rc = diff_compaction_request(bodies[-1][1], c)
        results.append({"from": bodies[-1][0], "to": lc, **rc})
        if not args.json:
            print_pair(bodies[-1][0], lc, rc)
        pending.append((lc, c))
    if pending:
        sys.stderr.write("%d compaction request(s) whose block no later request in the capture adopted: %s\n"
                         % (len(pending), ", ".join(l for l, _c in pending)))


# ----------------------------------------------------------------------------- 扫描模式

# 每条线索：（标题，行匹配模式，上下文匹配模式或 None，上下文窗口的行数，作用域）
# 作用域 "toolfn" = 仅匹配名称中含有 tool 的函数内部（append/extend/push 线索）。
LEADS = [
    ("system prompt re-rendered (time, counters, live state in the system prompt)",
     r"^(?!.*\b(log|logger|LOG|logging|audit|print|console\.|metrics|trace)\b).*(datetime\.(now|utcnow|today)\(|date\.today\(|time\.(time|strftime|ctime)\(|new Date\(|Date\.now\(|time\.Now\(|Time\.now|DateTime\.(Now|UtcNow)|moment\(|dayjs\(|\bstrftime\(|\btoISOString\()",
     r"(system|SYSTEM|prompt|Prompt|PROMPT|template|TEMPLATE|instructions|persona|PERSONA|preamble|boilerplate|BOILERPLATE|opener|render|\.format\(|f\"|f'|\$\{|%\s*[\w{(])", 8, None),
    ("system prompt re-rendered (environment, ids or random values interpolated into prompt text)",
     r"(os\.environ|process\.env|getenv\(|uuid|Math\.random\(|random\.choice|request_id|session_id|user_id|cwd\(\)|getcwd\(\)|hostname)",
     r"(system|prompt|instructions|persona)\b.*(=|\+|format|f\"|f'|\$\{|\.replace\()|(\.format\(|f\"|f'|\$\{).*(system|prompt|instructions)", 0, "sameline"),
    ("tool set changed mid-conversation (tools list mutated after the first request)",
     r"(\btools?\b\s*(\.append|\.push|\.extend|\.remove|\.pop|\.splice|\.filter|\.concat|\s*=\s*\[|\s*\+=|\s*=\s*\w+\s*\+)|\[['\"]tools['\"]\]\s*=|\.tools\s*=|del\s+tools\[|list_tools\(|listTools\(|get_tools\(|getTools\(|available_tools|plugin_tools|mcp.*(connect|tools)|(\+=|\.append\(|\.extend\(|\.push\(|\.concat\().*(functions\(\)|tools\(\)|plugin|mcp|connector))",
     None, 0, None),
    ("tool set changed mid-conversation (a list built inside a tool-related function)",
     r"(\.append\(|\.extend\(|\.push\(|\.concat\()", None, 0, "toolfn"),
    ("tool definitions re-rendered (same names, description/schema text rebuilt each request)",
     r"(description[\"']?\s*[:=]\s*f[\"']|description[\"']?\s*[:=].*(\$\{|\.format\(|\+\s*\w|%\s*[\w(])|input_schema[\"']?\s*[:=].*(\$\{|\.format\()|render_tool_(def|definition|schema|description)s?\(|describe_tools?\(|tool_description\(|build_tool_(def|definition|schema)s?\()",
     None, 0, None),
    ("older turns dropped or collapsed (sliding window / keep-last / compaction)",
     r"([\w.]+\s*\[\s*-\s*[\w.]+\s*:\s*\]|[\w.]+\s*\[\s*[\w.]+\s*:\s*\]\s*$|\.slice\(\s*-\s*[\w.]+\s*\)|\.splice\(\s*0\s*,|len\([\w.]+\)\s*-\s*[\w.]+\s*:|\.shift\(\)|\.pop\(\s*0\s*\)|del\s+[\w.]+\[\s*0|keep_last|keepLast|max_turns|maxTurns|max_messages|maxMessages|max_history|maxHistory|window_size|windowSize|\bwindow\b|summar(y|ize|ise|ies)\b|compact|recap|condense|\bfold\b|digest|gist)",
     r"messages|history|turns|conversation|transcript|context|memory|chat|thread|dialogue|exchange|convo", 4, None),
    ("opening message rewritten (message 0 rebuilt from current state each request)",
     r"([\w.]+\s*\[\s*0\s*\]\s*(=|\[.content.\]\s*=|\.content\s*=)|first_message|firstMessage|opening_message|context_header|contextHeader|build_context\(|buildContext\(|initial_context|initialContext)",
     r"messages|history|conversation|transcript|turns|thread|dialogue|exchange|convo", 3, None),
    ("old tool results rewritten (truncated / cleared after they were sent)",
     r"(\[\s*:\s*\d|\[\s*:\s*[A-Z_]+\s*\]|truncat|\.\.\.\[|\.slice\(0|shorten|elide|clear_old|micro.?compact|\[truncated\]|\[\"']content[\"']\]\s*=|\.content\s*=)",
     r"tool_result|toolResult|tool_results|results?\b|output", 3, None),
    ("per-turn reminder injected then stripped",
     r"(system-reminder|system_reminder|<reminder|reminder>|\bremind(er)?s?\b.*(strip|remove|re\.sub|replace|filter|del\b|pop)|(strip|remove|re\.sub|replace|filter)\(.*remind|\bnote\b.*(strip|remove|replace\())",
     None, 0, None),
    ("message content rewritten in place with a regex or replace (generic)",
     r"(re\.sub\(|\.replace\(|re\.subn\(|\.replaceAll\()",
     r"(content|text|message|msg|turn)\b.*(re\.sub\(|\.replace\(|\.replaceAll\()|(re\.sub\(|\.replace\().*(content|text|message|msg)", 0, "sameline"),
    ("thinking blocks removed or reordered (only a contiguous window of the original blocks replays; a middle gap or a reorder fails)",
     r"([\"']thinking[\"'].*(filter|remove|del\b|not in|!=|strip|pop)|(filter|remove|del\b|strip|!=|not in).*[\"']thinking[\"']|redacted_thinking|\bsignature\b)",
     None, 0, None),
    ("history re-serialised (lossy round trip through the app's own message model)",
     r"(json\.loads\(json\.dumps\(|JSON\.parse\(JSON\.stringify\(|to_dict\(\)|from_dict\(|from_json\(|as_json\(|to_json\(|fromJSON\(|toJSON\(|model_dump\(|model_dump_json\(|model_validate\(|model_validate_json\(|marshal|pydantic|dataclasses\.asdict|\.strip\(\)|normalize|normalise|sort_keys|indent=|\.dict\(\)|parse_obj\(|default=str)",
     r"messages|history|content|transcript|turns|conversation|thread|dialogue|exchange|convo", 4, None),
    ("media in earlier turns dropped or re-encoded (client media cap, resize, URL re-sign)",
     r"(max_images|maxImages|image_cap|image_limit|strip.*image|image.*(strip|drop|remove|resize|downscale|cap\b)|attachments?\b.*(\[\s*:|\[-|filter|remove|drop|cap)|presign|signed_url|signedUrl|expires_in|\bresize\(|thumbnail|(kind|type)\s*!==?\s*[\"'](image|document)|(filter|\bfor\b.*\bin\b|\bif\b|\bnot\b|&&|\|\|).*(kind|type)\s*===?\s*[\"'](image|document)[\"']|pictures?|photos?\b.*(drop|remove|stale|old))",
     None, 0, None),
    # --- 结构性线索（依据代码结构，而非名称）---
    ("system prompt produced by a call at request time (read that function for anything per-request: time, user, state)",
     r"[\"']?system[\"']?\s*[:=]\s*(?![\"'\[f])[\w.]+\(",
     None, 0, None),
    ("a time or date value passed into a prompt builder or template (the rendered prompt changes every call)",
     r"(\.format\([^)]*\b\w*(now|today|date|time|clock|stamp)\w*\s*=|\b(prompt|system|rules|instructions|persona|preamble|render|compose|build|banner|header|brief|opener)\w*\([^)]*\b\w*(now|today|clock|stamp)\w*\(\))",
     None, 0, None),
    ("opening message produced by a call and placed first (rebuilt from current state each request)",
     r"(\[\s*\w[\w.]*\([^)]*\)\s*,\s*(\.\.\.|\*)|\b(opening|opener|first|banner|preface|header|brief)\w*\([^)]*\)\s*,\s*(\.\.\.|\*)|^\s*[\w.]+\s*\[\s*0\s*\]\s*=\s*\{)",
     None, 0, None),
    ("a placeholder written into a content block (an earlier block replaced by a caption)",
     r"[\"']text[\"']\s*:\s*[\"'][^\"']*(omitted|no longer|earlier|elided|removed|truncated|redacted|placeholder|not shown|dropped)[^\"']*[\"']",
     None, 0, None),
    ("media counted against a budget while walking the history (older images or documents replaced or dropped)",
     r"\b(seen|count|kept|shown|n_media|n_images)\s*\+=\s*1",
     r"image|document|media|attachment|still|picture|photo|frame|visual", 3, None),
    ("turns removed in a loop until a budget fits (sliding window by tokens)",
     r"(\.splice\(\s*\d+\s*,\s*\d+\s*\)|\.shift\(\)|\.pop\(\s*0\s*\)|del\s+[\w.]+\[\s*\d+\s*\]|\.splice\(\s*\d+\s*,\s*0\s*,)",
     r"while|budget|tokens?|fit|limit|estimate|recap|summar|digest|gist|fold", 3, None),
    ("text blocks filtered by prefix (an injected note removed on replay)",
     r"(startswith|startsWith)\(",
     r"text|content|note|hint|remind", 0, "sameline"),
]
DEFAULT_EXT = "py,ts,tsx,js,jsx,mjs,go,rb,java,kt,rs,cs,php,scala,swift"
SKIP_DIRS = {".git", "node_modules", "dist", "build", "__pycache__", ".venv", "venv", "vendor", "target", ".next", "coverage", ".claude"}


def run_scan(args):
    exts = tuple("." + e.strip().lstrip(".") for e in args.ext.split(","))
    root = args.paths[0]
    if not os.path.isdir(root):
        raise SystemExit("--scan needs a directory (got %s)" % root)
    compiled = [(title, re.compile(pat, re.I), re.compile(ctx, re.I) if ctx else None, win, scope) for title, pat, ctx, win, scope in LEADS]
    fn_re = re.compile(r"^\s*(?:async\s+)?(?:def|function|func|fn|fun)\s+(\w+)|^\s*(?:export\s+)?(?:const|let|var)\s+(\w+)\s*=\s*(?:async\s*)?\(|^\s*(?:public|private|protected|static|\s)*\s*(?:async\s+)?(\w+)\s*\([^)]*\)\s*(?::\s*[\w<>\[\]|, ]+)?\s*\{")
    hits = {title: [] for title, _, _, _, _ in LEADS}
    nfiles = 0
    own_dir = os.path.dirname(os.path.abspath(__file__))   # 始终跳过此 Agent Skill 自身的脚本
    for dirpath, dirnames, filenames in os.walk(root):
        dirnames[:] = [d for d in dirnames if d not in SKIP_DIRS and os.path.abspath(os.path.join(dirpath, d)) != own_dir]
        if os.path.abspath(dirpath) == own_dir:
            continue
        for fn in filenames:
            if not fn.endswith(exts):
                continue
            path = os.path.join(dirpath, fn)
            try:
                with open(path, "r", encoding="utf-8", errors="replace") as f:
                    lines = f.read().split("\n")
            except OSError:
                continue
            nfiles += 1
            current_fn = ""
            for i, line in enumerate(lines):
                m = fn_re.match(line)
                if m:
                    current_fn = next((g for g in m.groups() if g), "") or ""
                if len(line) > 400 or line.lstrip().startswith(("#", "//", "*", "/*")):
                    continue
                const_array = re.match(r"^\s*(export\s+)?(const|let|var|final|static)?\s*[A-Z][A-Z0-9_]*\s*(:[^=]+)?=\s*\[", line)
                for title, pat, ctx, win, scope in compiled:
                    if not pat.search(line):
                        continue
                    if const_array and title.startswith("tool set changed"):
                        continue
                    if scope == "toolfn" and not re.search(r"tool|function|capabilit|abilit|available|enabled|allowed", current_fn, re.I):
                        continue
                    if scope == "sameline":
                        if ctx is not None and not ctx.search(line):
                            continue
                    elif ctx is not None:
                        lo, hi = max(0, i - win), min(len(lines), i + win + 1)
                        if not any(ctx.search(lines[q]) for q in range(lo, hi)):
                            continue
                    hits[title].append((os.path.relpath(path, root), i + 1, line.strip()))
    print("prefix_diff --scan: %d file(s) read under %s" % (nfiles, root))
    print('这些是正则表达式匹配出的线索（值得查看的位置），并非已确认的问题。请逐条使用')
    print('请求对差异比较或 API 响应中的 input_transformations / anthropic-thinking-prefix-mismatch 进行确认。\n')
    total = 0
    for title, _, _, _, _ in LEADS:
        rows = hits[title]
        if not rows:
            continue
        total += len(rows)
        print("== %s  (%d lead%s)" % (title, len(rows), "" if len(rows) == 1 else "s"))
        for path, ln, src in rows[: args.max_per_cause]:
            print("   %s:%d    %s" % (path, ln, src[:140]))
        if len(rows) > args.max_per_cause:
            print("   ... %d more" % (len(rows) - args.max_per_cause))
        print()
    if total == 0:
        print('未匹配到任何线索。这不足以证明符合要求。请对捕获记录运行请求对差异比较。')
    return 0


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("paths", nargs="+", help='capture.jsonl | reqA.json reqB.json | 捕获记录目录   （或带有 --scan 的仓库根目录）')
    ap.add_argument("--json", action="store_true", help='机器可读输出（差异比较模式）')
    ap.add_argument("--scan", action="store_true", help='扫描仓库以查找可能的原因，而不是比较请求的差异')
    ap.add_argument("--ext", default=DEFAULT_EXT, help='用于 --scan 的源文件扩展名，以逗号分隔')
    ap.add_argument("--max-per-cause", type=int, default=25)
    args = ap.parse_args(argv)
    return run_scan(args) if args.scan else run_diff(args)


if __name__ == "__main__":
    sys.exit(main())
