"""查找替换面板：输入查找／替换内容，套用内置常用正则。"""

from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QKeySequence, QShortcut
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QHBoxLayout,
    QLineEdit,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from novelmanager.models.search_rule import SearchRule
from novelmanager.views.theme import METRICS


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

        self.previous_button = QPushButton("上一个", self)
        self.next_button = QPushButton("下一个", self)
        self.replace_all_button = QPushButton("全部替换", self)
        self.close_button = QPushButton("关闭", self)
        self.regex_check = QCheckBox("正则", self)

        find_row = QHBoxLayout()
        find_row.addWidget(self.rule_combo)
        find_row.addWidget(self.find_edit, 1)
        find_row.addWidget(self.previous_button)
        find_row.addWidget(self.next_button)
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
