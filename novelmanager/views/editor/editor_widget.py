"""编辑器控件：QPlainTextEdit 子类，承载阅读与编辑的基础行为。"""

from PySide6.QtCore import QPoint, QRegularExpression, Qt, Signal
from PySide6.QtGui import QFont, QTextBlockFormat, QTextCharFormat, QTextCursor
from PySide6.QtWidgets import QMenu, QPlainTextEdit, QTextEdit

from novelmanager.constants import DEFAULT_INDENT
from novelmanager.models.document import Document
from novelmanager.views.theme import (
    READING_FAMILIES,
    READING_LINE_HEIGHT,
    READING_MARGIN,
    READING_POINT_SIZE,
)

# 视为缩进的行首字符：半角空格、制表符、全角空格。
_INDENT_CHARS = " \t\u3000"

# 单次最多高亮的可见区域匹配数，避免极端正则拖慢重绘。
_MAX_HIGHLIGHTS = 1000

# PySide6 的 setLineHeight 第二参数只接受 int，不能直接传枚举对象。
_PROPORTIONAL_HEIGHT = QTextBlockFormat.LineHeightTypes.ProportionalHeight.value


def _reading_font() -> QFont:
    """优先中文正文字体，缺失时由 Qt 按顺序回退到系统默认。"""
    font = QFont()
    font.setFamilies(list(READING_FAMILIES))
    font.setStyleHint(QFont.StyleHint.SansSerif)
    font.setPointSizeF(READING_POINT_SIZE)
    return font


