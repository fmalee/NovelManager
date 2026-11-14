"""章节面板：展示提取结果，点击条目请求跳转。"""

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import QListWidget, QListWidgetItem, QVBoxLayout, QWidget

from novelmanager.models.chapter import Chapter
from novelmanager.views.widgets.section_title import SectionTitle


class ChapterPanel(QWidget):
    chapter_activated = Signal(int)

    def __init__(self, parent=None) -> None:
        super().__init__(parent)

        self.title = SectionTitle("章节", self)
        self.list = QListWidget(self)
        self.list.setAlternatingRowColors(True)
        self.list.setStyleSheet("QListWidget::item { padding: 3px 2px; }")

        layout = QVBoxLayout(self)
        layout.setContentsMargins(6, 6, 6, 6)
        layout.setSpacing(6)
        layout.addWidget(self.title)
        layout.addWidget(self.list, 1)

        self.list.itemClicked.connect(self._emit_activation)
        self.list.itemActivated.connect(self._emit_activation)

    def set_chapters(self, chapters: list[Chapter]) -> None:
        self.title.setText(f"章节（{len(chapters)}）" if chapters else "章节")
        self.list.clear()
        if not chapters:
            self.list.addItem(self._placeholder("尚未提取章节"))
            return
        for chapter in chapters:
            item = QListWidgetItem(chapter.title)
            item.setData(Qt.ItemDataRole.UserRole, chapter.line)
            item.setToolTip(f"第 {chapter.line} 行")
            self.list.addItem(item)

    @staticmethod
    def _placeholder(text: str) -> QListWidgetItem:
        item = QListWidgetItem(text)
        item.setFlags(Qt.ItemFlag.NoItemFlags)
        item.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
        return item

    def _emit_activation(self, item: QListWidgetItem) -> None:
        line = item.data(Qt.ItemDataRole.UserRole)
        if line is None:
            return
        self.chapter_activated.emit(line)
