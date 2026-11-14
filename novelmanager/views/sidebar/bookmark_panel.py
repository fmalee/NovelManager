"""书签面板：添加、删除与跳转书签。"""

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QHBoxLayout,
    QLabel,
    QListWidget,
    QListWidgetItem,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from novelmanager.models.bookmark import Bookmark


class BookmarkPanel(QWidget):
    add_requested = Signal()
    remove_requested = Signal(int)
    bookmark_activated = Signal(int)

    def __init__(self, parent=None) -> None:
        super().__init__(parent)

        title = QLabel("书签", self)
        self.list = QListWidget(self)
        self.list.setAlternatingRowColors(True)

        self.add_button = QPushButton("添加", self)
        self.remove_button = QPushButton("删除", self)
        self.remove_button.setEnabled(False)

        buttons = QHBoxLayout()
        buttons.addWidget(self.add_button)
        buttons.addWidget(self.remove_button)
        buttons.addStretch(1)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(4, 4, 4, 4)
        layout.setSpacing(4)
        layout.addWidget(title)
        layout.addWidget(self.list, 1)
        layout.addLayout(buttons)

        self.add_button.clicked.connect(self.add_requested.emit)
        self.remove_button.clicked.connect(self._emit_remove)
        self.list.itemClicked.connect(self._emit_activation)
        self.list.itemActivated.connect(self._emit_activation)
        self.list.itemSelectionChanged.connect(self._sync_remove_button)

    def set_bookmarks(self, bookmarks: list[Bookmark]) -> None:
        self.list.clear()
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
            self.remove_requested.emit(item.data(Qt.ItemDataRole.UserRole))

    def _emit_activation(self, item: QListWidgetItem) -> None:
        self.bookmark_activated.emit(item.data(Qt.ItemDataRole.UserRole))

    def _sync_remove_button(self) -> None:
        self.remove_button.setEnabled(self.list.currentItem() is not None)
