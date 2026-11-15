"""评分页：点星星按分数筛选书目，再慢速点同一分数取消筛选。"""

import time

from PySide6.QtCore import Signal
from PySide6.QtWidgets import QApplication, QHBoxLayout, QLabel, QVBoxLayout, QWidget

from novelmanager.constants import RATED_LIST_LIMIT
from novelmanager.models.shelf_model import ShelfEntry
from novelmanager.views.library.book_list_panel import BookListPanel
from novelmanager.views.theme import METRICS
from novelmanager.views.widgets.section_title import make_secondary
from novelmanager.views.widgets.star_rating import StarRatingWidget


class RatingPanel(QWidget):
    refresh_requested = Signal()
    book_activated = Signal(object)
    rating_changed = Signal(int, int)
    filter_changed = Signal(object)

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self._filter: int | None = None
        self._last_click_at = 0.0

        header = QWidget(self)
        row = QHBoxLayout(header)
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(METRICS.gap_s)
        self.stars = StarRatingWidget(header)
        self.stars.setToolTip(
            "点第几颗星就只看该评分的书；隔一会儿再点同一分数可取消筛选"
        )
        self.hint = QLabel("", header)
        make_secondary(self.hint)
        row.addWidget(self.stars)
        row.addWidget(self.hint, 1)

        self.books = BookListPanel("还没有评分的书", self, header=header)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.addWidget(self.books)

        self.stars.rating_selected.connect(self._on_star_clicked)
        self.books.refresh_requested.connect(self.refresh_requested.emit)
        self.books.book_activated.connect(self.book_activated.emit)
        self.books.rating_changed.connect(self.rating_changed.emit)
        self._sync_hint()

    def current_filter(self) -> int | None:
        return self._filter

    def set_books(self, entries: list[ShelfEntry]) -> None:
        self.books.set_books(entries)

    def _on_star_clicked(self, value: int) -> None:
        """同一分数在双击间隔之外被再次点击才算取消，快速双击不会清掉筛选。"""
        interval = QApplication.doubleClickInterval() / 1000
        now = time.monotonic()
        if value == self._filter and now - self._last_click_at > interval:
            self._filter = None
        else:
            self._filter = value
        self._last_click_at = now
        self.stars.set_rating(self._filter or 0)
        self._sync_hint()
        self.filter_changed.emit(self._filter)

    def _sync_hint(self) -> None:
        if self._filter:
            self.hint.setText(f"仅显示 {self._filter} 星")
        else:
            self.hint.setText(f"全部有评分的书（最多 {RATED_LIST_LIMIT} 本）")
