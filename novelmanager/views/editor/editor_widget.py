"""编辑器控件：QPlainTextEdit 子类，承载阅读与编辑的基础行为。"""

from PySide6.QtCore import QPoint, QRegularExpression, Qt, Signal
from PySide6.QtGui import QColor, QTextCharFormat, QTextCursor
from PySide6.QtWidgets import QPlainTextEdit, QTextEdit

from novelmanager.constants import DEFAULT_INDENT
from novelmanager.models.document import Document

# 视为缩进的行首字符：半角空格、制表符、全角空格。
_INDENT_CHARS = " \t\u3000"

# 单次最多高亮的可见区域匹配数，避免极端正则拖慢重绘。
_MAX_HIGHLIGHTS = 1000


class EditorWidget(QPlainTextEdit):
    page_requested = Signal(int)

    def __init__(self, document: Document | None = None, parent=None) -> None:
        super().__init__(parent)
        self.document_state = document if document is not None else Document()
        self._search_regex: QRegularExpression | None = None
        self._locked = False

        self.verticalScrollBar().valueChanged.connect(self._refresh_search_highlights)
        self.textChanged.connect(self._refresh_search_highlights)

    def keyPressEvent(self, event) -> None:
        if self._locked:
            if event.key() == Qt.Key.Key_Space:
                backward = bool(event.modifiers() & Qt.KeyboardModifier.ShiftModifier)
                self.page_requested.emit(-1 if backward else 1)
                event.accept()
                return
            # 只读状态下其余按键交给基类处理，避免绕过程序化修改文本。
            super().keyPressEvent(event)
            return
        if event.key() in (Qt.Key_Return, Qt.Key_Enter):
            self._newline_with_indent()
            return
        super().keyPressEvent(event)

    def set_locked(self, locked: bool) -> None:
        """锁定只关闭输入，保留光标移动与滚动，供阅读时翻页。"""
        self._locked = locked
        self.setReadOnly(locked)

    def load_text(self, text: str) -> None:
        """一次性批量载入文本，避免逐段插入的重排开销。"""
        self.setUpdatesEnabled(False)
        try:
            self.setPlainText(text)
            self.document().clearUndoRedoStacks()
        finally:
            self.setUpdatesEnabled(True)
        self.moveCursor(QTextCursor.MoveOperation.Start)

    def replace_text_undoable(self, text: str) -> None:
        """整体替换文本，同时保留撤销记录。"""
        cursor = QTextCursor(self.document())
        cursor.beginEditBlock()
        cursor.select(QTextCursor.SelectionType.Document)
        cursor.insertText(text)
        cursor.endEditBlock()
        self.document().setModified(True)
        self.moveCursor(QTextCursor.MoveOperation.Start)

    def replace_range(self, start: int, end: int, replacement: str) -> None:
        """替换字符区间并按位移还原光标，保持撤销栈可用。"""
        cursor = self.textCursor()
        anchor = cursor.anchor()
        position = cursor.position()

        edit = QTextCursor(self.document())
        edit.beginEditBlock()
        edit.setPosition(start)
        edit.setPosition(end, QTextCursor.MoveMode.KeepAnchor)
        edit.insertText(replacement)
        edit.endEditBlock()

        delta = len(replacement) - (end - start)

        def remap(value: int) -> int:
            if value <= start:
                return value
            if value >= end:
                return value + delta
            # 光标原本落在被替换区间内，放到新内容末尾。
            return start + len(replacement)

        restored = QTextCursor(self.document())
        restored.setPosition(remap(anchor))
        restored.setPosition(remap(position), QTextCursor.MoveMode.KeepAnchor)
        self.setTextCursor(restored)

    def set_search_pattern(self, pattern: str, use_regex: bool) -> None:
        if not pattern:
            self.clear_search_highlight()
            return
        source = pattern if use_regex else QRegularExpression.escape(pattern)
        regex = QRegularExpression(source, QRegularExpression.PatternOption.MultilineOption)
        if not regex.isValid():
            self.clear_search_highlight()
            return
        self._search_regex = regex
        self._refresh_search_highlights()

    def clear_search_highlight(self) -> None:
        self._search_regex = None
        self.setExtraSelections([])

    def _refresh_search_highlights(self) -> None:
        """只高亮当前可见区域，避免大文件全量扫描拖慢滚动。"""
        regex = self._search_regex
        if regex is None:
            return

        start, end = self._visible_range()
        if end <= start:
            self.setExtraSelections([])
            return

        visible_text = self._range_text(start, end)
        fmt = QTextCharFormat()
        fmt.setBackground(QColor(255, 200, 60, 110))

        selections: list[QTextEdit.ExtraSelection] = []
        match = regex.globalMatch(visible_text)
        while match.hasNext() and len(selections) < _MAX_HIGHLIGHTS:
            item = match.next()
            length = item.capturedLength()
            if length <= 0:
                continue
            cursor = QTextCursor(self.document())
            cursor.setPosition(start + item.capturedStart())
            cursor.setPosition(
                start + item.capturedStart() + length, QTextCursor.MoveMode.KeepAnchor
            )
            selection = QTextEdit.ExtraSelection()
            selection.cursor = cursor
            selection.format = fmt
            selections.append(selection)

        self.setExtraSelections(selections)

    def _visible_range(self) -> tuple[int, int]:
        top = self.cursorForPosition(QPoint(0, 0)).block()
        bottom = self.cursorForPosition(
            QPoint(self.viewport().width(), self.viewport().height())
        ).block()
        end = bottom.position() + max(bottom.length() - 1, 0)
        return top.position(), end

    def _range_text(self, start: int, end: int) -> str:
        cursor = QTextCursor(self.document())
        cursor.setPosition(start)
        cursor.setPosition(end, QTextCursor.MoveMode.KeepAnchor)
        return cursor.selection().toPlainText()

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
