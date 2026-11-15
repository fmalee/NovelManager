"""主窗口：承载编辑器区域、查找替换面板与菜单。"""

from PySide6.QtCore import QEvent, QTimer, Qt, Signal
from PySide6.QtGui import QAction, QActionGroup, QColor, QKeySequence
from PySide6.QtWidgets import (
    QDockWidget,
    QGraphicsDropShadowEffect,
    QHBoxLayout,
    QLabel,
    QMainWindow,
    QTabBar,
    QTabWidget,
    QToolButton,
    QVBoxLayout,
    QWidget,
)

from novelmanager.constants import APP_DISPLAY_NAME
from novelmanager.models.book import Book
from novelmanager.models.search_rule import SearchRule
from novelmanager.views.editor.editor_area import EditorArea
from novelmanager.views.editor.find_replace_bar import FindReplaceBar
from novelmanager.views.editor.metadata_bar import MetadataBar
from novelmanager.views.library.book_list_panel import BookListPanel
from novelmanager.views.library.rating_panel import RatingPanel
from novelmanager.views.library.shelf_panel import ShelfPanel
from novelmanager.views.library.tag_panel import TagPanel
from novelmanager.views.palette.command_palette import CommandPalette
from novelmanager.views.sidebar.bookmark_panel import BookmarkPanel
from novelmanager.views.sidebar.chapter_panel import ChapterPanel
from novelmanager.views.sidebar.library_bookmark_panel import LibraryBookmarkPanel
from novelmanager.views.theme import METRICS, appearance_labels, colors_for_palette
from novelmanager.views.widgets.flared_tab_bar import FlaredTabBar
from novelmanager.views.widgets.section_title import SectionTitle