class EditorWidget(QPlainTextEdit):
    page_requested = Signal(int)
    # 右键菜单里的「添加书签」，由控制器接到当前文档的书签集合。
    add_bookmark_requested = Signal()
    # 右键「转换」分组里的动作，参数是 tidy_rules 中定义规则 key。
    convert_requested = Signal(str)

    def __init__(self, document: Document | None = None, parent=None) -> None:
        super().__init__(parent)
        self.document_state = document if document is not None else Document()
        self._search_regex: QRegularExpression | None = None
        self._locked = False
        self._loading = False
        self._stream_cursor: QTextCursor | None = None
        self._block_format = QTextBlockFormat()
        self._block_format.setLineHeight(
            READING_LINE_HEIGHT, _PROPORTIONAL_HEIGHT
        )

        self.setFont(_reading_font())
        self.document().setDefaultFont(self.font())
        self.document().setDocumentMargin(READING_MARGIN)
        self.setCursorWidth(2)
        # 空文档也要先套排版，首个段落才能与载入后的文本一致。
        self._apply_reading_format()
        self.document().clearUndoRedoStacks()
        # 套排版会触发 modified，空标签本身不应算作未保存改动。
        self.document().setModified(False)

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
        if self.isReadOnly():
            # 载入中不接受输入，否则会与正在追加的分片交错。
            super().keyPressEvent(event)
            return
        if event.key() in (Qt.Key_Return, Qt.Key_Enter):
            if event.modifiers() & Qt.KeyboardModifier.ShiftModifier:
                # Shift+回车只换行、不带自动缩进，用于写标题行等场景。
                super().keyPressEvent(event)
                return
            self._newline_with_indent()
            return
        super().keyPressEvent(event)

    def set_locked(self, locked: bool) -> None:
        """锁定只关闭输入，保留光标移动与滚动，供阅读时翻页。"""
        self._locked = locked
        self.setReadOnly(locked or self._loading)

    def set_loading(self, loading: bool) -> None:
        """分片载入期间保持只读，避免用户输入与追加的文本交错。"""
        self._loading = loading
        self.setReadOnly(loading or self._locked)

    def is_loading(self) -> bool:
        return self._loading

    def contextMenuEvent(self, event) -> None:
        self._build_context_menu().exec(event.globalPos())

    def _build_context_menu(self) -> QMenu:
        menu = self.createStandardContextMenu()
        menu.addSeparator()
        action = menu.addAction("添加书签")
        action.setEnabled(not self.document().isEmpty())
        action.triggered.connect(self.add_bookmark_requested.emit)

        # 转换类动作单独成组，后续的新转换继续追加在这一组里。
        menu.addSeparator()
        for key, label in (
            ("to_halfwidth", "全角转半角"),
            ("to_traditional", "简体转繁体"),
            ("to_simplified", "繁体转简体"),
        ):
            action = menu.addAction(label)
            action.setEnabled(
                not self.isReadOnly() and not self.document().isEmpty()
            )
            action.triggered.connect(
                lambda _checked=False, name=key: self.convert_requested.emit(name)
            )
        return menu

    def load_text(self, text: str) -> None:
        """一次性批量载入文本，避免逐段插入的重排开销。"""
        self.setUpdatesEnabled(False)
        try:
            self.setPlainText(text)
            self._apply_reading_format()
            self.document().clearUndoRedoStacks()
            # 套排版属于载入动作的一部分，不应把刚打开的文件标成未保存。
            self.document().setModified(False)
        finally:
            self.setUpdatesEnabled(True)
        self.moveCursor(QTextCursor.MoveOperation.Start)

    def begin_stream_load(self, first_text: str) -> None:
        """分片载入的首段：先让首屏可读，其余内容由调用方逐段追加。"""
        self.setUpdatesEnabled(False)
        try:
            self.setPlainText(first_text)
            self._apply_reading_format()
            self.document().clearUndoRedoStacks()
            # 载入属于打开动作，不应把文档标成未保存。
            self.document().setModified(False)
        finally:
            self.setUpdatesEnabled(True)
        self._stream_cursor = QTextCursor(self.document())
        self._stream_cursor.movePosition(QTextCursor.MoveOperation.End)
        self.moveCursor(QTextCursor.MoveOperation.Start)

    def append_stream_chunk(self, text: str) -> None:
        """追加一段文本，只给新增段落套行距，避免整篇重排拖慢载入。"""
        if not text or self._stream_cursor is None:
            return
        self.setUpdatesEnabled(False)
        try:
            start = self.document().characterCount() - 1
            self._stream_cursor.insertText(text)
            formatter = QTextCursor(self.document())
            formatter.setPosition(start)
            formatter.setPosition(
                self.document().characterCount() - 1,
                QTextCursor.MoveMode.KeepAnchor,
            )
            formatter.mergeBlockFormat(self._block_format)
            # 追加分片属于载入动作，若不清掉标记，标签会在载入过程中闪出未保存黑点。
            self.document().setModified(False)
        finally:
            self.setUpdatesEnabled(True)
        self.viewport().update()

    def end_stream_load(self) -> None:
        self._stream_cursor = None
        self.document().clearUndoRedoStacks()
        self.document().setModified(False)

    def replace_text_undoable(self, text: str) -> None:
        """整体替换文本，同时保留撤销记录。"""
        cursor = QTextCursor(self.document())
        cursor.beginEditBlock()
        cursor.select(QTextCursor.SelectionType.Document)
        cursor.insertText(text)
        # 与文本替换合并成同一次编辑，撤销时排版与内容一起回退。
        cursor.select(QTextCursor.SelectionType.Document)
        cursor.mergeBlockFormat(self._block_format)
        cursor.endEditBlock()
        self.document().setModified(True)
        self.moveCursor(QTextCursor.MoveOperation.Start)

    def _apply_reading_format(self) -> None:
        """给全文套统一行距；不改动文字内容与段落结构。"""
        cursor = QTextCursor(self.document())
        cursor.select(QTextCursor.SelectionType.Document)
        cursor.mergeBlockFormat(self._block_format)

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
        # 跟随主题高亮色，深色模式下也不会出现刺眼的固定黄色。
        highlight = self.palette().highlight().color()
        highlight.setAlpha(90)
        fmt.setBackground(highlight)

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
        # 新段落显式沿用阅读行距，避免只在载入时生效。
        cursor.mergeBlockFormat(self._block_format)
        cursor.endEditBlock()
        self.setTextCursor(cursor)
        self.ensureCursorVisible()
