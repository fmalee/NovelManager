"""历史、追更、标签与评分书籍列表：两行展示数据库记录，复用打开与评分交互。"""

from pathlib import Path

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QAbstractItemView,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QToolButton,
    QTreeWidget,
    QTreeWidgetItem,
    QVBoxLayout,
    QWidget,
)

from novelmanager.models.shelf_model import ShelfEntry
from novelmanager.views.library.book_item_delegate import (
    BOOK_ID_ROLE,
    METADATA_ROLE,
    RATING_ROLE,
    BookItemDelegate,
)
from novelmanager.views.theme import METRICS
from novelmanager.views.widgets.section_title import make_secondary

_PATH_ROLE = Qt.ItemDataRole.UserRole + 1


def format_read_time(value: str | None) -> str:
    """只展示到分钟：最近阅读时间用于排序与粗粒度回顾，秒没有意义。"""
    if not value:
        return "未读"
    return value[:16]


def format_word_count(value: int) -> str:
    """侧栏只保留紧凑数量，完整数字放在条目的提示里。"""
    if value >= 10000:
        return f"{value / 10000:.1f}万字"
    return f"{value}字"


class BookListTree(QTreeWidget):
    """两行单列的书籍列表；回车与双击都能打开选中的书。"""

    book_activated = Signal(object)

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self.setColumnCount(1)
        self.setHeaderHidden(True)
        self.setUniformRowHeights(True)
        self.setRootIsDecorated(False)
        self.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.header().setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        self.itemDoubleClicked.connect(self._emit_activation)

    def keyPressEvent(self, event) -> None:
        if event.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter):
            self._emit_activation(self.currentItem())
            return
        super().keyPressEvent(event)

    def _emit_activation(self, item: QTreeWidgetItem | None, _column: int = 0) -> None:
        if item is None:
            return
        path = item.data(0, _PATH_ROLE)
        if path:
            self.book_activated.emit(Path(path))


class BookListPanel(QWidget):
    refresh_requested = Signal()
    book_activated = Signal(object)
    rating_changed = Signal(int, int)

    def __init__(
        self,
        empty_text: str,
        parent=None,
        header: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self._items_by_book_id: dict[int, QTreeWidgetItem] = {}
        self._empty_text = empty_text

        self.tree = BookListTree(self)
        self.book_delegate = BookItemDelegate(self.tree)
        self.tree.setItemDelegate(self.book_delegate)

        self.status_label = QLabel("", self)
        self.status_label.setWordWrap(True)
        make_secondary(self.status_label)

        self.refresh_button = QToolButton(self)
        self.refresh_button.setText("刷新")
        self.refresh_button.setToolTip("从数据库重新读取，不重新扫描目录")
        self.refresh_button.setCursor(Qt.CursorShape.PointingHandCursor)

        status_row = QHBoxLayout()
        status_row.setSpacing(METRICS.gap_s)
        status_row.addWidget(self.status_label, 1)
        status_row.addWidget(self.refresh_button)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(
            METRICS.panel_padding,
            METRICS.panel_padding,
            METRICS.panel_padding,
            METRICS.panel_padding,
        )
        layout.setSpacing(METRICS.gap_s)
        if header is not None:
            # 标签页需要在列表上方放一条返回标签列表的导航行。
            layout.addWidget(header)
        layout.addWidget(self.tree, 1)
        layout.addLayout(status_row)

        self.refresh_button.clicked.connect(self.refresh_requested.emit)
        self.tree.book_activated.connect(self.book_activated.emit)
        self.book_delegate.rating_selected.connect(self._on_rating_selected)

    def set_books(self, entries: list[ShelfEntry]) -> None:
        self.tree.clear()
        self._items_by_book_id.clear()
        for entry in entries:
            book = entry.book
            title = book.title or entry.path.stem
            metadata = " · ".join(
                (
                    book.author or "佚名",
                    format_word_count(book.word_count),
                    format_read_time(book.last_read_at),
                )
            )
            item = QTreeWidgetItem(self.tree, [title])
            item.setData(0, BOOK_ID_ROLE, book.book_id)
            item.setData(0, _PATH_ROLE, str(entry.path))
            item.setData(0, RATING_ROLE, book.rating)
            item.setData(0, METADATA_ROLE, metadata)
            item.setToolTip(
                0,
                f"{title}\n{book.author or '佚名'} · {book.word_count:,} 字 · "
                f"{format_read_time(book.last_read_at)}\n{entry.path}",
            )
            self._items_by_book_id[int(book.book_id)] = item

        self.status_label.setText(f"共 {len(entries)} 本" if entries else self._empty_text)

    def set_rating_display(self, book_id: int, rating: int) -> None:
        item = self._items_by_book_id.get(book_id)
        if item is not None:
            item.setData(0, RATING_ROLE, rating)

    def book_count(self) -> int:
        return len(self._items_by_book_id)

    def _on_rating_selected(self, book_id: int, rating: int) -> None:
        self.set_rating_display(book_id, rating)
        self.rating_changed.emit(book_id, rating)
