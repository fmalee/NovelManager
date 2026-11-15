"""主题：颜色、间距、字号与圆角的唯一来源，生成 QPalette 与全局 QSS。"""

from dataclasses import dataclass
from string import Template

from PySide6.QtCore import Qt
from PySide6.QtGui import QColor, QFont, QPalette
from PySide6.QtWidgets import (
    QApplication,
    QProxyStyle,
    QStyle,
    QStyleFactory,
    QTabBar,
)

from novelmanager.constants import (
    APPEARANCE_MODE_DARK,
    APPEARANCE_MODE_LIGHT,
    APPEARANCE_MODE_SYSTEM,
)


@dataclass(frozen=True)
class Colors:
    window: str
    panel: str
    editor: str
    text: str
    secondary: str
    disabled: str
    border: str
    accent: str
    accent_text: str
    hover: str
    selected: str
    selected_text: str
    scroll: str
    scroll_hover: str
    shadow: str


@dataclass(frozen=True)
class Metrics:
    """界面尺寸与字号：全部以像素为单位，避免各处出现魔法数字。"""

    gap_xs: int = 4
    gap_s: int = 8
    gap_m: int = 12
    gap_l: int = 16
    gap_xl: int = 24
    radius: int = 8
    radius_small: int = 6
    radius_large: int = 10
    # 按钮、输入框等常用控件高度；图标按钮的可点击区域不小于 24。
    control_height: int = 30
    icon_button: int = 24
    toolbar_button: int = 28
    tab_height: int = 34
    # 标签最小宽度只兜底标题极短的标签，长标题仍按文字撑开。
    tab_min_width: int = 90
    # 标签左右内边距；两侧栏的标签更多、还要带数量，单独收窄一档。
    tab_padding_x: int = 10
    side_tab_padding_x: int = 10
    # 当前标签与正文相接的底边向两侧展开的圆弧半径。
    tab_flare: int = 8
    row_height: int = 30
    book_row_height: int = 56
    list_star_width: int = 14
    bookmark_row_height: int = 40
    # 标签关闭按钮：槽位宽度含与标签右边缘的内边距，图标画在槽位左侧的方形点击区内。
    # 视觉上只有一个小叉，点击区保持 24×20，避免变小后难点。
    tab_close_slot: int = 24
    tab_close_box: int = 20
    tab_close_icon: int = 9
    panel_padding: int = 12
    library_width: int = 320
    # 元数据栏字段的最小可读宽度；超出部分用省略号，避免长书名把整栏撑宽。
    metadata_value_min_width: int = 60
    palette_width: int = 620
    palette_height: int = 420
    font_small: int = 12
    font_section: int = 13
    font_base: int = 14
    font_title: int = 15
    # 标签标题后的数量（含括号）比标题再小一档，三个标签并排时不至于挤在一起。
    font_tab_count: int = 11


METRICS = Metrics()

LIGHT_COLORS = Colors(
    window="#F6F2EA",
    panel="#FBF8F3",
    editor="#FDFBF7",
    text="#2F2B26",
    secondary="#857D72",
    disabled="#B8B0A4",
    border="#E3DACD",
    accent="#A5765A",
    accent_text="#FFFFFF",
    hover="#EFE8DC",
    selected="#EADFCF",
    selected_text="#4B3B2C",
    scroll="#D5CBBC",
    scroll_hover="#C1B5A3",
    shadow="#1F000000",
)

DARK_COLORS = Colors(
    window="#1D2227",
    panel="#232A31",
    editor="#20262C",
    text="#D9DEE4",
    secondary="#93A0AB",
    disabled="#5D6872",
    border="#333C45",
    accent="#7FA8C9",
    accent_text="#172027",
    hover="#2B333B",
    selected="#33414D",
    selected_text="#EAF1F7",
    scroll="#3B4650",
    scroll_hover="#4C5965",
    shadow="#66000000",
)

# 正文排版参数：阅读区字体、字号、行距与页边距也归主题管理。
READING_FAMILIES = (
    "PingFang SC",
    "Hiragino Sans GB",
    "Source Han Sans SC",
    "Noto Sans CJK SC",
    "Microsoft YaHei",
)
READING_POINT_SIZE = 15.0
READING_LINE_HEIGHT = 150
READING_MARGIN = 20


@dataclass(frozen=True)
class Theme:
    colors: Colors
    metrics: Metrics
    dark: bool


def theme_for(dark: bool) -> Theme:
    return Theme(DARK_COLORS if dark else LIGHT_COLORS, METRICS, dark)


