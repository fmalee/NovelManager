"""可点击的五星评分控件，用于元数据栏等非列表场景。"""

from PySide6.QtCore import QRectF, Qt, Signal
from PySide6.QtGui import QFont, QPainter, QPalette
from PySide6.QtWidgets import QWidget

from novelmanager.views.theme import METRICS

STAR_COUNT = 5
STAR_CELL = 20


class StarRatingWidget(QWidget):
    """显示 0～5 分，点击第几颗星就发出几分。"""

    rating_selected = Signal(int)

    def __init__(self, parent=None, cell: int = STAR_CELL) -> None:
        super().__init__(parent)
        self._rating = 0
        self._read_only = False
        # 列表等紧凑场景可传更小的 cell；字号跟着缩，字形才不会顶到相邻格。
        self._cell = cell
        self._font_pixel_size = max(1, round(cell * 0.75))
        self.setFixedSize(cell * STAR_COUNT, METRICS.icon_button)
        self.setCursor(Qt.CursorShape.PointingHandCursor)

    def set_rating(self, rating: int) -> None:
        self._rating = min(max(0, rating), STAR_COUNT)
        self.update()

    def set_read_only(self, read_only: bool) -> None:
        self._read_only = read_only
        self.setCursor(
            Qt.CursorShape.ArrowCursor
            if read_only
            else Qt.CursorShape.PointingHandCursor
        )
        self.setToolTip("锁定状态下不可修改评分" if read_only else "点击星星评分")
        self.update()

    def paintEvent(self, event) -> None:
        painter = QPainter(self)
        font = QFont(self.font())
        font.setPixelSize(self._font_pixel_size)
        painter.setFont(font)
        filled_color = self.palette().color(QPalette.ColorRole.Highlight)
        empty_color = self.palette().color(QPalette.ColorRole.PlaceholderText)
        for star in range(STAR_COUNT):
            filled = star < self._rating
            painter.setPen(filled_color if filled else empty_color)
            painter.drawText(
                QRectF(star * self._cell, 0, self._cell, self.height()),
                Qt.AlignmentFlag.AlignCenter,
                "★" if filled else "☆",
            )

    def mousePressEvent(self, event) -> None:
        if self._read_only or event.button() != Qt.MouseButton.LeftButton:
            return
        offset = event.position().x() if hasattr(event, "position") else event.x()
        star = min(max(1, int(offset // self._cell) + 1), STAR_COUNT)
        self.rating_selected.emit(star)
