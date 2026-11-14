"""编辑器交互：打开、异步加载与保存文本文件。"""

from pathlib import Path

from PySide6.QtCore import QObject, QStandardPaths, QThread, Signal
from PySide6.QtWidgets import QFileDialog, QMessageBox

from novelmanager.constants import WORK_ENCODING
from novelmanager.models.document import Document
from novelmanager.services import text_codec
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


class EditorController(QObject):
    def __init__(self, window: MainWindow, parent: QObject | None = None) -> None:
        super().__init__(parent)
        self.window = window
        self.area = window.editor_area
        self._last_dir = (
            QStandardPaths.writableLocation(QStandardPaths.StandardLocation.DocumentsLocation)
            or str(Path.home())
        )

        window.open_requested.connect(self.open_file_dialog)
        window.save_requested.connect(self.save_current)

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
