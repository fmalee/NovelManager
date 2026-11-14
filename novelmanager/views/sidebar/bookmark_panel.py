"""书签面板：添加、删除与跳转书签。"""

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QHBoxLayout,
    QListWidget,
    QListWidgetItem,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from novelmanager.models.bookmark import Bookmark
from novelmanager.views.widgets.section_title import SectionTitle


class BookmarkPanel(QWidget):
    add_requested = Signal()
    remove_requested = Signal(int)
    bookmark_activated = Signal(int)

    def __init__(self, parent=None) -> None:
        super().__init__(parent)

        self.title = SectionTitle("书签", self)
        self.list = QListWidget(self)
        self.list.setAlternatingRowColors(True)
        self.list.setStyleSheet("QListWidget::item { padding: 3px 2px; }")

        self.add_button = QPushButton("添加", self)
        self.remove_button = QPushButton("删除", self)
        self.remove_button.setEnabled(False)

        buttons = QHBoxLayout()
        buttons.setSpacing(6)
        buttons.addWidget(self.add_button)
        buttons.addWidget(self.remove_button)
        buttons.addStretch(1)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(6, 6, 6, 6)
        layout.setSpacing(6)
        layout.addWidget(self.title)
        layout.addWidget(self.list, 1)
        layout.addLayout(buttons)

        self.add_button.clicked.connect(self.add_requested.emit)
        self.remove_button.clicked.connect(self._emit_remove)
        self.list.itemClicked.connect(self._emit_activation)
        self.list.itemActivated.connect(self._emit_activation)
        self.list.itemSelectionChanged.connect(self._sync_remove_button)

    def set_bookmarks(self, bookmarks: list[Bookmark]) -> None:
        self.title.setText(f"书签（{len(bookmarks)}）" if bookmarks else "书签")
        self.list.clear()
        if not bookmarks:
            placeholder = QListWidgetItem("暂无书签")
            placeholder.setFlags(Qt.ItemFlag.NoItemFlags)
            placeholder.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
            self.list.addItem(placeholder)
        for bookmark in bookmarks:
            item = QListWidgetItem(f"第 {bookmark.line} 行")
            item.setData(Qt.ItemDataRole.UserRole, bookmark.line)
            if bookmark.note:
                item.setToolTip(bookmark.note)
            self.list.addItem(item)
        self._sync_remove_button()

    def _emit_remove(self) -> None:
        item = self.list.currentItem()
        if item is not None:
            line = item.data(Qt.ItemDataRole.UserRole)
            if line is not None:
                self.remove_requested.emit(line)

    def _emit_activation(self, item: QListWidgetItem) -> None:
        line = item.data(Qt.ItemDataRole.UserRole)
        if line is None:
            return
        self.bookmark_activated.emit(line)

    def _sync_remove_button(self) -> None:
        item = self.list.currentItem()
        self.remove_button.setEnabled(
            item is not None and item.data(Qt.ItemDataRole.UserRole) is not None
        )
