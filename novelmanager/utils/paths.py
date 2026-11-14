"""资源与数据目录解析，避免在代码中硬编码路径。"""

from pathlib import Path

from PySide6.QtCore import QStandardPaths

from novelmanager.constants import DATABASE_FILENAME


def project_root() -> Path:
    return Path(__file__).resolve().parents[2]


def assets_dir() -> Path:
    return project_root() / "assets"


def data_dir() -> Path:
    path = Path(QStandardPaths.writableLocation(QStandardPaths.AppDataLocation))
    path.mkdir(parents=True, exist_ok=True)
    return path


def database_path() -> Path:
    return data_dir() / DATABASE_FILENAME
