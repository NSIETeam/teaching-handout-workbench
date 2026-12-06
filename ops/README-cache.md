# 静态缓存配置 · 放置与生效

> **2026-12-05 已上线**，实际落地方式与下文早期草案不同，以本节为准：
> 只新增 `/etc/nginx/conf.d/siyue-wb-cache-map.conf`（`map` + 两个 `limit_*_zone`），
> 再改 `snippets/siyue-workbench-next.conf` 两处：静态 location 的 `Cache-Control` 换成
> `$siyue_wb_cc`、API location 加三行限流 + `error_page 429 = @siyue_wb_busy`。
> 之所以不按扩展名写 `location ~*`，是因为同一 server 里还挂着 `/crm/`、
> `/java-candidate`、`/miniapp/workbench/`，正则 location 会连带改掉别人的缓存头。
> 实测：`js/*.js?v=<hash>` → `public, max-age=31536000, immutable`；`*.html` →
> `no-store, no-cache, must-revalidate`；180 个并发请求里超出的返回
> `429 {"error":"too_many_requests"}`，冷却后单请求恢复 200。

配套文件：`ops/nginx-cache.conf`（与线上一致）、`ops/nginx-wb-cache-map.conf`（`conf.d` 用）。


## 为什么要有它

工作台的 HTML 引用资源时都带 `?v=<指纹>`（`css/app.css?v=6b12bd89`），
但服务器侧一直没区分「带指纹」和「不带指纹」的请求，结果是：

- HTML 被中间层缓存 → 发版后老师仍加载旧模板，去请求已删除的旧资源；
- css/js 每次都回源、或反过来被缓存太久，发版后样式/引擎不更新；
- 题库分片 `realbank.p*.js` 体积最大，却没有 gzip，首屏白等。

本片段就是修这三件事：HTML `no-store`、`?v=` 资源 1 年 immutable、分片 1 天、图片字体 30 天，并开 gzip。

## 放置位置

`ops/nginx-cache.conf` 里有三段，**不能整段文件直接 include**（`map` 只能出现在 `http{}`）：

| 段 | 内容 | 放哪里 |
| --- | --- | --- |
| 段一 | `map $arg_v $siyue_asset_cc` | `http { ... }` 内，和 `include mime.types;` 同级 |
| 段二 | 各 `location` 缓存规则 | 站点 `server { ... }` 内，放在 `try_files` / `proxy_pass` 之前 |
| 段三 | `gzip` 参数 | `http{}` 或 `server{}`，站点里已有的 gzip 配置改成这一份即可 |

线上现状（按 `ops/README.md`）：站点根在 `/opt/siyue-annotate/`，nginx 把
`/miniapp/workbench-next/api/` 反代到 8799 的 `annotate-server.py`，静态文件由 nginx 直接发。
所以 `server` / `location` 段落要加在托管 `/miniapp/workbench-next/` 的那个 server 块里。

### 早期草案（未采用，保留供参考）

```bash
# 1. 段一 → /etc/nginx/conf.d/siyue-cache-map.conf（conf.d 默认已被 http{} include）
sed -n '/^map /,/^}/p' ops/nginx-cache.conf > /etc/nginx/conf.d/siyue-cache-map.conf

# 2. 段二 + 段三 → 放进站点 server{} 的 include 文件
sed -n '/^# 1) HTML/,$p' ops/nginx-cache.conf > /opt/siyue-annotate/ops/nginx-server-cache.conf
```

然后在站点配置的 `server { ... }` 里、`location /miniapp/workbench-next/ { ... }` 之前加一行：

```nginx
include /opt/siyue-annotate/ops/nginx-server-cache.conf;
```

> 若你们的 `server{}` 里已经有 `location ~* \.(css|js)$` 之类的规则，先删旧的再 include，
> 否则同优先级正则 location 先匹配者生效，新规则可能永远轮不到。

## 检查与 reload（**不要**在没有备份的情况下直接 reload 生产）

```bash
nginx -t                       # 必做：语法 + 变量检查，输出 "syntax is ok / test is successful"
cp -a /etc/nginx /root/nginx-backup-$(date +%F)   # 改之前留一份
systemctl reload nginx         # 平滑 reload，不断连接
```

验证（在任意机器上）：

```bash
BASE=https://www.siyuejn.com/miniapp/workbench-next

# HTML 不允许缓存
curl -sI $BASE/security.html | grep -i cache-control
# → cache-control: no-store, no-cache, must-revalidate

# 带 ?v= 的 css 一年 immutable
curl -sI "$BASE/css/app.css?v=6b12bd89" | grep -i cache-control
# → cache-control: public, max-age=31536000, immutable

# 不带 ?v= 的不许长缓存
curl -sI "$BASE/css/app.css" | grep -i cache-control
# → cache-control: no-cache

# 题库分片一天
curl -sI "$BASE/js/realbank.p12.js" | grep -i cache-control
# → cache-control: public, max-age=86400

# gzip 生效（看 content-encoding 与 content-length 差值）
curl -sI -H 'Accept-Encoding: gzip' $BASE/js/realbank.p1.js | grep -iE 'content-encoding|content-length'
curl -sI -H 'Accept-Encoding: gzip' "$BASE/css/app.css?v=6b12bd89" | grep -i content-encoding
```

`content-encoding: gzip` 出现即生效；若只有 `content-length` 变小而没有该头，
多半是中间还有一层 CDN/网关自己压缩，属正常。

## 回滚

```bash
cp -a /root/nginx-backup-YYYY-MM-DD/. /etc/nginx/   # 恢复备份
nginx -t && systemctl reload nginx
```

## 风险与注意

1. **`?v=` 不变的发布方式会踩坑**：如果发版脚本改了 css/js 内容却没改 `?v=`，
   浏览器会继续用旧文件整整一年。发版必须同时更新 HTML 里的 `?v=`（本仓库的
   `build-*.py` 会按内容哈希重写，本次未改动这些脚本）。
2. `immutable` 只在 https 且现代浏览器生效，老浏览器按 max-age 处理，行为一致。
3. `add_header` 有继承覆盖规则：在 `location` 里写了 `add_header`，`server` 级的
   `add_header` 就不再继承。若站点在 server 级加了 CORS / HSTS，记得在每个 location 里补一遍。
4. 本片段只改静态资源头，**不动 HTML 内容和接口**；`/api/` 的响应不走这些 location。
5. 2026-12-05 已在服务器落地并 reload；回滚点是
   `/etc/nginx/snippets/siyue-workbench-next.conf.bak-<时间戳>`，
   加上删掉 `/etc/nginx/conf.d/siyue-wb-cache-map.conf`。