def colors_for_palette(palette: QPalette) -> Colors:
    """自绘控件按当前调色板深浅取同一套颜色 token。"""
    dark = palette.color(QPalette.ColorRole.Window).lightness() < 128
    return DARK_COLORS if dark else LIGHT_COLORS


def system_is_dark(app: QApplication) -> bool:
    return app.styleHints().colorScheme() == Qt.ColorScheme.Dark


def appearance_labels() -> dict[str, str]:
    return {
        APPEARANCE_MODE_SYSTEM: "跟随系统",
        APPEARANCE_MODE_LIGHT: "浅色",
        APPEARANCE_MODE_DARK: "深色",
    }


def build_palette(theme: Theme) -> QPalette:
    """按主题生成调色板，菜单、对话框等原生控件也一并跟随。"""
    colors = theme.colors
    values = {
        QPalette.ColorRole.Window: colors.window,
        QPalette.ColorRole.WindowText: colors.text,
        QPalette.ColorRole.Base: colors.panel,
        QPalette.ColorRole.AlternateBase: colors.hover,
        QPalette.ColorRole.Text: colors.text,
        QPalette.ColorRole.Button: colors.panel,
        QPalette.ColorRole.ButtonText: colors.text,
        QPalette.ColorRole.BrightText: colors.accent_text,
        QPalette.ColorRole.Highlight: colors.accent,
        QPalette.ColorRole.HighlightedText: colors.accent_text,
        QPalette.ColorRole.PlaceholderText: colors.secondary,
        QPalette.ColorRole.ToolTipBase: colors.panel,
        QPalette.ColorRole.ToolTipText: colors.text,
        QPalette.ColorRole.Mid: colors.border,
        QPalette.ColorRole.Midlight: colors.border,
        QPalette.ColorRole.Dark: colors.border,
        QPalette.ColorRole.Shadow: colors.border,
        QPalette.ColorRole.Light: colors.panel,
        QPalette.ColorRole.Link: colors.accent,
        QPalette.ColorRole.LinkVisited: colors.accent,
    }
    palette = QPalette()
    for role, value in values.items():
        palette.setColor(role, QColor(value))
    for role in (
        QPalette.ColorRole.WindowText,
        QPalette.ColorRole.Text,
        QPalette.ColorRole.ButtonText,
        QPalette.ColorRole.PlaceholderText,
    ):
        palette.setColor(
            QPalette.ColorGroup.Disabled, role, QColor(colors.disabled)
        )
    return palette


