"""书籍两行条目：首行书名与评分，次行作者、字数和最近阅读。"""

from PySide6.QtCore import QEvent, QRect, QRectF, QSize, Qt, Signal
from PySide6.QtGui import QColor, QFont
from PySide6.QtWidgets import (
    QApplication,
    QStyle,
    QStyledItemDelegate,
    QStyleOptionViewItem,
)

from novelmanager.views.theme import METRICS, colors_for_palette
from novelmanager.views.widgets.star_rating import RatingClickTracker

BOOK_ID_ROLE = Qt.ItemDataRole.UserRole
RATING_ROLE = Qt.ItemDataRole.UserRole + 2
METADATA_ROLE = Qt.ItemDataRole.UserRole + 3
_STAR_COUNT = 5


class BookItemDelegate(QStyledItemDelegate):
    """自绘两行书籍条目，避免为每本书创建多个行内控件。"""

    rating_selected = Signal(int, int)

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        # 与元数据栏、标签页共用同一套「再点同分取消」的手势判定。
        self._rating_clicks = RatingClickTracker()

    def sizeHint(self, option, index) -> QSize:
        size = super().sizeHint(option, index)
        return QSize(size.width(), METRICS.book_row_height)

    def paint(self, painter, option, index) -> None:
        item_option = QStyleOptionViewItem(option)
        self.initStyleOption(item_option, index)
        # 文本由下面分区绘制；背景仍交给 style，保留 QSS 的圆角与选中反馈。
        item_option.text = ""
        widget = item_option.widget
        style = widget.style() if widget is not None else QApplication.style()
        style.drawControl(
            QStyle.ControlElement.CE_ItemViewItem, item_option, painter, widget
        )

        content = self._content_rect(item_option.rect)
        title_height = content.height() // 2
        rating_rect = self._rating_rect(item_option.rect)
        colors = colors_for_palette(item_option.palette)
        selected = bool(item_option.state & QStyle.StateFlag.State_Selected)

        painter.save()
        title_font = QFont(item_option.font)
        title_font.setPixelSize(METRICS.font_base)
        painter.setFont(title_font)
        painter.setPen(QColor(colors.selected_text if selected else colors.text))
        title_width = max(
            0, rating_rect.left() - METRICS.gap_s - content.left()
        )
        title = str(index.data(Qt.ItemDataRole.DisplayRole) or "")
        title = painter.fontMetrics().elidedText(
            title, Qt.TextElideMode.ElideRight, title_width
        )
        painter.drawText(
            QRect(
                content.left(),
                content.top(),
                title_width,
                title_height,
            ),
            Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter,
            title,
        )
        self._paint_stars(
            painter,
            rating_rect,
            int(index.data(RATING_ROLE) or 0),
            colors,
            selected,
        )

        metadata_color = QColor(
            colors.selected_text if selected else colors.secondary
        )
        if selected:
            metadata_color.setAlpha(190)
        metadata_font = QFont(item_option.font)
        metadata_font.setPixelSize(METRICS.font_small)
        painter.setFont(metadata_font)
        painter.setPen(metadata_color)
        metadata = str(index.data(METADATA_ROLE) or "")
        metadata = painter.fontMetrics().elidedText(
            metadata, Qt.TextElideMode.ElideRight, content.width()
        )
        painter.drawText(
            QRect(
                content.left(),
                content.top() + title_height,
                content.width(),
                content.height() - title_height,
            ),
            Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter,
            metadata,
        )
        painter.restore()

    def editorEvent(self, event, model, option, index):
        if (
            event.type() == QEvent.Type.MouseButtonRelease
            and event.button() == Qt.MouseButton.LeftButton
        ):
            rating_rect = self._rating_rect(option.rect)
            book_id = index.data(BOOK_ID_ROLE)
            if book_id is not None and rating_rect.contains(
                event.position().toPoint()
            ):
                offset = event.position().x() - rating_rect.left()
                rating = min(
                    max(1, int(offset // METRICS.list_star_width) + 1),
                    _STAR_COUNT,
                )
                current = int(index.data(RATING_ROLE) or 0)
                rating = self._rating_clicks.resolve(book_id, current, rating)
                self.rating_selected.emit(int(book_id), rating)
                return True
        return super().editorEvent(event, model, option, index)

    @staticmethod
    def _content_rect(rect: QRect) -> QRect:
        return rect.adjusted(
            METRICS.gap_s,
            METRICS.gap_xs,
            -METRICS.gap_s,
            -METRICS.gap_xs,
        )

    @classmethod
    def _rating_rect(cls, rect: QRect) -> QRect:
        content = cls._content_rect(rect)
        width = _STAR_COUNT * METRICS.list_star_width
        return QRect(
            content.right() - width + 1,
            content.top(),
            width,
            content.height() // 2,
        )

    @staticmethod
    def _paint_stars(painter, rect: QRect, rating: int, colors, selected: bool) -> None:
        font = QFont(painter.font())
        font.setPixelSize(METRICS.font_base)
        painter.setFont(font)
        filled = colors.selected_text if selected else colors.accent
        empty = colors.selected_text if selected else colors.secondary
        for star in range(_STAR_COUNT):
            painter.setPen(QColor(filled if star < rating else empty))
            painter.drawText(
                QRectF(
                    rect.left() + star * METRICS.list_star_width,
                    rect.top(),
                    METRICS.list_star_width,
                    rect.height(),
                ),
                Qt.AlignmentFlag.AlignCenter,
                "★" if star < rating else "☆",
            )
