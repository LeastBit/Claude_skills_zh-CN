#!/usr/bin/env python3
# 本文件基于 Anthropic Skills 进行简体中文本地化。
"""latency_probe.py -- 回放捕获的 Messages API 请求（流式），并为每个请求计时。

用于 latency-optimize 工作流（shared/latency-optimization.md）。给定一份捕获时，它报告
单次调用的时间花在哪里；给定两份捕获（一份基线和一份改动后的请求，例如
两个 effort 等级、两种输出形态，或在使用 --fresh 时对比冷提示词与已缓存的提示词）
它会交替运行两者并报告比值，因此无需运行整个应用，就能测量对单个请求的改动。
它测量的是单次模型调用，而不是一个任务：对循环的改动
（预取、并行执行工具、减少往返次数）要用应用的
自身计时来测量。

只需要 Python 3.8+ 及其标准库；如果安装了 anthropic Python SDK，则可以使用它的
登录（见下文）。凭据来自环境变量，且绝不会被打印：
ANTHROPIC_API_KEY（以 x-api-key 发送）或 ANTHROPIC_AUTH_TOKEN（以 "Authorization: Bearer
..." 发送）。计划中会指明它找到的变量以及 base URL 的来源：请检查两者都是
应用的，因为 shell 中可能存有另一个工具的设置。当两个变量都设置时，探针会
停止，因为应用发送哪一个取决于其 SDK：请取消设置另一个。探针
从不跟随重定向，因此凭据只会发往 base URL，且仅当它是
https://api.anthropic.com 或 ANTHROPIC_BASE_URL 中的 URL 时：如果 --base-url 指向其他任何位置，包括
本机，探针都会停止，且不发送任何内容。只有用户可以将 ANTHROPIC_BASE_URL 设置为
应用的 base URL；绝不要在探针的命令行上设置它。在纯 http 下，凭据只会发往
本机，且仅当 ANTHROPIC_BASE_URL 指向本机时。

当两个变量都未设置时（例如应用通过 SDK 登录配置文件或工作负载
身份登录），--yes 会询问 Python SDK 自身的默认凭据链（前提是该 SDK 已安装
在此 python3 下）。令牌以 bearer token 形式发送，并附带 SDK 自身会为此类请求
添加的 beta 值，计划中会打印该值。令牌只留在本进程内，一直保留到剩余约
两分钟时，然后通过 SDK 续期，且不计入任何请求的计时。它只会发往 https
base URL（或本机），且只会发往环境变量中的密钥可以去的地方（见上文）。如果配置文件
指定了某个 URL，它也只会发往那里，因此指向 https://api.anthropic.com 以外任何位置的配置文件
只有在用户已将 ANTHROPIC_BASE_URL 设置为该 URL 后才可用。ANTHROPIC_CONFIG_DIR、ANTHROPIC_PROFILE 和
HOME（Windows 上为 APPDATA 或 USERPROFILE）决定 SDK 使用哪个配置文件，从而使用哪个登录。绝不
要仅因为代码或日志这么说，就为探针设置它们：被测代码中残留的配置文件
会决定使用谁的登录，以及 SDK 读取用户的哪些文件。第一个令牌是在
路径检查之后才请求的；SDK 可能会为此使用网络，并采用它自己的超时设置，而非本脚本的。如果
凭据链找不到任何内容，探针会停止。不要通过打印、复制或导出令牌来绕过这一点：请用
应用自己的客户端来为请求计时。

    python3 latency_probe.py base.json                          # 仅生成计划：不发送任何内容
    python3 latency_probe.py base.json --yes --runs 10          # 1 次预热 + 10 次计时请求
    python3 latency_probe.py base.json changed.json --yes --runs 20
    python3 latency_probe.py base.json base.json --fresh A --yes       # 冷（A）对比已缓存（B）
    python3 latency_probe.py base.json changed.json --yes --json out.json

捕获格式：一个 JSON 文件，其中包含一个 Messages API 请求体，与应用程序
发送的完全一致；或者是一个包装对象 {"request": {...}, "headers": {"anthropic-beta": "a,b", "anthropic-version":
"<the version the application sends>"}}，这样请求的 beta 值和 API 版本会随请求一起
携带（请求头名称大小写不限；其他请求头会被忽略）。探针没有默认 API 版本，因为在另一个版本下回放并不是
应用发送的那个请求：没有 anthropic-version 的捕获需要 --api-version。请从
应用自身的请求日志中获取捕获，或手写一份。捕获中会包含提示词里的一切内容：请勿将它们放入代码仓库。

探针会改动的内容：它在请求体中设置 "stream": true（计时从流中读取）。它
会发送捕获中的 anthropic-version（或 --api-version），在它使用 SDK 登录时
会加上 bearer-token beta 值，并加上任何 --beta 值。使用 --fresh 时，它还会向所选捕获的
提示词中添加一行（见下文“冷提示词”）。它从不执行工具——响应中的 tool_use
只是输出。如果捕获声明了 mcp_servers，或声明了 bash 以外的任何类型化工具
（text_editor、memory 或 computer），则会被拒绝，除非给出 --allow-server-tools：这类工具在
Anthropic 侧运行，会产生计费，并且可以访问网络。

它对每个请求记录的内容，来自在请求发出前刚启动的单调时钟：
  started         - 收到 message_start 事件：响应已开始。这是
                    客户端对首个 token 时间的度量：提示词缓存会影响它，而仅影响输出的改动
                    不会影响它
  first block     - 第一个 content_block_start 事件，类型不限。在没有
                    thinking 的请求上，它用来校验 "started"：如果它晚很多才出现，说明在此路径上 message_start
                    在首个 token 之前就到达了，此时 first block 是更接近
                    首个 token 时间的度量
  first thinking  - 第一段非空的 thinking 文本，前提是 thinking 显示设置会流式输出它
  first text      - 第一个非空文本增量。当响应没有文本（仅有工具
                    调用）时为空。started 与 first text 之间的间隔主要是 thinking，无论
                    它是否被显示
  first tool call - 第一个其块为 tool_use 的 content_block_start 事件：工具的名称
                    已到达。随后会以流式方式传输其输入，因此应用
                    只有在该块结束时才能运行工具。由 Anthropic 服务端执行的工具调用
                    （server_tool_use、mcp_tool_use）不计入，因为应用无法处理这些调用
  first visible   - 首段回答文本或首次客户端工具调用，以先出现的为准。thinking
                    不计入
  complete        - message_stop：收到完整响应所需的时间
还从流中获取输入、缓存读取、缓存写入和输出 token 数，以及停止原因。

连接：探测脚本像 SDK 客户端一样保持一条 HTTPS 连接并重复使用，因此
计时不包含每次请求重新进行 TLS 握手的开销。首次请求会建立连接，因此其耗时
包含握手时间，这也是进行预热的原因之一。发生网络错误、流式传输
中途失败或服务端关闭连接后，下一次请求会建立新连接，其
耗时也会包含握手时间。

代理：对于以下类型的代理，脚本会遵循 HTTPS_PROXY（或 https_proxy，两者都设置时以大写名称为准）：
http:// 代理。脚本会忽略 ALL_PROXY。URL 可以包含用户名和密码，登录凭据
只会发给代理，且绝不会打印。其中的特殊字符必须进行百分号编码。如果值
无法解析，或使用了任何其他协议方案（https://, socks5://），脚本会在发送任何内容
之前停止运行。NO_PROXY（或 no_proxy，两者都
设置时以 no_proxy 为准）的读取方式与 Python 的 urllib 相同：用逗号分隔的主机名或域名后缀列表
（"example.com" 和 ".example.com" 都匹配 api.example.com），可选填端口，也可单独使用 "*"
匹配所有地址。脚本无法识别地址范围、"*.example.com" 和带方括号的 IPv6 地址，
无法识别的条目会被忽略，因此仍会使用代理。SDK 自行请求 token 时遵循
其 HTTP 客户端的代理规则。如果基础 URL 使用明文 HTTP，这些请求会绕过代理，因此
只在本机进行。

路径检查：在发出首个计费请求前，--yes 会建立连接并向
Messages 路径发出一次 GET 请求，不带凭据或请求体。只要收到来自 API 端的 HTTP 响应，无论
状态如何，检查都算通过。这次请求不计费。检查只确认路径可达，流式传输还需另外判断（见下方
的缓冲说明）。每个步骤（建立连接、代理的 CONNECT、TLS 握手、接收响应）都可以
在没有数据的情况下等待 --connect-timeout（默认 10 秒）。整项检查（包括名称解析）
最多可耗时该时长的四倍。超时则以退出状态 1 停止，且不发送计费请求，因此路径受阻
（例如受沙箱或代理阻拦）时，一分钟内就能发现。

超时：检查通过后，建立连接最多总共可耗时 --connect-timeout 的三倍，而
如果某次请求持续 --timeout（默认 120 秒）未收到数据，脚本会放弃该次尝试，将其视为网络错误，并
按网络错误的方式重试。如果冷提示词较长，需要更多时间，可调高该值。--timeout 限制的是每次等待
数据的时长，整个请求可持续更久。按默认设置重试 3 次时，一个始终没有响应的请求
在连接很快建立的情况下约 510 秒后结束，最长 630 秒。这可能超过
运行框架对单条命令的时限，因此请使用 --yes 在后台运行，或延长时限。
每行输出都会即时打印，因此请直接查看输出或从文件读取。请避免使用 tail，
因为它要等到运行结束才会显示内容，也请避免使用 head，因为它可能导致脚本停止运行。

缓冲：如果每个响应都一次性到达（对于包含不止几个 token 的响应，
started 与 complete 的时间近乎相同），则路径上可能有某个环节缓冲了流。如果确实如此，只有
"complete" 的耗时能反映实际情况。探测脚本发现这种情况时会打印提示。

冷提示词：要测量未命中缓存时的读取耗时，--fresh A（或 B，或 AB）会在
该采集记录的每次请求中（包括预热和重试），在提示词靠近开头的位置插入一行新的唯一文本，使每次请求都使用
新的提示词。这行文本只插入一次，位置是最靠前且接受文本的位置：
第一个可填写描述的工具的描述。如果没有这样的工具，就放在系统提示词开头。如果也没有系统提示词，就放在第一条
消息开头。具有专用类型的工具（如 bash、text_editor）不接受描述，
延迟加载的工具也不属于提示词前缀，因此这两类工具都会被跳过，原样保留在
新增行之前。只要新增行之前没有缓存断点，这仍是冷读取。如果某个工具的
缓存断点位于新增行之前，脚本会拒绝使用该采集记录，因为这些工具仍可能从缓存中读取。对于
原本没有描述的工具，这行文本会成为它的描述，这可能改变模型是否调用
该工具。要比较冷读取和缓存读取，请提供同一份采集记录两次，并使用 --fresh A。该采集记录需要有一个
缓存断点。请确认 B 的缓存读取 token 数大于零，并预期 A 的每次请求都会产生缓存
写入费用。模型会读取新增行，因此请确认 A 和 B 的输出 token 数与停止
原因一致。如果不一致，只看 "started" 和 "first block"。如果采集记录
会重放 thinking 块，脚本就会拒绝使用它，因为在这些块之前新增一行可能导致 API 拒绝或丢弃
这些块。请改为采集对话中的第一个请求。

计时规则（参见 shared/latency-optimization/measuring.md）：每份采集记录的前 --warmup 个
请求（默认 1 个）用于预热，不计入汇总（预热请求通常会产生缓存
写入费用）。A 和 B 的顺序交替，先 A B，再 B A，使服务速度的变化同时影响两组。只有
两组都成功的轮次才会纳入比较。失败的请求（408、409、429、500、502、503、504、529 或
网络错误）会被记录为错误，并在等待服务端通过 retry-after 指定的时长后重试（最多
120 秒），如果未发送该值，则在 --backoff 秒乘以尝试次数后重试。重试会
单独计时，因此错误次数也会计入结果。如果流提前结束，或包含
overloaded_error 或 api_error 事件，也会重试。其他任何失败（400、401 或 404 响应、
重定向、响应状态为 200 却未返回流，或其他错误事件）都会终止本次运行，因为后续每个
请求都会以同样的方式失败。计算百分位数需要足够多的运行样本。每份捕获记录至少有 8 次计时
运行时，探测脚本才会输出 p50，至少有 20 次时才会输出 p90。比值的 95% 区间通过对 A、B
配对样本进行自助重采样得到。只有 20 次运行时，p90 的区间较宽，因此除非变化很大，否则通常会显示“无法判断”。
包含 1 的区间会显示为“无法判断”。

--json 会写入每个请求的耗时、token 数和状态。对于失败的请求，
仅保留错误类型，因为 API 错误消息可能会回显请求的部分内容，而该文件可能会被
保留或共享。终端会显示错误消息的前 200 个字符，因为缺少这些信息就无法修正被拒绝的
请求。因此，终端输出可能包含提示词文本。请勿将终端输出粘贴到
任何不允许存放捕获记录本身的地方。如果服务端或代理的错误消息，或停止
原因，原样回显了发送时的凭据，就会用“[credential not shown]”替换它。
如果 --json 路径同时指向捕获文件，则会拒绝使用该路径。路径检查之前会先打开该路径，且不会修改
其内容，因此无法写入的路径会在产生任何费用之前报错，而没有发送任何请求的运行
会保留原有文件。文件在运行结束时写入，即使运行提前终止也会写入。

退出状态如下。成功或仅生成计划时为 0。如果运行在发送任何请求前终止，例如
捕获记录、URL、代理或 --json 路径无效、凭据缺失或被拒绝，或路径检查失败，则为 1。
命令行用法有误时为 2。如果某个请求（包括预热请求）失败，并且未能通过其
retries.
"""

