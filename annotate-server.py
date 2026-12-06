#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""本地页面批注器 · 单文件零依赖服务

用法
    python3 annotate-server.py              # http://127.0.0.1:8766
    python3 annotate-server.py 9000 --open  # 指定端口并自动打开首页

它做三件事
    1. 静态托管当前目录（index.html / builder.html … 以及 css、js）
    2. 提供 /api/*，让页面里的批注浮层把「意见」和「改字」写回磁盘
    3. 每次写入后重新生成 .annotations/annotations.md，人可以直接读，交接也方便

数据文件（都在 .annotations/ 下）
    annotations.json   批注：[{id, page, selector, snippet, tag, comment, x, y, at, status}]
    overrides.json     文字修改：[{page, selector, text, original, at}]
    annotations.md     上述两者的可读汇总

接口
    GET    /api/health                → {ok,v,t}（探活，不含路径/环境）
    GET    /api/state                 → {annotations:[], overrides:[], online:true}（脱敏，公共可读）
    POST   /api/annotations           → 新增一条批注
    PATCH  /api/annotations/<id>      → 改状态/意见（{status} 或 {comment}）  需 token 或 X-Review-Key
    DELETE /api/annotations/<id>      → 删除                                  需 token 或 X-Review-Key
    POST   /api/overrides             → 写入/覆盖一条文字修改（text 为空则删除）
    DELETE /api/overrides?page=&selector=                                      需 token 或 X-Review-Key
    POST   /api/reset                 → {scope:...}                           需 token 或 X-Review-Key

    导出留痕（含隐形水印 payload，便于外泄文档反查）
    GET    /api/exports               → 只返回本人（按 token 派生 owner）的记录，需登录
    POST   /api/exports               → 记一条并打上 owner，需登录

    工作区草稿（手机改完电脑能接着改）
    身份：Authorization: Bearer <token>（或 X-Draft-Token），token ≥16 位；
          owner = "u" + sha256(token)[:12]，纯本地派生，不依赖上游 auth 可用性。
    存储：DATA_DIR/<owner>__<id>.json，同一 id 在不同老师之间互不可见。
    GET    /api/drafts                → 自己命名空间内的草稿列表，需登录
    GET    /api/draft/<id>            → {id,rev,updatedAt,payload}，需登录
    PUT    /api/draft/<id>            → 体 {rev,payload}；rev 不匹配返回 409 + 线上那版，需登录
"""

import hashlib
import hmac
import http.client
import json
import os
import ssl
import pathlib
import re
import sys
import threading
import time
import urllib.parse
import webbrowser
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer

# 接口版本：/api/health 只吐这个常量，不吐路径/环境，避免泄露部署细节
VERSION = "2.0.0"

ROOT = pathlib.Path(__file__).resolve().parent
# 只跑 /api 时（正式站），站点文件在别处；用它算版本号
WEB_ROOT = pathlib.Path(os.environ.get("ANNOTATE_WEB_ROOT") or ROOT)

# 批注/导出记录：线上默认仍在 .annotations/；SIYUE_ANN_DIR 便于测试与迁移隔离
DATA = pathlib.Path(os.environ.get("SIYUE_ANN_DIR") or (ROOT / ".annotations"))
ANN_FILE = DATA / "annotations.json"
OVR_FILE = DATA / "overrides.json"
MD_FILE = DATA / "annotations.md"
# 导出记录：每次导出 PDF / Word / Markdown 都在服务端留一条，便于追溯水印 payload
EXPORTS_FILE = DATA / "exports.json"

# 工作区草稿：手机改完、电脑打开要看到同一份，所以内容落在这里。
# SIYUE_DATA_DIR 是新的统一入口；ANNOTATE_DRAFT_DIR 保留给老部署脚本，默认路径不变。
DRAFT_DIR = pathlib.Path(
    os.environ.get("SIYUE_DATA_DIR")
    or os.environ.get("ANNOTATE_DRAFT_DIR")
    or os.path.join(ROOT, ".drafts")
)

# 评审口令：PATCH/DELETE 批注时，除登录 token 外允许运维用这个头部操作
REVIEW_KEY = (os.environ.get("SIYUE_REVIEW_KEY") or "").strip()

# 登录校验：token 是上游 auth 服务下发的不透明串，本地算 sha256 只能保证「同一个 token
# 落到同一个人」，不能证明 token 是真的。之前 PATCH/DELETE 只判断「有没有 token」，
# 随便编一个 16 位串就能删光批注。这里改成向上游 /miniapp/api/me 验一次，结果按 token
# 哈希缓存（正 120s / 负 20s），正常评审一次只多一跳本机回环，不会成为瓶颈。
AUTH_CHECK = (os.environ.get("SIYUE_AUTH_CHECK") or "1").strip() != "0"
# 连哪台机器（默认本机回环）与发什么 Host（默认线上域名）分开配：
# 线上是本机 → nginx → java；本地自测可以直接连域名。
AUTH_ADDR = (os.environ.get("SIYUE_AUTH_ADDR") or "127.0.0.1").strip()
AUTH_HOST = (os.environ.get("SIYUE_AUTH_HOST") or "www.siyuejn.com").strip()
AUTH_PORT = int((os.environ.get("SIYUE_AUTH_PORT") or "443").strip() or 443)
AUTH_PATH = (os.environ.get("SIYUE_AUTH_PATH") or "/miniapp/api/me").strip()
AUTH_TIMEOUT = float((os.environ.get("SIYUE_AUTH_TIMEOUT") or "3").strip() or 3)
# 老数据（.drafts/<id>.json，所有人共用的那一份）默认允许「读一次」迁移；设 1 则彻底关闭
NO_LEGACY = (os.environ.get("SIYUE_NO_LEGACY") or "").strip() == "1"

# 草稿 id 白名单：1~40 位字母数字与 -_，落盘前还要再校验路径是否在数据目录内
DRAFT_ID_RE = re.compile(r"^[A-Za-z0-9_-]{1,40}$")
TOKEN_MIN = 16

LOCK = threading.Lock()

# 有 PORT 说明跑在托管环境（被反代访问），文件在容器里，行为要跟本地区分开
HOSTED = bool((os.environ.get("PORT") or "").strip())


# ---------------------------------------------------------------- 存储

def _ensure():
    # 某些沙箱/挂载环境里 mkdir(exist_ok=True) 仍会对已存在的目录抛错，所以先判断
    if not DATA.exists():
        DATA.mkdir(parents=True, exist_ok=True)
    for f, empty in ((ANN_FILE, []), (OVR_FILE, []), (EXPORTS_FILE, [])):
        if not f.exists():
            f.write_text(json.dumps(empty, ensure_ascii=False, indent=2), encoding="utf-8")


def _read(path, default):
    try:
        v = json.loads(path.read_text(encoding="utf-8"))
        return v if isinstance(v, list) else default
    except Exception:
        return default


def load_all():
    _ensure()
    return {"annotations": _read(ANN_FILE, []), "overrides": _read(OVR_FILE, [])}


def _write(path, value):
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(value, ensure_ascii=False, indent=2), encoding="utf-8")
    tmp.replace(path)


def save_annotations(items):
    _write(ANN_FILE, items)
    render_markdown()


def save_overrides(items):
    _write(OVR_FILE, items)
    render_markdown()


# ---------------------------------------------------------------- 身份
# 不依赖上游可用性：token（不透明串，≥16 位，实际由 /miniapp/api/auth/password 下发）
# 在本地做 sha256 派生归属 ID，不做任何网络校验。同一个 token 永远落到同一个命名空间。
# 这样即使上游 auth 服务宕机，读写草稿也不受影响；而 token 不可猜，服务端不需要认识它。

def token_of(handler):
    """从 Authorization: Bearer 或 X-Draft-Token 取 token；不足 16 位视为未登录。"""
    auth = (handler.headers.get("Authorization") or "").strip()
    tok = ""
    if auth[:7].lower() == "bearer ":
        tok = auth[7:].strip()
    if len(tok) < TOKEN_MIN:
        tok = (handler.headers.get("X-Draft-Token") or "").strip()
    return tok if len(tok) >= TOKEN_MIN else ""


def owner_of(token):
    """token → u<sha256 前 12 位>。纯本地派生，稳定且不可逆。"""
    return "u" + hashlib.sha256(token.encode("utf-8")).hexdigest()[:12]


def secrets_equal(given, expected):
    """常量时间比较，避免按位试探评审口令。"""
    if not given or not expected:
        return False
    return hmac.compare_digest(given.encode("utf-8"), expected.encode("utf-8"))


_AUTH_CACHE = {}
_AUTH_LOCK = threading.Lock()


def _ask_upstream(tok):
    """向上游确认 token 是否有效：True 有效 / False 无效 / None 查不了（网络或 5xx）。"""
    if not AUTH_CHECK:
        return None
    try:
        ctx = ssl._create_unverified_context()      # 走本机回环，证书名对不上是正常的
        conn = http.client.HTTPSConnection(AUTH_ADDR, AUTH_PORT, timeout=AUTH_TIMEOUT, context=ctx)
        # Host 必须带上，否则 nginx 按默认 server 分流，可能落到别的站点
        conn.request("GET", AUTH_PATH, headers={
            "Host": AUTH_HOST,
            "Authorization": "Bearer " + tok,
            "Accept": "application/json",
        })
        res = conn.getresponse()
        res.read()
        conn.close()
    except Exception:
        return None
    if res.status in (200, 204):
        return True
    if res.status in (401, 403):
        return False
    return None


def verify_token(tok):
    """带缓存的 token 校验，避免每次 PATCH 都打一次上游。"""
    key = hashlib.sha256(tok.encode("utf-8")).hexdigest()[:20]
    now = time.time()
    with _AUTH_LOCK:
        hit = _AUTH_CACHE.get(key)
        if hit and hit[1] > now:
            return hit[0]
    state = _ask_upstream(tok)
    ttl = 120.0 if state is True else (20.0 if state is False else 10.0)
    with _AUTH_LOCK:
        if len(_AUTH_CACHE) > 1024:                 # 无界缓存会被刷爆，超了直接清空
            _AUTH_CACHE.clear()
        _AUTH_CACHE[key] = (state, now + ttl)
    return state


# ---------------------------------------------------------------- 草稿
# 页面编辑（换题、改字、调例练结构）以前只写浏览器 localStorage，换台设备就看不到。
# 这里按「工作区 id」存一份 JSON，带 rev 做乐观锁：谁先拿到 rev 谁先写，后到的返回 409。
# 存盘名是 <owner>__<id>.json：所有老师共用 `workspace` 这个 id 也不会互相覆盖。

def _inside_data_dir(path):
    """落盘前把路径 resolve() 掉，再确认仍在数据目录内，防目录穿越/软链跳出。"""
    try:
        base = DRAFT_DIR.resolve()
        target = path.resolve()
        target.relative_to(base)
    except (ValueError, OSError):
        return None
    return target


def _draft_file(did, owner):
    """owner 命名空间内的草稿路径；id 非法或越界返回 None。"""
    if not DRAFT_ID_RE.match(did or "") or not owner:
        return None
    path = DRAFT_DIR / ("%s__%s.json" % (owner, did))
    path = _inside_data_dir(path)
    if path is None:
        return None
    if not path.parent.exists():
        try:
            path.parent.mkdir(parents=True, exist_ok=True)
        except OSError:
            return None
    return path


def _legacy_draft_file(did):
    """老数据：.drafts/<id>.json（所有人共用一份）。只用于只读迁移。"""
    if not DRAFT_ID_RE.match(did or "") or NO_LEGACY:
        return None
    path = _inside_data_dir(DRAFT_DIR / (did + ".json"))
    if path is None or not path.is_file():
        return None
    return path


def _load_draft_file(path, did, ro=False):
    empty = {"id": did, "rev": 0, "updatedAt": None, "payload": None}
    if not path:
        return empty
    try:
        v = json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        return empty
    if not isinstance(v, dict):
        return empty
    out = {"id": did, "rev": int(v.get("rev") or 0),
           "updatedAt": v.get("updatedAt"), "payload": v.get("payload")}
    if ro:
        out["ro"] = True          # 只读迁移：读到了，但写仍写进自己的命名空间
    return out


def read_draft(did, owner):
    return _load_draft_file(_draft_file(did, owner), did)


def read_draft_with_legacy(did, owner):
    """先读自己的；自己没有再看老共用档（只读一次，方便把老稿子救回来）。"""
    path = _draft_file(did, owner)
    doc = _load_draft_file(path, did)
    if doc["rev"] or doc["payload"] is not None:
        return doc
    legacy = _legacy_draft_file(did)
    if legacy:
        return _load_draft_file(legacy, did, ro=True)
    return doc


def write_draft(did, owner, payload, rev):
    f = _draft_file(did, owner)
    if f is None:
        return None
    doc = {"rev": rev, "updatedAt": time.strftime("%Y-%m-%d %H:%M:%S"), "payload": payload}
    _write(f, doc)
    return {"id": did, "rev": rev, "updatedAt": doc["updatedAt"]}


def list_drafts(owner):
    """只列 <owner>__ 前缀的草稿，且对外把前缀去掉。"""
    if not DRAFT_DIR.exists():
        return []
    prefix = "%s__" % owner
    out = []
    for f in sorted(DRAFT_DIR.glob("*.json")):
        if not f.name.startswith(prefix):
            continue
        did = f.stem[len(prefix):]
        if not DRAFT_ID_RE.match(did):
            continue
        try:
            v = json.loads(f.read_text(encoding="utf-8"))
        except Exception:
            continue
        out.append({"id": did, "rev": int(v.get("rev") or 0),
                    "updatedAt": v.get("updatedAt"), "bytes": f.stat().st_size})
    return out


# ---------------------------------------------------------------- 脱敏
# /api/state 与 /api/export 保留公开可读（评审流程依赖），但只出白名单字段：
# ip / ua / 邮箱 / 内部路径 / token 一概不外吐。白名单比黑名单稳，新加字段默认不外泄。
ANN_KEYS = ("id", "page", "selector", "snippet", "tag", "comment", "x", "y", "at", "status")
OVR_KEYS = ("page", "selector", "text", "original", "at")


def sanitize_ann(a):
    if not isinstance(a, dict):
        return {}
    return dict((k, a[k]) for k in ANN_KEYS if k in a)


def sanitize_ovr(o):
    if not isinstance(o, dict):
        return {}
    return dict((k, o[k]) for k in OVR_KEYS if k in o)


# /api/state 是评审期最热的读：编辑页每隔几秒轮询一次。
# 以前每次都全量解析 + 全量序列化，批注涨到几百条后读会变慢，而且全程占着 LOCK，
# 读还会把写堵住。这里做两件事：按数据文件 mtime/size 缓存序列化结果；支持 ?page=
# 只出当前页。缓存键里有 page，所以分页不会互相串。
_STATE_CACHE = {}
_STATE_LOCK = threading.Lock()


def state_payload(page=""):
    try:
        stat_key = (ANN_FILE.stat().st_mtime_ns, ANN_FILE.stat().st_size,
                    OVR_FILE.stat().st_mtime_ns, OVR_FILE.stat().st_size)
    except OSError:
        stat_key = (0, 0, 0, 0)
    key = stat_key + (page,)
    with _STATE_LOCK:
        hit = _STATE_CACHE.get(key)
    if hit:
        return hit
    with LOCK:
        d = load_all()
    anns = [sanitize_ann(a) for a in d["annotations"]]
    ovrs = [sanitize_ovr(o) for o in d["overrides"]]
    if page:
        anns = [a for a in anns if a.get("page") == page]
        ovrs = [o for o in ovrs if o.get("page") == page]
    body = json.dumps({"annotations": anns, "overrides": ovrs, "online": True},
                      ensure_ascii=False).encode("utf-8")
    value = (body, '"%s"' % hashlib.sha1(body).hexdigest()[:16])
    with _STATE_LOCK:
        if len(_STATE_CACHE) > 32:
            _STATE_CACHE.clear()
        _STATE_CACHE[key] = value
    return value


# ---------------------------------------------------------------- 可读汇总

TAG_LABEL = {
    "copy": "文案", "layout": "布局", "interact": "交互",
    "data": "数据", "bug": "问题", "other": "其它",
}


def render_markdown():
    """把 json 渲染成一份能直接读的 markdown，供人或 AI 阅读。

    这份 md 会被 /api/export 原样下载，所以只写白名单字段（走 sanitize_*）。
    """
    anns = [sanitize_ann(a) for a in _read(ANN_FILE, [])]
    ovrs = [sanitize_ovr(o) for o in _read(OVR_FILE, [])]
    lines = []
    stamp = time.strftime("%Y-%m-%d %H:%M")
    pending = [a for a in anns if a.get("status") != "done"]
    lines.append("# 页面批注清单")
    lines.append("")
    lines.append("> 由 `annotate-server.py` 自动生成于 %s ｜ 共 %d 条批注（待处理 %d）、%d 处文字修改"
                 % (stamp, len(anns), len(pending), len(ovrs)))
    lines.append("")

    if not anns and not ovrs:
        lines.append("_暂无批注。_")
        lines.append("")

    pages = []
    for a in anns:
        if a.get("page") not in pages:
            pages.append(a.get("page"))
    for o in ovrs:
        if o.get("page") not in pages:
            pages.append(o.get("page"))

    for page in pages:
        pa = [a for a in anns if a.get("page") == page]
        po = [o for o in ovrs if o.get("page") == page]
        lines.append("## %s" % (page or "（未知）"))
        lines.append("")
        if pa:
            for a in pa:
                box = "x" if a.get("status") == "done" else " "
                tag = TAG_LABEL.get(a.get("tag"), a.get("tag") or "其它")
                lines.append("- [%s] **(%s)** %s" % (box, tag, a.get("comment") or ""))
                lines.append("  - 位置：`%s`" % (a.get("selector") or ""))
                if a.get("snippet"):
                    lines.append("  - 原文：%s" % a["snippet"])
                lines.append("  - 时间：%s ｜ id `%s`" % (a.get("at") or "", a.get("id") or ""))
        if po:
            lines.append("")
            lines.append("**文字修改**")
            lines.append("")
            for o in po:
                lines.append("- `%s`" % (o.get("selector") or ""))
                lines.append("  - 原：%s" % (o.get("original") or "（空）"))
                lines.append("  - 新：%s" % (o.get("text") or "（空）"))
        lines.append("")

    MD_FILE.write_text("\n".join(lines) + "\n", encoding="utf-8")


# ---------------------------------------------------------------- HTTP

CONTENT_TYPES = {
    ".html": "text/html; charset=utf-8",
    ".js": "application/javascript; charset=utf-8",
    ".css": "text/css; charset=utf-8",
    ".json": "application/json; charset=utf-8",
    ".md": "text/markdown; charset=utf-8",
    ".svg": "image/svg+xml",
    ".png": "image/png", ".jpg": "image/jpeg", ".webp": "image/webp",
    ".ico": "image/x-icon", ".woff2": "font/woff2",
}


def revision():
    """css/js 的最近修改时间；页面里带着构建时的版本号，两个不一致就说明有新版。

    口径必须和 build-pages.py 的 asset_version() 完全一致（css/**/*.css、
    js/**/*.js、js/**/*.mjs 三者取最大值，精确到秒），否则一打开就会误报“已更新”。
    macOS 的 rsync 2.6.9 会把纳秒抹平，所以两边都只认秒。

    正式站上本服务只提供 /api，站点文件不在这里，所以用 ANNOTATE_WEB_ROOT
    指向真正被托管的目录；目录不存在或里面没有资产时返回 None，
    前端会跳过这项检查，不会误报。
    """
    base = WEB_ROOT if WEB_ROOT.is_dir() else ROOT
    stamp = 0
    for pat in ("css/**/*.css", "js/**/*.js", "js/**/*.mjs"):
        for f in base.glob(pat):
            try:
                stamp = max(stamp, int(f.stat().st_mtime))
            except OSError:
                pass
    return ("%x" % stamp) if stamp else None


class WorkbenchServer(ThreadingHTTPServer):
    """listen backlog 默认才 5 —— 压测里 100 并发掉连接主要就是它。"""
    daemon_threads = True
    request_queue_size = 256
    allow_reuse_address = True


class Handler(SimpleHTTPRequestHandler):
    server_version = "AnnotatorLocal/1.0"
    # 默认是 HTTP/1.0：每个 API 请求都新建 TCP，nginx 那边的 proxy_http_version 1.1
    # 等于白配，压测里 100 并发就开始掉连接。开 1.1 才能复用连接。
    protocol_version = "HTTP/1.1"

    def __init__(self, *a, **kw):
        super().__init__(*a, directory=str(ROOT), **kw)

    def handle_one_request(self):
        # 一个连接会跑多个请求，这个标记必须每次重置（否则第二个响应会丢 Cache-Control）
        self._cc_set = False
        return super().handle_one_request()

    # -- 基础设施 --------------------------------------------------
    def _same_origin(self):
        """Origin 的 host 与 Host 一致才回显；无 Origin（curl/同源导航）不回 CORS。

        以前无条件 Access-Control-Allow-Origin: *，等于任何站点都能拿老师 cookie 读接口。
        """
        origin = (self.headers.get("Origin") or "").strip()
        if not origin:
            return None
        try:
            o = urllib.parse.urlsplit(origin)
        except Exception:
            return None
        host = (self.headers.get("Host") or "").strip().lower()
        if not o.scheme or not o.netloc or not host:
            return None
        return origin if o.netloc.lower() == host else None

    def end_headers(self):
        # 本地开发一律不缓存，改完刷新就能看到；
        # 托管环境（有 PORT）给静态资源短缓存。
        # 题库分片（js/realbank.p*.js）另有处理：内容戳在文件名后的 ?v= 里，可以缓存一天。
        if not getattr(self, "_cc_set", False):
            p = urllib.parse.urlparse(self.path).path
            name = p.rsplit("/", 1)[-1]
            if HOSTED and name.startswith("realbank.p") and p.endswith(".js"):
                self.send_header("Cache-Control", "public, max-age=86400")
            elif HOSTED and p.endswith((".js", ".css", ".png", ".jpg", ".svg", ".woff2")):
                self.send_header("Cache-Control", "public, max-age=300")
            else:
                self.send_header("Cache-Control", "no-store, must-revalidate")
        origin = self._same_origin()
        if origin:
            self.send_header("Access-Control-Allow-Origin", origin)
            self.send_header("Vary", "Origin")
            self.send_header("Access-Control-Allow-Methods", "GET,POST,PUT,PATCH,DELETE,OPTIONS")
            self.send_header("Access-Control-Allow-Headers",
                             "Content-Type, Authorization, X-Draft-Token, X-Review-Key")
            self.send_header("Access-Control-Max-Age", "600")
        super().end_headers()

    # 题库分片加起来 32MB，不压一下首次进入题库页要等太久。
    # 只压文本资源，且只压超过 8KB 的；gzip 结果留在内存里，命中就直发。
    GZIP_MIN = 8 * 1024
    GZIP_EXT = (".js", ".css", ".json", ".html", ".svg")
    _gz_cache = {}

    def _serve_gzip(self):
        if not HOSTED:
            return False                                   # 本地打开，没必要折腾
        if "gzip" not in (self.headers.get("Accept-Encoding") or ""):
            return False
        url = urllib.parse.urlparse(self.path)
        path = urllib.parse.unquote(url.path)
        if not path.endswith(self.GZIP_EXT):
            return False
        fs = (ROOT / path.lstrip("/")).resolve()
        try:
            fs.relative_to(ROOT.resolve())
        except ValueError:
            return False
        if not fs.is_file() or fs.stat().st_size < self.GZIP_MIN:
            return False
        key = (str(fs), fs.stat().st_mtime_ns)
        data = self._gz_cache.get(key)
        if data is None:
            import gzip as _gzip
            raw = fs.read_bytes()
            data = _gzip.compress(raw, 6)
            if len(self._gz_cache) > 64:
                self._gz_cache.clear()
            self._gz_cache[key] = data
        ext = fs.suffix.lower()
        ctype = {".js": "application/javascript", ".css": "text/css", ".json": "application/json",
                 ".html": "text/html", ".svg": "image/svg+xml"}.get(ext, "application/octet-stream")
        self.send_response(200)
        self.send_header("Content-Type", ctype + "; charset=utf-8")
        self.send_header("Content-Encoding", "gzip")
        self.send_header("Vary", "Accept-Encoding")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)
        return True

    def log_message(self, fmt, *args):
        path = args[0] if args else ""
        if "/api/" in str(path):
            sys.stdout.write("  · %s %s\n" % (self.command, path))
            sys.stdout.flush()

    def _body(self):
        try:
            n = int(self.headers.get("Content-Length") or 0)
            raw = self.rfile.read(n) if n else b"{}"
            return json.loads(raw.decode("utf-8") or "{}")
        except Exception:
            return {}

    def _json(self, obj, code=200, headers=None):
        data = json.dumps(obj, ensure_ascii=False).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(data)))
        for k, v in (headers or {}).items():
            self.send_header(k, v)
        self.end_headers()
        self.wfile.write(data)
        # 必须有返回值：门禁靠「返回 None 才放行」判断，返回 None 会被当成放行，
        # 结果是 401 已经发出去、后面的删除/改状态照样执行了。
        return True

    def _unauthorized(self, need="login"):
        return self._json({"error": "unauthorized", "need": need}, 401)

    def _review_gate(self):
        """PATCH/DELETE 的门禁：放行返回 None，否则返回要发出去的响应。

        两条合法路径：
        · X-Review-Key == env SIYUE_REVIEW_KEY（运维批量处理，不依赖上游）
        · Authorization 里的 token 经上游 /miniapp/api/me 验证通过
        仅仅「看起来有个 token」不再放行 —— 那是上次被人伪造 Bearer 删光批注的原因。
        """
        if REVIEW_KEY and secrets_equal(self.headers.get("X-Review-Key") or "", REVIEW_KEY):
            return None
        tok = token_of(self)
        if not tok:
            return self._unauthorized()
        state = verify_token(tok)
        if state is True:
            return None
        if state is False:
            return self._unauthorized()
        # 上游暂时不通：既不误放行，也不假装 token 无效
        return self._json({"error": "auth_unavailable", "need": "retry"}, 503)

    def _path(self):
        return urllib.parse.urlparse(self.path)

    def do_OPTIONS(self):
        self.send_response(204)
        self.end_headers()

    # -- GET ------------------------------------------------------
    def do_GET(self):
        p = self._path().path
        if p == "/api/health":
            # 只吐版本与时间：探活不需要认识路径、环境、数据规模
            return self._json({"ok": True, "v": VERSION, "t": int(time.time())})
        if p == "/api/state":
            # 评审流程靠它读批注：保留可读，但脱敏 + noindex + ETag。
            # 编辑页轮询时带 If-None-Match，没新批注就 304，不再每次传一遍全量 JSON。
            q = urllib.parse.parse_qs(self._path().query)
            page = (q.get("page") or [""])[0][:120]
            body, etag = state_payload(page)
            inm = (self.headers.get("If-None-Match") or "").strip()
            if inm and etag in [x.strip() for x in inm.split(",")]:
                self.send_response(304)
                self.send_header("ETag", etag)
                self.send_header("Cache-Control", "no-cache")
                self.send_header("X-Robots-Tag", "noindex, nofollow")
                self._cc_set = True
                self.end_headers()
                return
            self.send_response(200)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.send_header("ETag", etag)
            self.send_header("Cache-Control", "no-cache")
            self.send_header("X-Robots-Tag", "noindex, nofollow")
            self._cc_set = True
            self.end_headers()
            self.wfile.write(body)
            return
        if p == "/api/revision":
            return self._json({"v": revision()})
        if p == "/api/export":
            with LOCK:
                render_markdown()
                data = MD_FILE.read_bytes()
            self.send_response(200)
            self.send_header("Content-Type", "text/markdown; charset=utf-8")
            self.send_header("Content-Length", str(len(data)))
            self.send_header("X-Robots-Tag", "noindex, nofollow")
            self.end_headers()
            self.wfile.write(data)
            return
        if p == "/api/exports":
            tok = token_of(self)
            if not tok:
                return self._unauthorized()
            me = owner_of(tok)
            with LOCK:
                items = [i for i in _read(EXPORTS_FILE, [])
                         if isinstance(i, dict) and i.get("owner") == me]
            return self._json({"ok": True, "items": items})
        if p == "/api/drafts":
            tok = token_of(self)
            if not tok:
                return self._unauthorized()
            me = owner_of(tok)
            with LOCK:
                return self._json({"ok": True, "items": list_drafts(me)})
        if p.startswith("/api/draft/"):
            tok = token_of(self)
            if not tok:
                return self._unauthorized()
            me = owner_of(tok)
            did = urllib.parse.unquote(p[len("/api/draft/"):])
            if not DRAFT_ID_RE.match(did):
                return self._json({"error": "bad id"}, 400)
            with LOCK:
                d = read_draft_with_legacy(did, me)
            return self._json(dict(d, ok=True))
        if p.startswith("/api/"):
            return self._json({"error": "not found"}, 404)
        # 线上托管时这些文件就在站点根目录里，但没人该直接下载到：
        # 本服务源码、原始批注 JSON、可读汇总 md。页面用不到它们，一律不提供。
        if p.startswith("/.") or p.endswith(".py") or p.endswith(".md"):
            return self._json({"error": "not found"}, 404)
        if p in ("/", ""):
            self.path = "/index.html"
        if self._serve_gzip():
            return
        return super().do_GET()

    # -- POST -----------------------------------------------------
    def do_POST(self):
        p = self._path().path
        body = self._body()

        if p == "/api/annotations":
            item = {
                "id": "a%d%s" % (int(time.time() * 1000) % 10_000_000, os.urandom(2).hex()),
                "page": body.get("page") or "index.html",
                "selector": body.get("selector") or "",
                "snippet": (body.get("snippet") or "")[:160],
                "tag": body.get("tag") or "other",
                "comment": (body.get("comment") or "").strip(),
                "x": body.get("x"), "y": body.get("y"),
                "at": time.strftime("%Y-%m-%d %H:%M:%S"),
                "status": "open",
            }
            if not item["comment"]:
                return self._json({"error": "comment required"}, 400)
            with LOCK:
                items = _read(ANN_FILE, [])
                items.append(item)
                save_annotations(items)
            return self._json({"ok": True, "item": item})

        if p == "/api/overrides":
            page = body.get("page") or "index.html"
            sel = body.get("selector") or ""
            text = body.get("text")
            if not sel:
                return self._json({"error": "selector required"}, 400)
            with LOCK:
                items = _read(OVR_FILE, [])
                items = [o for o in items if not (o.get("page") == page and o.get("selector") == sel)]
                if text is not None and str(text).strip() != "":
                    items.append({
                        "page": page, "selector": sel, "text": str(text),
                        "original": body.get("original") or "",
                        "at": time.strftime("%Y-%m-%d %H:%M:%S"),
                    })
                save_overrides(items)
            return self._json({"ok": True, "count": len(items)})

        if p == "/api/exports":
            # 导出留痕：PDF / Word / Markdown 每次下载都记一条，含隐形水印 payload，
            # 便于以后拿到外泄文档时反查是哪一次、哪份讲义导出的。
            # 记录带 owner，只有本人查得到（水印接收人本身就是敏感信息）。
            tok = token_of(self)
            if not tok:
                return self._unauthorized()
            item = {
                "id": "e%d%s" % (int(time.time() * 1000) % 10_000_000, os.urandom(2).hex()),
                "owner": owner_of(tok),
                "handoutId": str(body.get("handoutId") or "")[:80],
                "title": str(body.get("title") or "")[:160],
                "kind": str(body.get("kind") or "")[:16],
                "payload": str(body.get("payload") or "")[:200],
                "questions": body.get("questions"),
                "modules": body.get("modules"),
                "paper": str(body.get("paper") or "")[:16],
                "at": time.strftime("%Y-%m-%d %H:%M:%S"),
            }
            with LOCK:
                items = _read(EXPORTS_FILE, [])
                items.insert(0, item)
                items = items[:500]  # 只留最近 500 条，别无限涨
                _write(EXPORTS_FILE, items)
            return self._json({"ok": True, "item": item})

        if p == "/api/reset":
            # 正式站把整库清空的口子关掉：页面上的「清空本页」是逐条删，
            # 用不到这个接口；公开地址上留着它等于谁都能一键抹掉大家的意见。
            if os.environ.get("ANNOTATE_LOCK_RESET"):
                return self._json({"error": "disabled"}, 403)
            # 破坏性写入，同样只认真实登录态 / 评审口令（前端没在用这个接口）
            blocked = self._review_gate()
            if blocked:
                return blocked
            scope = body.get("scope") or "all"
            with LOCK:
                if scope in ("annotations", "all"):
                    save_annotations([])
                if scope in ("overrides", "all"):
                    save_overrides([])
            return self._json({"ok": True})

        return self._json({"error": "not found"}, 404)

    # -- PATCH ----------------------------------------------------
    def do_PATCH(self):
        p = self._path().path
        if p.startswith("/api/annotations/"):
            blocked = self._review_gate()
            if blocked:
                return blocked
            aid = p.rsplit("/", 1)[-1]
            body = self._body()
            with LOCK:
                items = _read(ANN_FILE, [])
                hit = None
                for it in items:
                    if it.get("id") == aid:
                        if "status" in body:
                            it["status"] = body["status"]
                        if "comment" in body:
                            it["comment"] = (body["comment"] or "").strip()
                        if "tag" in body:
                            it["tag"] = body["tag"]
                        hit = it
                if hit is None:
                    return self._json({"error": "not found"}, 404)
                save_annotations(items)
            return self._json({"ok": True, "item": hit})
        return self._json({"error": "not found"}, 404)

    # -- PUT ------------------------------------------------------
    def do_PUT(self):
        p = self._path().path
        if p.startswith("/api/draft/"):
            tok = token_of(self)
            if not tok:
                return self._unauthorized()
            me = owner_of(tok)
            did = urllib.parse.unquote(p[len("/api/draft/"):])
            if not DRAFT_ID_RE.match(did):
                return self._json({"error": "bad id"}, 400)
            if _draft_file(did, me) is None:
                return self._json({"error": "bad id"}, 400)
            try:
                n = int(self.headers.get("Content-Length") or 0)
            except Exception:
                n = 0
            if n > 8 * 1024 * 1024:
                return self._json({"error": "payload too large"}, 413)
            body = self._body()
            payload = body.get("payload")
            if payload is None:
                return self._json({"error": "payload required"}, 400)
            try:
                base = int(body.get("rev") or 0)
            except Exception:
                base = 0
            with LOCK:
                cur = read_draft(did, me)
                if cur["rev"] != base:
                    # 另一台设备先写了一版：把线上这版一起带回去，让页面自己决定用谁的
                    return self._json({"ok": False, "conflict": True, "id": did,
                                       "rev": cur["rev"], "updatedAt": cur["updatedAt"],
                                       "payload": cur["payload"]}, 409)
                saved = write_draft(did, me, payload, cur["rev"] + 1)
            if saved is None:
                return self._json({"error": "bad id"}, 400)
            return self._json(dict(saved, ok=True))

        return self._json({"error": "not found"}, 404)

    # -- DELETE ---------------------------------------------------
    def do_DELETE(self):
        u = self._path()
        p = u.path
        if p.startswith("/api/annotations/"):
            blocked = self._review_gate()
            if blocked:
                return blocked
            aid = p.rsplit("/", 1)[-1]
            with LOCK:
                items = [i for i in _read(ANN_FILE, []) if i.get("id") != aid]
                save_annotations(items)
            return self._json({"ok": True, "count": len(items)})
        if p == "/api/overrides":
            # 改字是评审人员的操作，同样收口，避免匿名改别人页面文案
            blocked = self._review_gate()
            if blocked:
                return blocked
            q = urllib.parse.parse_qs(u.query)
            page = (q.get("page") or [""])[0]
            sel = (q.get("selector") or [""])[0]
            with LOCK:
                items = [o for o in _read(OVR_FILE, [])
                         if not (o.get("page") == page and o.get("selector") == sel)]
                save_overrides(items)
            return self._json({"ok": True, "count": len(items)})
        return self._json({"error": "not found"}, 404)


def main():
    # 托管环境会注入 PORT；本地手起没有这个变量，就继续用 8766 只绑本机。
    # 有 PORT 说明是被反代访问的，必须绑 0.0.0.0，否则容器外连不进来。
    env_port = (os.environ.get("PORT") or "").strip()
    port = int(env_port) if env_port.isdigit() else 8766
    host = os.environ.get("BIND_HOST") or ("0.0.0.0" if env_port else "127.0.0.1")
    auto_open = False
    for arg in sys.argv[1:]:
        if arg == "--open":
            auto_open = True
        elif arg == "--host" and sys.argv.index(arg) + 1 < len(sys.argv):
            host = sys.argv[sys.argv.index(arg) + 1]
        elif arg.isdigit():
            port = int(arg)

    _ensure()
    render_markdown()

    # 静态文件是按进程工作目录找的。若从别处启动（cwd 不对），
    # 会出现「接口能用、网页全 404」的半死状态，所以强制切到脚本目录。
    try:
        os.chdir(ROOT)
    except Exception:
        pass

    srv = WorkbenchServer((host, port), Handler)
    url = "http://%s:%d/" % ("127.0.0.1" if host == "0.0.0.0" else host, port)
    print("")
    print("  页面批注器已启动")
    print("  ────────────────────────────────────────")
    print("  地址     %s" % url)
    print("  目录     %s" % ROOT)
    print("  数据     %s" % DATA)
    print("  草稿     %s（按登录 token 派生的 owner 分命名空间）" % DRAFT_DIR)
    print("  探活     %sapi/health" % url)
    print("  快捷键   Alt+A 批注  Alt+E 改字  Alt+L 列表  Esc 退出")
    print("  停止     Ctrl+C")
    print("")
    print("  提示：一定要用这个地址打开页面，直接双击 html 文件")
    print("        保存不了，只能存到浏览器本地（工具会提示离线）。")
    print("")
    if auto_open:
        webbrowser.open(url)
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        print("\n  已停止。")
        srv.server_close()


if __name__ == "__main__":
    main()
