#!/bin/bash
# 双击这个文件即可启动页面批注器（macOS）
# 首次运行如果提示"无法打开"，右键 → 打开，或在终端执行：
#   chmod +x 启动批注.command

cd "$(dirname "$0")" || exit 1

echo ""
echo "  正在启动页面批注器…"
echo ""

if ! command -v python3 >/dev/null 2>&1; then
  echo "  没找到 python3。macOS 可以执行：xcode-select --install"
  read -r -p "  按回车关闭" _
  exit 1
fi

python3 annotate-server.py 8766 --open

echo ""
read -r -p "  服务已停止，按回车关闭窗口" _