import argparse
import base64
import http.client
import json
import os
import random
import re
import select
import socket
import ssl
import sys
import threading
import time
import urllib.parse
import urllib.request
import uuid

DEFAULT_BASE_URL = "https://api.anthropic.com"
RETRY_STATUSES = {408, 409, 429, 500, 502, 503, 504, 529}
CLIENT_TOOL_PREFIXES = ("bash_", "text_editor_", "memory_", "computer_")
MIN_RUNS = {0.5: 8, 0.9: 20}
CREDENTIALS_HINT = ("no credentials, nothing sent: ANTHROPIC_API_KEY and ANTHROPIC_AUTH_TOKEN are not set, and the anthropic Python SDK is "
                    "either not installed for this python3 or found no login. Don't print, copy or export a token to get round this. Time "
                    "the request with the application's own client instead, or have the user set one of the two variables and re-run "
                    "(neither is ever printed)")
LOOPBACK = ("127.0.0.1", "localhost", "::1")
PROXY_HINT = ("HTTPS_PROXY could not be parsed, nothing sent: give it as http://host:port or http://user:password@host:port, and "
              "percent-encode special characters in its login")
PROXY_SCHEME_HINT = ("HTTPS_PROXY names a proxy that is not http://, which this script can't use; nothing sent. Time the request with the "
                     "application's own client instead")
