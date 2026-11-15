"""书库交互：书架扫描入库、历史／追更列表、评分与切换书库。"""

import sqlite3
from collections.abc import Callable
from pathlib import Path

from PySide6.QtCore import QCoreApplication, QObject, QThread, QTimer, Signal
from PySide6.QtWidgets import QFileDialog, QMessageBox

from novelmanager.constants import RATED_LIST_LIMIT
from novelmanager.models.shelf_model import ShelfEntry
from novelmanager.services import (
    book_repository,
    database,
    library_scanner,
    settings_store,
)
from novelmanager.services.book_identity import path_from_identity
from novelmanager.utils import paths
from novelmanager.views.main_window import MainWindow


class _ScanThread(QThread):
    """在后台扫描目录，避免几十本书的解析阻塞界面。"""

    progressed = Signal(int)
    scan_finished = Signal(int)
    failed = Signal(str)

    def __init__(self, root: Path, parent: QObject | None = None) -> None:
        super().__init__(parent)
        self._root = root
        self._stopped = False

    def stop(self) -> None:
        self._stopped = True

    def run(self) -> None:
        try:
            books = library_scanner.scan(
                self._root, self._on_progress, lambda: not self._stopped
            )
        except OSError as exc:
            self.failed.emit(f"扫描失败：{exc}")
            return
        self.scan_finished.emit(len(books))

    def _on_progress(self, count: int, _path: Path) -> None:
        # 每本都发信号会让主线程忙于刷新状态栏，按固定间隔合并。
        if count % 10 == 0:
            self.progressed.emit(count)


