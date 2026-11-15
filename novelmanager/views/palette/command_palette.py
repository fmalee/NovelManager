"""Command Palette：浮层输入框 + 结果列表，只负责展示与键位，不做查询。"""

from pathlib import Path

from PySide6.QtCore import QEvent, QPoint, QTimer, Qt, Signal
from PySide6.QtWidgets import (
    QDialog,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QVBoxLayout,
)

from novelmanager.models.shelf_model import PaletteEntry
from novelmanager.views.theme import METRICS

_PATH_ROLE = Qt.ItemDataRole.UserRole


class CommandPalette(QDialog):
    query_changed = Signal(str)
    entry_activated = Signal(object)

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self.setObjectName("commandPalette")
        # 不用 Qt.Popup：macOS 上 popup 无法成为 key window，键盘事件仍发给编辑器，
        # 输入法也不会附着到输入框，表现为点不进输入框、打不出中文。
        self.setWindowFlags(
            Qt.WindowType.Dialog | Qt.WindowType.FramelessWindowHint
        )
        self.setModal(False)
        self.resize(METRICS.palette_width, METRICS.palette_height)
        self._was_active = False

        self.input = QLineEdit(self)
        self.input.setPlaceholderText("输入书名、作者或标签…")
        self.input.setClearButtonEnabled(True)
        self.input.installEventFilter(self)

        self.results = QListWidget(self)
        self.results.setUniformItemSizes(True)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(
            METRICS.panel_padding,
            METRICS.panel_padding,
            METRICS.panel_padding,
            METRICS.panel_padding,
        )
        layout.setSpacing(METRICS.gap_s)
        layout.addWidget(self.input)
        layout.addWidget(self.results, 1)

        self.input.textChanged.connect(self.query_changed.emit)
        self.results.installEventFilter(self)
        self.results.itemDoubleClicked.connect(self._activate_item)

    def open_palette(self) -> None:
        """清空上次输入并出现在父窗口上方，不触发一次多余的查询。"""
        self._was_active = False
        self.input.blockSignals(True)
        self.input.clear()
        self.input.blockSignals(False)
        parent = self.parentWidget()
        if parent is not None:
            center = parent.rect().center()
            self.move(
                parent.mapToGlobal(
                    QPoint(center.x() - self.width() // 2, center.y() // 2)
                )
            )
        self.show()
        self.raise_()
        self.activateWindow()
        self.input.setFocus()
        # 激活窗口要等系统处理完当前事件，之后的焦点恢复会覆盖这次 setFocus。
        QTimer.singleShot(0, self._ensure_input_focus)

    def _ensure_input_focus(self) -> None:
        if self.isVisible():
            self.input.setFocus()

    def set_results(self, entries: list[PaletteEntry]) -> None:
        self.results.clear()
        for entry in entries:
            self.results.addItem(self._build_item(entry))
        if self.results.count():
            self.results.setCurrentRow(0)
        else:
            placeholder = QListWidgetItem("没有匹配的书")
            placeholder.setFlags(Qt.ItemFlag.NoItemFlags)
            self.results.addItem(placeholder)

    def current_path(self) -> Path | None:
        item = self.results.currentItem()
        if item is None:
            return None
        value = item.data(_PATH_ROLE)
        return Path(value) if value else None

    def event(self, event) -> bool:
        if event.type() == QEvent.Type.WindowActivate:
            self._was_active = True
        elif event.type() == QEvent.Type.WindowDeactivate and self._was_active:
            # 取代 Popup 的点击外部关闭：点到主窗口或切到别的应用时收起。
            self.close()
        return super().event(event)

    def eventFilter(self, obj, event) -> bool:
        if obj in (self.input, self.results) and event.type() == QEvent.Type.KeyPress:
            key = event.key()
            if obj is self.input and key == Qt.Key.Key_Down:
                self._move_selection(1)
                return True
            if obj is self.input and key == Qt.Key.Key_Up:
                self._move_selection(-1)
                return True
            if key in (Qt.Key.Key_Return, Qt.Key.Key_Enter):
                path = self.current_path()
                if path is not None:
                    self._emit_activation(path)
                return True
            if key == Qt.Key.Key_Escape:
                self.close()
                return True
        return super().eventFilter(obj, event)

    def _build_item(self, entry: PaletteEntry) -> QListWidgetItem:
        book = entry.book
        parts = [book.title or entry.path.stem, book.author or "佚名"]
        if book.word_count:
            parts.append(f"{book.word_count:,} 字")
        if book.last_read_at:
            parts.append(f"最近 {book.last_read_at[:16]}")
        item = QListWidgetItem("  ·  ".join(parts))
        item.setData(_PATH_ROLE, str(entry.path))
        item.setToolTip(str(entry.path))
        return item

    def _move_selection(self, step: int) -> None:
        count = self.results.count()
        if count == 0:
            return
        row = self.results.currentRow()
        if row < 0:
            row = 0
        else:
            row = min(max(row + step, 0), count - 1)
        self.results.setCurrentRow(row)

    def _activate_item(self, item: QListWidgetItem) -> None:
        value = item.data(_PATH_ROLE)
        if value:
            self._emit_activation(Path(value))

    def _emit_activation(self, path: Path) -> None:
        self.close()
        self.entry_activated.emit(path)
