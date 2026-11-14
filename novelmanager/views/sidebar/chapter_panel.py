"""章节面板：展示提取结果，点击条目请求跳转。"""

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import QLabel, QListWidget, QListWidgetItem, QVBoxLayout, QWidget

from novelmanager.models.chapter import Chapter


class ChapterPanel(QWidget):
    chapter_activated = Signal(int)

    def __init__(self, parent=None) -> None:
        super().__init__(parent)

        self.title = QLabel("章节", self)
        self.list = QListWidget(self)
        self.list.setAlternatingRowColors(True)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(4, 4, 4, 4)
        layout.setSpacing(4)
        layout.addWidget(self.title)
        layout.addWidget(self.list, 1)

        self.list.itemClicked.connect(self._emit_activation)
        self.list.itemActivated.connect(self._emit_activation)

    def set_chapters(self, chapters: list[Chapter]) -> None:
        self.title.setText(f"章节（{len(chapters)}）" if chapters else "章节")
        self.list.clear()
        for chapter in chapters:
            item = QListWidgetItem(chapter.title)
            item.setData(Qt.ItemDataRole.UserRole, chapter.line)
            item.setToolTip(f"第 {chapter.line} 行")
            self.list.addItem(item)

    def _emit_activation(self, item: QListWidgetItem) -> None:
        self.chapter_activated.emit(item.data(Qt.ItemDataRole.UserRole))
