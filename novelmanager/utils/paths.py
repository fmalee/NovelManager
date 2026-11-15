"""资源与数据目录解析，避免在代码中硬编码路径。"""

import sys
from pathlib import Path

from PySide6.QtCore import QStandardPaths

from novelmanager.constants import DATABASE_FILENAME

# 当前打开的书库根目录；数据库跟着书库走，为空时回落到应用数据目录的临时库。
_active_library: Path | None = None


def project_root() -> Path:
    return Path(__file__).resolve().parents[2]


def _frozen_assets() -> Path | None:
    """打包后的资源目录；源码运行时返回 None。

    PyInstaller 把 `--add-data` 的内容解到 `sys._MEIPASS`；macOS 的 .app
    另可能落在 `Contents/Resources`。两处都探一次，换打包模式也不会找不到词表。
    """
    base = getattr(sys, "_MEIPASS", None)
    if not base:
        return None
    candidates = [Path(base) / "assets"]
    executable = Path(sys.executable).resolve()
    if executable.parent.name == "MacOS":
        candidates.append(executable.parent.parent / "Resources" / "assets")
    for candidate in candidates:
        if candidate.is_dir():
            return candidate
    # 都不存在时按 _MEIPASS 约定返回，让后续读取报出明确路径。
    return candidates[0]


def assets_dir() -> Path:
    frozen = _frozen_assets()
    return frozen if frozen is not None else project_root() / "assets"


def data_dir() -> Path:
    path = Path(QStandardPaths.writableLocation(QStandardPaths.AppDataLocation))
    path.mkdir(parents=True, exist_ok=True)
    return path


def usable_library(root: Path | None) -> Path | None:
    """校验书库目录：归一化后必须是已存在的目录，否则返回 None。

    设置里可能留着一个已被移动或删除的目录；此时由调用方清掉失效设置并提示，
    避免每次启动都静默回落到应用数据目录的临时库。
    """
    if root is None:
        return None
    resolved = Path(root).expanduser().resolve()
    return resolved if resolved.is_dir() else None


def set_active_library(root: Path | None) -> None:
    """切换当前书库；传 None 表示回到应用数据目录的临时库。"""
    global _active_library
    _active_library = root


def active_library() -> Path | None:
    return _active_library


def database_path_for(root: Path) -> Path:
    """书库数据库固定放在根目录下，随目录一起复制、搬迁。"""
    return root / DATABASE_FILENAME


def database_path() -> Path:
    root = _active_library
    if root is not None:
        return database_path_for(root)
    # 没有有效书库时（首次启动、目录被移动）用应用数据目录兜底，保证会话可用。
    return data_dir() / DATABASE_FILENAME