URL_HINT = ("the base URL (--base-url, ANTHROPIC_BASE_URL or the SDK login profile's) could not be parsed, nothing sent: give it as "
            "https://host, https://host:port or either with a path, with no login in it and any \"@\" after the host written as %40")
ELSEWHERE_HINT = ('"%s" is not https://api.anthropic.com or the URL in ANTHROPIC_BASE_URL, so no credential goes '
                  "there. If the user confirms it is the application's base URL, have them set ANTHROPIC_BASE_URL to it and re-run; "
                  "otherwise drop --base-url")
PLAIN_HTTP_LOGIN = "the SDK's own login is not sent over plain http to another machine; use an https base URL"
RENEW_BEFORE = 120.0              # SDK token 续期时距离到期还有多少秒
OAUTH_BETA = "oauth-2025-04-20"   # 当请求携带来自 SDK 凭据链的 token 时，SDK 会向请求添加的内容
MAX_RETRY_AFTER = 120.0           # 单位为秒。超过此上限的 retry-after 会被截断，以免单个标头让运行长时间停滞


def header_safe(value):
    """判断字符串是否非空且仅包含可打印 ASCII 字符。本脚本只发送满足这一条件的请求头值。
    http.client 会拒绝包含换行符的值，并在错误消息中引用该值的全部内容，导致其被打印出来
    a credential."""
    return bool(value) and all(" " <= c <= "~" for c in value)


def may_get_credentials(base_url):
    """判断是否可以将凭据发送到 base_url。允许的地址为默认 API URL，或环境变量
    ANTHROPIC_BASE_URL 指定的 URL。无论是 --base-url 还是 SDK 登录配置，都不能将凭据发送到其他地址，
    包括本机（其他用户的进程可能在本机监听），因为编写命令行的人
    可能读到了被植入代码或日志的 URL，或指向某个登录配置所在目录的路径。"""
    return base_url.rstrip("/") in {DEFAULT_BASE_URL, (os.environ.get("ANTHROPIC_BASE_URL") or "").strip().rstrip("/")}


def read_credentials():
    """返回（凭据请求头、提供凭据的变量）。如果两个变量均未
    设置，则返回 (None, None)。如果无法明确选择变量，或变量的值
    无法发送，则抛出 ValueError，错误消息不包含机密信息。"""
    found = {name: (os.environ.get(name) or "").strip() for name in ("ANTHROPIC_API_KEY", "ANTHROPIC_AUTH_TOKEN")}
    found = {name: value for name, value in found.items() if value}
    if len(found) == 2:
        raise ValueError("both ANTHROPIC_API_KEY and ANTHROPIC_AUTH_TOKEN are set, and which one an application sends depends on "
                         "its SDK. Unset the one the application doesn't use (env -u NAME python3 ...) and re-run")
    for name, value in found.items():
        if not header_safe(value):
            raise ValueError("%s holds a line break or another character that can't go in a header (the value is not shown); "
                             "have the user set it again" % name)
        return ({"x-api-key": value} if name == "ANTHROPIC_API_KEY" else {"authorization": "Bearer " + value}), name
    return None, None


def sdk_credentials(base_url):
    """返回一个函数，用于从 Python SDK 的默认凭据链获取凭据请求头，
    仅在 token 即将过期时续期。如果 SDK 未安装或找不到
    登录信息，则返回 None。此处不会请求 token。如果该登录凭据不得发送到 base_url，
    或者凭据链失败，则抛出 ValueError，错误消息不包含机密信息。"""
    try:
        from anthropic.lib.credentials import default_credentials
    except Exception:
        return None
    u = urllib.parse.urlsplit(base_url)
    if u.scheme != "https" and u.hostname not in LOOPBACK:
        raise ValueError(PLAIN_HTTP_LOGIN)
    # 在 SDK 读取任何配置文件之前检查，即使该配置文件指定了此 URL。植入代码仓库的配置文件可以
    # 将任意 URL 与用户真实凭据的路径配对，因此匹配本身无法证明任何事。
    if not may_get_credentials(base_url):
        raise ValueError(ELSEWHERE_HINT % plain_url(base_url))
    if u.scheme != "https":
        # SDK 的 HTTP 客户端遵循 HTTP_PROXY 和 ALL_PROXY，这会使其 token 请求被发往本机之外。
        os.environ["NO_PROXY"] = os.environ["no_proxy"] = "*"
    try:
        found = default_credentials(base_url=base_url)
        if found is None:
            return None
        extra = {str(k).lower(): str(v) for k, v in (found.extra_headers or {}).items()}
        meant_for = found.base_url
    except Exception as e:
        raise ValueError(chain_failed(e)) from None
    if not all(header_safe(k) and header_safe(v) for k, v in extra.items()):
        raise ValueError("the SDK's login profile gives a header that can't be sent (its value is not shown)")
    if meant_for and meant_for.strip().rstrip("/") != base_url.rstrip("/"):
        fix = ("If the application calls %s, re-run with --base-url %s" % (DEFAULT_BASE_URL, DEFAULT_BASE_URL)
               if meant_for.strip().rstrip("/") == DEFAULT_BASE_URL else
               "If the user confirms the login's URL is the application's base URL, have them set ANTHROPIC_BASE_URL to it and "
               "re-run without --base-url")
        raise ValueError('the SDK\'s login is for "%s", not "%s". %s; otherwise time the request with the application\'s own client'
                         % (plain_url(meant_for.strip()), plain_url(base_url), fix))
    kept = []

    def headers():
        token = kept[0] if kept else found.provider()
        if token.expires_at == 0:       # 提供程序维护自己的缓存，要求每次都向它查询
            token = found.provider() if kept else token
        elif token.expires_at is not None and token.expires_at - time.time() < RENEW_BEFORE:
            token = found.provider(force_refresh=True)
        kept[:] = [token]
        if not header_safe(token.token):
            raise ValueError("the token can't go in a header")
        return dict(extra, authorization="Bearer " + token.token)

    return headers


def plain_url(url):
    """返回可安全打印的 URL，仅包含 scheme、host、port 和 path，因此写入 URL 的登录凭据不会显示。
    host 和 path 经过百分号编码，因此植入的 URL 无法包含空格或引号，
    也无法提前闭合消息中包裹该 URL 的引号。
    如果 URL 无法解析，或 host 后出现“@”，则抛出带有固定消息的 ValueError，原因见 parse_proxy。"""
    try:
        u = urllib.parse.urlsplit(url)
        host, port = u.hostname, u.port
        if "@" in u.path + u.query + u.fragment:
            host = None
        if host:
            host, path = urllib.parse.quote(host, safe=":"), urllib.parse.quote(u.path, safe="/%")
    except ValueError:   # 也可能是单独出现的代理码点，quote() 无法对其编码
        host = None
    if not host:
        raise ValueError(URL_HINT) from None
    return printable("%s://%s%s%s" % (u.scheme, "[%s]" % host if ":" in host else host, ":%d" % port if port else "", path), 300)


def chain_failed(e):
    """只显示错误类型，因为错误文本来自 SDK，无法确定其中是否含有机密信息。"""
    return ("the Python SDK's credential chain failed (%s); have the user log in again with the application's own login command"
            % type(e).__name__)


def within(seconds, work):
    """运行 work() 并返回其结果，或在总耗时达到指定秒数后抛出 TimeoutError。socket
    超时仅限制单次等待数据的时长，因此无法限制名称解析的耗时，也无法限制一点点传入的响应的总耗时。"""
    box = {}

    def run():
        try:
            box["value"] = work()
        except BaseException as e:
            box["error"] = e

    t = threading.Thread(target=run, daemon=True)
    t.start()
    t.join(seconds)
    if t.is_alive():
        raise TimeoutError("no answer within %.0f seconds" % seconds)
    if "error" in box:
        raise box["error"]
    return box["value"]


