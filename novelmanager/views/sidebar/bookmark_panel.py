"""书签面板：列表展示书签摘要，悬停显示删除按钮，点击条目跳转。"""

from PySide6.QtCore import QRect, Qt, Signal
from PySide6.QtGui import QPainter, QPalette
from PySide6.QtWidgets import (
    QListWidget,
    QListWidgetItem,
    QStyle,
    QStyledItemDelegate,
    QVBoxLayout,
    QWidget,
)

from novelmanager.models.bookmark import Bookmark
from novelmanager.views.widgets.section_title import SectionTitle

# 删除图标的点击热区：与委托绘制的图标位置保持一致。
_ICON_SIZE = 16
_ICON_MARGIN = 6


def _icon_rect(option) -> QRect:
    rect = option.rect
    return QRect(
        rect.right() - _ICON_SIZE - _ICON_MARGIN,
        rect.center().y() - _ICON_SIZE // 2,
        _ICON_SIZE,
        _ICON_SIZE,
    )


class _BookmarkDelegate(QStyledItemDelegate):
    """鼠标悬停在书签条目上时，在右侧画一个删除图标。"""

    def paint(self, painter, option, index) -> None:
        super().paint(painter, option, index)
        if index.data(Qt.ItemDataRole.UserRole) is None:
            return
        if not (option.state & QStyle.StateFlag.State_MouseOver):
            return
        painter.save()
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setPen(option.palette.color(QPalette.ColorRole.PlaceholderText))
        painter.drawText(_icon_rect(option), Qt.AlignmentFlag.AlignCenter, "✕")
        painter.restore()


class _BookmarkList(QListWidget):
    """点击条目跳转；点在右侧删除图标上时改为删除。"""

    remove_clicked = Signal(int)

    def mousePressEvent(self, event) -> None:
        if event.button() == Qt.MouseButton.LeftButton:
            item = self.itemAt(event.position().toPoint())
            if item is not None:
                line = item.data(Qt.ItemDataRole.UserRole)
                rect = self.visualItemRect(item)
                icon = QRect(
                    rect.right() - _ICON_SIZE - _ICON_MARGIN,
                    rect.center().y() - _ICON_SIZE // 2,
                    _ICON_SIZE,
                    _ICON_SIZE,
                )
                if line is not None and icon.contains(event.position().toPoint()):
                    self.remove_clicked.emit(line)
                    event.accept()
                    return
        super().mousePressEvent(event)


class BookmarkPanel(QWidget):
    remove_requested = Signal(int)
    bookmark_activated = Signal(int)

    def __init__(self, parent=None) -> None:
        super().__init__(parent)

        self.title = SectionTitle("书签", self)
        self.list = _BookmarkList(self)
        self.list.setAlternatingRowColors(True)
        self.list.setMouseTracking(True)
        self.list.viewport().setMouseTracking(True)
        self.list.viewport().setAttribute(Qt.WidgetAttribute.WA_Hover, True)
        self.list.setTextElideMode(Qt.TextElideMode.ElideRight)
        self.list.setStyleSheet("QListWidget::item { padding: 3px 22px 3px 2px; }")
        self.list.setItemDelegate(_BookmarkDelegate(self.list))

        layout = QVBoxLayout(self)
        layout.setContentsMargins(6, 6, 6, 6)
        layout.setSpacing(6)
        layout.addWidget(self.title)
        layout.addWidget(self.list, 1)

        self.list.itemClicked.connect(self._emit_activation)
        self.list.itemActivated.connect(self._emit_activation)
        self.list.remove_clicked.connect(self.remove_requested.emit)

    def set_bookmarks(
        self,
        bookmarks: list[Bookmark],
        summaries: dict[int, str] | None = None,
    ) -> None:
        """summaries 以行号为键，展示该行去掉行首缩进后的文字。"""
        self.title.setText(f"书签（{len(bookmarks)}）" if bookmarks else "书签")
        self.list.clear()
        if not bookmarks:
            placeholder = QListWidgetItem("暂无书签")
            placeholder.setFlags(Qt.ItemFlag.NoItemFlags)
            placeholder.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
            self.list.addItem(placeholder)
            return
        for bookmark in bookmarks:
            summary = (summaries or {}).get(bookmark.line, "")
            item = QListWidgetItem(summary or f"第 {bookmark.line} 行")
            item.setData(Qt.ItemDataRole.UserRole, bookmark.line)
            tooltip = f"第 {bookmark.line} 行"
            if summary:
                tooltip += f"\n{summary}"
            item.setToolTip(tooltip)
            self.list.addItem(item)

    def _emit_activation(self, item: QListWidgetItem) -> None:
        line = item.data(Qt.ItemDataRole.UserRole)
        if line is None:
            return
        self.bookmark_activated.emit(line)
