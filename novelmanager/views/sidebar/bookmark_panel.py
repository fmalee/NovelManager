"""书签面板：两行条目（行号 + 摘要），悬停显示删除图标，点击跳转。"""

from PySide6.QtCore import QRect, QSize, Qt, Signal
from PySide6.QtGui import QColor, QFont, QFontMetrics, QPainter, QPalette
from PySide6.QtWidgets import (
    QListWidget,
    QListWidgetItem,
    QStyle,
    QStyledItemDelegate,
    QVBoxLayout,
    QWidget,
)

from novelmanager.models.bookmark import Bookmark
from novelmanager.views.theme import METRICS, colors_for_palette
from novelmanager.views.widgets.section_title import SectionTitle

# 删除图标的点击热区：与委托绘制的图标位置保持一致。
_ICON_SIZE = 16
_ICON_MARGIN = METRICS.gap_s
# 摘要只保留一小段，给右侧删除图标留出固定空间。
_SUMMARY_MAX_CHARS = 15


def _short_summary(text: str) -> str:
    text = text.strip()
    if len(text) <= _SUMMARY_MAX_CHARS:
        return text
    return text[:_SUMMARY_MAX_CHARS] + "…"


def _icon_rect(option) -> QRect:
    rect = option.rect
    return QRect(
        rect.right() - _ICON_SIZE - _ICON_MARGIN,
        rect.center().y() - _ICON_SIZE // 2,
        _ICON_SIZE,
        _ICON_SIZE,
    )


class _BookmarkDelegate(QStyledItemDelegate):
    """自绘两行条目，并在悬停时于右侧画一个删除图标。"""

    def sizeHint(self, option, index) -> QSize:
        return QSize(option.rect.width(), METRICS.bookmark_row_height)

    def paint(self, painter, option, index) -> None:
        painter.save()
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        colors = colors_for_palette(option.palette)
        hover = bool(option.state & QStyle.StateFlag.State_MouseOver)
        selected = bool(option.state & QStyle.StateFlag.State_Selected)

        background = None
        if selected:
            background = QColor(colors.selected)
        elif hover:
            background = QColor(colors.hover)
        if background is not None:
            radius = METRICS.radius_small
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(background)
            painter.drawRoundedRect(
                option.rect.adjusted(1, 1, -1, -1), radius, radius
            )

        line = index.data(Qt.ItemDataRole.UserRole)
        if line is None:
            painter.setPen(QColor(colors.secondary))
            painter.drawText(
                option.rect,
                Qt.AlignmentFlag.AlignCenter,
                index.data(Qt.ItemDataRole.DisplayRole) or "暂无书签",
            )
            painter.restore()
            return

        text_color = QColor(colors.selected_text if selected else colors.text)
        muted = QColor(colors.selected_text if selected else colors.secondary)
        if selected:
            muted.setAlpha(170)

        inner = option.rect.adjusted(
            METRICS.gap_m,
            METRICS.gap_xs,
            -(_ICON_SIZE + _ICON_MARGIN),
            -METRICS.gap_xs,
        )
        title_font = QFont(option.font)
        title_font.setPixelSize(METRICS.font_small)
        painter.setFont(title_font)
        painter.setPen(muted)
        title_height = QFontMetrics(title_font).height()
        painter.drawText(
            QRect(inner.left(), inner.top(), inner.width(), title_height),
            Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter,
            f"第 {line} 行",
        )

        body_font = QFont(option.font)
        body_font.setPixelSize(METRICS.font_base)
        painter.setFont(body_font)
        painter.setPen(text_color)
        summary = index.data(Qt.ItemDataRole.DisplayRole) or ""
        body_rect = QRect(
            inner.left(),
            inner.top() + title_height + 2,
            inner.width(),
            inner.height() - title_height - 2,
        )
        painter.drawText(
            body_rect,
            Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignTop,
            QFontMetrics(body_font).elidedText(
                summary, Qt.TextElideMode.ElideRight, inner.width()
            ),
        )

        if hover:
            painter.setFont(title_font)
            painter.setPen(muted)
            painter.drawText(
                _icon_rect(option), Qt.AlignmentFlag.AlignCenter, "✕"
            )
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
        self.list.setObjectName("bookmarkList")
        self.list.setUniformItemSizes(True)
        self.list.setAlternatingRowColors(False)
        self.list.setMouseTracking(True)
        self.list.viewport().setMouseTracking(True)
        self.list.viewport().setAttribute(Qt.WidgetAttribute.WA_Hover, True)
        self.list.setTextElideMode(Qt.TextElideMode.ElideRight)
        # 摘要由委托自行省略，不需要横向滚动条。
        self.list.setHorizontalScrollBarPolicy(
            Qt.ScrollBarPolicy.ScrollBarAlwaysOff
        )
        self.list.setItemDelegate(_BookmarkDelegate(self.list))

        layout = QVBoxLayout(self)
        layout.setContentsMargins(
            METRICS.panel_padding,
            METRICS.panel_padding,
            METRICS.panel_padding,
            METRICS.panel_padding,
        )
        layout.setSpacing(METRICS.gap_s)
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
        """summaries 以行号为键，作为条目的第二行摘要。"""
        self.title.setText(f"书签（{len(bookmarks)}）" if bookmarks else "书签")
        self.list.clear()
        if not bookmarks:
            placeholder = QListWidgetItem("暂无书签")
            placeholder.setFlags(Qt.ItemFlag.NoItemFlags)
            self.list.addItem(placeholder)
            return
        for bookmark in bookmarks:
            summary = (summaries or {}).get(bookmark.line, "")
            short = _short_summary(summary)
            item = QListWidgetItem(short or f"第 {bookmark.line} 行")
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