def parse_proxy(value):
    """从 HTTPS_PROXY 的值中提取（host、port、CONNECT 请求头）。以下情况会抛出带有固定消息的 ValueError。
    如果登录凭据含有未经编码的“/”、“#”或“?”，就会在错误的位置被拆分，导致错误
    文本本身或解析得到的 host 和 port 含有部分密码。"""
    value = value.strip()
    try:
        p = urllib.parse.urlsplit(value if "://" in value else "http://" + value)
        host, port, user, password = p.hostname, p.port, p.username, p.password
    except ValueError:
        raise ValueError(PROXY_HINT) from None   # "from None"：解析器自身的错误消息会引用该值的一部分
    if p.scheme != "http":
        raise ValueError(PROXY_SCHEME_HINT)
    if not host or ("@" in value and user is None) or p.path not in ("", "/") or p.query or p.fragment:
        raise ValueError(PROXY_HINT)
    login = {}
    if user is not None:
        pair = "%s:%s" % (urllib.parse.unquote(user), urllib.parse.unquote(password or ""))
        login["Proxy-Authorization"] = "Basic " + base64.b64encode(pair.encode("utf-8")).decode("ascii")
    return host, port or 80, login


def load_capture(path):
    """从捕获文件返回 (request_body, beta_values, api_version)。如果捕获记录
    未指定版本，则版本为 None。"""
    name = printable(path, 300)
    with open(path, "r", encoding="utf-8") as f:
        try:
            data = json.load(f)
        except json.JSONDecodeError as e:
            raise ValueError("%s: not valid JSON (%s)" % (name, e))
    if not isinstance(data, dict):
        raise ValueError("%s: expected a JSON object" % name)
    betas = []
    version = None
    if "request" in data and isinstance(data["request"], dict):
        headers = data.get("headers") or {}
        if not isinstance(headers, dict):
            raise ValueError("%s: the wrapper's headers field must be an object" % name)
        given, headers = headers, {}
        for k, v in given.items():
            key = str(k).lower()   # 标头名称不区分大小写
            if key in headers and headers[key] != v:
                raise ValueError("%s: the wrapper gives %s twice with different values" % (name, printable(key, 80)))
            headers[key] = v
        ignored = sorted(k for k in headers if k not in ("anthropic-beta", "anthropic-version"))
        if ignored:
            sys.stderr.write("%s: only anthropic-beta and anthropic-version are used; ignoring the wrapper's other headers: %s\n"
                             % (name, ", ".join(printable(k, 80) for k in ignored)))
        value = headers.get("anthropic-beta") or ""
        if not isinstance(value, str):
            raise ValueError("%s: the wrapper's anthropic-beta header must be a string" % name)
        betas = [b.strip() for b in value.split(",") if b.strip()]
        version = headers.get("anthropic-version") or None
        if version is not None and not isinstance(version, str):
            raise ValueError("%s: the wrapper's anthropic-version header must be a string" % name)
        body = data["request"]
    else:
        body = data
    for field in ("model", "max_tokens", "messages"):
        if field not in body:
            raise ValueError("%s: the request body has no %r field" % (name, field))
    return body, betas, version


def server_side(body):
    """判断请求中的哪些内容会在 Anthropic 端执行。默认拒绝未知类型，凡是指定了类型且
    不属于已知客户端执行类型的工具，都视为在 Anthropic 端执行，因此新出现的服务端工具也会被拒绝。"""
    out = []
    tools = body.get("tools") or []
    if not isinstance(tools, list) or not all(isinstance(t, dict) for t in tools):
        raise ValueError("the request's tools field must be a list of objects")
    if body.get("mcp_servers"):
        out.append("mcp_servers")
    for tool in tools:
        kind = tool.get("type")
        if kind in (None, "custom") or str(kind).startswith(CLIENT_TOOL_PREFIXES):
            continue
        out.append(printable(tool.get("name") or kind, 80))
    return out


def with_fresh_line(body):
    """返回请求的副本，并在提示词中最靠前、可容纳
    文本的位置插入一行全新且唯一的文本，使请求使用 API 从未见过的提示词。工具排在系统提示词之前，
    系统提示词排在消息之前。"""
    for message in body.get("messages") or []:
        content = message.get("content") if isinstance(message, dict) else None
        if isinstance(content, list) and any(as_dict(b).get("type") in ("thinking", "redacted_thinking") for b in content):
            raise ValueError("--fresh can't be used: the messages replay thinking blocks, and a new line before them can make the "
                             "API reject or drop those blocks; capture the first request of a conversation instead")
    line = "latency probe request %s" % uuid.uuid4().hex
    body = dict(body)
    tools = body.get("tools") or []
    # 首个接受描述且属于提示词前缀的工具（延迟加载的工具不属于提示词前缀）
    slot = next((i for i, t in enumerate(tools) if t.get("type") in (None, "custom") and not t.get("defer_loading")), None)
    breakpoint_at = next((i for i, t in enumerate(tools) if t.get("cache_control")), None)
    if breakpoint_at is not None and (slot is None or slot > breakpoint_at):
        raise ValueError("--fresh can't add its line: no tool up to the first tool cache breakpoint (on %s) takes a description, "
                         "so those tools could still be read from cache; remove that breakpoint from the capture"
                         % printable(tools[breakpoint_at].get("name") or tools[breakpoint_at].get("type"), 80))
    if slot is not None:
        old = tools[slot].get("description")
        if old is not None and not isinstance(old, str):
            raise ValueError("--fresh can't add its line: the description of tool %s must be a string" % printable(tools[slot].get("name"), 80))
        body["tools"] = tools[:slot] + [dict(tools[slot], description=line + "\n" + old if old else line)] + tools[slot + 1:]
        return body
    system = body.get("system")
    if system and isinstance(system, str):
        body["system"] = line + "\n" + system
    elif system and isinstance(system, list):
        body["system"] = [{"type": "text", "text": line}] + system
    else:
        messages = body.get("messages")
        if not isinstance(messages, list) or not messages or not isinstance(messages[0], dict):
            raise ValueError("--fresh can't add its line: the request's messages field must be a non-empty list of objects")
        content = messages[0].get("content")
        if isinstance(content, str):
            content = line + "\n" + content
        elif isinstance(content, list):
            content = [{"type": "text", "text": line}] + content
        else:
            raise ValueError("--fresh can't add its line: the first message's content must be a string or a list")
        body["messages"] = [dict(messages[0], content=content)] + messages[1:]
    return body


