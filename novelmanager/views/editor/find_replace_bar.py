"""查找替换面板：输入查找／替换内容，套用内置常用正则。"""

from PySide6.QtCore import QEvent, QPointF, QSize, Qt, Signal
from PySide6.QtGui import (
    QColor,
    QIcon,
    QKeySequence,
    QPainter,
    QPalette,
    QPen,
    QPixmap,
    QShortcut,
)
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QToolButton,
    QVBoxLayout,
    QWidget,
)

from novelmanager.models.search_rule import SearchRule
from novelmanager.views.theme import METRICS, colors_for_palette


def _line_icon(kind: str, palette: QPalette) -> QIcon:
    """按主题次要色自绘箭头与关闭图标，避免为三个按钮引入图片资源。"""
    colors = colors_for_palette(palette)
    pixmap = QPixmap(32, 32)
    pixmap.fill(Qt.GlobalColor.transparent)
    painter = QPainter(pixmap)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    pen = QPen(QColor(colors.secondary))
    pen.setWidthF(2.6)
    pen.setCapStyle(Qt.PenCapStyle.RoundCap)
    pen.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
    painter.setPen(pen)
    if kind == "up":
        painter.drawLine(QPointF(16, 26), QPointF(16, 8))
        painter.drawLine(QPointF(8, 16), QPointF(16, 8))
        painter.drawLine(QPointF(24, 16), QPointF(16, 8))
    elif kind == "down":
        painter.drawLine(QPointF(16, 6), QPointF(16, 24))
        painter.drawLine(QPointF(8, 16), QPointF(16, 24))
        painter.drawLine(QPointF(24, 16), QPointF(16, 24))
    else:
        painter.drawLine(QPointF(10, 10), QPointF(22, 22))
        painter.drawLine(QPointF(22, 10), QPointF(10, 22))
    painter.end()
    return QIcon(pixmap)


class FindReplaceBar(QWidget):
    find_next_requested = Signal()
    find_previous_requested = Signal()
    replace_all_requested = Signal()
    pattern_changed = Signal(str)
    closed = Signal()

    def __init__(self, rules: tuple[SearchRule, ...] = (), parent=None) -> None:
        super().__init__(parent)
        self._rules = {rule.key: rule for rule in rules}
        self._build_ui(rules)

        shortcut = QShortcut(QKeySequence(Qt.Key.Key_Escape), self)
        shortcut.activated.connect(self.closed.emit)

    def _build_ui(self, rules: tuple[SearchRule, ...]) -> None:
        self._icon_buttons: list[QToolButton] = []
        self.rule_combo = QComboBox(self)
        self.rule_combo.addItem("常用正则…", None)
        for rule in rules:
            self.rule_combo.addItem(rule.label, rule.key)
            self.rule_combo.setItemData(
                self.rule_combo.count() - 1, rule.description, Qt.ItemDataRole.ToolTipRole
            )

        self.find_edit = QLineEdit(self)
        self.find_edit.setPlaceholderText("查找")
        self.replace_edit = QLineEdit(self)
        self.replace_edit.setPlaceholderText("替换为")

        self.previous_button = self._make_icon_button("up", "上一个（Shift+Enter）")
        self.next_button = self._make_icon_button("down", "下一个（Enter）")
        self.close_button = self._make_icon_button("close", "关闭（Esc）")
        self.replace_all_button = QPushButton("全部替换", self)
        self.regex_check = QCheckBox("正则", self)

        self.match_label = QLabel("", self)
        self.match_label.setProperty("role", "secondary")
        self.match_label.setAlignment(
            Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter
        )
        # 固定宽度，避免数字位数变化时整行控件来回跳动。
        self.match_label.setMinimumWidth(64)

        find_row = QHBoxLayout()
        find_row.addWidget(self.rule_combo)
        find_row.addWidget(self.find_edit, 1)
        find_row.addWidget(self.previous_button)
        find_row.addWidget(self.next_button)
        find_row.addWidget(self.match_label)
        find_row.addWidget(self.close_button)

        replace_row = QHBoxLayout()
        replace_row.addWidget(self.replace_edit, 1)
        replace_row.addWidget(self.regex_check)
        replace_row.addWidget(self.replace_all_button)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(
            METRICS.panel_padding, METRICS.gap_s, METRICS.panel_padding, METRICS.gap_s
        )
        layout.setSpacing(METRICS.gap_s)
        layout.addLayout(find_row)
        layout.addLayout(replace_row)

        self.rule_combo.currentIndexChanged.connect(self._apply_selected_rule)
        self.find_edit.textChanged.connect(self.pattern_changed.emit)
        self.find_edit.returnPressed.connect(self.find_next_requested.emit)
        self.previous_button.clicked.connect(self.find_previous_requested.emit)
        self.next_button.clicked.connect(self.find_next_requested.emit)
        self.replace_all_button.clicked.connect(self.replace_all_requested.emit)
        self.close_button.clicked.connect(self.closed.emit)
        self._refresh_icons()
        self.set_match_state(0, 0)

    def _make_icon_button(self, kind: str, tooltip: str) -> QToolButton:
        button = QToolButton(self)
        button.setToolTip(tooltip)
        button.setFixedSize(METRICS.icon_button, METRICS.icon_button)
        button.setIconSize(QSize(16, 16))
        button.setCursor(Qt.CursorShape.PointingHandCursor)
        button.setProperty("findIcon", kind)
        self._icon_buttons.append(button)
        return button

    def _refresh_icons(self) -> None:
        for button in self._icon_buttons:
            button.setIcon(
                _line_icon(str(button.property("findIcon")), self.palette())
            )

    def changeEvent(self, event) -> None:
        # 图标颜色取自调色板，切换浅色／深色后需要重画。
        if event.type() == QEvent.Type.PaletteChange:
            self._refresh_icons()
        super().changeEvent(event)

    def set_match_state(
        self, count: int, current: int, truncated: bool = False
    ) -> None:
        """更新匹配数量与当前序号；没有匹配时上下箭头置灰。"""
        has_match = count > 0
        self.previous_button.setEnabled(has_match)
        self.next_button.setEnabled(has_match)
        if not self.find_edit.text():
            self.match_label.clear()
        elif not has_match:
            self.match_label.setText("无匹配")
        else:
            suffix = "+" if truncated else ""
            self.match_label.setText(f"{current} / {count}{suffix}")

    def find_text(self) -> str:
        return self.find_edit.text()

    def replace_text(self) -> str:
        return self.replace_edit.text()

    def use_regex(self) -> bool:
        return self.regex_check.isChecked()

    def set_find_text(self, text: str) -> None:
        self.find_edit.setText(text)
        self.find_edit.selectAll()

    def focus_find(self) -> None:
        self.find_edit.setFocus()

    def _apply_selected_rule(self, index: int) -> None:
        key = self.rule_combo.itemData(index)
        rule = self._rules.get(key) if key else None
        if rule is None:
            return
        self.regex_check.setChecked(True)
        self.find_edit.setText(rule.pattern)
        self.replace_edit.setText(rule.replacement or "")
