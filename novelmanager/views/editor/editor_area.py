"""编辑器区域：标签栏 + 阅读区，负责新建、切换与标签状态显示。"""

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import QStackedWidget, QTabBar, QVBoxLayout, QWidget

from novelmanager.models.document import Document
from novelmanager.views.editor.editor_widget import EditorWidget


class EditorArea(QWidget):
    """用 QTabBar 与 QStackedWidget 拼装。

    QTabWidget 无法把控件插到标签栏与正文之间，查找替换栏需要这个位置，
    所以这里自行组合。对外保留原 QTabWidget 的常用方法名，减少调用方改动。
    """

    tabCloseRequested = Signal(int)
    currentChanged = Signal(int)

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self._untitled_count = 0
        self._titles: dict[EditorWidget, str] = {}
        self._editors: list[EditorWidget] = []

        self.tab_bar = QTabBar(self)
        self.tab_bar.setObjectName("editorTabs")
        # 不用 documentMode：macOS 下它会让标签栏底座按系统外观原生绘制，
        # 切换应用主题时不会跟随，浅色主题里会留下一条深色底。
        self.tab_bar.setMovable(True)
        self.tab_bar.setTabsClosable(True)
        self.tab_bar.setElideMode(Qt.TextElideMode.ElideRight)
        self.tab_bar.setUsesScrollButtons(True)
        # 不让单个标签撑满整条标签栏，宽度按标题自适应并以主题的最小宽度兜底。
        self.tab_bar.setExpanding(False)

        self.stack = QStackedWidget(self)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)
        layout.addWidget(self.tab_bar)
        layout.addWidget(self.stack, 1)

        self.tab_bar.tabCloseRequested.connect(self.tabCloseRequested.emit)
        self.tab_bar.currentChanged.connect(self._on_current_changed)
        self.tab_bar.tabMoved.connect(self._on_tab_moved)

    def set_below_tabs_widget(self, widget: QWidget) -> None:
        """把控件插到标签栏与正文之间，用于放置查找替换栏。"""
        self.layout().insertWidget(1, widget)

    def new_tab(self, document: Document | None = None) -> EditorWidget:
        document = document or Document()
        editor = EditorWidget(document, self)
        title = self._tab_title(document)
        self._titles[editor] = title
        self._editors.append(editor)
        self.stack.addWidget(editor)
        index = self.tab_bar.addTab(title)
        editor.document().modificationChanged.connect(
            lambda _modified, target=editor: self._apply_tab_text(target)
        )
        self.setCurrentIndex(index)
        editor.setFocus()
        return editor

    def current_editor(self) -> EditorWidget | None:
        index = self.currentIndex()
        if 0 <= index < len(self._editors):
            return self._editors[index]
        return None

    def set_tab_title(self, editor: EditorWidget, title: str) -> None:
        self._titles[editor] = title
        self._apply_tab_text(editor)

    def tab_title(self, editor: EditorWidget) -> str:
        return self._titles.get(editor, "")

    # 以下为与 QTabWidget 同名的常用接口，维持原有调用方式。
    def count(self) -> int:
        return self.tab_bar.count()

    def widget(self, index: int) -> EditorWidget | None:
        if 0 <= index < len(self._editors):
            return self._editors[index]
        return None

    def indexOf(self, editor: EditorWidget) -> int:
        try:
            return self._editors.index(editor)
        except ValueError:
            return -1

    def currentIndex(self) -> int:
        return self.tab_bar.currentIndex()

    def setCurrentIndex(self, index: int) -> None:
        self.tab_bar.setCurrentIndex(index)

    def currentWidget(self) -> EditorWidget | None:
        return self.current_editor()

    def setCurrentWidget(self, editor: EditorWidget) -> None:
        self.setCurrentIndex(self.indexOf(editor))

    def removeTab(self, index: int) -> None:
        if not 0 <= index < len(self._editors):
            return
        editor = self._editors.pop(index)
        self._titles.pop(editor, None)
        self.stack.removeWidget(editor)
        editor.deleteLater()
        self.tab_bar.removeTab(index)
        self._on_current_changed(self.tab_bar.currentIndex())

    def tabText(self, index: int) -> str:
        return self.tab_bar.tabText(index)

    def tabBar(self) -> QTabBar:
        return self.tab_bar

    def tabsClosable(self) -> bool:
        return self.tab_bar.tabsClosable()

    def moveTab(self, from_index: int, to_index: int) -> None:
        self.tab_bar.moveTab(from_index, to_index)

    def _on_current_changed(self, index: int) -> None:
        if 0 <= index < len(self._editors):
            editor = self._editors[index]
            if self.stack.currentWidget() is not editor:
                self.stack.setCurrentWidget(editor)
        self.currentChanged.emit(index)

    def _on_tab_moved(self, from_index: int, to_index: int) -> None:
        if 0 <= from_index < len(self._editors):
            editor = self._editors.pop(from_index)
            self._editors.insert(to_index, editor)

    def _apply_tab_text(self, editor: EditorWidget) -> None:
        index = self.indexOf(editor)
        if index < 0:
            return
        title = self._titles.get(editor, "")
        if editor.document().isModified():
            title = f"{title} ●"
        self.tab_bar.setTabText(index, title)

    def _tab_title(self, document: Document) -> str:
        if document.path is not None:
            return document.title
        self._untitled_count += 1
        return f"未命名 {self._untitled_count}"
