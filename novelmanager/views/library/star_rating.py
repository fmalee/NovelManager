"""五星评分：绘制空心／实心星，点击星星回传分数。"""

from PySide6.QtCore import QEvent, QRectF, Qt, Signal
from PySide6.QtGui import QPalette
from PySide6.QtWidgets import QStyledItemDelegate

from novelmanager.views.theme import METRICS

STAR_COUNT = 5
STAR_WIDTH = 16
RATING_ROLE = Qt.ItemDataRole.UserRole + 2


class StarRatingDelegate(QStyledItemDelegate):
    """把 0～5 的评分画成星星，并在鼠标点击时发出新分数。"""

    rating_selected = Signal(int, int)

    def paint(self, painter, option, index) -> None:
        book_id = index.data(Qt.ItemDataRole.UserRole)
        if book_id is None:
            return
        rating = int(index.data(RATING_ROLE) or 0)
        filled_color = option.palette.color(QPalette.ColorRole.Highlight)
        empty_color = option.palette.color(QPalette.ColorRole.PlaceholderText)
        painter.save()
        font = painter.font()
        font.setPixelSize(METRICS.font_title)
        painter.setFont(font)
        left = option.rect.left() + 4
        for star in range(STAR_COUNT):
            filled = star < rating
            painter.setPen(filled_color if filled else empty_color)
            painter.drawText(
                QRectF(
                    left + star * STAR_WIDTH,
                    option.rect.top(),
                    STAR_WIDTH,
                    option.rect.height(),
                ),
                Qt.AlignmentFlag.AlignCenter,
                "★" if filled else "☆",
            )
        painter.restore()

    def editorEvent(self, event, model, option, index):
        if (
            event.type() == QEvent.Type.MouseButtonRelease
            and event.button() == Qt.MouseButton.LeftButton
        ):
            book_id = index.data(Qt.ItemDataRole.UserRole)
            if book_id is not None:
                # 按点击位置换算成第几颗星，边缘点击夹到 1～5。
                offset = event.position().x() - option.rect.left() - 4
                star = min(max(1, int(offset // STAR_WIDTH) + 1), STAR_COUNT)
                self.rating_selected.emit(int(book_id), star)
                return True
        return super().editorEvent(event, model, option, index)
