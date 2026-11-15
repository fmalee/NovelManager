"""可点击的五星评分控件，以及所有评分入口共用的取消手势。"""

import time

from PySide6.QtCore import QRectF, Qt, Signal
from PySide6.QtGui import QFont, QPainter, QPalette
from PySide6.QtWidgets import QApplication, QWidget

from novelmanager.views.theme import METRICS

STAR_COUNT = 5
STAR_CELL = 20

_CANCEL_HINT = "点第几颗星就是几分；隔一会儿再点同一分数可取消评分"


class RatingClickTracker:
    """评分入口共用的取消手势：同一目标、同一分数被连着点两下时归零。

    取消要求上一次点击也是这一分数，所以在已有评分上第一次点击只会重申该分数；
    两次点击之间还要超过系统双击间隔，快速双击的第二下不会误清当前评分。
    目标用于区分列表里的不同条目，避免在一本书上点完立刻点另一本书的同一分数被误判为取消。
    """

    def __init__(self) -> None:
        self._target: object | None = None
        self._last_clicked: int | None = None
        self._last_at = 0.0

    def resolve(self, target: object, current: int, clicked: int) -> int:
        now = time.monotonic()
        interval = QApplication.doubleClickInterval() / 1000
        cancel = (
            clicked > 0
            and clicked == current
            and clicked == self._last_clicked
            and target == self._target
            and now - self._last_at > interval
        )
        self._target = target
        self._last_clicked = clicked
        self._last_at = now
        return 0 if cancel else clicked


class StarRatingWidget(QWidget):
    """显示 0～5 分，点击第几颗星就发出几分；再点同一分数发出 0 表示取消。"""

    rating_selected = Signal(int)

    def __init__(
        self,
        parent=None,
        cell: int = STAR_CELL,
        tracker: RatingClickTracker | None = None,
    ) -> None:
        super().__init__(parent)
        self._rating = 0
        self._read_only = False
        self._click_target: object = None
        # 列表会在改分后重建控件，需要长生命周期的手势判定时才由外部传入 tracker。
        self._click_tracker = tracker or RatingClickTracker()
        # 列表等紧凑场景可传更小的 cell；字号跟着缩，字形才不会顶到相邻格。
        self._cell = cell
        self._font_pixel_size = max(1, round(cell * 0.75))
        self.setFixedSize(cell * STAR_COUNT, METRICS.icon_button)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setToolTip(_CANCEL_HINT)

    def set_rating(self, rating: int) -> None:
        self._rating = min(max(0, rating), STAR_COUNT)
        self.update()

    def set_click_target(self, target: object) -> None:
        """切换到另一本书等不同目标后再点同分，不应被当成「再点一次」取消。"""
        self._click_target = target

    def set_read_only(self, read_only: bool) -> None:
        self._read_only = read_only
        self.setCursor(
            Qt.CursorShape.ArrowCursor
            if read_only
            else Qt.CursorShape.PointingHandCursor
        )
        self.setToolTip("锁定状态下不可修改评分" if read_only else _CANCEL_HINT)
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
        self.rating_selected.emit(
            self._click_tracker.resolve(self._click_target, self._rating, star)
        )
