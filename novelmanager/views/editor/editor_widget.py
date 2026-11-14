"""编辑器控件：QPlainTextEdit 子类，承载阅读与编辑的基础行为。"""

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QPlainTextEdit

from novelmanager.constants import DEFAULT_INDENT

# 视为缩进的行首字符：半角空格、制表符、全角空格。
_INDENT_CHARS = " \t\u3000"


class EditorWidget(QPlainTextEdit):
    def __init__(self, parent=None) -> None:
        super().__init__(parent)

    def keyPressEvent(self, event) -> None:
        if event.key() in (Qt.Key_Return, Qt.Key_Enter):
            self._newline_with_indent()
            return
        super().keyPressEvent(event)

    def _newline_with_indent(self) -> None:
        """换行后沿用当前行缩进，无缩进时使用默认的两个全角空格。"""
        cursor = self.textCursor()
        text = cursor.block().text()
        indent = text[: len(text) - len(text.lstrip(_INDENT_CHARS))] or DEFAULT_INDENT

        cursor.beginEditBlock()
        cursor.insertText("\n" + indent)
        cursor.endEditBlock()
        self.setTextCursor(cursor)
        self.ensureCursorVisible()
