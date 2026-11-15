"""资源与数据目录解析，避免在代码中硬编码路径。"""

from pathlib import Path

from PySide6.QtCore import QStandardPaths

from novelmanager.constants import DATABASE_FILENAME

# 当前打开的书库根目录；数据库跟着书库走，为空时回落到应用数据目录的临时库。
_active_library: Path | None = None


def project_root() -> Path:
    return Path(__file__).resolve().parents[2]


def assets_dir() -> Path:
    return project_root() / "assets"


def data_dir() -> Path:
    path = Path(QStandardPaths.writableLocation(QStandardPaths.AppDataLocation))
    path.mkdir(parents=True, exist_ok=True)
    return path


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