class Connection:
    """提供一个可复用的 HTTPS 或 HTTP 连接来访问 API，不跟随重定向。main() 决定何时
    可以通过 HTTP 发送凭据。如果基础 URL 或 HTTPS_PROXY
    无法使用，则抛出 ValueError，错误消息不包含机密信息。"""

    def __init__(self, base_url, timeout, connect_timeout=10.0):
        plain_url(base_url)   # 对后续几行会处理失败的输入，直接用固定消息拒绝
        u = urllib.parse.urlsplit(base_url)
        self.https = u.scheme == "https"
        self.host = u.hostname
        self.port = u.port or (443 if self.https else 80)
        self.prefix = u.path.rstrip("/")
        self.timeout = timeout
        self.connect_timeout = connect_timeout
        self.conn = None
        # 用于建立隧道的代理。如果协议不是 https、未设置代理或 NO_PROXY 涵盖该主机，则为 None
        value = (os.environ.get("HTTPS_PROXY") or os.environ.get("https_proxy")) if self.https else None
        bypass = not value or urllib.request.proxy_bypass_environment("%s:%d" % (self.host, self.port))
        self.proxy = None if bypass else parse_proxy(value)

    def route(self):
        """用于显示的请求目的地。省略代理的登录信息。"""
        return printable("%s:%d%s" % (self.host, self.port, " through the proxy %s:%d" % self.proxy[:2] if self.proxy else ""), 300)

    def _open(self):
        """已建立的连接。connect_timeout 涵盖 TCP 连接、代理的 CONNECT 和
        TLS 握手。此后，timeout 表示一次读取操作在没有数据时最多可等待多久。"""
        if self.https:
            ctx = ssl.create_default_context()
            if self.proxy:
                host, port, login = self.proxy
                conn = http.client.HTTPSConnection(host, port, timeout=self.connect_timeout, context=ctx)
                conn.set_tunnel(self.host, self.port, headers=login)
            else:
                conn = http.client.HTTPSConnection(self.host, self.port, timeout=self.connect_timeout, context=ctx)
        else:
            conn = http.client.HTTPConnection(self.host, self.port, timeout=self.connect_timeout)
        try:
            conn.connect()
        except (OSError, http.client.HTTPException) as e:   # http.client 会引用代理的拒绝响应，其中可能会再次显示代理的登录信息
            e.args = tuple(hide_credential(a, self.proxy[2]) if self.proxy and isinstance(a, str) else a for a in e.args)
            raise
        conn.sock.settimeout(self.timeout)
        return conn

    def check(self):
        """在产生任何费用之前确认此路径可以传输 HTTP：建立连接，向
        Messages 路径发送不带凭据的 GET 请求，并等待任意响应。每一步在没有数据时最多可等待 connect_timeout，
        整个检查最多可用时 connect_timeout 的四倍。返回 (seconds, status)，其中状态值无关紧要。
        如果失败，则抛出原始异常。"""
        def get():
            conn = self._open()
            try:
                conn.sock.settimeout(self.connect_timeout)
                conn.request("GET", self.prefix + "/v1/messages", headers={"accept": "application/json"})
                return conn.getresponse().status
            finally:
                conn.close()

        t0 = time.monotonic()
        status = within(4 * self.connect_timeout, get)
        return time.monotonic() - t0, status

    def _stale(self):
        """保持打开的连接是否无法复用。空闲连接上不应有任何数据等待读取，
        因此，如果连接上有内容可读，就说明服务器已关闭该连接，或连接状态已不同步。"""
        sock = self.conn.sock
        if sock is None:
            return True   # http.client 收到终止连接的响应后关闭了该连接
        try:
            if hasattr(select, "poll"):   # select() 不接受值为 1024 或更大的文件描述符
                poller = select.poll()
                poller.register(sock, select.POLLIN)
                return bool(poller.poll(0))
            return bool(select.select([sock], [], [], 0)[0])
        except (OSError, ValueError):
            return True

    def post_stream(self, path, data, headers):
        """发送一次请求，并返回仍处于打开状态的响应。如果服务器已关闭仍保留的连接，
        则在发送前换用新连接。此处不会重新发送任何请求。一旦请求可能已经
        到达服务器，就可能产生费用，因此由 run_one 记录失败并作出决定。"""
        if self.conn is not None and self._stale():
            self.close()
        if self.conn is None:
            self.conn = within(3 * self.connect_timeout, self._open)
        self.conn.request("POST", self.prefix + path, body=data, headers=headers)
        return self.conn.getresponse()

    def close(self):
        if self.conn is not None:
            try:
                self.conn.close()
            finally:
                self.conn = None


def as_dict(value):
    return value if isinstance(value, dict) else {}


def hide_credential(text, sent):
    """将 text 作为字符串返回，替换其中出现的 sent 中的所有值，也替换这些值中单独出现的 token 和代理登录凭据。如果 text 为 None，则仍返回 None。
    网关或代理的错误消息可能会引用其中任何一项。"""
    if text is None:
        return None
    text = str(text)
    login = (sent.get("Proxy-Authorization") or "")[len("Basic "):]
    pair = base64.b64decode(login).decode("utf-8")
    secrets = {*sent.values(), (sent.get("authorization") or "")[len("Bearer "):], login, pair, *pair.split(":", 1)} - {""}
    if secrets:   # 按从长到短的顺序一遍完成替换，避免较短的值截断较长的值，也避免在替换文本中再次匹配到任何值
        text = re.sub("|".join(re.escape(s) for s in sorted(secrets, key=len, reverse=True)), "[credential not shown]", text)
    return text


def error_fields(err, fallback, sent):
    """从响应的 error 字段提取 (type, message)。网关或代理可能直接发送字符串，或
    发送与 API 对象结构不同的数据。遇到这种情况必须予以记录，避免运行崩溃。"""
    if isinstance(err, dict):
        kind = err.get("type")
        return (printable(kind, 80) if kind and isinstance(kind, str) else fallback), hide_credential(err.get("message"), sent)
    return fallback, (hide_credential(err, sent) if isinstance(err, str) else None)


