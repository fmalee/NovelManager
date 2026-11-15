"""书库书签面板：按书分组列出整个书库的书签，点击打开该书的对应行。"""

from pathlib import Path

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QAbstractItemView,
    QTreeWidget,
    QTreeWidgetItem,
    QVBoxLayout,
    QWidget,
)

from novelmanager.models.bookmark_group import BookmarkGroup
from novelmanager.views.theme import METRICS

# 条目上挂的书籍路径与行号；书籍路径也放在组条目上，便于后续跳转。
_PATH_ROLE = Qt.ItemDataRole.UserRole
_LINE_ROLE = Qt.ItemDataRole.UserRole + 1
_SUMMARY_MAX_CHARS = 18


def _child_text(line: int, note: str) -> str:
    note = note.strip()
    if len(note) > _SUMMARY_MAX_CHARS:
        note = note[:_SUMMARY_MAX_CHARS] + "…"
    return f"第 {line} 行 · {note}" if note else f"第 {line} 行"


class LibraryBookmarkPanel(QWidget):
    """两行层级：书籍为组，组内是该书逐条书签；同一本书的书签因此合并显示。"""

    bookmark_activated = Signal(object, int)
    count_changed = Signal(int)

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self._count = 0

        self.tree = QTreeWidget(self)
        self.tree.setObjectName("libraryBookmarkTree")
        self.tree.setHeaderHidden(True)
        # 只展开一层，缩进不必像文件树那样深。
        self.tree.setIndentation(14)
        self.tree.setUniformRowHeights(True)
        self.tree.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        # 长标题交由视图省略，不出现横向滚动条。
        self.tree.setHorizontalScrollBarPolicy(
            Qt.ScrollBarPolicy.ScrollBarAlwaysOff
        )
        self.tree.setMouseTracking(True)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(
            METRICS.panel_padding,
            0,
            METRICS.panel_padding,
            METRICS.panel_padding,
        )
        layout.setSpacing(METRICS.gap_s)
        layout.addWidget(self.tree, 1)

        self.tree.itemClicked.connect(self._on_item_clicked)

    def count(self) -> int:
        return self._count

    def set_groups(self, groups: list[BookmarkGroup]) -> None:
        self._count = sum(len(group.bookmarks) for group in groups)
        self.count_changed.emit(self._count)
        self.tree.clear()
        if not groups:
            placeholder = QTreeWidgetItem(self.tree, ["暂无书签"])
            placeholder.setFlags(Qt.ItemFlag.NoItemFlags)
            return
        for group in groups:
            parent = QTreeWidgetItem(
                self.tree, [f"{group.title}（{len(group.bookmarks)}）"]
            )
            parent.setToolTip(0, str(group.path))
            parent.setData(0, _PATH_ROLE, str(group.path))
            font = parent.font(0)
            font.setBold(True)
            parent.setFont(0, font)
            for bookmark in group.bookmarks:
                child = QTreeWidgetItem(parent, [_child_text(bookmark.line, bookmark.note)])
                child.setData(0, _PATH_ROLE, str(group.path))
                child.setData(0, _LINE_ROLE, bookmark.line)
                child.setToolTip(
                    0, f"{group.title} · 第 {bookmark.line} 行"
                )
            # 直接铺开，避免每次刷新后还要逐个点开才能看到书签。
            parent.setExpanded(True)

    def _on_item_clicked(self, item: QTreeWidgetItem, _column: int) -> None:
        if item.parent() is None:
            # 点组名只在展开与收起之间切换，不触发打开书籍。
            if item.data(0, _PATH_ROLE) is not None:
                item.setExpanded(not item.isExpanded())
            return
        path = item.data(0, _PATH_ROLE)
        line = item.data(0, _LINE_ROLE)
        if path is None or line is None:
            return
        self.bookmark_activated.emit(Path(path), int(line))
