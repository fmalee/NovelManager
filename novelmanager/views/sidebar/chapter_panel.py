"""章节面板：展示提取结果，点击条目请求跳转。"""

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QAbstractItemView,
    QHBoxLayout,
    QListView,
    QVBoxLayout,
    QWidget,
)

from novelmanager.models.chapter_model import ChapterListModel
from novelmanager.views.theme import METRICS
from novelmanager.views.widgets.section_title import SectionTitle


class ChapterPanel(QWidget):
    chapter_activated = Signal(int)

    def __init__(self, parent=None) -> None:
        super().__init__(parent)

        self.model = ChapterListModel(self)
        self.model.set_chapters([], placeholder="尚未提取章节")

        self.title = SectionTitle("章节", self)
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
        # 标题行右侧留给外部注入的操作（主窗口在这里放收起侧栏按钮）。
        self.header = QHBoxLayout()
        self.header.setContentsMargins(0, 0, 0, 0)
        self.header.setSpacing(METRICS.gap_s)
        self.header.addWidget(self.title)
        self.header.addStretch(1)
        layout.addLayout(self.header)
        layout.addWidget(self.list, 1)

        self.model.modelReset.connect(self._sync_title)
        self.list.clicked.connect(self._emit_activation)
        self.list.activated.connect(self._emit_activation)
        self._sync_title()

    def add_header_widget(self, widget: QWidget) -> None:
        self.header.addWidget(widget)

    def set_model(self, model: ChapterListModel) -> None:
        """切换标签只替换模型；章节条目已按标签缓存，不再全量重建。"""
        if model is self.model:
            return
        self.model.modelReset.disconnect(self._sync_title)
        model.modelReset.connect(self._sync_title)
        self.model = model
        self.list.setModel(model)
        self._sync_title()

    def _sync_title(self) -> None:
        count = self.model.count()
        self.title.setText(f"章节（{count}）" if count else "章节")

    def _emit_activation(self, index) -> None:
        chapter = self.model.chapter_at(index.row())
        if chapter is None:
            return
        self.chapter_activated.emit(chapter.line)
