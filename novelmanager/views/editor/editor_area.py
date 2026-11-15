"""编辑器区域：标签栏 + 阅读区，负责新建、切换与标签状态显示。"""

from PySide6.QtCore import QEvent, QPoint, QRectF, Qt, Signal
from PySide6.QtGui import QColor, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import (
    QAbstractButton,
    QMenu,
    QStackedWidget,
    QTabBar,
    QVBoxLayout,
    QWidget,
)

from novelmanager.models.document import Document
from novelmanager.views.editor.editor_widget import EditorWidget
from novelmanager.views.theme import METRICS, colors_for_palette


class _TabCloseButton(QAbstractButton):
    """自绘的标签关闭按钮：只画一个小叉，悬停加深；不叠加额外底色。

    macOS 原生按钮是系统样式的红色小圆叉，配色不受主题控制、还会画到标签矩形外，
    所以这里完全自绘，颜色只从主题 token 取。
    """

    def __init__(self, tab_bar: QTabBar) -> None:
        super().__init__(tab_bar)
        self._tab_bar = tab_bar
        # 视觉图标很小，点击区保持 24×20，避免变小后难以命中。
        self.setFixedSize(METRICS.tab_close_slot, METRICS.tab_close_box)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setToolTip("关闭标签")
        self.setFocusPolicy(Qt.FocusPolicy.NoFocus)

    def changeEvent(self, event) -> None:
        super().changeEvent(event)
        # 切换外观后调色板会变，颜色在 paintEvent 里按新 token 重取，重绘即可。
        if event.type() == QEvent.Type.PaletteChange:
            self.update()

    def paintEvent(self, _event) -> None:
        colors = colors_for_palette(self.palette())
        selected = self._tab_index() == self._tab_bar.currentIndex()
        hovering = self.underMouse() or self.isDown()

        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        # 只画叉本身，不画圆底：标签背景统一由 QTabBar 绘制，按钮叠加底色会显得突兀。
        color = QColor(colors.text if hovering else colors.secondary)
        color.setAlpha(235 if hovering else (190 if selected else 135))
        pen = QPen(color, 1.2)
        pen.setCapStyle(Qt.PenCapStyle.RoundCap)
        painter.setPen(pen)

        inset = (METRICS.tab_close_box - METRICS.tab_close_icon) / 2
        icon = QRectF(
            inset,
            (self.height() - METRICS.tab_close_icon) / 2,
            METRICS.tab_close_icon,
            METRICS.tab_close_icon,
        )
        painter.drawLine(icon.topLeft(), icon.bottomRight())
        painter.drawLine(icon.topRight(), icon.bottomLeft())

    def _tab_index(self) -> int:
        for index in range(self._tab_bar.count()):
            if self._tab_bar.tabButton(index, QTabBar.ButtonPosition.RightSide) is self:
                return index
        return -1


