#!/usr/bin/env bash
# 打包 macOS 应用：用 PyInstaller 生成 dist/NovelManager.app。
# 打包工具不参与运行，首次使用先安装：.venv/bin/pip install -r requirements-dev.txt
set -euo pipefail

repo_root="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
venv_python="$repo_root/.venv/bin/python"
app_path="$repo_root/dist/NovelManager.app"

# 字节码缓存同样指向系统临时目录，不在仓库里生成 __pycache__。
export PYTHONPYCACHEPREFIX="${PYTHONPYCACHEPREFIX:-${TMPDIR:-/tmp}/novelmanager-pycache}"
# PyInstaller 默认把二进制缓存写进 ~/Library/Application Support，改到临时目录，
# 免得在用户目录留下构建状态。
export PYINSTALLER_CONFIG_DIR="${PYINSTALLER_CONFIG_DIR:-${TMPDIR:-/tmp}/novelmanager-pyinstaller}"

if [[ ! -x "$venv_python" ]]; then
  echo "未找到虚拟环境：$repo_root/.venv" >&2
  echo "请先执行：python3 -m venv .venv && .venv/bin/pip install -r requirements.txt" >&2
  exit 1
fi

if ! "$venv_python" -c "import PyInstaller" >/dev/null 2>&1; then
  echo "未安装打包工具，请先执行：$venv_python -m pip install -r requirements-dev.txt" >&2
  exit 1
fi

# 每次从干净目录开始，避免上次的中间产物混进新包。
rm -rf "$repo_root/build" "$repo_root/dist"
mkdir -p "$repo_root/build"

cd "$repo_root"
"$venv_python" -m PyInstaller \
  --noconfirm \
  --clean \
  --windowed \
  --name NovelManager \
  --osx-bundle-identifier com.novelmanager.app \
  --icon "$repo_root/assets/icons/app.icns" \
  --add-data "$repo_root/assets:assets" \
  --specpath build \
  main.py

if [[ ! -d "$app_path" ]]; then
  echo "打包失败：未生成 $app_path" >&2
  exit 1
fi

echo "已生成：$app_path"
echo "本机运行可先做 ad-hoc 签名：codesign --force --deep -s - \"$app_path\""