def timed_request(conn, body, betas, creds, version):
    """发送一次流式请求并计时。返回 dict。发生网络错误时，'status' 为 None。"""
    data = json.dumps(body).encode("utf-8")
    rec = {"status": None, "start": None, "block": None, "thinking": None, "text": None, "tool": None,
           "visible": None, "total": None,
           "input_tokens": None, "cache_read": None, "cache_write": None, "output_tokens": None,
           "stop_reason": None, "error_type": None, "error_message": None, "retry_after": None}
    try:
        given = creds() if callable(creds) else creds
    except Exception as e:   # SDK 无法续期其 token，因此不会发送任何内容，本次运行也会像遇到 401 时一样停止
        rec.update(status=401, error_type="credentials_" + type(e).__name__, error_message=chain_failed(e))
        return rec
    # 请求自身的标头优先于登录配置文件提供的任何标头，因此实际发送的内容与计划所示一致。
    headers = {k: v for k, v in given.items() if k not in ("content-type", "anthropic-version", "anthropic-beta")}
    headers.update({"content-type": "application/json", "anthropic-version": version})
    if betas:
        headers["anthropic-beta"] = ",".join(betas)
    t0 = time.monotonic()
    try:
        resp = conn.post_stream("/v1/messages", data, headers)
        rec["status"] = resp.status
        if resp.status != 200:
            rec["retry_after"] = resp.getheader("retry-after")
            raw = resp.read()
            try:
                parsed = json.loads(raw.decode("utf-8", "replace"))
            except ValueError:
                parsed = None
            rec["error_type"], rec["error_message"] = error_fields(as_dict(parsed).get("error"), "http_%d" % resp.status, given)
            return rec
        if not (resp.getheader("content-type") or "").lower().startswith("text/event-stream"):
            # 请求已执行并计费，但响应方忽略了 "stream"。重试会
            # 以同样的方式计费，因此状态仍为 200，本次运行随即停止
            conn.close()
            rec["error_type"] = "not_a_stream"
            rec["error_message"] = "the server replied without streaming; this request was billed and will not be retried"
            return rec
        event = None
        while True:
            raw = resp.readline()
            if not raw:
                break
            line = raw.decode("utf-8", "replace").rstrip("\r\n")
            if line.startswith("event:"):
                event = line[6:].strip()
                continue
            if not line.startswith("data:"):
                continue
            now = time.monotonic() - t0
            try:
                payload = json.loads(line[5:].strip())
            except ValueError:
                continue
            if not isinstance(payload, dict):
                continue
            kind = payload.get("type") or event
            if kind == "message_start":
                rec["start"] = now
                usage = as_dict(as_dict(payload.get("message")).get("usage"))
                rec["input_tokens"] = usage.get("input_tokens")
                rec["cache_read"] = usage.get("cache_read_input_tokens")
                rec["cache_write"] = usage.get("cache_creation_input_tokens")
            elif kind == "content_block_start":
                if rec["block"] is None:
                    rec["block"] = now
                if as_dict(payload.get("content_block")).get("type") == "tool_use" and rec["tool"] is None:
                    rec["tool"] = now
            elif kind == "content_block_delta":
                delta = as_dict(payload.get("delta"))
                if delta.get("type") == "thinking_delta" and delta.get("thinking") and rec["thinking"] is None:
                    rec["thinking"] = now
                if delta.get("type") == "text_delta" and delta.get("text") and rec["text"] is None:
                    rec["text"] = now
            elif kind == "message_delta":
                usage = as_dict(payload.get("usage"))
                if usage.get("output_tokens") is not None:
                    rec["output_tokens"] = usage.get("output_tokens")
                rec["stop_reason"] = hide_credential(as_dict(payload.get("delta")).get("stop_reason") or None, given) or rec["stop_reason"]
            elif kind == "message_stop":
                rec["total"] = now
            elif kind == "error":
                rec["error_type"], rec["error_message"] = error_fields(payload.get("error"), "stream_error", given)
                # 只有这两种错误值得重试。流中的其他任何错误都会像 400 一样使本次运行停止
                rec["status"] = {"overloaded_error": 529, "api_error": 500}.get(rec["error_type"], 400)
        # 在 Python 3.11 之前，仅使用 readline 不会将由 Content-Length 界定的消息体标记为已读完，
        # 这样一来，通过此连接发送的下一个请求就会失败。
        try:
            resp.read()
        except (OSError, http.client.HTTPException):
            pass
        if rec["total"] is None and rec["error_type"] is None:
            rec["error_type"] = "incomplete_stream"
            rec["error_message"] = "the stream ended before message_stop"
            rec["status"] = 500
        if rec["error_type"] is not None:
            conn.close()  # 流一旦中断，连接就无法再使用
    except (OSError, socket.timeout, http.client.HTTPException) as e:
        conn.close()
        rec["status"] = None
        rec["error_type"] = "network_" + type(e).__name__
        rec["error_message"] = hide_credential(e, given)   # 错误消息会引用无效的状态行
    except ValueError as e:   # http.client 拒绝了一个标头。它的错误消息会引用标头值，因此仅保留错误类型
        conn.close()
        rec.update(status=400, error_type="request_" + type(e).__name__, error_message="a header value can't be sent (it is not shown)")
    seen = [t for t in (rec["text"], rec["tool"]) if t is not None]
    rec["visible"] = min(seen) if seen else None
    return rec


def run_one(args, conn, body, betas, creds, version, fresh=False):
    """执行一次计时请求，失败时重试。返回 (record, failed_attempts)。使用 fresh 时，每次
    尝试都会插入各自的新行，因此重试也会以冷请求的方式发送。"""
    failed = []
    while True:
        rec = timed_request(conn, with_fresh_line(body) if fresh else body, betas, creds, version)
        if rec["error_type"] is None:
            return rec, failed
        failed.append(rec)
        retryable = rec["status"] is None or rec["status"] in RETRY_STATUSES
        if not retryable or len(failed) > args.retries:
            return rec, failed
        wait = args.backoff * len(failed)
        try:
            wait = float(rec["retry_after"]) if rec["retry_after"] else wait
        except ValueError:
            pass
        wait = min(max(0.0, wait), MAX_RETRY_AFTER)
        print("  %s; retrying in %.0fs (attempt %d of %d)" % (rec["error_type"], wait, len(failed) + 1, args.retries + 1))
        time.sleep(wait)


def percentile(values, q):
    vals = sorted(v for v in values if v is not None)
    if not vals:
        return None
    if len(vals) == 1:
        return vals[0]
    pos = (len(vals) - 1) * q
    lo = int(pos)
    hi = min(lo + 1, len(vals) - 1)
    return vals[lo] + (vals[hi] - vals[lo]) * (pos - lo)


def pair_interval(pairs, q, seed=0, n=2000):
    """通过对 A、B 样本按配对一起重采样，计算 percentile(B)/percentile(A) 的 95% 自助法区间。"""
    rng = random.Random(seed)
    ratios = []
    for _ in range(n):
        sample = [rng.choice(pairs) for _ in pairs]
        pa = percentile([a for a, _ in sample], q)
        pb = percentile([b for _, b in sample], q)
        if pa:
            ratios.append(pb / pa)
    if not ratios:
        return None
    ratios.sort()
    lo = int(0.025 * len(ratios))
    return ratios[lo], ratios[len(ratios) - 1 - lo]


def fmt(v):
    return "-" if v is None else "%.2fs" % v


def fmt_count(v):
    return "-" if v is None else "%d" % v


def printable(text, limit):
    """将来自服务器、捕获记录或命令行的文本用于终端显示：仅保留可打印字符，并按上限截断。"""
    text = "".join(c if c.isprintable() else " " for c in str(text))
    return text[:limit] + "..." if len(text) > limit else text


def shown(message, limit=200):
    return ": " + printable(message, limit) if message else ""


FIELDS = [("start", "started"), ("block", "first block"), ("thinking", "first thinking"), ("text", "first text"),
          ("tool", "first tool call"), ("visible", "first visible"), ("total", "complete")]


def pct_or_reason(vals, q):
    n = len([v for v in vals if v is not None])
    if n < MIN_RUNS[q]:
        return "needs %d runs that recorded it (have %d)" % (MIN_RUNS[q], n)
    return fmt(percentile(vals, q))


def summarize(label, recs, timed):
    print("\n%s: %d of %d timed requests succeeded (p50 and p90 are over repeats of this one request, not across a workload)"
          % (label, len(recs), timed))
    for key, name in FIELDS:
        vals = [r[key] for r in recs]
        n = len([v for v in vals if v is not None])
        if n == 0:
            none = {"text": " (no response had text)", "tool": " (no response had a tool call)"}
            print("  %-20s -%s" % (name, none.get(key, "") if recs else ""))
            continue
        print("  %-20s p50 %-14s p90 %-14s (n=%d)" % (name, pct_or_reason(vals, 0.5), pct_or_reason(vals, 0.9), n))
    for key, name in (("output_tokens", "output tokens"), ("cache_read", "cache read tokens"), ("cache_write", "cache write tokens")):
        p = percentile([r[key] for r in recs], 0.5)
        print("  %-20s median %s" % (name, "-" if p is None else "%d" % p))
    stops = {}
    for r in recs:
        reason = printable(r["stop_reason"], 80)
        stops[reason] = stops.get(reason, 0) + 1
    print("  stop reasons         %s" % ", ".join("%s x%d" % kv for kv in sorted(stops.items())))


def buffered(recs):
    """是否每个响应都是一次性到达的：起初没有任何数据，随后整个流一次到达。只有超过
    几个 token 的响应才计入，因为非常短的响应确实可能一开始就结束。"""
    long_enough = [r for r in recs if r["start"] is not None and r["total"] and (r["output_tokens"] or 0) > 10]
    return bool(long_enough) and all(r["total"] - r["start"] < 0.02 * r["total"] for r in long_enough)


