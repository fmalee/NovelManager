"""章节面板：展示提取结果，点击条目请求跳转；数量经信号交给外层标签页显示。"""

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QAbstractItemView,
    QListView,
    QVBoxLayout,
    QWidget,
)

from novelmanager.models.chapter_model import ChapterListModel
from novelmanager.views.theme import METRICS


class ChapterPanel(QWidget):
    chapter_activated = Signal(int)
    count_changed = Signal(int)

    def __init__(self, parent=None) -> None:
        super().__init__(parent)

        self.model = ChapterListModel(self)
        self.model.set_chapters([], placeholder="尚未提取章节")

        self.list = QListView(self)
        self.list.setModel(self.model)
        # 条目高度一致时视图只按需创建可见行，几千章也不会逐个建控件。
        self.list.setUniformItemSizes(True)
        self.list.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        # 长标题由视图省略显示，不出现横向滚动条。
        self.list.setHorizontalScrollBarPolicy(
            Qt.ScrollBarPolicy.ScrollBarAlwaysOff
        )

        layout = QVBoxLayout(self)
        layout.setContentsMargins(
            METRICS.panel_padding,
            METRICS.panel_padding,
            METRICS.panel_padding,
            METRICS.panel_padding,
        )
        layout.setSpacing(METRICS.gap_s)
        layout.addWidget(self.list, 1)

        self.model.modelReset.connect(self._notify_count)
        self.list.clicked.connect(self._emit_activation)
        self.list.activated.connect(self._emit_activation)

    def count(self) -> int:
        return self.model.count()

    def set_model(self, model: ChapterListModel) -> None:
        """切换标签只替换模型；章节条目已按标签缓存，不再全量重建。"""
        if model is self.model:
            return
        self.model.modelReset.disconnect(self._notify_count)
        model.modelReset.connect(self._notify_count)
        self.model = model
        self.list.setModel(model)
        self._notify_count()

    def _notify_count(self) -> None:
        self.count_changed.emit(self.model.count())

    def _emit_activation(self, index) -> None:
        chapter = self.model.chapter_at(index.row())
        if chapter is None:
            return
        self.chapter_activated.emit(chapter.line)
