#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""生成可对外发布的产物 dist/。

两个关键点：
1. dist/ 目录是发布工具识别"这是同一个应用"的依据，固定用它，分享链接才不会变。
2. 线上版带批注套件：annotate.js + annotate-server.py 一起发布，由这个 py 服务同时托管
   静态页面和 /api/*，批注写在服务端 .annotations/ 里，访问者之间共享（教研评审要的
   就是汇总意见）。本地那 35 条内部批注不会被带走——dist 里只预置空档案。

用法：python3 build-pages.py && python3 build-deploy.py
      （发布时 language=python，启动命令 python3 annotate-server.py）
"""
import os
import shutil
import pathlib

BASE = pathlib.Path(__file__).resolve().parent
DIST = BASE / "dist"

# 只带走运行页面真正需要的目录
COPY_DIRS = ["css", "js", "assets"]   # assets/splitq：讲义真题的原题裁图
# 根目录下的散装静态文件（PWA 清单之类），页面 head 引用了就必须带走
EXTRA_FILES = ["manifest.webmanifest"]
# 单文件服务：与页面同目录，负责静态托管 + /api/*
SERVER_FILE = "annotate-server.py"

ANALYTICS = (
    '<script async src="https://cdn.jsdelivr.net/npm/'
    '@tencent-ai/workbuddy-analytics@latest/lib/analytics.global.js"></script>'
)

# 本地版里有几句是写给我们自己看的工作备注，对外页面上不该出现，发布时替换成中性说法。
# 键里带文件相对路径，只替换对应文件，避免误伤。
TEXT_SWAPS = {
    # 文件头注释里的内部说明：源码可被查看，对外版换成中性说法
    "js/data.js": [
        ('   说明：线上业务接口（/miniapp/api/*）需登录，此处为按线上契约构造的本地测试数据，',
         '   说明：本文件是按契约构造的本地测试数据，'),
        ('   非线上真实业务数据。接入时替换为接口返回即可。',
         '   接入真实数据时替换为接口返回即可。'),
        ('   字段与线上工作台（siyuejn.com/miniapp/workbench）对齐：',
         '   字段与工作台契约对齐：'),
        ('   - 维度定义取自线上 library-workspace.mjs 的 dimensions 导出',
         '   - 维度定义取自 dimensions 导出'),
        ('  /* 线上维度定义（与 library-workspace.mjs 的 dimensions 一致） */',
         '  /* 维度定义（与工作台契约一致） */'),
        ("dataSource:'按线上工作台字段契约（dimensions / knowledgePoints / 状态机）构造的本地测试数据；线上业务接口需登录，非真实业务数据。'",
         "dataSource:'按工作台字段契约（dimensions / knowledgePoints / 状态机）构造的本地测试数据，非真实业务数据。'"),
    ],
    "js/kg-data.js": [
        ('   线上接口（GET /miniapp/api/knowledge-graph）需要登录态，接入时替换本文件即可。',
         '   接入真实数据源时替换本文件即可。'),
        ('   原先这里是手写的 59 个知识点，和教材目录对不上。现在改成从 Curriculum 直接派生：',
         '   节点与边由课程树直接派生：'),
    ],
    "js/modules/templates.js": [(
        "Utils.toast('线上直接下载：'+(n.dataset.dl==='pdf'?STD.pdf:STD.word));",
        "Utils.toast('标准模板下载：'+(n.dataset.dl==='pdf'?STD.pdf:STD.word));",
    )],
}


def apply_swaps():
    for rel, pairs in TEXT_SWAPS.items():
        f = DIST / rel
        if not f.exists():
            print("skip swap (missing)", rel)
            continue
        s = f.read_text(encoding="utf-8")
        for old, new in pairs:
            if old not in s:
                print("swap MISS", rel, old[:24])
                continue
            s = s.replace(old, new)
        # 改写完把 mtime 还原：页面上的 ?v= 是按源码 mtime 算的，
        # 这里留下新的 mtime 会让线上「有新版本」的版本号对不上、一直误报。
        st = f.stat()
        f.write_text(s, encoding="utf-8")
        os.utime(f, ns=(st.st_atime_ns, st.st_mtime_ns))
        print("swap ok", rel)


def clean_html(s: str) -> str:
    # 批注脚本本身要留着，只把那句写给开发者看的注释换成访问者能懂的说明
    s = s.replace(
        "<!-- 批注工具：Alt+A 批注 / Alt+E 改字 / Alt+L 列表。由 annotate-server.py 保存到 .annotations/ -->",
        "<!-- 页面批注：Alt+A 批注 / Alt+E 改字 / Alt+L 列表（意见保存在服务端，所有人可见） -->",
    )
    # 注入口径统一的访问统计（放在 </head> 前）
    if "workbuddy-analytics" not in s:
        s = s.replace("</head>", ANALYTICS + "\n</head>", 1)
    return s


def drop_annotations():
    """dist 里不放 .annotations/。

    线上批注就写在这个目录里，如果每次发布都带一份空档案上去，重新部署就会把
    老师们积累的意见覆盖掉。缺了它服务启动时自己会建，所以干脆不带。
    """
    d = DIST / ".annotations"
    if d.exists():
        shutil.rmtree(d)
    print("keep .annotations/ off the package（线上已有批注不会被覆盖）")


def main():
    if DIST.exists():
        shutil.rmtree(DIST)
    DIST.mkdir()

    for d in COPY_DIRS:
        src = BASE / d
        if not src.exists():
            continue
        shutil.copytree(src, DIST / d)

    for name in EXTRA_FILES:
        src = BASE / name
        if src.exists():
            shutil.copy2(src, DIST / name)
            print("extra", name)

    shutil.copy2(BASE / SERVER_FILE, DIST / SERVER_FILE)
    print("server", SERVER_FILE)

    pages = 0
    for f in sorted(BASE.glob("*.html")):
        out = DIST / f.name
        out.write_text(clean_html(f.read_text(encoding="utf-8")), encoding="utf-8")
        pages += 1
        print("page", f.name, out.stat().st_size, "bytes")

    apply_swaps()
    drop_annotations()

    # 收尾核对：文档/脚本之外的杂物一个都不能留，内部批注也不能混进来
    leftovers = [p.name for p in DIST.rglob("*") if p.is_file()
                 and p.name.endswith((".md", ".command"))
                 and p.name != SERVER_FILE]
    print("pages:", pages, "leftovers:", leftovers)
    total = sum(p.stat().st_size for p in DIST.rglob("*") if p.is_file())
    print("dist size: %.1f KB" % (total / 1024))


if __name__ == "__main__":
    main()
