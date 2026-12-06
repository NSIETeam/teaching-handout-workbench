# 工程说明（本地起、构建、验证、发版）

教研工作台是**纯静态前端**：没有打包器、没有 node_modules、没有后端依赖。
`index.html` 是唯一页面模板，`build-pages.py` 把它展开成 9 个页面，另外两个脚本产出两套发布目录。

```
教研系统原型/
├── index.html            # 唯一模板（改页面结构只改这里）
├── build-pages.py        # index.html → index/builder/editor/templates/upload/library/tagger/model/security.html
├── build-deploy.py       # → dist/           （自用部署包）
├── build-siyue.py        # → dist-siyue/     （思跃线上包，线上路径 /miniapp/workbench-next/）
├── js/
│   ├── app.js            # 路由 + 启动（boot）+ 顶栏账号
│   ├── a11y.js           # 语义/可访问性运行时修正层（h1/h2、焦点陷阱、aria-label）
│   ├── utils.js          # toast / modal / 格式化
│   ├── real.js           # 线上接口（token: siyue_web_token）
│   ├── sync.js           # 草稿同步（DraftSync，服务端 /api/draft/workspace）
│   └── modules/*.js      # 9 个页面各一个模块
├── css/{app,a11y,print}.css
├── tests/smoke.py        # Playwright WebKit 9 页冒烟
└── scripts/verify-local.sh
```

## 1. 本地起

```bash
cd 教研系统原型            # 必须在这个目录起，否则 css/ js/ 相对路径全 404
python3 -m http.server 8899 --bind 127.0.0.1
# 打开 http://127.0.0.1:8899/index.html
```

等价写法：`npm run serve`（不需要 `npm install`，`package.json` 无依赖）。

- 直接双击 html（`file://`）也能看，但 `fetch('/api/...')` 全部失败：只能看界面，不能用线上讲义库/草稿同步。
- 本地没有后端，控制台里 `GET /api/draft/workspace` 之类的 404 属预期，冒烟脚本已把它当噪音过滤。

## 2. 构建

```bash
npm run build
# = python3 build-pages.py && python3 build-deploy.py && python3 build-siyue.py
```

顺序不能换：`build-pages.py` 先产出 9 个 html，后两个脚本才拷贝。

**改完 `index.html` 必须重跑 `build-pages.py`**，否则另外 8 个页面拿不到新的 `<head>`（脚本/样式标签不会同步）。

- `?v=` 版本号由 build 按 `js/**` `css/**` 的最新 mtime 自动生成，手写的标签不用带 `?v=`。
- `build-pages.py` 每次会先 normalize（清掉上一次的 `?v=`、`__PAGE__`、nav href），所以模板保持干净即可。
- 页面里有 `js/parse-file.js`、`assets/favicon.svg`、`manifest.webmanifest`：前者由解析同事维护，缺失时页面照常工作（脚本 404 不阻断）。

## 3. 验证

```bash
npm run verify          # = bash scripts/verify-local.sh
```

脚本做三件事：8899 端口有人在用就复用、否则起一个临时服务 → 跑 `python3 tests/smoke.py` → 退出码透传，末尾把自己起的服务 kill 掉。

`tests/smoke.py` 每个页面断言 4 条（WebKit / 1440×900）：

| 断言 | 口径 |
| --- | --- |
| 无 pageerror | 过滤 `/api/` 401/404 等本地无后端的网络噪音 |
| 不横向溢出 | `scrollWidth <= clientWidth + 1`（documentElement 与 body 取大） |
| 语义标题 | `document.querySelectorAll('h1').length === 1` |
| 内容非空 | `#content` 文本长度 > 200 |

输出逐页 `PASS/FAIL + 原因`，任一失败退出码 1。只想单页排错时：

```bash
python3 -m http.server 8899 &      # 先起服务
python3 tests/smoke.py             # 会打印每页的 h1 数 / 文本长度 / 溢出像素
```

## 4. 发布前必做三件事

1. **`npm run build`**：9 个页面 + 两套 dist 全部重新生成（只改了 js/css 也要跑，`?v=` 才会变）。
2. **`npm run verify` 全绿**：9 页 4 条断言全过；有 FAIL 就不要发。
3. **人眼过一遍 6 件事**：1440 桌面 + 375 手机各开一次 `index.html`、`editor.html`、`library.html`。
   - 顶栏账号能登录/退出，登录后草稿条（侧栏底部）变成「已同步」
   - 讲义库 `本机 / 线上 / 全部` 三个来源切换正常，线上需要登录态
   - 讲义编辑器里打开单题面板，Tab 循环、Esc 关闭、焦点回到原按钮
   - 浏览器打印预览（⌘P）没有侧栏/顶栏，表格不横切
   - 控制台无红色报错（`/api/` 的 401/404 除外）

发布方式：把 `dist/` 或 `dist-siyue/` 内容同步到服务器对应目录，线上入口 `https://www.siyuejn.com/miniapp/workbench-next/`。
本仓库不存放发布产物（见 `.gitignore`：`dist/`、`dist-siyue/`、`js/realbank*.js`、`assets/splitq/`）。
