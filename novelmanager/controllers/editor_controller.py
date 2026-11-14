"""编辑器交互：文件读写、查找替换与编辑器状态编排。"""

import re
from pathlib import Path

from PySide6.QtCore import (
    QCoreApplication,
    QObject,
    QPoint,
    QStandardPaths,
    QThread,
    QTimer,
    Signal,
)
from PySide6.QtGui import QTextCursor
from PySide6.QtWidgets import QFileDialog, QMessageBox

from novelmanager.constants import WORK_ENCODING
from novelmanager.models.bookmark import Bookmark
from novelmanager.models.chapter import Chapter
from novelmanager.models.document import Document
from novelmanager.services import bookmark_repository, chapter_parser, search, text_codec, tidy
from novelmanager.views.editor.editor_widget import EditorWidget
from novelmanager.views.main_window import MainWindow


class _LoadThread(QThread):
    """在后台读取并解码文件，避免几十 MB 的文本阻塞界面。"""

    loaded = Signal(str, str)
    failed = Signal(str)

    def __init__(self, path: Path, parent: QObject | None = None) -> None:
        super().__init__(parent)
        self._path = path

    def run(self) -> None:
        try:
            result = text_codec.read_text(self._path)
        except OSError as exc:
            self.failed.emit(f"无法读取文件：{exc}")
            return
        self.loaded.emit(result.text, result.encoding)


class _TidyThread(QThread):
    """在后台整理文本，避免大文件正则处理冻结界面。"""

    finished_text = Signal(str)
    failed = Signal(str)

    def __init__(self, text: str, parent: QObject | None = None) -> None:
        super().__init__(parent)
        self._text = text

    def run(self) -> None:
        try:
            result = tidy.tidy_text(self._text)
        except Exception as exc:  # 线程内异常无法向调用方抛出，转成信号提示。
            self.failed.emit(f"整理失败：{exc}")
            return
        self.finished_text.emit(result)


class _ChapterThread(QThread):
    """在后台提取章节，避免十几 MB 的文件解析时卡住界面。"""

    parsed = Signal(object)

    def __init__(self, text: str, parent: QObject | None = None) -> None:
        super().__init__(parent)
        self._text = text

    def run(self) -> None:
        self.parsed.emit(chapter_parser.parse_chapters(self._text))


