"""界面小件：统一的小标题与次要文字样式，减少侧栏视觉噪声。"""

from PySide6.QtGui import QPalette
from PySide6.QtWidgets import QLabel


def make_secondary(label: QLabel, *, small: bool = True) -> None:
    """把提示类文字调成次要色；small 时字号降一档。"""
    font = label.font()
    size = font.pointSizeF()
    if small and size > 0:
        font.setPointSizeF(max(size - 1.0, 9.0))
        label.setFont(font)
    palette = label.palette()
    palette.setColor(
        QPalette.ColorRole.WindowText,
        palette.color(QPalette.ColorRole.PlaceholderText),
    )
    label.setPalette(palette)


class SectionTitle(QLabel):
    """面板标题：比正文小一号、加粗、次要色，避免和内容抢注意力。"""

    def __init__(self, text: str, parent=None) -> None:
        super().__init__(text, parent)
        font = self.font()
        font.setBold(True)
        self.setFont(font)
        make_secondary(self)
