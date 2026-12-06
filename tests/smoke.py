#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""9 个页面的冒烟检查（Playwright · WebKit · 桌面 1440×900）。

为什么是 WebKit：老师端一半以上是 iPad / Mac Safari，WebKit 内核能提前暴露
  只有 Safari 才犯的毛病（dialog 焦点、:focus-visible、flex 溢出）。

每页四条断言：
  1. 无 pageerror —— 过滤 /api/ 的 401/404 网络噪音（本地没有后端，属预期）
  2. 不横向溢出 —— documentElement / body 的 scrollWidth <= clientWidth + 1
  3. 有且仅有 1 个 <h1>（语义层在运行时补，所以等 A11y 接管后再数）
  4. #content 文本长度 > 200（页面真的渲染出了内容，不是空壳）

输出：每页一行 PASS/FAIL + 失败原因；任一失败退出码 1。

用法：
    python3 tests/smoke.py                 # 需要先起 http://127.0.0.1:8899
    bash scripts/verify-local.sh           # 起服务 + 跑本脚本 + 收尾
"""
import os
import re
import sys

from playwright.sync_api import sync_playwright

# 默认就是 verify-local.sh 起的那个服务；换端口时用 SIYUE_BASE 覆盖
BASE = os.environ.get("SIYUE_BASE") or "http://127.0.0.1:8899/"
if not BASE.endswith("/"):
    BASE += "/"
PAGES = [
    "index.html",
    "builder.html",
    "editor.html",
    "templates.html",
    "upload.html",
    "library.html",
    "tagger.html",
    "model.html",
    "security.html",
]

# 本地无后端的预期噪音：接口 401/404、草稿同步失败、批注服务不可达
NOISE = re.compile(
    r"(/api/|Failed to fetch|NetworkError|Load failed|AbortError|net::ERR|"
    r"The Internet connection appears to be offline|Load resource)",
    re.I,
)

MIN_TEXT = 200


def check(page, name):
    """返回 (ok, 详情文本, 失败原因列表)。"""
    reasons = []
    errors = []

    page.on("pageerror", lambda e: errors.append(str(e)))

    resp = page.goto(BASE + name, wait_until="load", timeout=30000)
    if resp is None:
        reasons.append("没有拿到响应")
    elif not resp.ok:
        reasons.append("HTTP %s" % resp.status)

    # 语义层是运行时补的（h1/h2、aria-label），等它接管再断言
    try:
        page.wait_for_function(
            "() => document.querySelectorAll('h1').length === 1", timeout=5000
        )
    except Exception:
        pass
    page.wait_for_timeout(250)

    metrics = page.evaluate(
        """() => {
            const d = document.documentElement, b = document.body;
            const c = document.getElementById('content');
            return {
                h1: document.querySelectorAll('h1').length,
                dw: d.scrollWidth - d.clientWidth,
                bw: b ? b.scrollWidth - b.clientWidth : 0,
                textLen: c ? (c.innerText || '').trim().length : 0,
            };
        }"""
    )

    real_errors = [e for e in errors if not NOISE.search(e)]
    if real_errors:
        reasons.append("pageerror: " + " | ".join(real_errors[:3]))

    overflow = max(metrics["dw"], metrics["bw"])
    if overflow > 1:
        reasons.append("横向溢出 %dpx" % overflow)

    if metrics["h1"] != 1:
        reasons.append("h1 数量为 %d" % metrics["h1"])

    if metrics["textLen"] <= MIN_TEXT:
        reasons.append("#content 文本仅 %d 字" % metrics["textLen"])

    detail = "h1=%d text=%d overflow=%d" % (
        metrics["h1"],
        metrics["textLen"],
        overflow,
    )
    return (not reasons, detail, reasons)


def main():
    failures = 0
    with sync_playwright() as p:
        browser = p.webkit.launch(headless=True)
        ctx = browser.new_context(viewport={"width": 1440, "height": 900})
        for name in PAGES:
            page = ctx.new_page()
            try:
                ok, detail, reasons = check(page, name)
            except Exception as e:  # 连不上服务、页面崩溃等
                ok, detail, reasons = False, "-", ["异常: %s" % e]
            finally:
                page.close()

            if ok:
                print("PASS  %-16s %s" % (name, detail))
            else:
                failures += 1
                print("FAIL  %-16s %s" % (name, detail))
                for r in reasons:
                    print("        · %s" % r)
        browser.close()

    total = len(PAGES)
    print("-" * 64)
    print("%d/%d 页通过" % (total - failures, total))
    return 0 if failures == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
