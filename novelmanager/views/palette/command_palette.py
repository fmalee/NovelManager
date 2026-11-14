"""Command Palette：浮层输入框 + 结果列表，只负责展示与键位，不做查询。"""

from pathlib import Path

from PySide6.QtCore import QEvent, QPoint, Qt, Signal
from PySide6.QtWidgets import (
    QDialog,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QVBoxLayout,
)

from novelmanager.models.shelf_model import PaletteEntry

_PATH_ROLE = Qt.ItemDataRole.UserRole
_PALETTE_WIDTH = 560
_PALETTE_HEIGHT = 380


class CommandPalette(QDialog):
    query_changed = Signal(str)
    entry_activated = Signal(object)

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self.setWindowFlags(
            Qt.WindowType.Popup | Qt.WindowType.FramelessWindowHint
        )
        self.resize(_PALETTE_WIDTH, _PALETTE_HEIGHT)

        self.input = QLineEdit(self)
        self.input.setPlaceholderText("输入书名、作者或标签…")
        self.input.setClearButtonEnabled(True)
        self.input.installEventFilter(self)

        self.results = QListWidget(self)
        self.results.setAlternatingRowColors(True)
        self.results.setUniformItemSizes(True)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(8, 8, 8, 8)
        layout.setSpacing(6)
        layout.addWidget(self.input)
        layout.addWidget(self.results, 1)

        # 边框与分隔线使用调色板颜色，深浅主题下都不会出现突兀的死灰。
        self.setStyleSheet(
            "CommandPalette {"
            " background: palette(window);"
            " border: 1px solid palette(mid);"
            " }"
            "QLineEdit {"
            " font-size: 15px;"
            " padding: 6px;"
            " background: palette(base);"
            " border: 1px solid palette(mid);"
            " border-radius: 4px;"
            " }"
            "QListWidget { border: none; }"
            "QListWidget::item { padding: 4px; }"
        )

        self.input.textChanged.connect(self.query_changed.emit)
        self.results.installEventFilter(self)
        self.results.itemDoubleClicked.connect(self._activate_item)

    def open_palette(self) -> None:
        """清空上次输入并出现在父窗口上方，不触发一次多余的查询。"""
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
