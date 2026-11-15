"""应用设置持久化：记住书架根目录、外观模式等跨启动状态。"""

from pathlib import Path

from PySide6.QtCore import QSettings

from novelmanager.constants import APPEARANCE_MODE_SYSTEM, APPEARANCE_MODES

_LIBRARY_ROOT_KEY = "library/root"
_APPEARANCE_MODE_KEY = "appearance/mode"
_CLOSE_BUTTONS_KEY = "editor/always_show_close_buttons"
_SHELF_WIDTH_KEY = "layout/shelf_width"
_SIDEBAR_WIDTH_KEY = "layout/sidebar_width"
_BOOKMARK_WIDTH_KEY = "layout/bookmark_width"

# 侧栏宽度夹在可用范围内：过窄读不到内容，过宽会把正文挤没。
_SIDE_WIDTH_MIN = 160
_SIDE_WIDTH_MAX = 640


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


def side_widths(default: int) -> tuple[int, int, int]:
    """左右侧栏宽度（书库、章节与书签、书库书签）；没存过或读数异常时用默认值。"""
    settings = _settings()
    return (
        _read_width(settings, _SHELF_WIDTH_KEY, default),
        _read_width(settings, _SIDEBAR_WIDTH_KEY, default),
        _read_width(settings, _BOOKMARK_WIDTH_KEY, default),
    )


def set_side_widths(shelf_width: int, sidebar_width: int, bookmark_width: int) -> None:
    settings = _settings()
    settings.setValue(_SHELF_WIDTH_KEY, _clamp_width(shelf_width))
    settings.setValue(_SIDEBAR_WIDTH_KEY, _clamp_width(sidebar_width))
    settings.setValue(_BOOKMARK_WIDTH_KEY, _clamp_width(bookmark_width))


def _read_width(settings: QSettings, key: str, default: int) -> int:
    value = settings.value(key, default)
    try:
        return _clamp_width(int(value))
    except (TypeError, ValueError):
        return _clamp_width(default)


def _clamp_width(value: int) -> int:
    return max(_SIDE_WIDTH_MIN, min(_SIDE_WIDTH_MAX, value))
