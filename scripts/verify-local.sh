#!/usr/bin/env bash
# ============================================================
# 本地自检：起（或复用）8899 的静态服务 → 跑 tests/smoke.py → 透传退出码 → 收工杀进程
# 用法：bash scripts/verify-local.sh [--headed]
# ============================================================
set -uo pipefail

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
cd "$ROOT" || exit 1

PORT=8899
HOST=127.0.0.1
STARTED=0
SRV_PID=""
LOG="${TMPDIR:-/tmp}/siyue-verify-server.log"

cleanup() {
  if [ "$STARTED" = "1" ] && [ -n "$SRV_PID" ]; then
    kill "$SRV_PID" 2>/dev/null || true
    wait "$SRV_PID" 2>/dev/null || true
  fi
}
trap cleanup EXIT INT TERM

if ! command -v python3 >/dev/null 2>&1; then
  echo "✗ 需要 python3"
  exit 127
fi

# ---- 1. 服务：已在跑就复用，别抢端口 ----
if lsof -nP -iTCP:"$PORT" -sTCP:LISTEN >/dev/null 2>&1; then
  echo "· 复用已在 ${PORT} 上运行的服务"
else
  python3 -m http.server "$PORT" --bind "$HOST" >"$LOG" 2>&1 &
  SRV_PID=$!
  STARTED=1
  ready=0
  for _ in $(seq 1 40); do
    if curl -sf "http://$HOST:$PORT/index.html" -o /dev/null 2>/dev/null; then ready=1; break; fi
    sleep 0.25
  done
  if [ "$ready" != "1" ]; then
    echo "✗ 服务没起来，日志：$LOG"
    exit 1
  fi
  echo "· 已在 $HOST:$PORT 起服务（pid ${SRV_PID}）"
fi

# ---- 2. 冒烟 ----
export SIYUE_BASE="http://$HOST:$PORT/"
python3 tests/smoke.py "$@"
RC=$?

if [ "$RC" = "0" ]; then
  echo "✓ verify-local 通过"
else
  echo "✗ verify-local 失败（smoke exit=${RC}）"
fi

# 退出码透传（trap 负责收尾）
exit "$RC"
