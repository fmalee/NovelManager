"""编辑器区域：多标签容器，负责新建与切换标签页。"""

from PySide6.QtWidgets import QTabWidget

from novelmanager.models.document import Document
from novelmanager.views.editor.editor_widget import EditorWidget


class EditorArea(QTabWidget):
    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self.setDocumentMode(True)
        self.setMovable(True)
        self.setTabsClosable(True)
        self._untitled_count = 0
        self._titles: dict[EditorWidget, str] = {}

    def new_tab(self, document: Document | None = None) -> EditorWidget:
        document = document or Document()
        editor = EditorWidget(document, self)
        title = self._tab_title(document)
        self._titles[editor] = title
        index = self.addTab(editor, title)
        editor.document().modificationChanged.connect(
            lambda _modified, target=editor: self._apply_tab_text(target)
        )
        self.setCurrentIndex(index)
        editor.setFocus()
        return editor

    def current_editor(self) -> EditorWidget | None:
        widget = self.currentWidget()
        return widget if isinstance(widget, EditorWidget) else None

    def set_tab_title(self, editor: EditorWidget, title: str) -> None:
        self._titles[editor] = title
        self._apply_tab_text(editor)

    def tab_title(self, editor: EditorWidget) -> str:
        return self._titles.get(editor, "")

    def _apply_tab_text(self, editor: EditorWidget) -> None:
        index = self.indexOf(editor)
        if index < 0:
            return
        title = self._titles.get(editor, "")
        if editor.document().isModified():
            title = f"{title} ●"
        self.setTabText(index, title)

    def _tab_title(self, document: Document) -> str:
        if document.path is not None:
            return document.title
        self._untitled_count += 1
        return f"未命名 {self._untitled_count}"
