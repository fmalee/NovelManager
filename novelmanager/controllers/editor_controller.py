"""编辑器交互：文件读写、查找替换与编辑器状态编排。"""

import re
from pathlib import Path

from PySide6.QtCore import QObject, QStandardPaths, QThread, Signal
from PySide6.QtGui import QTextCursor
from PySide6.QtWidgets import QFileDialog, QMessageBox

from novelmanager.constants import WORK_ENCODING
from novelmanager.models.document import Document
from novelmanager.services import search, text_codec, tidy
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


class EditorController(QObject):
    def __init__(self, window: MainWindow, parent: QObject | None = None) -> None:
        super().__init__(parent)
        self.window = window
        self.area = window.editor_area
        self.find_bar = window.find_bar
        self._last_dir = (
            QStandardPaths.writableLocation(QStandardPaths.StandardLocation.DocumentsLocation)
            or str(Path.home())
        )

        window.open_requested.connect(self.open_file_dialog)
        window.save_requested.connect(self.save_current)
        window.find_requested.connect(self.show_find_bar)
        window.tidy_requested.connect(self.tidy_current)

        self.find_bar.find_next_requested.connect(self.find_next)
        self.find_bar.find_previous_requested.connect(self.find_previous)
        self.find_bar.replace_all_requested.connect(self.replace_all)
        self.find_bar.pattern_changed.connect(lambda _text: self._apply_search_highlight())
        self.find_bar.closed.connect(self.close_find_bar)
        self.area.currentChanged.connect(lambda _index: self._apply_search_highlight())

    def new_tab(self) -> EditorWidget:
        return self.area.new_tab()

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
        self._write(editor)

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
        self._apply_search_highlight()
        self.window.statusBar().showMessage("已整理完成，可用撤销恢复", 5000)

    def _on_tidy_failed(self, message: str) -> None:
        self.window.tidy_action.setEnabled(True)
        self.window.statusBar().showMessage(message, 5000)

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

    def _write(self, editor: EditorWidget) -> None:
        document = editor.document_state
        path = document.path
        if path is None:
            return
        try:
            text_codec.write_text(path, editor.toPlainText())
        except OSError as exc:
            QMessageBox.warning(self.window, "保存失败", f"无法写入文件：{exc}")
            return

        document.encoding = WORK_ENCODING
        editor.document().setModified(False)
        self._last_dir = str(path.parent)
        self.area.set_tab_title(editor, path.name)
        self.window.statusBar().showMessage(f"已保存 {path.name}", 5000)

    def _on_loaded(self, path: Path, text: str, encoding: str) -> None:
        editor = self.area.new_tab(Document(path=path, encoding=encoding))
        editor.load_text(text)
        self.window.statusBar().showMessage(
            f"已打开 {path.name}（编码：{encoding.upper()}）", 5000
        )

    def _on_load_failed(self, message: str) -> None:
        self.window.statusBar().clearMessage()
        QMessageBox.warning(self.window, "打开失败", message)
