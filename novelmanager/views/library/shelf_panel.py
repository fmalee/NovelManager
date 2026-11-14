"""书架面板：按数据库记录展示目录树、作者、字数与五星评分。"""

from pathlib import Path

from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QFontMetrics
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
from novelmanager.views.library.star_rating import (
    STAR_WIDTH,
    StarRatingDelegate,
    RATING_ROLE,
)
from novelmanager.views.theme import METRICS
from novelmanager.views.widgets.section_title import make_secondary

_BOOK_ID_ROLE = Qt.ItemDataRole.UserRole
_PATH_ROLE = Qt.ItemDataRole.UserRole + 1
_RATING_COLUMN = 3


class _ShelfTree(QTreeWidget):
    """回车与双击都能打开选中的书。"""

    book_activated = Signal(object)

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self.setColumnCount(4)
        self.setHeaderLabels(["名称", "作者", "字数", "评分"])
        self.setUniformRowHeights(True)
        self.setRootIsDecorated(True)
        self.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self.setColumnWidth(_RATING_COLUMN, STAR_WIDTH * 5 + 8)
        header = self.header()
        header.setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        header.setSectionResizeMode(1, QHeaderView.ResizeMode.ResizeToContents)
        header.setSectionResizeMode(2, QHeaderView.ResizeMode.ResizeToContents)
        header.setSectionResizeMode(_RATING_COLUMN, QHeaderView.ResizeMode.Fixed)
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


class ShelfPanel(QWidget):
    refresh_requested = Signal()
    book_activated = Signal(object)
    rating_changed = Signal(int, int)

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self._items_by_book_id: dict[int, QTreeWidgetItem] = {}

        self.root_label = QLabel("尚未选择目录", self)
        self.root_label.setToolTip("")
        make_secondary(self.root_label)

        self.tree = _ShelfTree(self)
        self.rating_delegate = StarRatingDelegate(self)
        self.tree.setItemDelegateForColumn(_RATING_COLUMN, self.rating_delegate)

        self.status_label = QLabel("", self)
        self.status_label.setWordWrap(True)
        make_secondary(self.status_label)

        # 刷新只重新读库，不扫盘；放在统计文字右侧，顶部不再单独占一条工具条。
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
        layout.addWidget(self.root_label)
        layout.addWidget(self.tree, 1)
        layout.addLayout(status_row)

        self.refresh_button.clicked.connect(self.refresh_requested.emit)
        self.tree.book_activated.connect(self.book_activated.emit)
        self.rating_delegate.rating_selected.connect(self._on_rating_selected)

    def set_root(self, root: Path | None) -> None:
        if root is None:
            self.root_label.setText("尚未选择目录")
            self.root_label.setToolTip("")
            return
        metrics = QFontMetrics(self.root_label.font())
        self.root_label.setText(
            metrics.elidedText(str(root), Qt.TextElideMode.ElideMiddle, 260)
        )
        self.root_label.setToolTip(str(root))

    def set_busy(self, busy: bool) -> None:
        self.refresh_button.setEnabled(not busy)
        if busy:
            self.status_label.setText("正在扫描目录…")

    def show_status(self, message: str) -> None:
        self.status_label.setText(message)

    def set_books(self, root: Path | None, entries: list[ShelfEntry]) -> None:
        self.tree.clear()
        self._items_by_book_id.clear()
        self.set_root(root)
        if root is None:
            self.status_label.setText("尚未选择书架目录")
            return

        directories: dict[tuple[str, ...], QTreeWidgetItem] = {}
        root_item = self.tree.invisibleRootItem()
        for entry in entries:
            try:
                relative = entry.path.relative_to(root)
            except ValueError:
                # 记录指向根目录之外时按文件名平铺，避免出现空行。
                relative = Path(entry.path.name)
            parent = root_item
            key: tuple[str, ...] = ()
            for part in relative.parts[:-1]:
                key += (part,)
                item = directories.get(key)
                if item is None:
                    item = QTreeWidgetItem(parent, [part])
                    font = item.font(0)
                    font.setBold(True)
                    item.setFont(0, font)
                    item.setFlags(item.flags() & ~Qt.ItemFlag.ItemIsSelectable)
                    directories[key] = item
                parent = item

            book = entry.book
            item = QTreeWidgetItem(
                parent,
                [
                    book.title or entry.path.stem,
                    book.author or "佚名",
                    f"{book.word_count:,}",
                    "",
                ],
            )
            item.setData(0, _BOOK_ID_ROLE, book.book_id)
            item.setData(0, _PATH_ROLE, str(entry.path))
            item.setToolTip(0, str(entry.path))
            item.setToolTip(1, book.author)
            item.setToolTip(2, f"{book.word_count} 字")
            item.setToolTip(_RATING_COLUMN, "点击星星评分")
            item.setData(_RATING_COLUMN, _BOOK_ID_ROLE, book.book_id)
            item.setData(_RATING_COLUMN, RATING_ROLE, book.rating)
            self._items_by_book_id[int(book.book_id)] = item

        self.tree.expandToDepth(0)
        self.status_label.setText(
            f"共 {len(entries)} 本" if entries else "此目录下没有入库的 TXT 文件"
        )

    def clear_books(self, message: str) -> None:
        self.tree.clear()
        self._items_by_book_id.clear()
        self.status_label.setText(message)

    def set_rating_display(self, book_id: int, rating: int) -> None:
        item = self._items_by_book_id.get(book_id)
        if item is not None:
            item.setData(_RATING_COLUMN, RATING_ROLE, rating)

    def book_count(self) -> int:
        return len(self._items_by_book_id)

    def _on_rating_selected(self, book_id: int, rating: int) -> None:
        self.set_rating_display(book_id, rating)
        self.rating_changed.emit(book_id, rating)