class EditorTabBar(QTabBar):
    """标签栏：把平台原生关闭按钮换成自绘按钮，并只在悬停或选中时显示。"""

    tabContextRequested = Signal(int, QPoint)

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self._hovered = -1
        self._always_show_close = False
        self.setMouseTracking(True)
        self.currentChanged.connect(self._on_current_changed)

    def set_always_show_close(self, always: bool) -> None:
        """开关控制是否让所有标签常驻关闭按钮，而不是只在悬停/选中时出现。"""
        if always == self._always_show_close:
            return
        self._always_show_close = always
        self._update_close_buttons()

    def tabInserted(self, index: int) -> None:
        super().tabInserted(index)
        # 父类会按平台样式创建原生按钮，这里立即换掉；槽位仍由 QTabBar 排在右侧。
        button = _TabCloseButton(self)
        button.clicked.connect(
            lambda _checked=False, target=button: self._emit_close(target)
        )
        self.setTabButton(index, QTabBar.ButtonPosition.RightSide, button)
        self._update_close_buttons()

    def event(self, event) -> bool:
        if event.type() == QEvent.Type.MouseMove:
            index = self.tabAt(event.position().toPoint())
            if index != self._hovered:
                self._hovered = index
                self._update_close_buttons()
        elif event.type() == QEvent.Type.Leave:
            self._hovered = -1
            self._update_close_buttons()
        return super().event(event)

    def _on_current_changed(self, _index: int) -> None:
        self._update_close_buttons()

    def _update_close_buttons(self) -> None:
        # 只改可见性：按钮的槽位始终保留，标签宽度不会随鼠标进出而跳动。
        current = self.currentIndex()
        for index in range(self.count()):
            button = self.tabButton(index, QTabBar.ButtonPosition.RightSide)
            if button is not None:
                button.setVisible(
                    self._always_show_close
                    or index == current
                    or index == self._hovered
                )
        # 当前标签的圆弧画在标签矩形之外，局部重绘会留下旧弧线，这里整体重画一次。
        self.update()

    def contextMenuEvent(self, event) -> None:
        # QContextMenuEvent 不是 QSinglePointEvent，只有 pos()/globalPos()，没有 position()。
        index = self.tabAt(event.pos())
        if index < 0:
            super().contextMenuEvent(event)
            return
        self.setCurrentIndex(index)
        self.tabContextRequested.emit(index, event.globalPos())
        event.accept()

    def _emit_close(self, button: QAbstractButton) -> None:
        for index in range(self.count()):
            if self.tabButton(index, QTabBar.ButtonPosition.RightSide) is button:
                self.tabCloseRequested.emit(index)
                return

    def paintEvent(self, event) -> None:
        super().paintEvent(event)
        self._paint_current_flare()

    def _paint_current_flare(self) -> None:
        """当前标签与正文相接处向两侧展开成圆弧，像 Chrome 一样连到正文区域。

        QSS 画不了凹角，这里在标签底角外侧补两块正文底色：四分之一圆与标签侧边相切，
        到标签栏底边转为水平，标签底边看起来就向两侧展开；再抹掉交界处的 1px 分隔线，
        并沿圆弧补回描边，与标签左右边框接上。
        """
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
        painter.setBrush(QColor(colors.editor))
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


