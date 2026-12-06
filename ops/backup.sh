#!/usr/bin/env bash
# ============ 思跃教研工作台 · 数据备份 ============
# 打包批注库（.annotations）、工作区草稿（.drafts）与导出留痕（exports.json）
# 到 $APP_DIR/backups/，只留最近 KEEP 份。
#
# 环境变量（systemd 里可用 Environment= 覆盖）
#   SIYUE_APP_DIR     应用根目录，默认 /opt/siyue-annotate
#   SIYUE_DATA_DIR    草稿目录，默认 $SIYUE_APP_DIR/.drafts
#   SIYUE_ANN_DIR     批注/导出目录，默认 $SIYUE_APP_DIR/.annotations
#   SIYUE_BACKUP_DIR  备份落点，默认 $SIYUE_APP_DIR/backups
#   SIYUE_BACKUP_KEEP 保留份数，默认 14
set -euo pipefail

APP_DIR=${SIYUE_APP_DIR:-/opt/siyue-annotate}
DATA_DIR=${SIYUE_DATA_DIR:-$APP_DIR/.drafts}
ANN_DIR=${SIYUE_ANN_DIR:-$APP_DIR/.annotations}
DEST=${SIYUE_BACKUP_DIR:-$APP_DIR/backups}
KEEP=${SIYUE_BACKUP_KEEP:-14}
STAMP=$(date -u +%Y%m%dT%H%M%SZ)
ARCHIVE="$DEST/siyue-annotate-$STAMP.tar.gz"

# 备份里有老师手机号/邮箱类内容，只给属主读
umask 077
mkdir -p "$DEST"

# 收集要打包的数据路径（相对 / 存放，恢复时原位覆盖）。
# PATHS 用计数器判断，兼容 bash 3.2 的 set -u。
PATHS=()
NP=0
add() {
  if [ -e "$1" ]; then
    PATHS+=("${1#/}")
    NP=$((NP + 1))
  fi
  return 0
}
add "$ANN_DIR"                 # 含 annotations.json / overrides.json / exports.json
add "$DATA_DIR"                # 草稿（按 owner 分命名空间）
add "$APP_DIR/exports.json"    # 老版本把导出记录放在根目录

if [ "$NP" -eq 0 ]; then
  echo "backup failed: no data found under $APP_DIR (checked $ANN_DIR, $DATA_DIR)" >&2
  exit 1
fi

tar -czf "$ARCHIVE" -C / "${PATHS[@]+"${PATHS[@]}"}"

# 只留最近 $KEEP 份：文件名带 UTC 时间戳，按名字倒序即按时间倒序
find "$DEST" -maxdepth 1 -type f -name 'siyue-annotate-*.tar.gz' -print \
  | sort -r | tail -n "+$((KEEP + 1))" \
  | while IFS= read -r old; do rm -f -- "$old"; done

SIZE=$(du -h "$ARCHIVE" | awk '{print $1}')
COUNT=$(find "$DEST" -maxdepth 1 -type f -name 'siyue-annotate-*.tar.gz' | wc -l | tr -d ' ')
echo "backup ok: $ARCHIVE (${SIZE}), kept ${COUNT}/${KEEP}, at $(date -u +%FT%TZ)"
