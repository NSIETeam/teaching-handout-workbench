#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""把 index.html 展开成 10 个独立页面文档。

为什么这么做：内置批注只能针对"当前这一个 HTML 文档"，而单页应用是靠 JS 换 #content
内容的，一换页面原来的 DOM 就没了，批注自然挂不住、也切不过去。所以把每个模块输出成
独立文档（builder.html / editor.html …），侧栏用真实 <a href> 链接跳转，每页都是完整
文档，批注可以逐页标注、也可以直接按 URL 打开某一页。

index.html 仍保留为工作台首页（与 dashboard.html 内容一致），改完 index.html 后重跑本脚本即可。
"""
import re
import pathlib

BASE = pathlib.Path(__file__).resolve().parent
SRC = BASE / "index.html"

ROUTES = [
    ("handouts", "讲义库"),
    ("builder", "自动组讲义"),
    ("editor", "讲义编辑"),
    ("templates", "教研室模板"),
    ("upload", "题目批量上传"),
    ("library", "知识图谱与题库"),
    ("tagger", "AI 打标"),
    ("model", "模型配置"),
    ("security", "水印与分发"),
]


# 首页就是讲义库（工作台已下线，进来默认看讲义库）
HREF = {"handouts": "index.html"}


def normalize(s: str) -> str:
    """去掉上一次构建留下的痕迹，回到干净的模板状态。"""
    s = re.sub(r"<script>window\.__PAGE__='[a-z]+';window\.App\.boot\(\);</script>",
               "<script>window.App.boot();</script>", s)
    s = re.sub(r'(<a class="nav-item" data-route="[a-z]+")[^>]*>', r'\1>', s)
    # 去掉上一版给 css/js 加的 ?v=，避免越叠越长
    s = re.sub(r'((?:href|src)="(?:css|js)/[^"?]+)\?v=[^"]*"', r'\1"', s)
    return s


def asset_version() -> str:
    """按 css/js 的最近修改时间算一个版本号，浏览器就不会拿到旧缓存。

    口径只到「秒」：macOS 自带的 rsync 2.6.9 传文件会把纳秒抹平，
    用纳秒算的话线上算出来的值和页面里写死的 ?v= 对不上，批注器会一直提示“有新版本”。
    """
    files = sorted(list((BASE / "js").rglob("*.js")) + list((BASE / "js").rglob("*.mjs")) + list((BASE / "css").rglob("*.css")))
    stamp = 0
    for f in files:
        stamp = max(stamp, int(f.stat().st_mtime))
    return "%x" % stamp


def stamp_assets(s: str, ver: str) -> str:
    return re.sub(r'((?:href|src)="(?:css|js)/[^"?]+)(?:\?v=[^"]*)?(")',
                  lambda m: "%s?v=%s%s" % (m.group(1), ver, m.group(2)), s)


# 上一轮的旧地址：工作台下线、知识图谱并进题库。留一个跳转，别让旧链接变成 404。
LEGACY = {
    "handouts.html": "index.html",
    "dashboard.html": "index.html",
    "kgraph.html": "library.html",
}

LEGACY_TPL = """<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="UTF-8">
<meta http-equiv="refresh" content="0;url=%s">
<title>已移到新位置</title>
<style>body{font-family:-apple-system,"PingFang SC",sans-serif;padding:80px 24px;color:#5c6270;text-align:center}
a{color:#2f6bd8}</style>
</head>
<body>这一页已经并到 <a href="%s">%s</a>，正在跳转…</body>
</html>
"""


def write_legacy():
    for name, target in LEGACY.items():
        (BASE / name).write_text(LEGACY_TPL % (target, target, target), encoding="utf-8")
        print("legacy", name, "->", target)


def build(tpl: str, route: str, name: str) -> str:
    s = tpl
    s = re.sub(r'<a class="nav-item" data-route="([a-z]+)"',
               lambda m: '<a class="nav-item" data-route="%s" href="%s"' % (m.group(1), HREF.get(m.group(1), m.group(1) + ".html")),
               s)
    s = s.replace("<script>window.App.boot();</script>",
                  "<script>window.__PAGE__='%s';window.App.boot();</script>" % route)
    s = re.sub(r"<title>[^<]*</title>", "<title>%s · 教研工作台</title>" % name, s)
    return s


def main():
    tpl = normalize(SRC.read_text(encoding="utf-8"))
    ver = asset_version()
    for route, name in ROUTES:
        html = stamp_assets(build(tpl, route, name), ver)
        out = SRC if route == "handouts" else BASE / ("%s.html" % route)
        out.write_text(html, encoding="utf-8")
        print("wrote", out.name, len(html), "bytes")
    print("asset version:", ver)
    write_legacy()


if __name__ == "__main__":
    main()