_QSS = Template(
    """
QMainWindow, QDialog { background: $window; }
QWidget { color: $text; }
QMenuBar { background: $window; border: none; padding: 2px $gap_s; }
QMenuBar::item { background: transparent; padding: 5px 10px; border-radius: $radius_small; }
QMenuBar::item:selected { background: $hover; }
QMenuBar::item:pressed { background: $selected; }
QMenu { background: $panel; border: 1px solid $border; border-radius: $radius; padding: 6px; }
QMenu::item { padding: 6px 22px 6px 14px; border-radius: $radius_small; }
QMenu::item:selected { background: $selected; color: $selected_text; }
QMenu::item:disabled { color: $disabled; }
QMenu::separator { height: 1px; background: $border; margin: 6px 10px; }
QStatusBar { background: $window; border-top: 1px solid $border; }
QStatusBar::item { border: none; }
QStatusBar QLabel { color: $secondary; font-size: ${font_section}px; padding: 0 6px; }
QMainWindow::separator { background: $border; width: 1px; height: 1px; }
QDockWidget { background: $window; }
QTabWidget::pane { border: none; background: $panel; }
QTabWidget::tab-bar { left: $gap_s; }
QTabBar { background: $window; }
QTabBar::tab {
    background: transparent;
    color: $secondary;
    /* 透明边框补齐编辑器标签自带的 1px，三类标签栏底边才会落在同一水平线。 */
    border: 1px solid transparent;
    border-bottom: none;
    padding: 5px ${tab_padding_x}px;
    margin: 2px 2px 0 2px;
    /* 四角圆角简写在 Qt 里四个角都会生效，底角必须单独置零，否则当前标签底部内收。 */
    border-top-left-radius: ${radius}px;
    border-top-right-radius: ${radius}px;
    border-bottom-left-radius: 0;
    border-bottom-right-radius: 0;
    font-size: ${font_base}px;
    min-height: ${tab_min_height}px;
}
QTabBar#editorTabs { border-bottom: 1px solid $border; }
/* 编辑器标签紧邻排列：左右不留外边距，当前标签的外展圆弧才能贴住标签侧边。 */
QTabBar#editorTabs::tab { min-width: $tab_min_width; margin: 2px 0 0 0; }
/* 首尾标签留出圆弧的落点，否则首尾标签的外展圆弧会被标签栏边界裁掉。 */
QTabBar#editorTabs::tab:first { margin-left: ${tab_flare}px; }
QTabBar#editorTabs::tab:last { margin-right: ${tab_flare}px; }
/* 两侧栏的标签条：标题后还要放小号数量，左右内边距收窄，三个标签才不会挤到出滚动箭头；
   外展圆弧与编辑器标签同一套画法，标签左右不留外边距，首尾留圆弧落点。 */
QTabBar#sideTabs::tab {
    padding: 5px ${side_tab_padding_x}px;
    margin: 2px 0 0 0;
}
QTabBar#sideTabs::tab:first { margin-left: ${tab_flare}px; }
QTabBar#sideTabs::tab:last { margin-right: ${tab_flare}px; }
/* 选中标签与下方面板同色，圆弧填充色才接得上。 */
QTabBar#sideTabs::tab:selected { background: $panel; border-color: $border; }
QTabBar#editorTabs::tab:selected {
    background: $editor;
    border-color: $border;
}
QTabBar::tab:selected { background: $editor; color: $text; }
QTabBar::tab:hover:!selected { background: $hover; color: $text; }
QTabBar::tab:disabled { color: $disabled; }
QPlainTextEdit {
    background: $editor;
    border: none;
    padding: 0;
    selection-background-color: $selected;
    selection-color: $text;
}
QListView, QTreeView {
    background: $panel;
    border: 1px solid $border;
    border-radius: ${radius}px;
    padding: ${gap_xs}px;
    outline: none;
    selection-background-color: $selected;
    selection-color: $selected_text;
}
QListView::item, QTreeView::item {
    padding: 6px 10px;
    border-radius: $radius_small;
    background: transparent;
    min-height: ${row_min_height}px;
}
QListView::item:hover, QTreeView::item:hover { background: $hover; }
QListView::item:selected, QTreeView::item:selected {
    background: $selected;
    color: $selected_text;
}
QListView::item:disabled, QTreeView::item:disabled { color: $secondary; }
QHeaderView::section {
    background: $window;
    color: $secondary;
    border: none;
    border-bottom: 1px solid $border;
    padding: 6px $gap_s;
    font-size: ${font_section}px;
}
QListWidget#bookmarkList::item { padding: 0; background: transparent; }
QLineEdit {
    background: $editor;
    border: 1px solid $border;
    border-radius: ${radius}px;
    padding: 5px 10px;
    min-height: ${control_min_height}px;
    selection-background-color: $selected;
    selection-color: $text;
}
QLineEdit:focus { border-color: $accent; }
QLineEdit:disabled { color: $disabled; background: $window; }
QComboBox {
    background: $editor;
    border: 1px solid $border;
    border-radius: ${radius}px;
    padding: 5px 10px;
    min-height: ${control_min_height}px;
}
QComboBox:hover { border-color: $accent; }
QComboBox::drop-down { border: none; width: 18px; }
QComboBox QAbstractItemView {
    background: $panel;
    border: 1px solid $border;
    border-radius: $radius_small;
    padding: 4px;
    selection-background-color: $selected;
    selection-color: $selected_text;
}
QPushButton {
    background: $panel;
    border: 1px solid $border;
    border-radius: ${radius}px;
    padding: 5px 14px;
    min-height: ${control_min_height}px;
}
QPushButton:hover { background: $hover; border-color: $accent; }
QPushButton:pressed { background: $selected; }
QPushButton:disabled { color: $disabled; background: $window; border-color: $border; }
QToolButton { border: none; border-radius: $radius_small; padding: 3px; }
QToolButton:hover { background: $hover; }
QToolButton:pressed { background: $selected; }
QToolButton:checked { background: $selected; }
QToolButton:disabled { color: $disabled; }
QToolButton#statusLock {
    background: $panel;
    border: 1px solid $border;
    border-radius: $radius_small;
    padding: 2px 10px;
    color: $secondary;
    font-size: ${font_section}px;
}
QToolButton#statusLock:hover { background: $hover; color: $text; }
QToolButton#statusLock:checked {
    background: $selected;
    border-color: $accent;
    color: $selected_text;
}
QCheckBox { spacing: $gap_s; }
QCheckBox::indicator {
    width: 16px;
    height: 16px;
    border: 1px solid $border;
    border-radius: 4px;
    background: $editor;
}
QCheckBox::indicator:hover { border-color: $accent; }
QCheckBox::indicator:checked { background: $accent; border-color: $accent; }
QScrollBar:vertical { background: transparent; width: 10px; margin: 2px; }
QScrollBar::handle:vertical { background: $scroll; border-radius: 5px; min-height: 32px; }
QScrollBar::handle:vertical:hover { background: $scroll_hover; }
QScrollBar:horizontal { background: transparent; height: 10px; margin: 2px; }
QScrollBar::handle:horizontal { background: $scroll; border-radius: 5px; min-width: 32px; }
QScrollBar::handle:horizontal:hover { background: $scroll_hover; }
QScrollBar::add-line, QScrollBar::sub-line { width: 0; height: 0; background: transparent; }
QScrollBar::add-page, QScrollBar::sub-page { background: transparent; }
QToolTip {
    background: $panel;
    color: $text;
    border: 1px solid $border;
    border-radius: $radius_small;
    padding: 4px 8px;
}
QLabel[role="secondary"] { color: $secondary; font-size: ${font_section}px; }
QLabel[role="tabCount"] {
    color: $secondary;
    font-size: ${font_tab_count}px;
    /* 右侧留一点内边距，数字才不会贴着标签页的右边缘。 */
    padding-right: ${gap_s}px;
}
QLabel[role="sectionTitle"] {
    color: $secondary;
    font-size: ${font_section}px;
    font-weight: 600;
}
QWidget#metadataBar { background: $panel; border-top: 1px solid $border; }
QDialog#commandPalette { background: $panel; border: 1px solid $border; }
QDialog#commandPalette QLineEdit { padding: 8px 12px; font-size: ${font_title}px; }
"""
)


