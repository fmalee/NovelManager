"""当前标签带外展圆弧的标签栏，编辑器与左右侧栏共用。"""

from PySide6.QtCore import Qt
from PySide6.QtGui import QColor, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import QTabBar

from novelmanager.views.theme import METRICS, colors_for_palette


class FlaredTabBar(QTabBar):
    """当前标签底边向两侧展开成圆弧，像 Chrome 一样与下方内容连成一体。

    QSS 只能画正圆角，底角外侧的凹角要在 paintEvent 里补画；`fill_role` 指定填充色
    取下方内容区的颜色（编辑器是 editor，侧栏是 panel），接缝才不会露出色差。
    """

    def __init__(self, parent=None, fill_role: str = "editor") -> None:
        super().__init__(parent)
        self._fill_role = fill_role
        # macOS 原生样式会在标签栏底部画一条带竖向收边的「底座」，首尾标签留出圆弧
        # 落点后，这两段收边就露在标签栏两端，看起来像两条竖线；底边线改由 QSS 负责。
        self.setDrawBase(False)
        # 圆弧画在标签矩形之外，切换当前页时 QTabBar 只重绘新旧标签，这里整体重画。
        self.currentChanged.connect(self._repaint)

    def _repaint(self, *_args) -> None:
        self.update()

    def paintEvent(self, event) -> None:
        super().paintEvent(event)
        self._paint_current_flare()

    def _paint_current_flare(self) -> None:
        index = self.currentIndex()
        if index < 0:
            return
        rect = self.tabRect(index)
        flare = METRICS.tab_flare
        bottom = self.height()
        if rect.width() <= flare * 2 or rect.height() <= flare:
            return
        if rect.bottom() < bottom - 2:
            return

        colors = colors_for_palette(self.palette())
        fill = getattr(colors, self._fill_role)
        # 首尾标签在 QSS 里多留了 tab_flare 的外边距，标签主体比 tabRect 内缩一档，
        # 圆弧正好画在这段空隙里，首尾标签的外展圆弧才不会被标签栏边界裁掉。
        body_left = rect.left() + (flare if index == 0 else 0)
        body_right = rect.right() + 1 - (flare if index == self.count() - 1 else 0)
        # 四分之一圆的贝塞尔控制点系数；圆心在标签底角内侧，圆弧向外下方展开。
        k = flare * 0.5523
        left_arc = QPainterPath()
        left_arc.moveTo(body_left, bottom - flare)
        left_arc.cubicTo(
            body_left,
            bottom - flare + k,
            body_left - flare + k,
            bottom,
            body_left - flare,
            bottom,
        )
        right_arc = QPainterPath()
        right_arc.moveTo(body_right, bottom - flare)
        right_arc.cubicTo(
            body_right,
            bottom - flare + k,
            body_right + flare - k,
            bottom,
            body_right + flare,
            bottom,
        )

        # 圆弧与底角围出的两块月牙，向内多填 1px 盖掉底角处残留的竖边框。
        feet = QPainterPath()
        feet.moveTo(body_left + 1, bottom - flare)
        feet.lineTo(body_left + 1, bottom)
        feet.lineTo(body_left - flare, bottom)
        feet.cubicTo(
            body_left - flare + k,
            bottom,
            body_left,
            bottom - flare + k,
            body_left,
            bottom - flare,
        )
        feet.closeSubpath()
        feet.moveTo(body_right - 1, bottom - flare)
        feet.lineTo(body_right - 1, bottom)
        feet.lineTo(body_right + flare, bottom)
        feet.cubicTo(
            body_right + flare - k,
            bottom,
            body_right,
            bottom - flare + k,
            body_right,
            bottom - flare,
        )
        feet.closeSubpath()

        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor(fill))
        painter.drawPath(feet)
        # 标签底边之外的 1px 分隔线一并盖掉，接缝才干净。
        painter.fillRect(
            body_left - flare,
            bottom - 1,
            body_right - body_left + flare * 2,
            1,
            painter.brush(),
        )

        # 圆弧外侧补回 1px 描边，避免标签左右边框在底角处突然断掉。
        painter.setPen(QPen(QColor(colors.border), 1))
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.drawPath(left_arc)
        painter.drawPath(right_arc)
