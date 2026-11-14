"""章节列表模型：章节数据挂在标签上，切换标签时只换模型不重建条目。"""

from PySide6.QtCore import QAbstractListModel, QModelIndex, Qt

from novelmanager.models.chapter import Chapter


class ChapterListModel(QAbstractListModel):
    """一个编辑器标签对应一个实例，章节解析完成后原位更新。"""

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self._chapters: list[Chapter] = []
        self._placeholder = ""

    def set_chapters(self, chapters, *, placeholder: str = "") -> None:
        self.beginResetModel()
        self._chapters = list(chapters)
        self._placeholder = placeholder
        self.endResetModel()

    def count(self) -> int:
        return len(self._chapters)

    def chapter_at(self, row: int) -> Chapter | None:
        if 0 <= row < len(self._chapters):
            return self._chapters[row]
        return None

    def rowCount(self, parent=QModelIndex()) -> int:
        if parent.isValid():
            return 0
        if self._chapters:
            return len(self._chapters)
        return 1 if self._placeholder else 0

    def data(self, index, role=Qt.ItemDataRole.DisplayRole):
        if not index.isValid():
            return None
        row = index.row()
        if not 0 <= row < len(self._chapters):
            if role == Qt.ItemDataRole.DisplayRole:
                return self._placeholder
            if role == Qt.ItemDataRole.TextAlignmentRole:
                return Qt.AlignmentFlag.AlignCenter
            return None
        chapter = self._chapters[row]
        if role == Qt.ItemDataRole.DisplayRole:
            return chapter.title
        if role == Qt.ItemDataRole.ToolTipRole:
            return f"第 {chapter.line} 行"
        if role == Qt.ItemDataRole.UserRole:
            return chapter.line
        return None

    def flags(self, index):
        # 占位行不可选中，避免点击后被当成章节。
        if not index.isValid() or not 0 <= index.row() < len(self._chapters):
            return Qt.ItemFlag.NoItemFlags
        return Qt.ItemFlag.ItemIsEnabled | Qt.ItemFlag.ItemIsSelectable
