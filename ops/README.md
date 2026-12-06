# 思跃教研工作台 · 运维（备份 / 恢复）

服务：`annotate-server.py`，线上容器 8799 端口，nginx 把
`/miniapp/workbench-next/api/` 反代到它。数据全在 `/opt/siyue-annotate/` 下：

| 路径 | 内容 |
| --- | --- |
| `.drafts/<owner>__<id>.json` | 工作区草稿，按登录 token 派生的 owner 分命名空间 |
| `.drafts/<id>.json` | **老数据**：所有人共用的那一份，只读兼容，建议迁完就挪走 |
| `.annotations/annotations.json` | 批注 |
| `.annotations/overrides.json` | 改字 |
| `.annotations/exports.json` | 导出留痕（含水印 payload 与 `owner`） |
| `backups/` | 每日 tar.gz（默认保留 14 份） |

## 安装（在服务器上，root）

```bash
install -d -m755 /opt/siyue-annotate/backups
install -m755 /opt/siyue-annotate/ops/backup.sh       /opt/siyue-annotate/ops/backup.sh
install -m644 /opt/siyue-annotate/ops/siyue-backup.service /etc/systemd/system/siyue-backup.service
install -m644 /opt/siyue-annotate/ops/siyue-backup.timer   /etc/systemd/system/siyue-backup.timer
systemctl daemon-reload
systemctl enable --now siyue-backup.timer
```

验收：

```bash
systemctl list-timers siyue-backup.timer --no-pager   # 下一次触发时间
systemctl start siyue-backup.service                  # 立刻跑一次
journalctl -u siyue-backup.service -n 20 --no-pager   # 应有一行 "backup ok: ..."
ls -lh /opt/siyue-annotate/backups/ | tail -3
```

手动跑：`/opt/siyue-annotate/ops/backup.sh`（退出码非 0 表示没找到数据或打包失败）。

## 恢复

```bash
# 1. 停写，避免恢复中被覆盖
systemctl stop annotate-server        # 或你们的进程管理名

# 2. 原地展开（包里路径相对 /，会覆盖同名文件）
cd / && tar -xzf /opt/siyue-annotate/backups/siyue-annotate-20261205T032000Z.tar.gz \
  opt/siyue-annotate/.annotations opt/siyue-annotate/.drafts

# 3. 校验条数与最新时间
python3 - <<'PY'
import json, pathlib
d = pathlib.Path('/opt/siyue-annotate')
a = json.loads((d/'.annotations/annotations.json').read_text())
e = json.loads((d/'.annotations/exports.json').read_text())
drafts = sorted((d/'.drafts').glob('*.json'))
print('annotations=%d exports=%d drafts=%d' % (len(a), len(e), len(drafts)))
PY

# 4. 起服务
systemctl start annotate-server
curl -s https://www.siyuejn.com/miniapp/workbench-next/api/health   # {"ok":true,...}
```

只回滚某一份草稿：从包里单独取

```bash
tar -xzOf siyue-annotate-20261205T032000Z.tar.gz \
  opt/siyue-annotate/.drafts/u1a2b3c4d5e6f__workspace.json > /tmp/w.json
```

> 注意：恢复会覆盖备份之后的新改动，先备份现网再回滚，别把 14 份历史也一起抹掉。

## `SIYUE_DATA_DIR` 的作用

草稿目录的开关，默认 `/opt/siyue-annotate/.drafts`：

```bash
# 起服务时指向别的盘（例如挂载的块设备），不碰默认路径
SIYUE_DATA_DIR=/data/siyue/drafts PORT=8799 python3 /opt/siyue-annotate/annotate-server.py
```

- 用于把「老师草稿」放到独立分区/独立快照上，扩容或做快照策略时不用改代码。
- 测试隔离：`SIYUE_DATA_DIR=/tmp/siyue-draft-test PORT=8811` 起一个假实例，不污染现网数据。
- 备份脚本读同一个变量：`SIYUE_DATA_DIR=/data/siyue/drafts ./backup.sh` 才会打包新位置。
- 改完记得同步改 systemd 里服务的 `Environment=`，否则重启后又会落回默认目录。
- 相关变量：`SIYUE_ANN_DIR`（批注/导出目录，默认 `.annotations`）、`SIYUE_REVIEW_KEY`
  （评审口令，配合请求头 `X-Review-Key` 修改/删除批注；不配则只认登录 token）、
  `SIYUE_NO_LEGACY=1`（彻底关闭老共用草稿的只读兼容）。

## 排查

```bash
curl -s .../api/health                     # 探活，不含任何路径信息
curl -sI .../api/state | grep -i robots    # 应为 noindex, nofollow
curl -s  .../api/draft/workspace           # 无 token：401 {"error":"unauthorized"}
```
