#!/bin/zsh
set -e

cd "$(dirname "$0")"

if [[ ! -x ".venv/bin/python" ]]; then
  echo "未找到项目虚拟环境：$PWD/.venv/bin/python"
  echo "请先按照 README 完成环境安装。"
  read -r "?按回车关闭窗口..."
  exit 1
fi

export PYTHONPATH="$PWD/src"
exec .venv/bin/python app/chat_server.py
