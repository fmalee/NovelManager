"""书库交互：书架扫描入库、历史／追更列表、评分与打开书籍。"""

from collections.abc import Callable
from pathlib import Path

from PySide6.QtCore import QCoreApplication, QObject, QThread, Signal
from PySide6.QtWidgets import QFileDialog

from novelmanager.models.shelf_model import ShelfEntry
from novelmanager.services import book_repository, library_scanner, settings_store
from novelmanager.services.book_identity import path_from_identity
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
        self, window: MainWindow, open_book: Callable[[Path], None]
    ) -> None:
        super().__init__(window)
        self.window = window
        self.panel = window.shelf_panel
        self.tabs = window.library_tabs
        self.history_panel = window.history_panel
        self.following_panel = window.following_panel
        self.tag_panel = window.tag_panel
        self._open_book = open_book
        root = settings_store.library_root()
        # 统一解析符号链接，保证与 book_key 记录、视图分组使用同一条路径。
        self._root: Path | None = root.resolve() if root is not None else None
        self._scan_thread: _ScanThread | None = None

        self.panel.refresh_requested.connect(self.reload)
        self.panel.book_activated.connect(self._open_book)
        self.panel.rating_changed.connect(self.set_rating)
        window.shelf_open_requested.connect(self.choose_root)

        for panel in (self.history_panel, self.following_panel):
            panel.book_activated.connect(self._open_book)
            panel.refresh_requested.connect(self.refresh_lists)
            panel.rating_changed.connect(self.set_rating)

        self.tag_panel.book_activated.connect(self._open_book)
        self.tag_panel.refresh_requested.connect(self._on_tag_refresh)
        self.tag_panel.rating_changed.connect(self.set_rating)
        self.tag_panel.tag_selected.connect(self.show_tag_books)
        # 切到历史／追更时再读库，保证刚打开过的书和最新标签能及时出现。
        self.tabs.currentChanged.connect(self._on_tab_changed)

        app = QCoreApplication.instance()
        if app is not None:
            app.aboutToQuit.connect(self.stop_scan)

        self.refresh_lists()
        self._restore_root()

    def _restore_root(self) -> None:
        root = self._root
        if root is None:
            self.panel.set_books(None, [])
            return
        self.panel.set_root(root)
        if not root.is_dir():
            self.panel.clear_books("书架目录不存在，请重新选择或检查目录是否被移动")
            self.window.statusBar().showMessage(f"书架目录不存在：{root}", 6000)
            return
        self.reload()

    def choose_root(self) -> None:
        start = (
            str(self._root)
            if self._root is not None and self._root.is_dir()
            else str(Path.home())
        )
        chosen = QFileDialog.getExistingDirectory(self.window, "选择书架根目录", start)
        if not chosen:
            return
        self._root = Path(chosen).resolve()
        settings_store.set_library_root(self._root)
        self.panel.set_root(self._root)
        # 换目录时先停掉旧扫描，避免旧目录的结果写进新书架。
        self.stop_scan()
        self.start_scan()

    def start_scan(self) -> None:
        root = self._root
        if root is None or not root.is_dir():
            self.panel.clear_books("书架目录不存在，请重新选择")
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

    def reload(self) -> int:
        """只从数据库读取当前根目录下的记录，不访问磁盘。"""
        root = self._root
        if root is None:
            self.panel.set_books(None, [])
            return 0
        books = book_repository.list_books_under(root)
        entries = self._entries(books)
        self.panel.set_books(root, entries)
        return len(entries)

    def refresh_lists(self) -> None:
        self.reload_history()
        self.reload_following()
        self.reload_tags()
        tag = self.tag_panel.current_tag()
        if tag is not None:
            self.show_tag_books(tag)

    def reload_tags(self) -> int:
        """标签与数量直接来自数据库；打开新书后标签可能变化，随列表一起刷新。"""
        counts = book_repository.list_tag_counts()
        self.tag_panel.set_tags(counts)
        return len(counts)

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

    def _on_tab_changed(self, index: int) -> None:
        widget = self.tabs.widget(index)
        if widget is self.history_panel:
            self.reload_history()
        elif widget is self.following_panel:
            self.reload_following()
        elif widget is self.tag_panel:
            self.reload_tags()
            tag = self.tag_panel.current_tag()
            if tag is not None:
                self.show_tag_books(tag)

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
        # 同一本书可能同时出现在书架与两个列表里，逐处更新显示。
        for panel in (
            self.panel,
            self.history_panel,
            self.following_panel,
            self.tag_panel,
        ):
            panel.set_rating_display(book_id, rating)

    def _on_scan_progress(self, count: int) -> None:
        if self.sender() is not self._scan_thread:
            return
        self.panel.show_status(f"正在扫描，已检查 {count} 个文件…")

    def _on_scan_finished(self, count: int) -> None:
        if self.sender() is not self._scan_thread:
            return
        self.panel.set_busy(False)
        total = self.reload()
        self.refresh_lists()
        self.window.statusBar().showMessage(
            f"扫描完成：入库 {count} 本，书架共 {total} 本", 6000
        )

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
