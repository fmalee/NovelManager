"""编辑器区域：多标签容器，负责新建与切换标签页。"""

from PySide6.QtWidgets import QTabWidget

from novelmanager.views.editor.editor_widget import EditorWidget


class EditorArea(QTabWidget):
    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self.setDocumentMode(True)
        self.setMovable(True)
        self._untitled_count = 0

    def new_tab(self) -> EditorWidget:
        self._untitled_count += 1
        editor = EditorWidget(self)
        index = self.addTab(editor, f"未命名 {self._untitled_count}")
        self.setCurrentIndex(index)
        editor.setFocus()
        return editor
