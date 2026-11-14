"""应用设置持久化：记住书架根目录等跨启动状态。"""

from pathlib import Path

from PySide6.QtCore import QSettings

_LIBRARY_ROOT_KEY = "library/root"


def _settings() -> QSettings:
    return QSettings()


def library_root() -> Path | None:
    value = _settings().value(_LIBRARY_ROOT_KEY, "")
    return Path(str(value)) if value else None


def set_library_root(path: Path | None) -> None:
    settings = _settings()
    if path is None:
        settings.remove(_LIBRARY_ROOT_KEY)
    else:
        settings.setValue(_LIBRARY_ROOT_KEY, str(path))