class MainWindow(QMainWindow):
    new_requested = Signal()
    open_requested = Signal()
    shelf_open_requested = Signal()
    save_requested = Signal()
    find_requested = Signal()
    tidy_requested = Signal()
    convert_requested = Signal(str)
    lock_toggled = Signal(bool)
    close_current_requested = Signal()
    close_others_requested = Signal()
    close_all_requested = Signal()
    command_palette_requested = Signal()
    appearance_changed = Signal(str)
    next_tab_requested = Signal()
    previous_tab_requested = Signal()
    close_buttons_always_changed = Signal(bool)
    dock_widths_changed = Signal(int, int)

    def __init__(self, search_rules: tuple[SearchRule, ...] = ()) -> None:
        super().__init__()
        self.setWindowTitle(APP_DISPLAY_NAME)
        self.resize(1100, 760)

        self.editor_area = EditorArea(self)
        self.metadata_bar = MetadataBar(self)
        self.find_bar = FindReplaceBar(search_rules, self)
        # 查找栏跟着标签栏走：收起时也不影响正文上方的层级关系。
        self.editor_area.set_below_tabs_widget(self.find_bar)
        self.find_bar.hide()
        self.command_palette = CommandPalette(self)

        central = QWidget(self)
        outer = QHBoxLayout(central)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(0)

        # 侧栏收起后在窗口边缘保留一枚搜索样式的按钮，用来重新展开。
        self.shelf_expand_button = self._make_expand_button("展开书库")
        self.sidebar_expand_button = self._make_expand_button("展开章节与书签")

        column = QVBoxLayout()
        column.setContentsMargins(0, 0, 0, 0)
        column.setSpacing(0)
        column.addWidget(self.editor_area, 1)
        column.addWidget(self.metadata_bar)

        outer.addWidget(self.shelf_expand_button)
        outer.addLayout(column, 1)
        outer.addWidget(self.sidebar_expand_button)
        self.setCentralWidget(central)

        self.stats_label = QLabel("", self)
        self.statusBar().addPermanentWidget(self.stats_label)
        self.position_label = QLabel("", self)
        self.statusBar().addPermanentWidget(self.position_label)
        self.lock_label = QLabel("已锁定 · 空格翻页", self)
        self.lock_label.setVisible(False)
        self.statusBar().addPermanentWidget(self.lock_label)

        # 状态栏里的锁定开关：不做成醒目按钮，只用一层描边和轻微阴影表示可点。
        self.lock_button = QToolButton(self)
        self.lock_button.setObjectName("statusLock")
        self.lock_button.setText("锁定阅读")
        self.lock_button.setToolTip("锁定后只能翻页，与「视图 → 锁定阅读」同一开关")
        self.lock_button.setCheckable(True)
        self.lock_button.setCursor(Qt.CursorShape.PointingHandCursor)
        self._lock_shadow = QGraphicsDropShadowEffect(self.lock_button)
        self._lock_shadow.setBlurRadius(8)
        self._lock_shadow.setOffset(0, 1)
        self.lock_button.setGraphicsEffect(self._lock_shadow)
        self._sync_lock_shadow()
        self.statusBar().addPermanentWidget(self.lock_button)

        self._dock_widths = (METRICS.library_width, METRICS.library_width)
        self._build_shelf()
        self._build_sidebar()
        # 左右两栏宽度统一，避免一侧宽一侧窄把正文挤得不对称。
        self._resize_docks()
        self._docks_sized = False
        self._build_menu()

    def showEvent(self, event) -> None:
        super().showEvent(event)
        # show 之前设置的分栏宽度会在首次布局时被内容 sizeHint 覆盖，
        # 表现为一侧保持 320、另一侧被压成最小值；显示后再校正一次。
        if not self._docks_sized:
            self._docks_sized = True
            QTimer.singleShot(0, self._resize_docks)

    def _resize_docks(self) -> None:
        shelf_width, sidebar_width = self._dock_widths
        self.resizeDocks(
            [self.shelf, self.sidebar],
            [shelf_width, sidebar_width],
            Qt.Orientation.Horizontal,
        )

    def set_side_widths(self, shelf_width: int, sidebar_width: int) -> None:
        self._dock_widths = (shelf_width, sidebar_width)
        self._resize_docks()

    def closeEvent(self, event) -> None:
        # 拖动后的宽度只在关闭时落盘，避免拖动过程中反复写设置；
        # 收起状态下保留上次宽度，不然存下来的是 0。
        widths = [
            dock.width() if dock.isVisible() else stored
            for dock, stored in zip((self.shelf, self.sidebar), self._dock_widths)
        ]
        self.dock_widths_changed.emit(*widths)
        super().closeEvent(event)

    def set_book_title(self, book: Book | None) -> None:
        if book is None:
            self.setWindowTitle(APP_DISPLAY_NAME)
        else:
            self.setWindowTitle(f"{APP_DISPLAY_NAME} — {book.title}")

    def set_locked(self, locked: bool) -> None:
        self.lock_action.blockSignals(True)
        self.lock_action.setChecked(locked)
        self.lock_action.blockSignals(False)
        self.lock_button.setChecked(locked)
        self.lock_label.setVisible(locked)
        self.tidy_action.setEnabled(not locked)
        for action in self.convert_actions:
            action.setEnabled(not locked)
        self.statusBar().showMessage(
            "已锁定，空格向下翻页，Shift+空格向上翻页" if locked else "已解锁，可继续编辑",
            4000,
        )

    def set_reading_position(self, line: int, total: int) -> None:
        """状态栏右侧常驻阅读进度；没有文档时清空，避免残留上一本的数字。"""
        self.position_label.setText(f"行 {line} / {total}" if total > 0 else "")

    def set_book_stats(self, word_count: int, last_read_at: str | None) -> None:
        """状态栏常驻字数与最近阅读时间；没有书籍记录（未保存标签）时清空。"""
        if word_count <= 0 and not last_read_at:
            self.stats_label.setText("")
            return
        parts = [f"{word_count:,} 字"] if word_count > 0 else []
        # 与书架列表一致只显示到分钟，秒级时间对阅读回顾没有意义。
        parts.append(f"最近阅读 {last_read_at[:16]}" if last_read_at else "未读")
        self.stats_label.setText(" · ".join(parts))

    def set_appearance_mode(self, mode: str) -> None:
        """同步「视图 → 外观」的勾选状态，不重复触发切换。"""
        action = self.appearance_actions.get(mode)
        if action is None:
            return
        # 只触发 triggered 的是用户点击；setChecked 只发出 toggled，不会形成回环。
        action.setChecked(True)

    def set_close_buttons_always_visible(self, visible: bool) -> None:
        """恢复「始终显示标签关闭按钮」开关，不把初始化当成用户操作再持久化。"""
        self.close_buttons_always_action.blockSignals(True)
        self.close_buttons_always_action.setChecked(visible)
        self.close_buttons_always_action.blockSignals(False)
        self.editor_area.set_always_show_close_buttons(visible)

    def _on_close_buttons_always_toggled(self, checked: bool) -> None:
        self.editor_area.set_always_show_close_buttons(checked)
        self.close_buttons_always_changed.emit(checked)

    def _build_shelf(self) -> None:
        # 书架、追更、标签、评分共用左侧栏位置，用标签页切换，避免再占一块屏幕空间。
        self.shelf_panel = ShelfPanel(self)
        self.following_panel = BookListPanel("没有带「追更」标签的书", self)
        self.tag_panel = TagPanel(self)
        self.rating_panel = RatingPanel(self)

        self.library_tabs = QTabWidget(self)
        # 侧栏标签条另有一套更窄的左右内边距，由主题按这个名称匹配。
        # 与编辑器标签栏一致：documentMode 在 macOS 下会走原生绘制，不跟随主题；
        # 当前标签同样画外展圆弧，填充色取下方面板色。
        self.library_tabs.setTabBar(FlaredTabBar(fill_role="panel"))
        self.library_tabs.tabBar().setObjectName("sideTabs")
        self.library_tabs.addTab(self.shelf_panel, "书架")
        self.library_tabs.addTab(self.following_panel, "追更")
        self.library_tabs.addTab(self.tag_panel, "标签")
        self.library_tabs.addTab(self.rating_panel, "评分")

        self.shelf = QDockWidget("书库", self)
        self.shelf.setObjectName("shelf")
        self.shelf.setAllowedAreas(Qt.DockWidgetArea.LeftDockWidgetArea)
        # 不需要浮动与关闭，去掉系统标题栏；标签页本身已表达这是书库。
        self.shelf.setFeatures(QDockWidget.DockWidgetFeature.NoDockWidgetFeatures)
        self.shelf.setTitleBarWidget(QWidget())
        self.shelf.setWidget(self.library_tabs)
        self.addDockWidget(Qt.DockWidgetArea.LeftDockWidgetArea, self.shelf)
        self.resizeDocks(
            [self.shelf], [METRICS.library_width], Qt.Orientation.Horizontal
        )

        self.collapse_shelf_button = self._make_collapse_button("收起书库", "«")
        self.collapse_shelf_button.clicked.connect(self.shelf.hide)
        self.library_tabs.setCornerWidget(
            self.collapse_shelf_button, Qt.Corner.TopRightCorner
        )
        self.shelf_expand_button.clicked.connect(self.shelf.show)
        self.shelf.visibilityChanged.connect(self._sync_expand_buttons)

    def _build_sidebar(self) -> None:
        self.chapter_panel = ChapterPanel(self)
        self.bookmark_panel = BookmarkPanel(self)
        self.library_bookmark_panel = LibraryBookmarkPanel(self)
        self.history_panel = BookListPanel("还没有阅读记录", self)
        self.bookmark_title = SectionTitle("本书书签", self)

        # 章节页仍是「章节在上、本书书签在下三分之一」，切到书签页时整页一起隐藏。
        chapter_page = QWidget(self)
        column = QVBoxLayout(chapter_page)
        column.setContentsMargins(0, 0, 0, 0)
        column.setSpacing(0)
        column.addWidget(self.chapter_panel, 2)
        column.addWidget(self._make_section_header(self.bookmark_title))
        column.addWidget(self.bookmark_panel, 1)

        # 与左侧书库一致：章节、书签、历史共用右侧栏位置，用标签页切换。
        self.sidebar_tabs = QTabWidget(self)
        self.sidebar_tabs.setTabBar(FlaredTabBar(fill_role="panel"))
        self.sidebar_tabs.tabBar().setObjectName("sideTabs")
        self.sidebar_tabs.addTab(chapter_page, "章节")
        self.sidebar_tabs.addTab(self.library_bookmark_panel, "书签")
        self.sidebar_tabs.addTab(self.history_panel, "历史")

        self.sidebar = QDockWidget("章节与书签", self)
        self.sidebar.setObjectName("sidebar")
        self.sidebar.setAllowedAreas(Qt.DockWidgetArea.RightDockWidgetArea)
        self.sidebar.setFeatures(QDockWidget.DockWidgetFeature.NoDockWidgetFeatures)
        self.sidebar.setTitleBarWidget(QWidget())
        self.sidebar.setWidget(self.sidebar_tabs)
        self.addDockWidget(Qt.DockWidgetArea.RightDockWidgetArea, self.sidebar)

        self.collapse_sidebar_button = self._make_collapse_button("收起侧栏", "»")
        self.collapse_sidebar_button.clicked.connect(self.sidebar.hide)
        self.sidebar_tabs.setCornerWidget(
            self.collapse_sidebar_button, Qt.Corner.TopRightCorner
        )

        self.chapter_panel.count_changed.connect(self._sync_sidebar_titles)
        self.bookmark_panel.count_changed.connect(self._sync_sidebar_titles)
        self.library_bookmark_panel.count_changed.connect(self._sync_sidebar_titles)
        self._sync_sidebar_titles()

        self.sidebar_expand_button.clicked.connect(self.sidebar.show)
        self.sidebar.visibilityChanged.connect(self._sync_expand_buttons)

    def _make_section_header(
        self, title: SectionTitle, collapse_button: QToolButton | None = None
    ) -> QWidget:
        """面板小标题行；给了收起按钮就放在右端，与左栏的收起按钮对齐。"""
        header = QWidget(self)
        row = QHBoxLayout(header)
        right = METRICS.gap_xs if collapse_button is not None else METRICS.panel_padding
        row.setContentsMargins(METRICS.panel_padding, METRICS.gap_s, right, 0)
        row.setSpacing(METRICS.gap_xs)
        row.addWidget(title)
        row.addStretch(1)
        if collapse_button is not None:
            collapse_button.setParent(header)
            row.addWidget(collapse_button)
        return header

    def _sync_sidebar_titles(self) -> None:
        """数量用小号字跟在标签标题后；「本书书签」是章节页内的小节标题，也带上数量。"""
        chapter_count = self.chapter_panel.count()
        bookmark_count = self.bookmark_panel.count()
        library_count = self.library_bookmark_panel.count()
        self._set_tab_count(0, "章节", chapter_count)
        self._set_tab_count(1, "书签", library_count)
        self.bookmark_title.setText(
            f"本书书签（{bookmark_count}）" if bookmark_count else "本书书签"
        )

    def _set_tab_count(self, index: int, title: str, count: int) -> None:
        """标题与小号数量分开画：数量挂在标签右侧，为 0 时只显示标题。

        小标签换了文字 QTabBar 不会重算标签宽度，只有重新设置一次按钮才会；
        所以每次都换一个新建的小标签，既有按钮由 QTabBar 自行回收。
        """
        self.sidebar_tabs.setTabText(index, title)
        tab_bar = self.sidebar_tabs.tabBar()
        if not count:
            tab_bar.setTabButton(index, QTabBar.ButtonPosition.RightSide, None)
            return
        # 标题与数量之间靠字号与次要色区分，不再加括号，省一点宽度也更清爽。
        label = QLabel(str(count), self.sidebar_tabs)
        label.setProperty("role", "tabCount")
        # 点在小字上也要能切到对应标签页。
        label.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        tab_bar.setTabButton(index, QTabBar.ButtonPosition.RightSide, label)

    def _make_expand_button(self, tooltip: str) -> QToolButton:
        """收起侧栏后留在窗口边缘的展开按钮，样式接近搜索入口。"""
        button = QToolButton(self)
        button.setText("⌕")
        button.setToolTip(tooltip)
        button.setAutoRaise(True)
        button.setFixedWidth(METRICS.toolbar_button)
        font = button.font()
        font.setPixelSize(METRICS.font_title)
        button.setFont(font)
        button.setCursor(Qt.CursorShape.PointingHandCursor)
        button.hide()
        return button

    def _make_collapse_button(self, tooltip: str, text: str) -> QToolButton:
        button = QToolButton(self)
        button.setText(text)
        button.setToolTip(tooltip)
        button.setAutoRaise(True)
        button.setFixedSize(METRICS.icon_button, METRICS.icon_button)
        button.setCursor(Qt.CursorShape.PointingHandCursor)
        return button

    def _sync_expand_buttons(self) -> None:
        self.shelf_expand_button.setVisible(not self.shelf.isVisible())
        self.sidebar_expand_button.setVisible(not self.sidebar.isVisible())

    def _sync_lock_shadow(self) -> None:
        self._lock_shadow.setColor(QColor(colors_for_palette(self.palette()).shadow))

    def changeEvent(self, event) -> None:
        super().changeEvent(event)
        # 切换外观会换整套调色板，阴影也要跟着换成对应深浅的透明度。
        if event.type() == QEvent.Type.PaletteChange and hasattr(self, "_lock_shadow"):
            self._sync_lock_shadow()

    def _build_menu(self) -> None:
        file_menu = self.menuBar().addMenu("文件")

        self.new_action = QAction("新建", self)
        self.new_action.setShortcut(QKeySequence.StandardKey.New)
        self.new_action.triggered.connect(lambda: self.new_requested.emit())
        file_menu.addAction(self.new_action)

        self.open_action = QAction("打开…", self)
        self.open_action.setShortcut(QKeySequence.StandardKey.Open)
        self.open_action.triggered.connect(lambda: self.open_requested.emit())
        file_menu.addAction(self.open_action)

        # Qt 的 Ctrl 在 macOS 上映射为 Command，两个平台都符合习惯。
        self.quick_open_action = QAction("快速打开…", self)
        self.quick_open_action.setShortcut(QKeySequence("Ctrl+P"))
        self.quick_open_action.triggered.connect(
            lambda: self.command_palette_requested.emit()
        )
        file_menu.addAction(self.quick_open_action)

        self.shelf_open_action = QAction("打开书架目录…", self)
        self.shelf_open_action.triggered.connect(
            lambda: self.shelf_open_requested.emit()
        )
        file_menu.addAction(self.shelf_open_action)

        file_menu.addSeparator()
        self.save_action = QAction("保存", self)
        self.save_action.setShortcut(QKeySequence.StandardKey.Save)
        self.save_action.triggered.connect(lambda: self.save_requested.emit())
        file_menu.addAction(self.save_action)

        file_menu.addSeparator()
        self.close_action = QAction("关闭标签", self)
        self.close_action.setShortcut(QKeySequence("Ctrl+W"))
        self.close_action.triggered.connect(lambda: self.close_current_requested.emit())
        file_menu.addAction(self.close_action)

        self.close_others_action = QAction("关闭其他标签", self)
        self.close_others_action.setShortcut(QKeySequence("Ctrl+Shift+W"))
        self.close_others_action.triggered.connect(
            lambda: self.close_others_requested.emit()
        )
        file_menu.addAction(self.close_others_action)

        self.close_all_action = QAction("关闭全部标签", self)
        self.close_all_action.setShortcut(QKeySequence("Ctrl+Alt+W"))
        self.close_all_action.triggered.connect(lambda: self.close_all_requested.emit())
        file_menu.addAction(self.close_all_action)

        edit_menu = self.menuBar().addMenu("编辑")

        self.find_action = QAction("查找替换…", self)
        self.find_action.setShortcut(QKeySequence.StandardKey.Find)
        self.find_action.triggered.connect(lambda: self.find_requested.emit())
        edit_menu.addAction(self.find_action)

        self.tidy_action = QAction("一键整理", self)
        self.tidy_action.triggered.connect(lambda: self.tidy_requested.emit())
        edit_menu.addAction(self.tidy_action)

        edit_menu.addSeparator()
        convert_menu = edit_menu.addMenu("简繁转换")
        self.convert_actions: list[QAction] = []
        for key, label in (
            ("to_traditional", "简体转繁体"),
            ("to_simplified", "繁体转简体"),
        ):
            action = QAction(label, self)
            action.triggered.connect(
                lambda _checked=False, name=key: self.convert_requested.emit(name)
            )
            convert_menu.addAction(action)
            self.convert_actions.append(action)

        view_menu = self.menuBar().addMenu("视图")

        # Qt 在 macOS 上把 Ctrl 映射为 Command、Alt 映射为 Option，一套写法两端都成立。
        # 主快捷键用 Cmd+Option+方向键（更顺手），PgUp/PgDn 作为附加快捷键保留；
        # 菜单只展示第一个，避免一行堆两个组合。
        self.next_tab_action = QAction("下一个标签", self)
        self.next_tab_action.setShortcuts(
            [QKeySequence("Ctrl+Alt+Right"), QKeySequence("Ctrl+PgDown")]
        )
        self.next_tab_action.triggered.connect(lambda: self.next_tab_requested.emit())
        view_menu.addAction(self.next_tab_action)

        self.previous_tab_action = QAction("上一个标签", self)
        self.previous_tab_action.setShortcuts(
            [QKeySequence("Ctrl+Alt+Left"), QKeySequence("Ctrl+PgUp")]
        )
        self.previous_tab_action.triggered.connect(
            lambda: self.previous_tab_requested.emit()
        )
        view_menu.addAction(self.previous_tab_action)

        view_menu.addSeparator()

        self.close_buttons_always_action = QAction("始终显示标签关闭按钮", self)
        self.close_buttons_always_action.setCheckable(True)
        self.close_buttons_always_action.toggled.connect(
            self._on_close_buttons_always_toggled
        )
        view_menu.addAction(self.close_buttons_always_action)

        view_menu.addSeparator()

        self.shelf_action = QAction("显示书库", self)
        self.shelf_action.setCheckable(True)
        self.shelf_action.setChecked(True)
        self.shelf_action.setShortcut(QKeySequence("Ctrl+Shift+B"))
        self.shelf_action.triggered.connect(lambda checked: self.shelf.setVisible(checked))
        self.shelf.visibilityChanged.connect(self.shelf_action.setChecked)
        view_menu.addAction(self.shelf_action)

        self.sidebar_action = QAction("显示侧栏", self)
        self.sidebar_action.setCheckable(True)
        self.sidebar_action.setChecked(True)
        self.sidebar_action.setShortcut(QKeySequence("Ctrl+B"))
        self.sidebar_action.triggered.connect(lambda checked: self.sidebar.setVisible(checked))
        self.sidebar.visibilityChanged.connect(self.sidebar_action.setChecked)
        view_menu.addAction(self.sidebar_action)

        view_menu.addSeparator()
        appearance_menu = view_menu.addMenu("外观")
        self.appearance_group = QActionGroup(self)
        self.appearance_group.setExclusive(True)
        self.appearance_actions: dict[str, QAction] = {}
        for mode, label in appearance_labels().items():
            action = QAction(label, self)
            action.setCheckable(True)
            action.setData(mode)
            action.triggered.connect(
                lambda _checked=False, value=mode: self.appearance_changed.emit(value)
            )
            self.appearance_group.addAction(action)
            appearance_menu.addAction(action)
            self.appearance_actions[mode] = action

        view_menu.addSeparator()
        self.lock_action = QAction("锁定阅读", self)
        self.lock_action.setCheckable(True)
        self.lock_action.setShortcut(QKeySequence("Ctrl+L"))
        self.lock_action.toggled.connect(self.lock_toggled.emit)
        view_menu.addAction(self.lock_action)
        # 状态栏按钮与菜单项是同一个开关，点击后统一走菜单项的 toggled。
        self.lock_button.clicked.connect(
            lambda checked: self.lock_action.setChecked(checked)
        )
