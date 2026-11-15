"""书架面板：以资源管理器方式列出根目录下的目录与 TXT 文件。

目录按需展开、只读文件名，不在书架里展示作者／字数／评分等数据库字段；
元数据由后台扫描负责入库，供历史、追更与标签页使用。
"""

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

from novelmanager.views.theme import METRICS
from novelmanager.views.widgets.section_title import make_secondary

_PATH_ROLE = Qt.ItemDataRole.UserRole
_IS_DIR_ROLE = Qt.ItemDataRole.UserRole + 1
_LOADED_ROLE = Qt.ItemDataRole.UserRole + 2


def _directory_entries(path: Path) -> list[Path]:
    """只列当前一层：目录在前、TXT 在后，按名称排序，展开时再读下一层。"""
    try:
        entries = list(path.iterdir())
    except OSError:
        return []
    directories = [entry for entry in entries if entry.is_dir()]
    files = [
        entry
        for entry in entries
        if entry.is_file() and entry.suffix.lower() == ".txt"
    ]
    directories.sort(key=lambda entry: entry.name.lower())
    files.sort(key=lambda entry: entry.name.lower())
    return directories + files


class _ShelfTree(QTreeWidget):
    """文件树：目录双击展开，TXT 双击或回车打开。"""

    book_activated = Signal(object)

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self.setColumnCount(1)
        self.setHeaderHidden(True)
        self.setUniformRowHeights(True)
        self.setRootIsDecorated(True)
        self.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self.header().setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        self.itemDoubleClicked.connect(self._on_double_clicked)

    def keyPressEvent(self, event) -> None:
        if event.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter):
            self._activate(self.currentItem())
            return
        super().keyPressEvent(event)

    def _on_double_clicked(self, item: QTreeWidgetItem, _column: int) -> None:
        # 目录的双击展开由 QTreeWidget 自己处理，这里只接住文件。
        if item is not None and not item.data(0, _IS_DIR_ROLE):
            self._activate(item)

    def _activate(self, item: QTreeWidgetItem | None) -> None:
        if item is None:
            return
        path = item.data(0, _PATH_ROLE)
        if not path:
            return
        if item.data(0, _IS_DIR_ROLE):
            item.setExpanded(not item.isExpanded())
            return
        self.book_activated.emit(Path(path))


class ShelfPanel(QWidget):
    refresh_requested = Signal()
    book_activated = Signal(object)

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self._root: Path | None = None

        self.tree = _ShelfTree(self)
        self.tree.itemExpanded.connect(self._load_children)

        self.status_label = QLabel("", self)
        self.status_label.setWordWrap(True)
        make_secondary(self.status_label)

        # 刷新只重读目录树；扫描元数据是后台任务，不阻塞这里。
        self.refresh_button = QToolButton(self)
        self.refresh_button.setText("刷新")
        self.refresh_button.setToolTip("重新读取当前目录树")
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
        layout.addWidget(self.tree, 1)
        layout.addLayout(status_row)

        self.refresh_button.clicked.connect(self.refresh_requested.emit)
        self.tree.book_activated.connect(self.book_activated.emit)

    def set_root(self, root: Path | None) -> None:
        """立即铺出根目录的第一层，后续目录在展开时按需读取。"""
        self._root = root
        self.tree.clear()
        if root is None:
            self.status_label.setText("尚未选择书架目录")
            return
        if not root.is_dir():
            self.status_label.setText("书架目录不存在，请重新选择")
            return
        self.status_label.clear()
        self._populate(self.tree.invisibleRootItem(), root)

    def clear_tree(self, message: str) -> None:
        self._root = None
        self.tree.clear()
        self.status_label.setText(message)

    def set_busy(self, busy: bool) -> None:
        self.refresh_button.setEnabled(not busy)
        if busy:
            self.status_label.setText("正在扫描目录…")

    def show_status(self, message: str) -> None:
        self.status_label.setText(message)

    def _populate(self, parent: QTreeWidgetItem, path: Path) -> None:
        for entry in _directory_entries(path):
            item = QTreeWidgetItem(parent, [entry.name])
            item.setData(0, _PATH_ROLE, str(entry))
            item.setData(0, _IS_DIR_ROLE, entry.is_dir())
            item.setToolTip(0, str(entry))
            if entry.is_dir():
                # 占位子项让目录先显示展开箭头，真正内容等展开时再读。
                placeholder = QTreeWidgetItem(item, [""])
                placeholder.setFlags(Qt.ItemFlag.NoItemFlags)

    def _load_children(self, item: QTreeWidgetItem) -> None:
        if item.data(0, _IS_DIR_ROLE) is not True:
            return
        if item.data(0, _LOADED_ROLE):
            return
        item.setData(0, _LOADED_ROLE, True)
        item.takeChildren()
        path = item.data(0, _PATH_ROLE)
        if path:
            self._populate(item, Path(path))
