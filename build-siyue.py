#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""生成部署到 siyuejn 正式服务器的版本（dist-siyue/）。

与 dist/（WorkBuddy 分享链接用）的区别：
  - 不带访问统计（那是 workbuddy.host 的统计脚本，正式站不引外部 CDN）
  - 不带 annotate-server.py（正式站的 /api 由 systemd 起的
    siyue-annotate.service 提供，nginx 只做反代；py 源码不进站点目录）
  - 批注套件 js/annotate.js 保留：本轮到正式站上评审用，
    接口地址由脚本按自己的 <script src> 自动推断为 <站点路径>/api

用法：python3 build-pages.py && python3 build-deploy.py && python3 build-siyue.py
关掉批注套件重新出包：SIYUE_ANNOTATE=0 python3 build-siyue.py
"""
import os
import pathlib
import re
import shutil

BASE = pathlib.Path(__file__).resolve().parent
DIST = BASE / "dist"
OUT = BASE / "dist-siyue"

KEEP_ANNOTATE = os.environ.get("SIYUE_ANNOTATE", "1") != "0"

# 服务端源码不随站点发布（会以静态文件被下载到）
DROP_FILES = ["annotate-server.py"]

# 本地版那句注释是写给我们自己看的（提到 py 文件名），线上换成访问者能懂的说法
ANNOTATE_NOTE_OLD = "<!-- 批注工具：Alt+A 批注 / Alt+E 改字 / Alt+L 列表。由 annotate-server.py 保存到 .annotations/ -->"
ANNOTATE_NOTE_NEW = "<!-- 页面批注：Alt+A 批注 / Alt+E 改字 / Alt+L 列表（意见保存在服务端，所有人可见） -->"


def clean(html: str) -> str:
    if KEEP_ANNOTATE:
        html = html.replace(ANNOTATE_NOTE_OLD, ANNOTATE_NOTE_NEW)
    else:
        html = re.sub(r"<!--[^>]*批注[^>]*-->\s*", "", html)
        html = re.sub(r'<script src="js/annotate\.js[^"]*"></script>\s*', "", html)
    # 访问统计（外部 CDN）
    html = re.sub(r'<script async src="https://cdn\.jsdelivr\.net[^"]*"></script>\s*', "", html)
    return html


def main():
    if not DIST.exists():
        raise SystemExit("先跑 build-deploy.py 生成 dist/")
    if OUT.exists():
        shutil.rmtree(OUT)
    shutil.copytree(DIST, OUT)

    for rel in DROP_FILES:
        f = OUT / rel
        if f.exists():
            f.unlink()
            print("drop", rel)

    if not KEEP_ANNOTATE:
        f = OUT / "js" / "annotate.js"
        if f.exists():
            f.unlink()
            print("drop js/annotate.js")

    pages = 0
    for f in sorted(OUT.glob("*.html")):
        s = f.read_text(encoding="utf-8")
        t = clean(s)
        if t != s:
            f.write_text(t, encoding="utf-8")
            pages += 1

    using = [f.name for f in OUT.glob("*.html") if "js/annotate.js" in f.read_text(encoding="utf-8")]
    print("cleaned pages:", pages)
    print("批注套件:", ("已带（%d 页）" % len(using)) if KEEP_ANNOTATE else "已摘除", using if KEEP_ANNOTATE else "")
    print("files:", sum(1 for _ in OUT.rglob("*") if _.is_file()))


if __name__ == "__main__":
    main()