class EditorController(QObject):
    def __init__(self, window: MainWindow, parent: QObject | None = None) -> None:
        super().__init__(parent)
        self.window = window
        self.area = window.editor_area
        self.find_bar = window.find_bar
        self.chapter_panel = window.chapter_panel
        self.bookmark_panel = window.bookmark_panel
        self._block_counts: dict[EditorWidget, int] = {}
        self._tracked_editors: set[EditorWidget] = set()
        self._dirty_bookmark_editors: set[EditorWidget] = set()
        self._locked = False
        self._bookmark_timer = QTimer(self)
        self._bookmark_timer.setSingleShot(True)
        self._bookmark_timer.setInterval(800)
        self._bookmark_timer.timeout.connect(self._flush_bookmarks)
        app = QCoreApplication.instance()
        if app is not None:
            app.aboutToQuit.connect(self._flush_bookmarks)
        self._last_dir = (
            QStandardPaths.writableLocation(QStandardPaths.StandardLocation.DocumentsLocation)
            or str(Path.home())
        )

        window.open_requested.connect(self.open_file_dialog)
        window.save_requested.connect(self.save_current)
        window.find_requested.connect(self.show_find_bar)
        window.tidy_requested.connect(self.tidy_current)
        window.lock_toggled.connect(self.set_locked)

        self.find_bar.find_next_requested.connect(self.find_next)
        self.find_bar.find_previous_requested.connect(self.find_previous)
        self.find_bar.replace_all_requested.connect(self.replace_all)
        self.find_bar.pattern_changed.connect(lambda _text: self._apply_search_highlight())
        self.find_bar.closed.connect(self.close_find_bar)
        self.area.currentChanged.connect(lambda _index: self._apply_search_highlight())
        self.area.currentChanged.connect(lambda _index: self._refresh_sidebar())
        self.area.currentChanged.connect(lambda _index: self._flush_bookmarks())

        self.chapter_panel.chapter_activated.connect(self._jump_to_line)
        self.bookmark_panel.bookmark_activated.connect(self._jump_to_line)
        self.bookmark_panel.add_requested.connect(self.add_bookmark)
        self.bookmark_panel.remove_requested.connect(self.remove_bookmark)

    def new_tab(self) -> EditorWidget:
        editor = self.area.new_tab()
        self._track_editor(editor)
        return editor

    def open_file_dialog(self) -> None:
        path_str, _ = QFileDialog.getOpenFileName(
            self.window,
            "打开小说",
            self._last_dir,
            "文本文件 (*.txt);;所有文件 (*)",
        )
        if path_str:
            self.open_path(Path(path_str))

    def open_path(self, path: Path) -> None:
        path = path.resolve()
        self._last_dir = str(path.parent)
        self.window.statusBar().showMessage(f"正在打开 {path.name}…")

        thread = _LoadThread(path, self)
        thread.loaded.connect(lambda text, encoding: self._on_loaded(path, text, encoding))
        thread.failed.connect(self._on_load_failed)
        thread.finished.connect(thread.deleteLater)
        thread.start()

    def save_current(self) -> None:
        editor = self.area.current_editor()
        if editor is None:
            return
        document = editor.document_state
        if document.path is None and not self._ask_save_path(document):
            return
        if not self._write(editor):
            return
        self._dirty_bookmark_editors.discard(editor)
        if not self._dirty_bookmark_editors:
            self._bookmark_timer.stop()
        if document.path is not None:
            # 保存时统一回写，首次保存也借此把会话内书签纳入数据库。
            bookmark_repository.replace_bookmarks(document.path, document.bookmarks)

    def show_find_bar(self) -> None:
        editor = self.area.current_editor()
        if editor is None:
            return
        cursor = editor.textCursor()
        if cursor.hasSelection():
            selected = cursor.selectedText().replace("\u2029", "\n")
            self.find_bar.set_find_text(selected)
        self.find_bar.show()
        self.find_bar.focus_find()
        self._apply_search_highlight()

    def close_find_bar(self) -> None:
        self.find_bar.hide()
        for index in range(self.area.count()):
            widget = self.area.widget(index)
            if isinstance(widget, EditorWidget):
                widget.clear_search_highlight()

    def find_next(self) -> None:
        self._find(forward=True)

    def find_previous(self) -> None:
        self._find(forward=False)

    def replace_all(self) -> None:
        editor = self.area.current_editor()
        pattern = self.find_bar.find_text()
        if editor is None or not pattern:
            return
        if self._locked:
            self.window.statusBar().showMessage("已锁定，无法替换文本", 3000)
            return

        try:
            new_text, count = search.replace_all(
                editor.toPlainText(),
                pattern,
                self.find_bar.replace_text(),
                self.find_bar.use_regex(),
            )
        except re.error as exc:
            self.window.statusBar().showMessage(f"正则表达式无效：{exc}", 5000)
            return
        if count == 0:
            self.window.statusBar().showMessage("未找到匹配", 3000)
            return

        editor.load_text(new_text)
        self._block_counts[editor] = editor.blockCount()
        editor.document().setModified(True)
        self._apply_search_highlight()
        self.window.statusBar().showMessage(f"已替换 {count} 处", 5000)

    def _find(self, forward: bool) -> None:
        editor = self.area.current_editor()
        pattern = self.find_bar.find_text()
        if editor is None or not pattern:
            return

        text = editor.toPlainText()
        cursor = editor.textCursor()
        try:
            if forward:
                span = search.find_next(
                    text, pattern, self.find_bar.use_regex(), cursor.selectionEnd()
                )
            else:
                span = search.find_previous(
                    text, pattern, self.find_bar.use_regex(), cursor.selectionStart()
                )
        except re.error as exc:
            self.window.statusBar().showMessage(f"正则表达式无效：{exc}", 5000)
            return
        if span is None:
            self.window.statusBar().showMessage("未找到匹配", 3000)
            return

        target = QTextCursor(editor.document())
        target.setPosition(span[0])
        target.setPosition(span[1], QTextCursor.MoveMode.KeepAnchor)
        editor.setTextCursor(target)
        editor.centerCursor()

    def _apply_search_highlight(self) -> None:
        editor = self.area.current_editor()
        if editor is None:
            return
        if not self.find_bar.isVisible():
            editor.clear_search_highlight()
            return
        editor.set_search_pattern(self.find_bar.find_text(), self.find_bar.use_regex())

    def tidy_current(self) -> None:
        editor = self.area.current_editor()
        if editor is None:
            return
        if self._locked:
            self.window.statusBar().showMessage("已锁定，无法整理文本", 3000)
            return
        text = editor.toPlainText()
        if not text:
            self.window.statusBar().showMessage("当前文档为空，无需整理", 3000)
            return

        self.window.tidy_action.setEnabled(False)
        self.window.statusBar().showMessage("正在整理…")
        thread = _TidyThread(text, self)
        thread.finished_text.connect(
            lambda new_text: self._on_tidy_finished(editor, text, new_text)
        )
        thread.failed.connect(self._on_tidy_failed)
        thread.finished.connect(thread.deleteLater)
        thread.start()

    def _on_tidy_finished(self, editor: EditorWidget, original: str, new_text: str) -> None:
        self.window.tidy_action.setEnabled(True)
        if self.area.indexOf(editor) < 0:
            self.window.statusBar().showMessage("文档已关闭，整理结果未应用", 5000)
            return
        if editor.toPlainText() != original:
            self.window.statusBar().showMessage("整理期间文本已修改，结果未应用", 5000)
            return

        editor.document_state.encoding = WORK_ENCODING
        if new_text == original:
            self.window.statusBar().showMessage("文本无需整理", 3000)
            return

        editor.replace_text_undoable(new_text)
        self._block_counts[editor] = editor.blockCount()
        self._apply_search_highlight()
        self.window.statusBar().showMessage("已整理完成，可用撤销恢复", 5000)

    def _on_tidy_failed(self, message: str) -> None:
        self.window.tidy_action.setEnabled(True)
        self.window.statusBar().showMessage(message, 5000)

    def set_locked(self, locked: bool) -> None:
        self._locked = locked
        for index in range(self.area.count()):
            widget = self.area.widget(index)
            if isinstance(widget, EditorWidget):
                widget.set_locked(locked)
        self.window.set_locked(locked)
        if locked:
            editor = self.area.current_editor()
            if editor is not None:
                editor.setFocus()

    def _page(self, direction: int) -> None:
        """按视口可见行数翻页，并把光标带到新页顶部，避免停在不可见位置。"""
        editor = self.area.current_editor()
        if editor is None:
            return

        top = editor.cursorForPosition(QPoint(0, 0)).blockNumber()
        bottom = editor.cursorForPosition(
            QPoint(0, editor.viewport().height() - 1)
        ).blockNumber()
        page_lines = max(1, bottom - top)
        target = max(0, min(editor.blockCount() - 1, top + direction * page_lines))

        # QPlainTextEdit 的垂直滚动条以行（块）为单位。
        editor.verticalScrollBar().setValue(target)
        cursor = QTextCursor(editor.document().findBlockByNumber(target))
        editor.setTextCursor(cursor)
        line = target + 1
        editor.document_state.progress_line = line
        self.window.statusBar().showMessage(f"阅读到第 {line} 行", 2000)

    def _track_editor(self, editor: EditorWidget) -> None:
        if editor not in self._tracked_editors:
            self._tracked_editors.add(editor)
            editor.document().contentsChange.connect(
                lambda position, removed, added, target=editor: self._on_contents_change(
                    target, position, removed, added
                )
            )
            editor.page_requested.connect(self._page)
        editor.set_locked(self._locked)
        self._block_counts[editor] = editor.blockCount()

    def _refresh_sidebar(self) -> None:
        editor = self.area.current_editor()
        if editor is None:
            self.chapter_panel.set_chapters([])
            self.bookmark_panel.set_bookmarks([])
            return
        self._block_counts[editor] = editor.blockCount()
        document = editor.document_state
        self.chapter_panel.set_chapters(document.chapters)
        self.bookmark_panel.set_bookmarks(document.bookmarks)

    def _start_chapter_parse(self, editor: EditorWidget) -> None:
        thread = _ChapterThread(editor.toPlainText(), self)
        thread.parsed.connect(
            lambda chapters, target=editor: self._on_chapters_parsed(target, chapters)
        )
        thread.finished.connect(thread.deleteLater)
        thread.start()

    def _on_chapters_parsed(self, editor: EditorWidget, chapters: list[Chapter]) -> None:
        if self.area.indexOf(editor) < 0:
            return
        editor.document_state.chapters = chapters
        if editor is self.area.current_editor():
            self.chapter_panel.set_chapters(chapters)
            self.window.statusBar().showMessage(f"已提取 {len(chapters)} 个章节", 4000)

    def add_bookmark(self) -> None:
        editor = self.area.current_editor()
        if editor is None:
            return
        cursor = editor.textCursor()
        line = cursor.blockNumber() + 1
        document = editor.document_state
        if any(bookmark.line == line for bookmark in document.bookmarks):
            self.window.statusBar().showMessage("该行已有书签", 3000)
            return
        note = cursor.block().text().strip()[:40]
        document.bookmarks.append(Bookmark(line=line, note=note))
        document.bookmarks.sort(key=lambda bookmark: bookmark.line)
        if document.path is not None:
            bookmark_repository.add_bookmark(document.path, line, note)
        self.bookmark_panel.set_bookmarks(document.bookmarks)

    def remove_bookmark(self, line: int) -> None:
        editor = self.area.current_editor()
        if editor is None:
            return
        document = editor.document_state
        document.bookmarks = [
            bookmark for bookmark in document.bookmarks if bookmark.line != line
        ]
        if document.path is not None:
            bookmark_repository.remove_bookmark(document.path, line)
        self.bookmark_panel.set_bookmarks(document.bookmarks)

    def _jump_to_line(self, line: int) -> None:
        editor = self.area.current_editor()
        if editor is None:
            return
        block = editor.document().findBlockByNumber(max(0, line - 1))
        if not block.isValid():
            return
        editor.setTextCursor(QTextCursor(block))
        editor.centerCursor()
        editor.setFocus()

    def _mark_bookmarks_dirty(self, editor: EditorWidget) -> None:
        """标记书签行号已漂移；未保存文档没有稳定身份，保持只在内存中。"""
        if editor.document_state.path is None:
            return
        self._dirty_bookmark_editors.add(editor)
        self._bookmark_timer.start()

    def _flush_bookmarks(self) -> None:
        self._bookmark_timer.stop()
        pending = list(self._dirty_bookmark_editors)
        self._dirty_bookmark_editors.clear()
        for editor in pending:
            document = editor.document_state
            if document.path is None:
                continue
            bookmark_repository.replace_bookmarks(document.path, document.bookmarks)

    def _on_contents_change(self, editor: EditorWidget, position: int, removed: int, added: int) -> None:
        """按行差量平移书签，避免大段插入或删除后书签全部失效。"""
        previous = self._block_counts.get(editor)
        current = editor.blockCount()
        self._block_counts[editor] = current
        document = editor.document_state
        if previous is None or not document.bookmarks:
            return

        delta = current - previous
        if delta == 0:
            return

        changed_line = editor.document().findBlock(position).blockNumber() + 1
        removed_lines = max(0, -delta)
        adjusted: list[Bookmark] = []
        for bookmark in document.bookmarks:
            if bookmark.line < changed_line:
                adjusted.append(bookmark)
            elif delta > 0:
                adjusted.append(Bookmark(bookmark.line + delta, bookmark.note))
            elif bookmark.line > changed_line + removed_lines:
                adjusted.append(Bookmark(bookmark.line + delta, bookmark.note))

        # 平移后可能落到同一行，按行号去重，避免触发数据库唯一约束。
        unique: list[Bookmark] = []
        seen: set[int] = set()
        for bookmark in adjusted:
            if bookmark.line in seen:
                continue
            seen.add(bookmark.line)
            unique.append(bookmark)

        if unique == document.bookmarks:
            return
        document.bookmarks = unique
        if editor is self.area.current_editor():
            self.bookmark_panel.set_bookmarks(document.bookmarks)
        self._mark_bookmarks_dirty(editor)

    def _ask_save_path(self, document: Document) -> bool:
        suggested = str(Path(self._last_dir) / "未命名.txt")
        path_str, _ = QFileDialog.getSaveFileName(
            self.window,
            "保存小说",
            suggested,
            "文本文件 (*.txt)",
        )
        if not path_str:
            return False

        path = Path(path_str)
        if not path.suffix:
            path = path.with_name(path.name + ".txt")
        document.path = path
        return True

    def _write(self, editor: EditorWidget) -> bool:
        document = editor.document_state
        path = document.path
        if path is None:
            return False
        try:
            text_codec.write_text(path, editor.toPlainText())
        except OSError as exc:
            QMessageBox.warning(self.window, "保存失败", f"无法写入文件：{exc}")
            return False

        document.encoding = WORK_ENCODING
        editor.document().setModified(False)
        self._last_dir = str(path.parent)
        self.area.set_tab_title(editor, path.name)
        self.window.statusBar().showMessage(f"已保存 {path.name}", 5000)
        return True

    def _on_loaded(self, path: Path, text: str, encoding: str) -> None:
        document = Document(path=path, encoding=encoding)
        editor = self.area.new_tab(document)
        editor.load_text(text)
        self._track_editor(editor)
        document.bookmarks = [
            bookmark
            for bookmark in bookmark_repository.list_bookmarks(path)
            if bookmark.line <= editor.blockCount()
        ]
        self._refresh_sidebar()
        self._start_chapter_parse(editor)
        self.window.statusBar().showMessage(
            f"已打开 {path.name}（编码：{encoding.upper()}）", 5000
        )

    def _on_load_failed(self, message: str) -> None:
        self.window.statusBar().clearMessage()
        QMessageBox.warning(self.window, "打开失败", message)
