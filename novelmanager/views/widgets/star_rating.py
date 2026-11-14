"""可点击的五星评分控件，用于元数据栏等非列表场景。"""

from PySide6.QtCore import QRectF, Qt, Signal
from PySide6.QtGui import QColor, QPainter
from PySide6.QtWidgets import QWidget

STAR_COUNT = 5
STAR_CELL = 18

_FILLED_COLOR = QColor("#d4a017")
_EMPTY_COLOR = QColor("#9a9a9a")


class StarRatingWidget(QWidget):
    """显示 0～5 分，点击第几颗星就发出几分。"""

    rating_selected = Signal(int)

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self._rating = 0
        self._read_only = False
        self.setFixedSize(STAR_CELL * STAR_COUNT, 20)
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
        font = painter.font()
        font.setPixelSize(15)
        painter.setFont(font)
        for star in range(STAR_COUNT):
            filled = star < self._rating
            painter.setPen(_FILLED_COLOR if filled else _EMPTY_COLOR)
            painter.drawText(
                QRectF(star * STAR_CELL, 0, STAR_CELL, self.height()),
                Qt.AlignmentFlag.AlignCenter,
                "★" if filled else "☆",
            )

    def mousePressEvent(self, event) -> None:
        if self._read_only or event.button() != Qt.MouseButton.LeftButton:
            return
        offset = event.position().x() if hasattr(event, "position") else event.x()
        star = min(max(1, int(offset // STAR_CELL) + 1), STAR_COUNT)
        self.rating_selected.emit(star)
