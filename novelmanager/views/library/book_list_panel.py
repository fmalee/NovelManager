"""历史与追更列表：平铺展示数据库记录，复用书架的打开与评分交互。"""

from pathlib import Path

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QAbstractItemView,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QPushButton,
    QTreeWidget,
    QTreeWidgetItem,
    QVBoxLayout,
    QWidget,
)

from novelmanager.models.shelf_model import ShelfEntry
from novelmanager.views.library.star_rating import (
    RATING_ROLE,
    STAR_WIDTH,
    StarRatingDelegate,
)
from novelmanager.views.theme import METRICS
from novelmanager.views.widgets.section_title import SectionTitle, make_secondary

_BOOK_ID_ROLE = Qt.ItemDataRole.UserRole
_PATH_ROLE = Qt.ItemDataRole.UserRole + 1
_RATING_COLUMN = 3
_TIME_COLUMN = 4


def format_read_time(value: str | None) -> str:
    """只展示到分钟：最近阅读时间用于排序与粗粒度回顾，秒没有意义。"""
    if not value:
        return "—"
    return value[:16]


class _BookListTree(QTreeWidget):
    """平铺列表；回车与双击都能打开选中的书。"""

    book_activated = Signal(object)

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self.setColumnCount(5)
        self.setHeaderLabels(["名称", "作者", "字数", "评分", "最近阅读"])
        self.setAlternatingRowColors(True)
        self.setUniformRowHeights(True)
        self.setRootIsDecorated(False)
        self.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self.setColumnWidth(_RATING_COLUMN, STAR_WIDTH * 5 + 8)
        header = self.header()
        header.setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        header.setSectionResizeMode(1, QHeaderView.ResizeMode.ResizeToContents)
        header.setSectionResizeMode(2, QHeaderView.ResizeMode.ResizeToContents)
        header.setSectionResizeMode(_RATING_COLUMN, QHeaderView.ResizeMode.Fixed)
        header.setSectionResizeMode(_TIME_COLUMN, QHeaderView.ResizeMode.ResizeToContents)
        self.itemDoubleClicked.connect(self._emit_activation)

    def keyPressEvent(self, event) -> None:
        if event.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter):
            self._emit_activation(self.currentItem())
            return
        super().keyPressEvent(event)

    def _emit_activation(self, item: QTreeWidgetItem | None) -> None:
        if item is None:
            return
        path = item.data(0, _PATH_ROLE)
        if path:
            self.book_activated.emit(Path(path))


class BookListPanel(QWidget):
    refresh_requested = Signal()
    book_activated = Signal(object)
    rating_changed = Signal(int, int)

    def __init__(self, title: str, empty_text: str, parent=None) -> None:
        super().__init__(parent)
        self._items_by_book_id: dict[int, QTreeWidgetItem] = {}
        self._empty_text = empty_text

        self.title_label = SectionTitle(title, self)
        self.refresh_button = QPushButton("刷新", self)
        self.refresh_button.setToolTip("从数据库重新读取，不重新扫描目录")

        buttons = QHBoxLayout()
        buttons.setSpacing(METRICS.gap_s)
        buttons.addWidget(self.title_label)
        buttons.addStretch(1)
        buttons.addWidget(self.refresh_button)

        self.tree = _BookListTree(self)
        self.rating_delegate = StarRatingDelegate(self)
        self.tree.setItemDelegateForColumn(_RATING_COLUMN, self.rating_delegate)

        self.status_label = QLabel("", self)
        self.status_label.setWordWrap(True)
        make_secondary(self.status_label)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(
            METRICS.panel_padding,
            METRICS.panel_padding,
            METRICS.panel_padding,
            METRICS.panel_padding,
        )
        layout.setSpacing(METRICS.gap_s)
        layout.addLayout(buttons)
        layout.addWidget(self.tree, 1)
        layout.addWidget(self.status_label)

        self.refresh_button.clicked.connect(self.refresh_requested.emit)
        self.tree.book_activated.connect(self.book_activated.emit)
        self.rating_delegate.rating_selected.connect(self._on_rating_selected)

    def set_books(self, entries: list[ShelfEntry]) -> None:
        self.tree.clear()
        self._items_by_book_id.clear()
        for entry in entries:
            book = entry.book
            item = QTreeWidgetItem(
                self.tree,
                [
                    book.title or entry.path.stem,
                    book.author or "佚名",
                    f"{book.word_count:,}",
                    "",
                    format_read_time(book.last_read_at),
                ],
            )
            item.setData(0, _BOOK_ID_ROLE, book.book_id)
            item.setData(0, _PATH_ROLE, str(entry.path))
            item.setToolTip(0, str(entry.path))
            item.setToolTip(1, book.author)
            item.setToolTip(2, f"{book.word_count} 字")
            item.setToolTip(_RATING_COLUMN, "点击星星评分")
            item.setToolTip(_TIME_COLUMN, book.last_read_at or "尚未阅读")
            item.setData(_RATING_COLUMN, _BOOK_ID_ROLE, book.book_id)
            item.setData(_RATING_COLUMN, RATING_ROLE, book.rating)
            self._items_by_book_id[int(book.book_id)] = item

        self.status_label.setText(f"共 {len(entries)} 本" if entries else self._empty_text)

    def set_rating_display(self, book_id: int, rating: int) -> None:
        item = self._items_by_book_id.get(book_id)
        if item is not None:
            item.setData(_RATING_COLUMN, RATING_ROLE, rating)

    def book_count(self) -> int:
        return len(self._items_by_book_id)

    def _on_rating_selected(self, book_id: int, rating: int) -> None:
        self.set_rating_display(book_id, rating)
        self.rating_changed.emit(book_id, rating)
