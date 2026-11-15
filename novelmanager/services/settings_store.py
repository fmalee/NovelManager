"""应用设置持久化：记住书架根目录、外观模式等跨启动状态。"""

from pathlib import Path

from PySide6.QtCore import QSettings

from novelmanager.constants import APPEARANCE_MODE_SYSTEM, APPEARANCE_MODES

_LIBRARY_ROOT_KEY = "library/root"
_APPEARANCE_MODE_KEY = "appearance/mode"
_CLOSE_BUTTONS_KEY = "editor/always_show_close_buttons"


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


def appearance_mode() -> str:
    value = str(_settings().value(_APPEARANCE_MODE_KEY, APPEARANCE_MODE_SYSTEM) or "")
    return value if value in APPEARANCE_MODES else APPEARANCE_MODE_SYSTEM


def set_appearance_mode(mode: str) -> None:
    _settings().setValue(_APPEARANCE_MODE_KEY, mode)


def always_show_close_buttons() -> bool:
    # 默认常驻，方便直接关闭任意标签；关掉后恢复只在悬停/选中时显示。
    return bool(_settings().value(_CLOSE_BUTTONS_KEY, True, type=bool))


def set_always_show_close_buttons(visible: bool) -> None:
    _settings().setValue(_CLOSE_BUTTONS_KEY, bool(visible))