class LibraryController(QObject):
    def __init__(
        self,
        window: MainWindow,
        open_book: Callable[[Path], None],
        prepare_switch: Callable[[], bool],
        restore_session: Callable[[], None],
    ) -> None:
        super().__init__(window)
        self.window = window
        self.panel = window.shelf_panel
        self.tabs = window.library_tabs
        self.sidebar_tabs = window.sidebar_tabs
        self.history_panel = window.history_panel
        self.following_panel = window.following_panel
        self.tag_panel = window.tag_panel
        self.rating_panel = window.rating_panel
        self._open_book = open_book
        # 换库前把当前标签存档并关闭；换库后恢复新库自己的会话。
        self._prepare_switch = prepare_switch
        self._restore_session = restore_session
        root = settings_store.library_root()
        # 统一解析符号链接，保证与 book_key 记录、视图分组使用同一条路径。
        self._root: Path | None = root.resolve() if root is not None else None
        self._scan_thread: _ScanThread | None = None

        self.panel.refresh_requested.connect(self.refresh_tree)
        self.panel.book_activated.connect(self._open_book)
        window.shelf_open_requested.connect(self.choose_root)

        for panel in (self.history_panel, self.following_panel):
            panel.book_activated.connect(self._open_book)
            panel.refresh_requested.connect(self.refresh_lists)
            panel.rating_changed.connect(self.set_rating)

        self.tag_panel.book_activated.connect(self._open_book)
        self.tag_panel.refresh_requested.connect(self._on_tag_refresh)
        self.tag_panel.rating_changed.connect(self.set_rating)
        self.tag_panel.tag_rating_changed.connect(self.set_tag_rating)
        self.tag_panel.tag_selected.connect(self.show_tag_books)
        self.rating_panel.book_activated.connect(self._open_book)
        self.rating_panel.refresh_requested.connect(self.reload_rating_list)
        self.rating_panel.rating_changed.connect(self.set_rating)
        self.rating_panel.filter_changed.connect(self.reload_rating_list)
        # 切到追更／标签时再读库，保证刚打开过的书和最新标签能及时出现。
        self.tabs.currentChanged.connect(self._on_tab_changed)
        # 历史在右侧栏，同样在切到该页时重新读库。
        self.sidebar_tabs.currentChanged.connect(self._on_sidebar_tab_changed)

        app = QCoreApplication.instance()
        if app is not None:
            app.aboutToQuit.connect(self.stop_scan)

        self.refresh_lists()
        self._restore_root()

    def _restore_root(self) -> None:
        root = self._root
        if root is None:
            self.panel.set_root(None)
            return
        if not root.is_dir():
            self.panel.clear_tree("书架目录不存在，请重新选择或检查目录是否被移动")
            self.window.statusBar().showMessage(f"书架目录不存在：{root}", 6000)
            return
        # 启动时直接铺出目录树；元数据沿用上次扫描结果，不在启动时重扫全库。
        self.panel.set_root(root)

    def choose_root(self) -> None:
        start = (
            str(self._root)
            if self._root is not None and self._root.is_dir()
            else str(Path.home())
        )
        chosen = QFileDialog.getExistingDirectory(self.window, "选择书架根目录", start)
        if not chosen:
            return
        self.switch_root(Path(chosen).resolve())

    def switch_root(self, new_root: Path) -> bool:
        """切换书库：先建好新库，再存档旧库、关标签并恢复新库会话。"""
        if self._root is not None and new_root == self._root:
            return False
        if not new_root.is_dir():
            QMessageBox.warning(self.window, "更换书库", f"目录不存在：{new_root}")
            return False
        if self.window.editor_area.count() > 0:
            answer = QMessageBox.question(
                self.window,
                "更换书库",
                "更换书库会关闭当前标签；未保存的草稿会保存在原书库。是否继续？",
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                QMessageBox.StandardButton.No,
            )
            if answer != QMessageBox.StandardButton.Yes:
                return False
        # 先把新库建好：失败时当前书库与标签都保持原样。
        try:
            database.initialize(paths.database_path_for(new_root))
        except (OSError, sqlite3.Error) as exc:
            QMessageBox.warning(
                self.window, "更换书库", f"无法在该目录创建数据库：{exc}"
            )
            return False
        # 旧目录的扫描还在写库，必须先停掉再切换活动库。
        if not self._prepare_switch():
            self.window.statusBar().showMessage("正在载入文件，请稍后再切换书库", 4000)
            return False
        self.stop_scan()
        paths.set_active_library(new_root)
        settings_store.set_library_root(new_root)
        self._root = new_root
        # 换目录先铺出目录树，扫描只负责后台补元数据，不挡界面。
        self.panel.set_root(self._root)
        self.refresh_lists()
        self._restore_session()
        self.start_scan()
        self.window.statusBar().showMessage(
            f"已切换书库：{new_root}（数据库 novelmanager.db）", 6000
        )
        return True

    def start_scan(self) -> None:
        root = self._root
        if root is None or not root.is_dir():
            self.panel.clear_tree("书架目录不存在，请重新选择")
            return
        if self._scan_thread is not None and self._scan_thread.isRunning():
            return

        self.panel.set_busy(True)
        self.window.statusBar().showMessage(f"正在扫描 {root}…")
        thread = _ScanThread(root, self)
        thread.progressed.connect(self._on_scan_progress)
        thread.scan_finished.connect(self._on_scan_finished)
        thread.failed.connect(self._on_scan_failed)
        thread.finished.connect(thread.deleteLater)
        thread.finished.connect(self._clear_scan_thread)
        self._scan_thread = thread
        thread.start()

    def stop_scan(self) -> None:
        thread = self._scan_thread
        if thread is None:
            return
        thread.stop()
        thread.wait(2000)

    def refresh_tree(self) -> None:
        """只重读当前目录树，不访问数据库，也不触发全库扫描。"""
        root = self._root
        if root is None:
            self.panel.set_root(None)
            return
        if not root.is_dir():
            self.panel.clear_tree("书架目录不存在，请重新选择")
            return
        self.panel.set_root(root)
        self.window.statusBar().showMessage("已刷新书架目录", 3000)

    def refresh_lists(self) -> None:
        self.reload_history()
        self.reload_following()
        self.reload_tags()
        self.reload_rating_list()
        tag = self.tag_panel.current_tag()
        if tag is not None:
            self.show_tag_books(tag)

    def reload_tags(self) -> int:
        """标签、数量与标签评分直接来自数据库；打开新书后标签可能变化，随列表一起刷新。"""
        tags = book_repository.list_tags()
        self.tag_panel.set_tags(tags)
        return len(tags)

    def set_tag_rating(self, tag: str, rating: int) -> None:
        """标签评分只进数据库，不写正文；改完按新评分重排标签列表。"""
        book_repository.set_tag_rating(tag, rating)
        self.reload_tags()
        message = f"「{tag}」评分为 {rating} 星" if rating else f"已取消「{tag}」的评分"
        self.window.statusBar().showMessage(message, 3000)

    def show_tag_books(self, tag: str) -> int:
        books = book_repository.list_books_by_tag(tag)
        self.tag_panel.show_tag(tag, self._entries(books))
        return len(books)

    def _on_tag_refresh(self) -> None:
        # 标签页里的刷新只更新当前所见：标签列表或某个标签下的书。
        tag = self.tag_panel.current_tag()
        if tag is None:
            self.reload_tags()
        else:
            self.show_tag_books(tag)

    def reload_history(self) -> int:
        """历史按最近阅读时间倒序，由数据库排序，不扫盘。"""
        books = book_repository.list_history()
        self.history_panel.set_books(self._entries(books))
        return len(books)

    def reload_following(self) -> int:
        books = book_repository.list_following()
        self.following_panel.set_books(self._entries(books))
        return len(books)

    def reload_rating_list(self, rating: int | None = None) -> int:
        """评分页：有筛选只列该分数，未筛选列全部有评分的书（最多 100 本）。"""
        if rating is None:
            rating = self.rating_panel.current_filter()
        limit = None if rating else RATED_LIST_LIMIT
        books = book_repository.list_rated(rating, limit)
        self.rating_panel.set_books(self._entries(books))
        return len(books)

    def _on_tab_changed(self, index: int) -> None:
        widget = self.tabs.widget(index)
        if widget is self.following_panel:
            self.reload_following()
        elif widget is self.rating_panel:
            self.reload_rating_list()
        elif widget is self.tag_panel:
            self.reload_tags()
            tag = self.tag_panel.current_tag()
            if tag is not None:
                self.show_tag_books(tag)

    def _on_sidebar_tab_changed(self, index: int) -> None:
        if self.sidebar_tabs.widget(index) is self.history_panel:
            self.reload_history()

    @staticmethod
    def _entries(books) -> list[ShelfEntry]:
        return [
            ShelfEntry(
                book=book,
                path=path_from_identity(book.filename, book.relative_path),
            )
            for book in books
        ]

    def set_rating(self, book_id: int, rating: int) -> None:
        book_repository.set_rating(book_id, rating)
        # 同一本书可能同时出现在历史、追更与标签列表里，逐处更新显示。
        for panel in (
            self.history_panel,
            self.following_panel,
            self.tag_panel,
        ):
            panel.set_rating_display(book_id, rating)
        # 评分页按评分排序并可能按分数筛选，改分后整页重排（未筛选时最多 100 本）。
        # 信号是在委托的鼠标事件里发出的，直接重建会在事件处理中删掉当前条目，推迟一轮。
        QTimer.singleShot(0, self.reload_rating_list)

    def _on_scan_progress(self, count: int) -> None:
        if self.sender() is not self._scan_thread:
            return
        self.panel.show_status(f"正在扫描，已检查 {count} 个文件…")

    def _on_scan_finished(self, count: int) -> None:
        if self.sender() is not self._scan_thread:
            return
        self.panel.set_busy(False)
        self.panel.show_status(f"共 {count} 本")
        self.refresh_lists()
        self.window.statusBar().showMessage(f"扫描完成：共 {count} 本", 6000)

    def _on_scan_failed(self, message: str) -> None:
        if self.sender() is not self._scan_thread:
            return
        self.panel.set_busy(False)
        self.panel.show_status("扫描失败")
        self.window.statusBar().showMessage(message, 6000)

    def _clear_scan_thread(self) -> None:
        # 换目录后旧线程的 finished 可能晚到，不能误清掉新线程。
        if self.sender() is self._scan_thread:
            self._scan_thread = None
