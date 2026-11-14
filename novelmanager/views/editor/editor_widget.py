"""编辑器控件：QPlainTextEdit 子类，承载阅读与编辑的基础行为。"""

from PySide6.QtCore import Qt
from PySide6.QtGui import QTextCursor
from PySide6.QtWidgets import QPlainTextEdit

from novelmanager.constants import DEFAULT_INDENT
from novelmanager.models.document import Document

# 视为缩进的行首字符：半角空格、制表符、全角空格。
_INDENT_CHARS = " \t\u3000"


class EditorWidget(QPlainTextEdit):
    def __init__(self, document: Document | None = None, parent=None) -> None:
        super().__init__(parent)
        self.document_state = document if document is not None else Document()

    def keyPressEvent(self, event) -> None:
        if event.key() in (Qt.Key_Return, Qt.Key_Enter):
            self._newline_with_indent()
            return
        super().keyPressEvent(event)

    def load_text(self, text: str) -> None:
        """一次性批量载入文本，避免逐段插入的重排开销。"""
        self.setUpdatesEnabled(False)
        try:
            self.setPlainText(text)
            self.document().clearUndoRedoStacks()
        finally:
            self.setUpdatesEnabled(True)
        self.moveCursor(QTextCursor.MoveOperation.Start)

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
