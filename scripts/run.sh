#!/usr/bin/env bash
# 以开发环境启动应用：把字节码缓存指向系统临时目录，避免在仓库内生成 __pycache__。
# 该脚本入库；重建 .venv 后无需额外配置即可继续生效。
set -euo pipefail

repo_root="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
venv_python="$repo_root/.venv/bin/python"

# 允许调用方显式指定；默认使用系统临时目录下的项目专属子目录。
# 注意：其他会导入项目模块的命令（如 pytest）也需同样设置该变量。
export PYTHONPYCACHEPREFIX="${PYTHONPYCACHEPREFIX:-${TMPDIR:-/tmp}/novelmanager-pycache}"

if [[ ! -x "$venv_python" ]]; then
  echo "未找到虚拟环境：$repo_root/.venv" >&2
  echo "请先执行：python3 -m venv .venv && .venv/bin/pip install -r requirements.txt" >&2
  exit 1
fi

exec "$venv_python" "$repo_root/main.py" "$@"