class EditorArea(QWidget):
    """用 QTabBar 与 QStackedWidget 拼装。

    QTabWidget 无法把控件插到标签栏与正文之间，查找替换栏需要这个位置，
    所以这里自行组合。对外保留原 QTabWidget 的常用方法名，减少调用方改动。
    """

    tabCloseRequested = Signal(int)
    currentChanged = Signal(int)
    tabActionRequested = Signal(int, str)

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self._untitled_count = 0
        self._titles: dict[EditorWidget, str] = {}
        self._editors: list[EditorWidget] = []

        self.tab_bar = EditorTabBar(self)
        self.tab_bar.setObjectName("editorTabs")
        # 不用 documentMode：macOS 下它会让标签栏底座按系统外观原生绘制，
        # 切换应用主题时不会跟随，浅色主题里会留下一条深色底。
        self.tab_bar.setMovable(True)
        self.tab_bar.setTabsClosable(True)
        self.tab_bar.setElideMode(Qt.TextElideMode.ElideRight)
        self.tab_bar.setUsesScrollButtons(True)
        # 不让单个标签撑满整条标签栏，宽度按标题自适应并以主题的最小宽度兜底。
        self.tab_bar.setExpanding(False)

        self.stack = QStackedWidget(self)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)
        layout.addWidget(self.tab_bar)
        layout.addWidget(self.stack, 1)

        self.tab_bar.tabCloseRequested.connect(self.tabCloseRequested.emit)
        self.tab_bar.currentChanged.connect(self._on_current_changed)
        self.tab_bar.tabMoved.connect(self._on_tab_moved)
        self.tab_bar.tabContextRequested.connect(self._show_tab_menu)

    def set_below_tabs_widget(self, widget: QWidget) -> None:
        """把控件插到标签栏与正文之间，用于放置查找替换栏。"""
        self.layout().insertWidget(1, widget)

    def set_always_show_close_buttons(self, always: bool) -> None:
        self.tab_bar.set_always_show_close(always)

    def _show_tab_menu(self, index: int, position: QPoint) -> None:
        menu = self._build_tab_menu(index)
        if menu is not None:
            menu.exec(position)

    def _build_tab_menu(self, index: int) -> QMenu | None:
        """标签右键菜单：读写文件的操作只在已保存到磁盘的标签上可用。"""
        editor = self.widget(index)
        if editor is None:
            return None
        has_path = editor.document_state.path is not None
        menu = QMenu(self)
        for text, key, enabled in (
            ("保存", "save", True),
            ("关闭", "close", True),
            ("关闭其他", "close_others", self.count() > 1),
            ("关闭全部", "close_all", True),
        ):
            action = menu.addAction(text)
            action.setData(key)
            action.setEnabled(enabled)
        menu.addSeparator()
        for text, key in (
            ("重命名…", "rename"),
            ("删除…", "delete"),
            ("在 Finder 中显示", "reveal"),
        ):
            action = menu.addAction(text)
            action.setData(key)
            action.setEnabled(has_path)
        # 统一在菜单上分发：选中项把自身动作键回传给控制器，避免逐个连 lambda。
        menu.triggered.connect(
            lambda action: self.tabActionRequested.emit(index, action.data())
        )
        return menu

    def new_tab(self, document: Document | None = None) -> EditorWidget:
        document = document or Document()
        editor = EditorWidget(document, self)
        title = self._tab_title(document)
        self._titles[editor] = title
        self._editors.append(editor)
        self.stack.addWidget(editor)
        index = self.tab_bar.addTab(title)
        editor.document().modificationChanged.connect(
            lambda _modified, target=editor: self._apply_tab_text(target)
        )
        self.setCurrentIndex(index)
        editor.setFocus()
        return editor

    def current_editor(self) -> EditorWidget | None:
        index = self.currentIndex()
        if 0 <= index < len(self._editors):
            return self._editors[index]
        return None

    def set_tab_title(self, editor: EditorWidget, title: str) -> None:
        self._titles[editor] = title
        self._apply_tab_text(editor)

    def tab_title(self, editor: EditorWidget) -> str:
        return self._titles.get(editor, "")

    # 以下为与 QTabWidget 同名的常用接口，维持原有调用方式。
    def count(self) -> int:
        return self.tab_bar.count()

    def widget(self, index: int) -> EditorWidget | None:
        if 0 <= index < len(self._editors):
            return self._editors[index]
        return None

    def indexOf(self, editor: EditorWidget) -> int:
        try:
            return self._editors.index(editor)
        except ValueError:
            return -1

    def currentIndex(self) -> int:
        return self.tab_bar.currentIndex()

    def setCurrentIndex(self, index: int) -> None:
        self.tab_bar.setCurrentIndex(index)

    def currentWidget(self) -> EditorWidget | None:
        return self.current_editor()

    def setCurrentWidget(self, editor: EditorWidget) -> None:
        self.setCurrentIndex(self.indexOf(editor))

    def removeTab(self, index: int) -> None:
        if not 0 <= index < len(self._editors):
            return
        editor = self._editors.pop(index)
        self._titles.pop(editor, None)
        self.stack.removeWidget(editor)
        editor.deleteLater()
        self.tab_bar.removeTab(index)
        self._on_current_changed(self.tab_bar.currentIndex())

    def tabText(self, index: int) -> str:
        return self.tab_bar.tabText(index)

    def tabBar(self) -> QTabBar:
        return self.tab_bar

    def tabsClosable(self) -> bool:
        return self.tab_bar.tabsClosable()

    def moveTab(self, from_index: int, to_index: int) -> None:
        self.tab_bar.moveTab(from_index, to_index)

    def _on_current_changed(self, index: int) -> None:
        if 0 <= index < len(self._editors):
            editor = self._editors[index]
            if self.stack.currentWidget() is not editor:
                self.stack.setCurrentWidget(editor)
        self.currentChanged.emit(index)

    def _on_tab_moved(self, from_index: int, to_index: int) -> None:
        if 0 <= from_index < len(self._editors):
            editor = self._editors.pop(from_index)
            self._editors.insert(to_index, editor)

    def _apply_tab_text(self, editor: EditorWidget) -> None:
        index = self.indexOf(editor)
        if index < 0:
            return
        title = self._titles.get(editor, "")
        # 分片载入本身会短暂置位 modified，载入期间不显示未保存黑点以免闪烁。
        if editor.document().isModified() and not editor.is_loading():
            title = f"{title} ●"
        self.tab_bar.setTabText(index, title)

    def _tab_title(self, document: Document) -> str:
        if document.path is not None:
            return document.title
        self._untitled_count += 1
        return f"未命名 {self._untitled_count}"