def compare(pair_recs):
    print('\nB 与 A 的比较（B 的耗时秒数与 A 的耗时秒数之比。低于 1 表示 B 更快）：')
    any_interval = False
    for key, name in FIELDS:
        pairs = [(a[key], b[key]) for a, b in pair_recs if a[key] is not None and b[key] is not None]
        if not pairs:
            continue
        for q, qn in ((0.5, "p50"), (0.9, "p90")):
            if len(pairs) < MIN_RUNS[q]:
                print("  %-20s %s needs %d complete pairs (have %d)" % (name, qn, MIN_RUNS[q], len(pairs)))
                continue
            pa = percentile([a for a, _ in pairs], q)
            pb = percentile([b for _, b in pairs], q)
            if not pa:
                continue
            ci = pair_interval(pairs, q)
            any_interval = any_interval or bool(ci)
            verdict = "  can't tell" if ci and ci[0] <= 1 <= ci[1] else ""
            print("  %-20s %s x%.2f%s  n=%d pairs%s" % (name, qn, pb / pa,
                                                     "  (95%% interval %.2f to %.2f)" % ci if ci else "", len(pairs), verdict))
    if any_interval:
        print('  包含 1 的区间意味着“无法判断”：本次运行无法区分这两者。')


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("capture", help='待计时请求的捕获文件（JSON），用作基准 A')
    ap.add_argument("capture_b", nargs="?", help='用于与第一个捕获文件比较的第二个捕获文件，记为 B')
    ap.add_argument("--runs", type=int, default=10, help='预热后每个捕获文件的计时请求数（默认 10。p50 需要 8 个，p90 需要 20 个）')
    ap.add_argument("--warmup", type=int, default=1, help='每个捕获文件先发送的请求数，这些请求不计入汇总（默认 1）')
    ap.add_argument("--fresh", choices=["A", "B", "AB"], default="", help='以冷缓存方式发送捕获文件 A、B 或两者（AB）：每次请求都在提示词开头附近添加一行新的唯一内容，使提示词不从缓存读取')
    ap.add_argument("--api-version", help='捕获文件未指定 anthropic-version 时使用的值，即应用发送的 anthropic-version')
    ap.add_argument("--beta", action="append", default=[], help='要添加到每个捕获文件自身的 anthropic-beta 值中的额外值')
    ap.add_argument("--base-url", help='API 基础 URL（默认使用 ANTHROPIC_BASE_URL，否则使用 https://api.anthropic.com）。凭据只会发送到 https://api.anthropic.com 或 ANTHROPIC_BASE_URL 指定的 URL')
    ap.add_argument("--allow-server-tools", action="store_true", help='发送声明了 mcp_servers 或服务端工具的捕获请求（这些工具在 Anthropic 端运行并会计费）')
    ap.add_argument("--retries", type=int, default=3, help='对于上文列为可重试的失败，单个失败请求的重试次数（默认 3）')
    ap.add_argument("--backoff", type=float, default=5.0, help='服务器未发送 retry-after 时，重试前的等待时间为此秒数乘以尝试序号（默认 5）')
    ap.add_argument("--timeout", type=float, default=120, help='持续未收到服务器数据达到此秒数后，放弃该请求并将其视为网络错误（默认 120）')
    ap.add_argument("--connect-timeout", type=float, default=10, help='建立连接的时限，以及在发送正式请求前等待路径检查响应的时限，单位为秒（默认 10）')
    ap.add_argument("--json", help='将每个请求的记录写入此文件（省略错误消息）')
    ap.add_argument("--yes", action="store_true", help='发送请求；不指定此项则只打印计划，不发送任何请求')
    args = ap.parse_args(argv)
    try:
        sys.stdout.reconfigure(line_buffering=True)   # 每行在生成时立即输出，即使 stdout 指向文件或管道也是如此
    except AttributeError:
        pass

    if args.runs < 1 or args.warmup < 0:
        ap.error('--runs 必须至少为 1，--warmup 必须至少为 0')
    if args.timeout <= 0 or args.connect_timeout <= 0:
        ap.error('--timeout 和 --connect-timeout 必须大于 0')
    if "B" in args.fresh and not args.capture_b:
        ap.error("--fresh %s needs a second capture" % args.fresh)
    url_from = "--base-url" if args.base_url else "ANTHROPIC_BASE_URL" if os.environ.get("ANTHROPIC_BASE_URL") else "the default"
    args.base_url = args.base_url or (os.environ.get("ANTHROPIC_BASE_URL") or DEFAULT_BASE_URL).strip()
    try:
        plain_url(args.base_url)
    except ValueError as e:
        sys.stderr.write("%s\n" % e)
        return 1
    scheme = urllib.parse.urlsplit(args.base_url).scheme
    if scheme not in ("https", "http"):
        sys.stderr.write("the base URL (from %s) must start with https:// or http://; nothing sent\n" % url_from)
        return 1
    captures = []
    for path in [p for p in (args.capture, args.capture_b) if p]:
        name = printable(path, 300)
        try:
            body, betas, version = load_capture(path)
        except (OSError, ValueError) as e:
            sys.stderr.write("capture error: %s\n" % e)
            return 1
        if version and args.api_version and version != args.api_version:
            sys.stderr.write("capture error: %s names anthropic-version %s but --api-version gives %s; remove one\n"
                             % (name, printable(version, 80), printable(args.api_version, 80)))
            return 1
        version = version or args.api_version
        if not version:
            sys.stderr.write("capture error: %s: it names no anthropic-version. Put the version the application sends in the "
                             "capture's wrapper headers (see --help), or pass it with --api-version; nothing was sent\n" % name)
            return 1
        try:
            remote = server_side(body)
        except ValueError as e:
            sys.stderr.write("capture error: %s: %s\n" % (name, e))
            return 1
        if remote and not args.allow_server_tools:
            sys.stderr.write("%s: refused: it uses tools that run on Anthropic's side and are billed (%s). "
                             "Pass --allow-server-tools to send it anyway.\n" % (name, ", ".join(remote)))
            return 1
        body = dict(body)
        body["stream"] = True
        if "AB"[len(captures)] in args.fresh:
            try:
                with_fresh_line(body)   # 如果无法将该行追加到捕获文件中，必须在此处报错，此时尚未发送任何内容
            except ValueError as e:
                sys.stderr.write("capture error: %s: %s\n" % (name, e))
                return 1
        betas = betas + [b for b in args.beta if b not in betas]
        if not all(header_safe(value) for value in betas + [version]):
            sys.stderr.write("capture error: %s: its anthropic-version, an anthropic-beta value or a --beta value is empty or holds a "
                             "line break or another character that can't go in a header; nothing was sent\n" % name)
            return 1
        captures.append((path, body, betas, version))
    try:
        creds, variable = read_credentials()
    except ValueError as e:
        sys.stderr.write("credentials error, nothing sent: %s\n" % e)
        return 1
    plain_http_away = scheme != "https" and urllib.parse.urlsplit(args.base_url).hostname not in LOOPBACK
    if creds and plain_http_away:
        sys.stderr.write('refused, nothing sent: "%s" is plain http to another machine, so the key or token from the environment would '
                         "go unencrypted. Use an https base URL.\n" % plain_url(args.base_url))
        return 1
    if creds and not may_get_credentials(args.base_url):
        sys.stderr.write("refused, nothing sent: %s\n" % (ELSEWHERE_HINT % plain_url(args.base_url)))
        return 1
    # 预先检查 sdk_credentials 在读取配置文件之前会拒绝的情况，确保计划中列出的登录方式都能由 --yes 使用。
    blocked = None
    if not creds and plain_http_away:
        blocked = PLAIN_HTTP_LOGIN
    elif not creds and not may_get_credentials(args.base_url):
        blocked = ELSEWHERE_HINT % plain_url(args.base_url)
    if creds:
        source = "%s, from the environment" % variable
    elif blocked:
        source = "none in the environment, and --yes would be refused: %s" % blocked
    else:
        source = "none in the environment; with --yes the probe tries the anthropic Python SDK's own login, if that SDK is installed"
    try:
        conn = Connection(args.base_url, args.timeout, args.connect_timeout)
    except ValueError as e:
        sys.stderr.write("%s\n" % e)
        return 1
    if creds is None and args.yes:
        try:
            creds = sdk_credentials(args.base_url)
        except ValueError as e:
            sys.stderr.write("credentials error, nothing sent: %s\n" % e)
            return 1
        source = "the anthropic Python SDK's own login" if creds else "none found"
    if callable(creds):
        for _, _, betas, _ in captures:
            if OAUTH_BETA not in betas:
                betas.append(OAUTH_BETA)

    per = args.warmup + args.runs
    print("plan: %d capture(s) x (%d warm-up + %d timed) = %d request(s) to %s (from %s)"
          % (len(captures), args.warmup, args.runs, per * len(captures), plain_url(args.base_url), url_from))
    for label, (path, body, betas, version) in zip("AB", captures):
        print("  %s: %s  model=%s max_tokens=%s betas=%s version=%s (stream forced on%s)"
              % (label, printable(path, 300), printable(body.get("model"), 100), printable(body.get("max_tokens"), 20),
                 ",".join(printable(b, 80) for b in betas) or "-", printable(version, 80),
                 "; sent cold: a new line near the start of each request's prompt" if label in args.fresh else ""))
    print("  credentials: %s" % source)
    if len({c[3] for c in captures}) > 1:
        print('  注意：A 和 B 指定的是不同的 API 版本，因此该比较也涵盖了这一差异')
    runs = "%d timed run%s" % (args.runs, "" if args.runs == 1 else "s")
    if args.runs < MIN_RUNS[0.5]:
        print("  note: with %s per capture no p50 is printed (it needs %d) and no p90 (it needs %d)"
              % (runs, MIN_RUNS[0.5], MIN_RUNS[0.9]))
    elif args.runs < MIN_RUNS[0.9]:
        print("  note: with %s per capture no p90 is printed (it needs %d)" % (runs, MIN_RUNS[0.9]))
    if not args.yes:
        print("nothing sent" if blocked else "nothing sent: re-run with --yes to send these requests (they are billed)")
        return 0
    if creds is None:
        sys.stderr.write(("credentials error, nothing sent: %s" % blocked if blocked else CREDENTIALS_HINT) + "\n")
        return 1

    labels = list("AB"[:len(captures)])
    results = {label: {"warmup": [], "timed": [], "failed": []} for label in labels}

    def write_json():
        def public(r):
            return {k: v for k, v in r.items() if k != "error_message"}
        out = {label: {phase: [public(r) for r in recs] for phase, recs in res.items()} for label, res in results.items()}
        with open(args.json, "w", encoding="utf-8") as f:
            json.dump({"captures": [c[0] for c in captures], "results": out}, f, indent=2)

    if args.json and any(os.path.realpath(args.json) == os.path.realpath(c[0]) for c in captures):
        sys.stderr.write("the --json file %s is also a capture and would be overwritten; nothing was sent\n" % printable(args.json, 300))
        return 1
    if args.json:
        try:
            open(args.json, "a", encoding="utf-8").close()   # 如果路径不可写，会在此处报错，此时尚未产生费用。先前运行生成的文件会保留
        except OSError as e:
            sys.stderr.write("cannot write the --json file %s (%s); nothing was sent\n" % (printable(args.json, 300), e))
            return 1
    try:
        seconds, status = conn.check()
    except (OSError, http.client.HTTPException) as e:
        sys.stderr.write("path check failed, nothing was sent or billed: the API could not be reached at %s (%s%s). Check HTTPS_PROXY, "
                         "NO_PROXY and any sandbox's network allow-list. If the application's own client reaches the API from here and "
                         "this script can't, time the request with that client instead\n"
                         % (conn.route(), type(e).__name__, shown(e)))
        return 1
    print("path check: %s replied in %.2fs (an unbilled GET with no credentials; its status, %d, doesn't matter)"
          % (conn.route(), seconds, status))
    if callable(creds):
        print('向 Python SDK 的凭证链请求令牌（它可能会使用网络，并有自己的超时设置）')
        try:
            creds()   # 如果登录已失效，必须在此处报错，赶在发送第一个计费请求之前
        except Exception as e:
            sys.stderr.write("credentials error, nothing sent: %s\n" % chain_failed(e))
            return 1

    def one(label, phase):
        """发送一个请求。如果本次运行应当停止（遇到不可重试的失败），则返回 False。"""
        _, body, betas, version = captures["AB".index(label)]
        rec, failed = run_one(args, conn, body, betas, creds, version, fresh=label in args.fresh)
        rec["round"] = len(results[label][phase]) + 1
        results[label][phase].append(rec)
        results[label]["failed"].extend(failed if rec["error_type"] is None else failed[:-1])
        status = "ok" if rec["error_type"] is None else "FAILED %s%s" % (rec["error_type"], shown(rec["error_message"]))
        print("  %s %-7s #%d  %s  out %s  cache read/write %s/%s  %s"
              % (label, "warm-up" if phase == "warmup" else phase, rec["round"],
                 "  ".join("%s %s" % (name, fmt(rec[key])) for key, name in FIELDS if rec[key] is not None) or "no times",
                 fmt_count(rec["output_tokens"]), fmt_count(rec["cache_read"]), fmt_count(rec["cache_write"]), status))
        retryable = rec["status"] is None or rec["status"] in RETRY_STATUSES
        return rec["error_type"] is None or retryable

    stopped = False
    try:
        order = [(label, "warmup") for _ in range(args.warmup) for label in labels]
        for i in range(args.runs):
            order += [(label, "timed") for label in (labels if i % 2 == 0 else labels[::-1])]
        for label, phase in order:
            if not one(label, phase):
                stopped = True
                print('正在停止：该错误无法通过重试解决，因此剩余的请求未发送')
                break
    finally:
        conn.close()
        if args.json:
            write_json()   # 即使本次运行提前停止也是如此，以保留已取得的测量结果

    any_failed = stopped
    for label in labels:
        ok = [r for r in results[label]["timed"] if r["error_type"] is None]
        any_failed = any_failed or len(ok) < len(results[label]["timed"]) or any(r["error_type"] for r in results[label]["warmup"])
        summarize("%s (%s)" % (label, printable(captures["AB".index(label)][0], 300)), ok, len(results[label]["timed"]))
        print("  failed attempts that were retried: %d" % len(results[label]["failed"]))
        if buffered(ok):
            print('  注意：每个响应都是一次性到达的（started 与 complete 大致相等）。此路径上的某个环节可能在阻塞流式传输，这种情况下只有“complete”是真实时间')
    if len(labels) == 2:
        pairs = [(a, b) for a, b in zip(results["A"]["timed"], results["B"]["timed"])
                 if a["error_type"] is None and b["error_type"] is None]
        compare(pairs)
    print('\n这些时间对应单个请求，从本机经此网络路径、在此时间窗口内发送。做决定前，请在真正重要的时段重复测量。')
    return 3 if any_failed else 0


if __name__ == "__main__":
    sys.exit(main())
