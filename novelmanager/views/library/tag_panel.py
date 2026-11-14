"""标签页：先列出库中的标签与书目数量，选中标签后展示该标签下的书。"""

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QAbstractItemView,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QStackedWidget,
    QToolButton,
    QTreeWidget,
    QTreeWidgetItem,
    QVBoxLayout,
    QWidget,
)

from novelmanager.models.shelf_model import ShelfEntry
from novelmanager.views.library.book_list_panel import BookListPanel
from novelmanager.views.theme import METRICS
from novelmanager.views.widgets.section_title import make_secondary

_TAG_ROLE = Qt.ItemDataRole.UserRole


class _TagTree(QTreeWidget):
    """两列：标签与书目数量；单击或回车进入该标签。"""

    tag_activated = Signal(str)

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self.setColumnCount(2)
        self.setHeaderLabels(["标签", "数量"])
        self.setUniformRowHeights(True)
        self.setRootIsDecorated(False)
        self.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        header = self.header()
        header.setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        header.setSectionResizeMode(1, QHeaderView.ResizeMode.ResizeToContents)
        self.itemClicked.connect(self._emit_activation)

    def keyPressEvent(self, event) -> None:
        if event.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter):
            self._emit_activation(self.currentItem())
            return
        super().keyPressEvent(event)

    def _emit_activation(self, item: QTreeWidgetItem | None) -> None:
        if item is None:
            return
        tag = item.data(0, _TAG_ROLE)
        if tag:
            self.tag_activated.emit(str(tag))


class TagPanel(QWidget):
    refresh_requested = Signal()
    tag_selected = Signal(str)
    book_activated = Signal(object)
    rating_changed = Signal(int, int)

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self._tag: str | None = None

        self._tag_page = QWidget(self)
        self.tags = _TagTree(self._tag_page)
        self.tags_status = QLabel("", self._tag_page)
        self.tags_status.setWordWrap(True)
        make_secondary(self.tags_status)

        self.refresh_button = QToolButton(self._tag_page)
        self.refresh_button.setText("刷新")
        self.refresh_button.setToolTip("从数据库重新读取标签")
        self.refresh_button.setCursor(Qt.CursorShape.PointingHandCursor)

        status_row = QHBoxLayout()
        status_row.setSpacing(METRICS.gap_s)
        status_row.addWidget(self.tags_status, 1)
        status_row.addWidget(self.refresh_button)

        tag_layout = QVBoxLayout(self._tag_page)
        tag_layout.setContentsMargins(
            METRICS.panel_padding,
            METRICS.panel_padding,
            METRICS.panel_padding,
            METRICS.panel_padding,
        )
        tag_layout.setSpacing(METRICS.gap_s)
        tag_layout.addWidget(self.tags, 1)
        tag_layout.addLayout(status_row)

        # 书籍页复用历史／追更的列表形态，只在顶部多一条返回标签列表的导航行。
        header = QWidget(self)
        header_row = QHBoxLayout(header)
        header_row.setContentsMargins(0, 0, 0, 0)
        header_row.setSpacing(METRICS.gap_s)
        self.back_button = QToolButton(header)
        self.back_button.setText("← 标签")
        self.back_button.setToolTip("回到标签列表")
        self.back_button.setCursor(Qt.CursorShape.PointingHandCursor)
        self.tag_label = QLabel("", header)
        make_secondary(self.tag_label)
        header_row.addWidget(self.back_button)
        header_row.addWidget(self.tag_label, 1)

        self.books = BookListPanel("该标签下还没有书", self, header=header)

        self.stack = QStackedWidget(self)
        self.stack.addWidget(self._tag_page)
        self.stack.addWidget(self.books)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.addWidget(self.stack)

        self.refresh_button.clicked.connect(self.refresh_requested.emit)
        self.books.refresh_requested.connect(self.refresh_requested.emit)
        self.back_button.clicked.connect(self.show_tags)
        self.tags.tag_activated.connect(self.tag_selected.emit)
        self.books.book_activated.connect(self.book_activated.emit)
        self.books.rating_changed.connect(self.rating_changed.emit)

    def set_tags(self, tags: list[tuple[str, int]]) -> None:
        self.tags.clear()
        for tag, count in tags:
            item = QTreeWidgetItem(self.tags, [tag, f"{count} 本"])
            item.setData(0, _TAG_ROLE, tag)
            item.setToolTip(0, f"查看「{tag}」下的书")
        self.tags_status.setText(f"共 {len(tags)} 个标签" if tags else "还没有标签")

    def current_tag(self) -> str | None:
        return self._tag

    def show_tag(self, tag: str, entries: list[ShelfEntry]) -> None:
        self._tag = tag
        self.tag_label.setText(f"「{tag}」下的书")
        self.books.set_books(entries)
        self.stack.setCurrentWidget(self.books)

    def show_tags(self) -> None:
        self._tag = None
        self.stack.setCurrentWidget(self._tag_page)

    def set_rating_display(self, book_id: int, rating: int) -> None:
        self.books.set_rating_display(book_id, rating)
