"""元数据栏：点击字段就地编辑，回车提交，失焦放弃；评分直接点星。"""

from PySide6.QtCore import QEvent, Qt, Signal
from PySide6.QtWidgets import (
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QSizePolicy,
    QWidget,
)

from novelmanager.models.book import Book
from novelmanager.views.theme import METRICS
from novelmanager.views.widgets.section_title import SectionTitle
from novelmanager.views.widgets.star_rating import StarRatingWidget


class _ClickableLabel(QLabel):
    clicked = Signal()

    def __init__(self, text: str = "", parent=None) -> None:
        super().__init__(text, parent)
        self._full_text = text
        # 书名与标签可能很长：横向尺寸交给布局分配、超出部分画省略号，
        # 否则 QLabel 会按全文宽度要空间，把中间的元数据栏撑得比窗口还宽。
        self.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
        self.setMinimumWidth(METRICS.metadata_value_min_width)
        self._apply_elide()

    def setText(self, text: str) -> None:
        self._full_text = text
        self._apply_elide()

    def resizeEvent(self, event) -> None:
        super().resizeEvent(event)
        self._apply_elide()

    def _apply_elide(self) -> None:
        width = max(self.width(), METRICS.metadata_value_min_width)
        elided = self.fontMetrics().elidedText(
            self._full_text, Qt.TextElideMode.ElideRight, width
        )
        # 走 QLabel 的实现，避免再次进入本类的 setText。
        QLabel.setText(self, elided)

    def mousePressEvent(self, event) -> None:
        if event.button() == Qt.MouseButton.LeftButton:
            self.clicked.emit()
        super().mousePressEvent(event)


class _InlineField(QWidget):
    """显示值与输入框叠放，点击进入编辑，回车提交，失焦恢复原值。"""

    committed = Signal(str)

    def __init__(self, caption: str, parent=None) -> None:
        super().__init__(parent)
        self._value = ""
        self._editable = False
        self._editing = False

        self.caption_label = SectionTitle(caption, self)
        self.value_label = _ClickableLabel("—", self)
        self.edit = QLineEdit(self)
        self.edit.hide()
        self.edit.installEventFilter(self)

        layout = QHBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(METRICS.gap_xs)
        layout.addWidget(self.caption_label)
        layout.addWidget(self.value_label, 1)
        layout.addWidget(self.edit, 1)

        self.value_label.clicked.connect(self.start_edit)
        self.edit.returnPressed.connect(self._commit)

    def set_value(self, value: str, *, editable: bool) -> None:
        if self._editing:
            self._finish()
        self._value = value
        self._editable = editable
        self.value_label.setText(value or "—")
        self.value_label.setEnabled(editable)
        self.value_label.setCursor(
            Qt.CursorShape.PointingHandCursor
            if editable
            else Qt.CursorShape.ArrowCursor
        )
        # 显示值可能被省略，完整内容放进提示里，仍能确认当前写的是什么。
        tooltip = value or "—"
        if editable:
            tooltip = f"{tooltip}\n点击编辑{self.caption_label.text()}"
        self.value_label.setToolTip(tooltip)

    def start_edit(self) -> None:
        if not self._editable or self._editing:
            return
        self._editing = True
        self.edit.setText(self._value)
        self.value_label.hide()
        self.edit.show()
        self.edit.setFocus()
        self.edit.selectAll()

    def eventFilter(self, obj, event) -> bool:
        if (
            obj is self.edit
            and event.type() == QEvent.Type.FocusOut
            and self._editing
        ):
            # 失焦视为放弃，恢复为进入编辑前的值。
            self._finish()
        return super().eventFilter(obj, event)

    def _commit(self) -> None:
        value = self.edit.text().strip()
        self._finish()
        if value != self._value:
            self.committed.emit(value)

    def _finish(self) -> None:
        self._editing = False
        self.edit.hide()
        self.value_label.setText(self._value or "—")
        self.value_label.show()


class MetadataBar(QWidget):
    field_committed = Signal(str, str)
    rating_selected = Signal(int)

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self.setObjectName("metadataBar")
        self._book: Book | None = None
        self._locked = False

        self.fields = {
            "title": _InlineField("书名", self),
            "author": _InlineField("作者", self),
            "tags": _InlineField("标签", self),
        }
        self.rating_caption = SectionTitle("评分", self)
        self.rating_widget = StarRatingWidget(self)

        layout = QHBoxLayout(self)
        layout.setContentsMargins(
            METRICS.panel_padding, METRICS.gap_xs, METRICS.panel_padding, METRICS.gap_xs
        )
        layout.setSpacing(METRICS.gap_l)
        layout.addWidget(self.fields["title"], 2)
        layout.addWidget(self.fields["author"], 1)
        layout.addWidget(self.fields["tags"], 2)
        layout.addWidget(self.rating_caption)
        layout.addWidget(self.rating_widget)

        for name, field in self.fields.items():
            field.committed.connect(
                lambda value, key=name: self.field_committed.emit(key, value)
            )
        self.rating_widget.rating_selected.connect(self.rating_selected.emit)

        self.set_book(None)

    def set_book(self, book: Book | None) -> None:
        self._book = book
        editable = book is not None and not self._locked
        self.setEnabled(book is not None)
        self.fields["title"].set_value(book.title if book else "", editable=editable)
        self.fields["author"].set_value(book.author if book else "", editable=editable)
        tags = " ".join(book.tags) if book else ""
        self.fields["tags"].set_value(tags, editable=editable)
        self.rating_widget.set_rating(book.rating if book else 0)
        # 换一本书后，上一个目标的连点状态不应延续到当前这本。
        self.rating_widget.set_click_target(book.book_id if book else None)
        self.rating_widget.set_read_only(not editable)

    def set_locked(self, locked: bool) -> None:
        self._locked = locked
        self.set_book(self._book)