def build_stylesheet(theme: Theme) -> str:
    colors = theme.colors
    metrics = theme.metrics
    values = {name: value for name, value in vars(colors).items()}
    values.update({name: value for name, value in vars(metrics).items()})
    # QSS 的 min-height 是内容区高度，减去内边距／边框才是 token 里的整体高度；
    # 标签页还带 2px 外边距，一并扣掉。减 14 而非 16，是给上下透明边框后的
    # 实测校准值：三类标签栏的底边才落在同一水平线，且与编辑器关闭按钮不冲突。
    values["tab_min_height"] = max(metrics.tab_height - 14, 0)
    values["row_min_height"] = max(metrics.row_height - 12, 0)
    values["control_min_height"] = max(metrics.control_height - 12, 0)
    return _QSS.substitute(values)


class ReadingStyle(QProxyStyle):
    """沿用平台样式，只收敛标签栏的两处平台差异。

    macOS 默认把标签关闭按钮放在左侧、内容不足时整排标签居中，
    与桌面阅读器的习惯不一致，这里统一成「关闭在右、标签靠左」。
    """

    def __init__(self, base: QStyle | None = None) -> None:
        super().__init__(base)
        # QProxyStyle 不接管 base 的所有权，保留引用避免被 Python 回收。
        self._base = base

    def styleHint(self, hint, option=None, widget=None, returnData=None) -> int:
        if hint == QStyle.StyleHint.SH_TabBar_CloseButtonPosition:
            return QTabBar.ButtonPosition.RightSide.value
        if hint == QStyle.StyleHint.SH_TabBar_Alignment:
            return Qt.AlignmentFlag.AlignLeft.value
        return super().styleHint(hint, option, widget, returnData)


def install_style(app: QApplication) -> None:
    """在窗口创建前替换样式，让标签栏按统一习惯布局；重复调用无副作用。"""
    if getattr(app, "_reading_style", False):
        return
    base = QStyleFactory.create(app.style().objectName())
    app.setStyle(ReadingStyle(base))
    app._reading_style = True
    # 若已有标签栏是在旧样式下创建的，重新生成一次关闭按钮。
    for widget in app.allWidgets():
        if not isinstance(widget, QTabBar) or not widget.tabsClosable():
            continue
        if widget.tabButton(0, QTabBar.ButtonPosition.LeftSide) is not None:
            widget.setTabsClosable(False)
            widget.setTabsClosable(True)


def apply_theme(app: QApplication, theme: Theme) -> None:
    """应用调色板、默认字号与全局样式表；启动时与切换外观时都走这里。"""
    install_style(app)
    app.setPalette(build_palette(theme))
    font = QFont(app.font())
    font.setPixelSize(theme.metrics.font_base)
    app.setFont(font)
    app.setStyleSheet(build_stylesheet(theme))


def apply_appearance(app: QApplication, mode: str) -> Theme:
    """按外观模式选择浅色／深色主题，跟随系统时读取系统配色。"""
    dark = mode == APPEARANCE_MODE_DARK or (
        mode == APPEARANCE_MODE_SYSTEM and system_is_dark(app)
    )
    theme = theme_for(dark)
    apply_theme(app, theme)
    return theme
