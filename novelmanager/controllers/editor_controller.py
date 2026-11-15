"""编辑器交互：文件读写、查找替换与编辑器状态编排。"""

import re
import subprocess
import sys
from pathlib import Path

from PySide6.QtCore import (
    QCoreApplication,
    QFile,
    QObject,
    QPoint,
    QStandardPaths,
    QThread,
    QTimer,
    QUrl,
    Signal,
)
from PySide6.QtGui import QDesktopServices, QTextCursor
from PySide6.QtWidgets import QFileDialog, QInputDialog, QMessageBox

from novelmanager.constants import WORK_ENCODING
from novelmanager.models.bookmark import Bookmark
from novelmanager.models.chapter import Chapter
from novelmanager.models.chapter_model import ChapterListModel
from novelmanager.models.document import Document
from novelmanager.models.session import SessionState, SessionTab
from novelmanager.services import (
    book_identity,
    book_repository,
    bookmark_repository,
    chapter_parser,
    chinese_convert,
    finder_metadata,
    metadata_parser,
    metadata_writer,
    search,
    session_store,
    text_codec,
    text_convert,
    tidy,
)
from novelmanager.views.dialogs.close_confirm import ask_close_unsaved
from novelmanager.views.editor.editor_widget import EditorWidget
from novelmanager.views.main_window import MainWindow

# 阅读时间只需分钟级精度：用较长防抖合并连续翻页，避免每移动一次光标就写库。
_READ_STAMP_DELAY_MS = 60_000

# 大文件分片载入：首段足够铺满首屏即可先读，其余按块追加并让出事件循环。
_STREAM_FIRST_CHARS = 200_000
_STREAM_CHUNK_CHARS = 600_000

# 右键「转换」分组与「编辑 → 简繁转换」支持的动作，新增转换在此登记。
_CONVERSIONS = {
    "to_halfwidth": text_convert.to_halfwidth,
    "to_traditional": chinese_convert.to_traditional,
    "to_simplified": chinese_convert.to_simplified,
}


def _converted_message(scope: str, note: str) -> str:
    """转换成功的状态栏文案；简繁转换会附带保留项说明。"""
    message = f"已转换{scope}，可用撤销恢复"
    return f"{message}；{note}" if note else message


class _StreamTask:
    """一次分片载入的进度与完成回调。"""

    __slots__ = ("editor", "text", "offset", "name", "on_done", "on_cancel")

    def __init__(
        self, editor: EditorWidget, text: str, name: str, on_done, on_cancel=None
    ) -> None:
        self.editor = editor
        self.text = text
        self.offset = 0
        self.name = name
        self.on_done = on_done
        # 标签在载入途中被关掉时不再收尾，但要给恢复会话的队列一个继续的信号。
        self.on_cancel = on_cancel


class _LoadThread(QThread):
    """在后台读取并解码文件，避免几十 MB 的文本阻塞界面。"""

    loaded = Signal(str, str)
    failed = Signal(str)

    def __init__(self, path: Path, parent: QObject | None = None) -> None:
        super().__init__(parent)
        self._path = path

    def run(self) -> None:
        try:
            result = text_codec.read_text(self._path)
        except OSError as exc:
            self.failed.emit(f"无法读取文件：{exc}")
            return
        self.loaded.emit(result.text, result.encoding)


class _TidyThread(QThread):
    """在后台整理文本，避免大文件正则处理冻结界面。"""

    finished_text = Signal(str)
    failed = Signal(str)

    def __init__(self, text: str, parent: QObject | None = None) -> None:
        super().__init__(parent)
        self._text = text

    def run(self) -> None:
        try:
            result = tidy.tidy_text(self._text)
        except Exception as exc:  # 线程内异常无法向调用方抛出，转成信号提示。
            self.failed.emit(f"整理失败：{exc}")
            return
        self.finished_text.emit(result)


class _ChapterThread(QThread):
    """在后台提取章节，避免十几 MB 的文件解析时卡住界面。"""

    parsed = Signal(object)

    def __init__(self, text: str, parent: QObject | None = None) -> None:
        super().__init__(parent)
        self._text = text

    def run(self) -> None:
        self.parsed.emit(chapter_parser.parse_chapters(self._text))


class EditorController(QObject):
    # 书籍记录（最近阅读时间、元数据、评分）变化后通知书库列表刷新。
    library_changed = Signal()
    # 磁盘文件被重命名或删除后通知刷新书架目录树（数据库记录由 library_changed 覆盖）。
    files_changed = Signal()

    def __init__(self, window: MainWindow, parent: QObject | None = None) -> None:
        super().__init__(parent)
        self.window = window
        self.area = window.editor_area
        self.find_bar = window.find_bar
        self.metadata_bar = window.metadata_bar
        self.chapter_panel = window.chapter_panel
        self.bookmark_panel = window.bookmark_panel
        self.library_bookmark_panel = window.library_bookmark_panel
        # 书库书签里点了别的书：先记下要跳的行，等载入完成再定位。
        self._pending_bookmark_jumps: dict[str, int] = {}
        self._block_counts: dict[EditorWidget, int] = {}
        self._tracked_editors: set[EditorWidget] = set()
        self._dirty_bookmark_editors: set[EditorWidget] = set()
        self._session_row_ids: dict[EditorWidget, int] = {}
        self._chapter_models: dict[EditorWidget, ChapterListModel] = {}
        self._chapter_versions: dict[EditorWidget, int] = {}
        self._empty_chapters = ChapterListModel(self)
        self._empty_chapters.set_chapters([], placeholder="尚未提取章节")
        self._stream_tasks: list[_StreamTask] = []
        # 正在后台载入的路径：双击会在载入完成前触发第二次打开，需按文件去重。
        self._pending_paths: list[Path] = []
        self._stream_timer = QTimer(self)
        self._stream_timer.setInterval(0)
        self._stream_timer.timeout.connect(self._pump_stream)
        self._closing = False
        self._restoring = False
        self._progress_dirty: set[EditorWidget] = set()
        # 恢复会话时还没载入正文的标签：切到它时才读文件，避免后台标签占内存。
        self._restore_pending: dict[EditorWidget, SessionTab] = {}
        self._restore_skipped = 0
        self._restore_created = 0
        self._locked = False
        self._bookmark_timer = QTimer(self)
        self._bookmark_timer.setSingleShot(True)
        self._bookmark_timer.setInterval(800)
        self._bookmark_timer.timeout.connect(self._flush_bookmarks)
        self._progress_timer = QTimer(self)
        self._progress_timer.setSingleShot(True)
        self._progress_timer.setInterval(800)
        self._progress_timer.timeout.connect(self._flush_progress)
        self._read_stamp_pending: set[EditorWidget] = set()
        self._read_stamp_timer = QTimer(self)
        self._read_stamp_timer.setSingleShot(True)
        self._read_stamp_timer.setInterval(_READ_STAMP_DELAY_MS)
        self._read_stamp_timer.timeout.connect(self._flush_read_stamps)
        app = QCoreApplication.instance()
        if app is not None:
            app.aboutToQuit.connect(self._flush_bookmarks)
            app.aboutToQuit.connect(self._flush_read_stamps)
            app.aboutToQuit.connect(self.persist_session)
            app.aboutToQuit.connect(self._flush_finder_comments)
        self._last_dir = (
            QStandardPaths.writableLocation(QStandardPaths.StandardLocation.DocumentsLocation)
            or str(Path.home())
        )

        window.new_requested.connect(self.new_tab)
        window.open_requested.connect(self.open_file_dialog)
        window.save_requested.connect(self.save_current)
        window.close_current_requested.connect(self.close_current_tab)
        window.close_others_requested.connect(self.close_other_tabs)
        window.close_all_requested.connect(self.close_all_tabs)
        window.next_tab_requested.connect(self.next_tab)
        window.previous_tab_requested.connect(self.previous_tab)
        self.area.tabCloseRequested.connect(self.close_tab)
        self.area.tabActionRequested.connect(self._on_tab_action)
        window.find_requested.connect(self.show_find_bar)
        window.tidy_requested.connect(self.tidy_current)
        window.convert_requested.connect(self._convert_current_tab)
        window.lock_toggled.connect(self.set_locked)

        self.find_bar.find_next_requested.connect(self.find_next)
        self.find_bar.find_previous_requested.connect(self.find_previous)
        self.find_bar.replace_all_requested.connect(self.replace_all)
        self.find_bar.pattern_changed.connect(lambda _text: self._apply_search_highlight())
        self.find_bar.closed.connect(self.close_find_bar)
        self.metadata_bar.field_committed.connect(self._commit_metadata_field)
        self.metadata_bar.rating_selected.connect(self._commit_rating)
        self.area.currentChanged.connect(lambda _index: self._apply_search_highlight())
        self.area.currentChanged.connect(lambda _index: self._refresh_sidebar())
        self.area.currentChanged.connect(lambda _index: self._flush_bookmarks())
        self.area.currentChanged.connect(lambda _index: self._flush_progress())
        self.area.currentChanged.connect(lambda _index: self._flush_read_stamps())
        self.area.currentChanged.connect(lambda _index: self._update_book_title())
        self.area.currentChanged.connect(lambda _index: self._refresh_metadata_bar())
        self.area.currentChanged.connect(lambda _index: self._load_pending_restore_tab())

        self.chapter_panel.chapter_activated.connect(self._jump_to_line)
        self.bookmark_panel.bookmark_activated.connect(self._jump_to_line)
        self.bookmark_panel.remove_requested.connect(self.remove_bookmark)
        self.library_bookmark_panel.bookmark_activated.connect(
            self._open_library_bookmark
        )

    def new_tab(self) -> EditorWidget:
        editor = self.area.new_tab()
        self._track_editor(editor)
        self._refresh_metadata_bar()
        return editor

    def restore_session(self) -> int:
        """按上次顺序恢复标签；返回待恢复数量，0 表示没有可恢复会话。

        先把所有标签按会话一次性建出来（只带标题），界面一次成型，不再逐个弹出；
        正文只读当前标签，其余标签等用户切过去再读，省掉后台标签占用的内存。
        """
        state = session_store.load_session()
        if not state.tabs:
            return 0
        self._restoring = True
        self._restore_skipped = 0
        self._restore_created = 0
        active = min(max(state.active_index, 0), len(state.tabs) - 1)
        self._restore_pending = {}
        active_editor: EditorWidget | None = None
        for index, tab in enumerate(state.tabs):
            if tab.path is not None and tab.path.exists():
                editor = self._create_restore_tab(tab)
                # 正文还没读进来，先登记为待载入；切到它时再触发读取。
                self._restore_pending[editor] = tab
            else:
                editor = self._restore_local(tab)
                if editor is None:
                    continue
            if index == active:
                active_editor = editor
        if self.area.count() == 0:
            # 会话里的文件全部缺失且没有草稿：与空会话一样留一页空白。
            self._finish_restore()
            return len(state.tabs)

        target = active_editor or self.area.widget(0)
        self.area.setCurrentIndex(max(self.area.indexOf(target), 0))
        self._refresh_sidebar()
        self._update_book_title()
        self._refresh_metadata_bar()
        # 当前标签可能在建标签时就已经是当前页（不触发 currentChanged），这里显式开读。
        self._load_pending_restore_tab()
        return len(state.tabs)

    def _create_restore_tab(self, tab: SessionTab) -> EditorWidget:
        """文件标签先只建标题并置为载入态，正文等切到它时再读。"""
        editor = self.area.new_tab(Document(path=tab.path))
        self._track_editor(editor)
        self._restore_created += 1
        if tab.title:
            self.area.set_tab_title(editor, tab.title)
        if tab.row_id is not None:
            self._session_row_ids[editor] = tab.row_id
        # 进度先按会话里的记录显示，载入完成后会按正文重新校正。
        editor.document_state.progress_line = tab.progress_line
        editor.set_loading(True)
        return editor

    def _load_pending_restore_tab(self) -> None:
        """切到还没载入正文的标签时才读文件：恢复时其余标签按需加载。"""
        editor = self.area.current_editor()
        if editor is None:
            return
        tab = self._restore_pending.get(editor)
        if tab is not None:
            self._load_restore_tab(editor, tab)

    def _load_restore_tab(self, editor: EditorWidget, tab: SessionTab) -> None:
        """读取一个恢复标签的正文；读到后照常分片写入，与打开文件走同一条路径。"""
        self._restore_pending.pop(editor, None)
        thread = _LoadThread(tab.path, self)
        thread.loaded.connect(
            lambda text, encoding: self._on_restore_loaded(editor, tab, text, encoding)
        )
        thread.failed.connect(
            lambda message: self._on_restore_failed(editor, tab, message)
        )
        thread.finished.connect(thread.deleteLater)
        thread.start()

    def _on_restore_failed(
        self, editor: EditorWidget, tab: SessionTab, message: str
    ) -> None:
        self.window.statusBar().showMessage(message, 4000)
        if self.area.indexOf(editor) < 0:
            if self._restoring:
                self._finish_restore()
            return
        if tab.draft is None:
            # 没有草稿可救：把只剩标题的空标签撤掉，与「缺失文件」同样计数。
            self.area.removeTab(self.area.indexOf(editor))
            self._restore_skipped += 1
        else:
            # 有草稿就降级成未命名标签，内容不丢，保存时重新选位置。
            editor.document_state.path = None
            editor.load_text(tab.draft)
            editor.set_loading(False)
            editor.document().setModified(True)
            name = tab.title or (tab.path.name if tab.path is not None else "草稿")
            self.area.set_tab_title(editor, f"{name}（文件缺失）")
            self._start_chapter_parse(editor)
        if self._restoring:
            self._finish_restore()

    def _on_restore_loaded(
        self, editor: EditorWidget, tab: SessionTab, text: str, encoding: str
    ) -> None:
        if self.area.indexOf(editor) < 0:
            if self._restoring:
                self._finish_restore()
            return
        editor.document_state.encoding = encoding
        content = tab.draft if tab.draft is not None else text
        name = tab.path.name if tab.path is not None else "草稿"
        self._stream_into(
            editor,
            content,
            name,
            lambda: self._finish_restore_tab(tab, editor, content),
            # 恢复途中这个标签被关掉时，恢复流程也要收尾，不能一直停在载入中。
            on_cancel=self._on_restore_cancelled,
        )

    def _on_restore_cancelled(self) -> None:
        if self._restoring:
            self._finish_restore()

    def _finish_restore_tab(
        self, tab: SessionTab, editor: EditorWidget, content: str
    ) -> None:
        editor.document().setModified(tab.modified)
        if tab.row_id is not None:
            self._session_row_ids[editor] = tab.row_id
        self._sync_metadata(editor, content)
        self._sync_tab_title(editor)
        if self._mark_book_read(editor):
            self.library_changed.emit()
        if editor is self.area.current_editor():
            # 正文是按需载入的，切过来的标签读完要把元数据栏与侧栏补上。
            self._refresh_status_stats()
            self._refresh_metadata_bar()
            self._refresh_sidebar()
        document = editor.document_state
        if tab.path is not None:
            document.bookmarks = [
                bookmark
                for bookmark in bookmark_repository.list_bookmarks(tab.path)
                if bookmark.line <= editor.blockCount()
            ]
        self._restore_cursor(editor, tab.progress_line)
        self._start_chapter_parse(editor)
        # 首屏标签读完后恢复流程即结束；之后切回其它标签属于按需载入。
        if self._restoring:
            self._finish_restore()

    def _restore_local(self, tab: SessionTab) -> EditorWidget | None:
        """恢复未命名草稿，或把文件已缺失但仍有草稿的标签降级为未命名标签。"""
        if tab.path is not None and tab.draft is None:
            self._restore_skipped += 1
            return None

        editor = self.area.new_tab(Document())
        editor.load_text(tab.draft or "")
        self._restore_created += 1
        title = tab.title or (tab.path.name if tab.path is not None else "")
        if tab.path is not None:
            title = f"{title}（文件缺失）"
        if title:
            self.area.set_tab_title(editor, title)
        editor.document().setModified(tab.modified or tab.path is not None)
        self._track_editor(editor)
        if tab.row_id is not None:
            self._session_row_ids[editor] = tab.row_id
        self._restore_cursor(editor, tab.progress_line)
        self._start_chapter_parse(editor)
        return editor

    def _restore_cursor(self, editor: EditorWidget, progress_line: int) -> None:
        line = min(max(1, progress_line), editor.blockCount())
        block = editor.document().findBlockByNumber(line - 1)
        editor.setTextCursor(QTextCursor(block))
        editor.centerCursor()
        editor.document_state.progress_line = line

    def _finish_restore(self) -> None:
        self._restoring = False
        if self._restore_created == 0:
            # 会话里的文件全部缺失且没有草稿：与空会话一样留一页空白。
            self.new_tab()
        self._refresh_sidebar()
        # 恢复完成时当前标签可能未变化（不触发 currentChanged），这里补一次标题刷新。
        self._update_book_title()
        self._refresh_metadata_bar()
        message = f"已恢复 {self.area.count()} 个标签"
        if self._restore_skipped:
            message += f"，跳过 {self._restore_skipped} 个缺失文件"
        if self._restore_pending:
            message += f"，其余 {len(self._restore_pending)} 个切换到再载入"
        self.window.statusBar().showMessage(message, 6000)

    def persist_session(self) -> None:
        """收集当前标签状态写入数据库，退出时与测试中手动调用均走这里。"""
        self._flush_progress()
        self._flush_bookmarks()
        if self._restoring:
            return
        if self.area.count() == 0:
            # 关到空窗口也要写一次空会话，避免上次运行残留的标签在下次启动被恢复。
            session_store.save_session(SessionState(tabs=[], active_index=0))
            return

        tabs: list[SessionTab] = []
        for index in range(self.area.count()):
            editor = self.area.widget(index)
            if not isinstance(editor, EditorWidget):
                continue
            pending = self._restore_pending.get(editor)
            if pending is not None:
                # 还没载入正文的标签：原样写回会话里的记录，否则会把它当成空草稿覆盖掉。
                tabs.append(pending)
                continue
            document = editor.document_state
            modified = editor.document().isModified()
            draft = editor.toPlainText() if (document.path is None or modified) else None
            line = document.progress_line or (editor.textCursor().blockNumber() + 1)
            line = min(max(1, line), editor.blockCount())
            tabs.append(
                SessionTab(
                    path=document.path,
                    title=self.area.tab_title(editor),
                    progress_line=line,
                    modified=modified,
                    draft=draft,
                )
            )
        session_store.save_session(
            SessionState(tabs=tabs, active_index=self.area.currentIndex())
        )

    def _flush_progress(self) -> None:
        self._progress_timer.stop()
        pending = list(self._progress_dirty)
        self._progress_dirty.clear()
        for editor in pending:
            row_id = self._session_row_ids.get(editor)
            if row_id is None:
                continue
            session_store.update_progress(row_id, editor.document_state.progress_line)

    def _mark_book_read(self, editor: EditorWidget) -> bool:
        """写入最近阅读时间；未入库的文档没有 book_id，直接跳过。"""
        book = editor.document_state.book
        if book is None or book.book_id is None:
            return False
        book.last_read_at = book_repository.mark_read(book.book_id)
        return True

    def _flush_read_stamps(self) -> None:
        self._read_stamp_timer.stop()
        pending = list(self._read_stamp_pending)
        self._read_stamp_pending.clear()
        changed = False
        for editor in pending:
            if self._mark_book_read(editor):
                changed = True
        if changed:
            # 防抖写入只更新内存里的时间戳，状态栏要跟着刷新当前书籍的最近阅读时间。
            self._refresh_status_stats()
            self.library_changed.emit()

    def _on_cursor_moved(self, editor: EditorWidget) -> None:
        line = editor.textCursor().blockNumber() + 1
        if editor is self.area.current_editor():
            self.window.set_reading_position(line, editor.blockCount())
        document = editor.document_state
        if document.progress_line == line:
            return
        document.progress_line = line
        if editor in self._session_row_ids:
            self._progress_dirty.add(editor)
            self._progress_timer.start()
        book = document.book
        if book is not None and book.book_id is not None:
            self._read_stamp_pending.add(editor)
            self._read_stamp_timer.start()

    def open_file_dialog(self) -> None:
        path_str, _ = QFileDialog.getOpenFileName(
            self.window,
            "打开小说",
            self._last_dir,
            "文本文件 (*.txt);;所有文件 (*)",
        )
        if path_str:
            self.open_path(Path(path_str))

    def open_path(self, path: Path) -> None:
        path = path.resolve()
        self._last_dir = str(path.parent)
        if self._focus_open_tab(path):
            return
        # 载入是异步的，同一文件在载入完成前被再次请求时直接忽略，避免各建一个标签。
        if any(book_identity.same_file(pending, path) for pending in self._pending_paths):
            self.window.statusBar().showMessage(f"正在打开 {path.name}…")
            return
        self.window.statusBar().showMessage(f"正在打开 {path.name}…")

        self._pending_paths.append(path)
        thread = _LoadThread(path, self)
        thread.loaded.connect(lambda text, encoding: self._on_loaded(path, text, encoding))
        thread.failed.connect(self._on_load_failed)
        # 载入失败就不再留着跳转目标，避免下次打开同一本书时误跳到旧书签。
        thread.failed.connect(
            lambda _message, item=path: self._pending_bookmark_jumps.pop(str(item), None)
        )
        thread.finished.connect(lambda: self._forget_pending(path))
        thread.finished.connect(thread.deleteLater)
        thread.start()

    def _focus_open_tab(self, path: Path) -> bool:
        """同一文件已在标签中打开时切过去，而不是再开一个标签。

        路径按 inode 归一化比较，可合并符号链接、../ 相对路径与大小写差异；
        未保存草稿的 path 为 None，不参与判断，不受影响。
        """
        for index in range(self.area.count()):
            editor = self.area.widget(index)
            if not isinstance(editor, EditorWidget):
                continue
            opened = editor.document_state.path
            if opened is None or not book_identity.same_file(opened, path):
                continue
            self.area.setCurrentIndex(index)
            # 编辑器实例没有重建，光标与滚动位置本就保留，这里只确保阅读位置可见。
            editor.ensureCursorVisible()
            editor.setFocus()
            self.window.statusBar().showMessage(f"已切换到已打开的 {path.name}", 4000)
            return True
        return False

    def _forget_pending(self, path: Path) -> None:
        self._pending_paths = [
            pending
            for pending in self._pending_paths
            if not book_identity.same_file(pending, path)
        ]

    def save_current(self) -> bool:
        editor = self.area.current_editor()
        if editor is None:
            return False
        if editor.is_loading():
            self.window.statusBar().showMessage("文档正在载入，请稍后保存", 3000)
            return False
        document = editor.document_state
        if document.path is None and not self._ask_save_path(document):
            return False
        if not self._write(editor):
            return False
        self._dirty_bookmark_editors.discard(editor)
        if not self._dirty_bookmark_editors:
            self._bookmark_timer.stop()
        if document.path is not None:
            # 保存时统一回写，首次保存也借此把会话内书签纳入数据库。
            bookmark_repository.replace_bookmarks(document.path, document.bookmarks)
        return True

    def show_find_bar(self) -> None:
        # Ctrl+F 在搜索栏已打开时再次按下即关闭，省去额外找关闭按钮。
        if self.find_bar.isVisible():
            self.close_find_bar()
            return
        editor = self.area.current_editor()
        if editor is None:
            return
        if editor.is_loading():
            self.window.statusBar().showMessage("文档正在载入，载入完成后再查找", 3000)
            return
        cursor = editor.textCursor()
        if cursor.hasSelection():
            selected = cursor.selectedText().replace("\u2029", "\n")
            self.find_bar.set_find_text(selected)
        self.find_bar.show()
        self.find_bar.focus_find()
        self._apply_search_highlight()

    def close_find_bar(self) -> None:
        self.find_bar.hide()
        for index in range(self.area.count()):
            widget = self.area.widget(index)
            if isinstance(widget, EditorWidget):
                widget.clear_search_highlight()

    def find_next(self) -> None:
        self._find(forward=True)

    def find_previous(self) -> None:
        self._find(forward=False)

    def replace_all(self) -> None:
        editor = self.area.current_editor()
        pattern = self.find_bar.find_text()
        if editor is None or not pattern:
            return
        if editor.is_loading():
            self.window.statusBar().showMessage("文档正在载入，载入完成后再替换", 3000)
            return
        if self._locked:
            self.window.statusBar().showMessage("已锁定，无法替换文本", 3000)
            return

        try:
            new_text, count = search.replace_all(
                editor.toPlainText(),
                pattern,
                self.find_bar.replace_text(),
                self.find_bar.use_regex(),
            )
        except re.error as exc:
            self.window.statusBar().showMessage(f"正则表达式无效：{exc}", 5000)
            return
        if count == 0:
            self.window.statusBar().showMessage("未找到匹配", 3000)
            return

        editor.load_text(new_text)
        self._block_counts[editor] = editor.blockCount()
        editor.document().setModified(True)
        self._apply_search_highlight()
        self.window.statusBar().showMessage(f"已替换 {count} 处", 5000)

    def _find(self, forward: bool) -> None:
        editor = self.area.current_editor()
        pattern = self.find_bar.find_text()
        if editor is None or not pattern:
            return
        if editor.is_loading():
            self.window.statusBar().showMessage("文档正在载入，载入完成后再查找", 3000)
            return

        text = editor.toPlainText()
        cursor = editor.textCursor()
        try:
            if forward:
                span = search.find_next(
                    text, pattern, self.find_bar.use_regex(), cursor.selectionEnd()
                )
            else:
                span = search.find_previous(
                    text, pattern, self.find_bar.use_regex(), cursor.selectionStart()
                )
        except re.error as exc:
            self.window.statusBar().showMessage(f"正则表达式无效：{exc}", 5000)
            return
        if span is None:
            self.window.statusBar().showMessage("未找到匹配", 3000)
            return

        target = QTextCursor(editor.document())
        target.setPosition(span[0])
        target.setPosition(span[1], QTextCursor.MoveMode.KeepAnchor)
        editor.setTextCursor(target)
        editor.centerCursor()
        self._update_match_status()

    def _apply_search_highlight(self) -> None:
        editor = self.area.current_editor()
        if editor is None:
            return
        if not self.find_bar.isVisible():
            editor.clear_search_highlight()
            return
        editor.set_search_pattern(self.find_bar.find_text(), self.find_bar.use_regex())
        self._update_match_status()

    def _update_match_status(self) -> None:
        """统计匹配总数和当前序号，供查找栏显示并控制箭头可用状态。"""
        editor = self.area.current_editor()
        pattern = self.find_bar.find_text()
        if editor is None or not pattern or editor.is_loading():
            self.find_bar.set_match_state(0, 0)
            return
        try:
            count, current, truncated = search.match_summary(
                editor.toPlainText(),
                pattern,
                self.find_bar.use_regex(),
                editor.textCursor().selectionStart(),
            )
        except re.error:
            self.find_bar.set_match_state(0, 0)
            return
        self.find_bar.set_match_state(count, current, truncated)

    def tidy_current(self) -> None:
        editor = self.area.current_editor()
        if editor is None:
            return
        if editor.is_loading():
            self.window.statusBar().showMessage("文档正在载入，载入完成后再整理", 3000)
            return
        if self._locked:
            self.window.statusBar().showMessage("已锁定，无法整理文本", 3000)
            return
        text = editor.toPlainText()
        if not text:
            self.window.statusBar().showMessage("当前文档为空，无需整理", 3000)
            return

        self.window.tidy_action.setEnabled(False)
        self.window.statusBar().showMessage("正在整理…")
        thread = _TidyThread(text, self)
        thread.finished_text.connect(
            lambda new_text: self._on_tidy_finished(editor, text, new_text)
        )
        thread.failed.connect(self._on_tidy_failed)
        thread.finished.connect(thread.deleteLater)
        thread.start()

    def _on_tidy_finished(self, editor: EditorWidget, original: str, new_text: str) -> None:
        self.window.tidy_action.setEnabled(True)
        if self.area.indexOf(editor) < 0:
            self.window.statusBar().showMessage("文档已关闭，整理结果未应用", 5000)
            return
        if editor.toPlainText() != original:
            self.window.statusBar().showMessage("整理期间文本已修改，结果未应用", 5000)
            return

        editor.document_state.encoding = WORK_ENCODING
        if new_text == original:
            self.window.statusBar().showMessage("文本无需整理", 3000)
            return

        editor.replace_text_undoable(new_text)
        self._block_counts[editor] = editor.blockCount()
        self._apply_search_highlight()
        self.window.statusBar().showMessage("已整理完成，可用撤销恢复", 5000)

    def _on_tidy_failed(self, message: str) -> None:
        self.window.tidy_action.setEnabled(True)
        self.window.statusBar().showMessage(message, 5000)

    def set_locked(self, locked: bool) -> None:
        self._locked = locked
        for index in range(self.area.count()):
            widget = self.area.widget(index)
            if isinstance(widget, EditorWidget):
                widget.set_locked(locked)
        self.window.set_locked(locked)
        self.metadata_bar.set_locked(locked)
        if locked:
            editor = self.area.current_editor()
            if editor is not None:
                editor.setFocus()

    def _page(self, direction: int) -> None:
        """按视口可见行数翻页，并把光标带到新页顶部，避免停在不可见位置。"""
        editor = self.area.current_editor()
        if editor is None:
            return

        top = editor.cursorForPosition(QPoint(0, 0)).blockNumber()
        bottom = editor.cursorForPosition(
            QPoint(0, editor.viewport().height() - 1)
        ).blockNumber()
        page_lines = max(1, bottom - top)
        target = max(0, min(editor.blockCount() - 1, top + direction * page_lines))

        # QPlainTextEdit 的垂直滚动条以行（块）为单位。
        editor.verticalScrollBar().setValue(target)
        cursor = QTextCursor(editor.document().findBlockByNumber(target))
        editor.setTextCursor(cursor)
        line = target + 1
        editor.document_state.progress_line = line
        self.window.statusBar().showMessage(f"阅读到第 {line} 行", 2000)

    def _convert_text(self, editor: EditorWidget, key: str) -> None:
        """转换类动作：有选区就转选区，否则转全文，整个过程可撤销。"""
        transform = _CONVERSIONS.get(key)
        if transform is None or editor.isReadOnly() or editor.is_loading():
            return
        cursor = editor.textCursor()
        if cursor.hasSelection():
            original = cursor.selectedText().replace("\u2029", "\n")
            result = transform(original)
            if result.text == original:
                self.window.statusBar().showMessage("选区没有可转换的内容", 3000)
                return
            editor.replace_range(
                cursor.selectionStart(), cursor.selectionEnd(), result.text
            )
            self.window.statusBar().showMessage(
                _converted_message("选区", result.note), 5000
            )
            return
        original = editor.toPlainText()
        result = transform(original)
        if result.text == original:
            self.window.statusBar().showMessage("全文没有可转换的内容", 3000)
            return
        position = cursor.position()
        editor.replace_text_undoable(result.text)
        # 整体替换会把光标移到开头，转换后按字符位置放回原处。
        restored = editor.textCursor()
        restored.setPosition(
            min(position, max(editor.document().characterCount() - 1, 0))
        )
        editor.setTextCursor(restored)
        self.window.statusBar().showMessage(
            _converted_message("全文", result.note), 5000
        )

    def _convert_current_tab(self, key: str) -> None:
        """菜单「编辑 → 简繁转换」作用于当前标签，不依赖编辑器是否持有焦点。"""
        editor = self.area.currentWidget()
        if isinstance(editor, EditorWidget):
            self._convert_text(editor, key)

    def _track_editor(self, editor: EditorWidget) -> None:
        if editor not in self._tracked_editors:
            self._tracked_editors.add(editor)
            editor.document().contentsChange.connect(
                lambda position, removed, added, target=editor: self._on_contents_change(
                    target, position, removed, added
                )
            )
            editor.page_requested.connect(self._page)
            editor.add_bookmark_requested.connect(self.add_bookmark)
            editor.convert_requested.connect(
                lambda key, target=editor: self._convert_text(target, key)
            )
            editor.cursorPositionChanged.connect(
                lambda target=editor: self._on_cursor_moved(target)
            )
        if editor not in self._chapter_models:
            # 章节模型跟着标签走：切换标签只换模型，不重建几千条章节。
            model = ChapterListModel(self)
            model.set_chapters(
                editor.document_state.chapters, placeholder="尚未提取章节"
            )
            self._chapter_models[editor] = model
        editor.set_locked(self._locked)
        self._block_counts[editor] = editor.blockCount()

    def _stream_into(
        self, editor: EditorWidget, text: str, name: str, on_done, on_cancel=None
    ) -> None:
        """按块把文本写进编辑器：首段先可读，其余在事件循环里逐段追加。"""
        editor.set_loading(True)
        first = text[:_STREAM_FIRST_CHARS]
        editor.begin_stream_load(first)
        task = _StreamTask(editor, text, name, on_done, on_cancel)
        task.offset = len(first)
        self._stream_tasks.append(task)
        self._update_stream_status(task)
        self._stream_timer.start()

    def _pump_stream(self) -> None:
        if not self._stream_tasks:
            self._stream_timer.stop()
            return
        task = self._stream_tasks[0]
        if self.area.indexOf(task.editor) < 0:
            # 标签在载入途中被关闭，丢弃剩余内容。
            self._stream_tasks.pop(0)
            if task.on_cancel is not None:
                task.on_cancel()
            return
        chunk = task.text[task.offset : task.offset + _STREAM_CHUNK_CHARS]
        if chunk:
            task.editor.append_stream_chunk(chunk)
            task.offset += len(chunk)
        self._update_stream_status(task)
        if task.offset >= len(task.text):
            self._stream_tasks.pop(0)
            task.editor.end_stream_load()
            task.editor.set_loading(False)
            task.on_done()

    def _update_stream_status(self, task: _StreamTask) -> None:
        total = len(task.text)
        percent = 100 if total == 0 else int(task.offset * 100 / total)
        self.window.statusBar().showMessage(f"正在载入 {task.name}… {percent}%")

    def _refresh_sidebar(self) -> None:
        # 关闭标签期间先不刷新：等文档销毁与标签切换结束，再统一刷新一次。
        if self._closing:
            return
        # 书库书签是全库视图，与当前标签无关，没有标签时也照常刷新。
        self._refresh_library_bookmarks()
        editor = self.area.current_editor()
        if editor is None:
            self.chapter_panel.set_model(self._empty_chapters)
            self.bookmark_panel.set_bookmarks([])
            return
        self._block_counts[editor] = editor.blockCount()
        document = editor.document_state
        self.chapter_panel.set_model(self._chapter_model(editor))
        self.bookmark_panel.set_bookmarks(
            document.bookmarks, self._bookmark_summaries(editor)
        )

    def _refresh_library_bookmarks(self) -> None:
        self.library_bookmark_panel.set_groups(
            bookmark_repository.list_library_bookmarks()
        )

    def _chapter_model(self, editor: EditorWidget) -> ChapterListModel:
        model = self._chapter_models.get(editor)
        if model is None:
            model = ChapterListModel(self)
            model.set_chapters(
                editor.document_state.chapters, placeholder="尚未提取章节"
            )
            self._chapter_models[editor] = model
        return model

    def _bookmark_summaries(self, editor: EditorWidget) -> dict[int, str]:
        """书签以该行去掉行首缩进后的文字作为摘要，行号只用于定位。"""
        summaries: dict[int, str] = {}
        text_document = editor.document()
        for bookmark in editor.document_state.bookmarks:
            block = text_document.findBlockByNumber(bookmark.line - 1)
            if not block.isValid():
                continue
            text = block.text().lstrip(" \t\u3000").strip()
            if text:
                summaries[bookmark.line] = text[:60]
        return summaries

    def _start_chapter_parse(
        self, editor: EditorWidget, text: str | None = None
    ) -> None:
        """后台提取章节；保存后重跑时复用已取出的正文，避免再复制一遍。

        每轮提取带一个版本号，只接受最新一轮结果，连续保存不会用旧章节覆盖新章节。
        """
        version = self._chapter_versions.get(editor, 0) + 1
        self._chapter_versions[editor] = version
        thread = _ChapterThread(editor.toPlainText() if text is None else text, self)
        thread.parsed.connect(
            lambda chapters, target=editor, current=version: (
                self._on_chapters_parsed(target, chapters, current)
            )
        )
        thread.finished.connect(thread.deleteLater)
        thread.start()

    def _on_chapters_parsed(
        self, editor: EditorWidget, chapters: list[Chapter], version: int
    ) -> None:
        if self.area.indexOf(editor) < 0:
            return
        if self._chapter_versions.get(editor, 0) != version:
            return
        editor.document_state.chapters = chapters
        # 章节模型按标签缓存，落到对应模型；当前展示的模型会自动刷新标题。
        self._chapter_model(editor).set_chapters(
            chapters, placeholder="尚未提取章节"
        )

    def add_bookmark(self) -> None:
        editor = self.area.current_editor()
        if editor is None:
            return
        cursor = editor.textCursor()
        block = cursor.block()
        # 空行做书签没有可读摘要，顺延到下一个有文字的行；文末全空则放弃。
        while block.isValid() and not block.text().strip():
            block = block.next()
        if not block.isValid():
            self.window.statusBar().showMessage("光标以下没有可收录的内容", 3000)
            return
        line = block.blockNumber() + 1
        document = editor.document_state
        if any(bookmark.line == line for bookmark in document.bookmarks):
            self.window.statusBar().showMessage("该行已有书签", 3000)
            return
        note = block.text().strip()[:40]
        document.bookmarks.append(Bookmark(line=line, note=note))
        document.bookmarks.sort(key=lambda bookmark: bookmark.line)
        if document.path is not None:
            bookmark_repository.add_bookmark(document.path, line, note)
        self.bookmark_panel.set_bookmarks(
            document.bookmarks, self._bookmark_summaries(editor)
        )
        self._refresh_library_bookmarks()

    def remove_bookmark(self, line: int) -> None:
        editor = self.area.current_editor()
        if editor is None:
            return
        document = editor.document_state
        document.bookmarks = [
            bookmark for bookmark in document.bookmarks if bookmark.line != line
        ]
        if document.path is not None:
            bookmark_repository.remove_bookmark(document.path, line)
        self.bookmark_panel.set_bookmarks(
            document.bookmarks, self._bookmark_summaries(editor)
        )
        self._refresh_library_bookmarks()

    def _open_library_bookmark(self, path: Path, line: int) -> None:
        """书库书签：书已在标签里就直接跳行，否则打开该书并在载入完成后定位。"""
        if self._focus_open_tab(path):
            self._jump_to_line(line)
            return
        if not path.exists():
            self.window.statusBar().showMessage(f"文件已不存在：{path}", 5000)
            return
        self._pending_bookmark_jumps[str(path.resolve())] = line
        self.open_path(path)

    def _jump_to_line(self, line: int) -> None:
        editor = self.area.current_editor()
        if editor is None:
            return
        block = editor.document().findBlockByNumber(max(0, line - 1))
        if not block.isValid():
            return
        editor.setTextCursor(QTextCursor(block))
        editor.centerCursor()
        editor.setFocus()

    def _mark_bookmarks_dirty(self, editor: EditorWidget) -> None:
        """标记书签行号已漂移；未保存文档没有稳定身份，保持只在内存中。"""
        if editor.document_state.path is None:
            return
        self._dirty_bookmark_editors.add(editor)
        self._bookmark_timer.start()

    def _flush_bookmarks(self) -> None:
        self._bookmark_timer.stop()
        pending = list(self._dirty_bookmark_editors)
        self._dirty_bookmark_editors.clear()
        for editor in pending:
            document = editor.document_state
            if document.path is None:
                continue
            bookmark_repository.replace_bookmarks(document.path, document.bookmarks)
        if pending:
            # 行号漂移已落库，书库书签栏里的行号也要跟着更新。
            self._refresh_library_bookmarks()

    def _on_contents_change(self, editor: EditorWidget, position: int, removed: int, added: int) -> None:
        """按行差量平移书签，避免大段插入或删除后书签全部失效。"""
        previous = self._block_counts.get(editor)
        current = editor.blockCount()
        self._block_counts[editor] = current
        document = editor.document_state
        if previous is None or not document.bookmarks:
            return

        delta = current - previous
        if delta == 0:
            return

        changed_line = editor.document().findBlock(position).blockNumber() + 1
        removed_lines = max(0, -delta)
        adjusted: list[Bookmark] = []
        for bookmark in document.bookmarks:
            if bookmark.line < changed_line:
                adjusted.append(bookmark)
            elif delta > 0:
                adjusted.append(Bookmark(bookmark.line + delta, bookmark.note))
            elif bookmark.line > changed_line + removed_lines:
                adjusted.append(Bookmark(bookmark.line + delta, bookmark.note))

        # 平移后可能落到同一行，按行号去重，避免触发数据库唯一约束。
        unique: list[Bookmark] = []
        seen: set[int] = set()
        for bookmark in adjusted:
            if bookmark.line in seen:
                continue
            seen.add(bookmark.line)
            unique.append(bookmark)

        if unique == document.bookmarks:
            return
        document.bookmarks = unique
        if editor is self.area.current_editor():
            self.bookmark_panel.set_bookmarks(document.bookmarks)
        self._mark_bookmarks_dirty(editor)

    def next_tab(self) -> None:
        self._cycle_tab(1)

    def previous_tab(self) -> None:
        self._cycle_tab(-1)

    def _cycle_tab(self, step: int) -> None:
        count = self.area.count()
        if count < 2:
            return
        self.area.setCurrentIndex((self.area.currentIndex() + step) % count)

    def close_tab(self, index: int) -> None:
        if index < 0:
            return
        self._close_tabs([index])

    def close_current_tab(self) -> None:
        self._close_tabs([self.area.currentIndex()])

    def close_other_tabs(self) -> None:
        current = self.area.currentIndex()
        self._close_tabs(
            [index for index in range(self.area.count()) if index != current]
        )

    def close_all_tabs(self) -> None:
        self._close_tabs(list(range(self.area.count())))

    def is_busy(self) -> bool:
        """正在恢复会话或分片载入时换库会丢状态，调用方据此拦截。"""
        return self._restoring or bool(self._stream_tasks)

    def prepare_library_switch(self) -> bool:
        """换库前把当前标签存进旧库并静默关闭；返回是否允许切换。"""
        if self.is_busy():
            return False
        self.persist_session()
        # 会话刚写进旧库，关闭时不能再逐行删除，否则切回来就恢复不到标签。
        self._close_tabs(
            list(range(self.area.count())), ask=False, drop_session_rows=False
        )
        return True

    def _on_tab_action(self, index: int, action: str) -> None:
        if action == "save":
            self.area.setCurrentIndex(index)
            self.save_current()
        elif action == "close":
            self.close_tab(index)
        elif action == "close_others":
            self.area.setCurrentIndex(index)
            self.close_other_tabs()
        elif action == "close_all":
            self.close_all_tabs()
        elif action == "rename":
            self.rename_tab(index)
        elif action == "delete":
            self.delete_tab_file(index)
        elif action == "reveal":
            self.reveal_tab_file(index)

    def rename_tab(self, index: int) -> None:
        """重命名磁盘文件，并同步标签、会话与数据库身份。"""
        editor = self.area.widget(index)
        if not isinstance(editor, EditorWidget):
            return
        document = editor.document_state
        if document.path is None:
            return
        old_path = document.path
        new_name, accepted = QInputDialog.getText(
            self.window, "重命名", "文件名：", text=old_path.stem
        )
        if not accepted:
            return
        new_name = new_name.strip()
        if not new_name:
            return
        if Path(new_name).name != new_name or new_name in (".", ".."):
            QMessageBox.warning(self.window, "重命名", "文件名不能包含路径分隔符。")
            return
        if not new_name.lower().endswith(".txt"):
            new_name = f"{new_name}.txt"
        new_path = old_path.with_name(new_name)
        if new_path == old_path:
            return
        if new_path.exists():
            QMessageBox.warning(self.window, "重命名", f"「{new_name}」已存在。")
            return
        try:
            old_path.rename(new_path)
        except OSError as exc:
            QMessageBox.warning(self.window, "重命名", f"重命名失败：{exc}")
            return
        document.path = new_path
        book_repository.rename_book(old_path, new_path)
        self.area.set_tab_title(editor, new_path.name)
        self.persist_session()
        self.files_changed.emit()
        self.library_changed.emit()
        self.window.statusBar().showMessage(f"已重命名为 {new_path.name}", 4000)

    def delete_tab_file(self, index: int) -> None:
        """把文件移到废纸篓后关闭标签并清理记录。"""
        editor = self.area.widget(index)
        if not isinstance(editor, EditorWidget):
            return
        path = editor.document_state.path
        if path is None:
            return
        detail = "未保存的修改也会一并丢弃。" if editor.document().isModified() else ""
        answer = QMessageBox.question(
            self.window,
            "移到废纸篓",
            f"将「{path.name}」移到废纸篓？{detail}",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.Cancel,
            QMessageBox.StandardButton.Cancel,
        )
        if answer != QMessageBox.StandardButton.Yes:
            return
        if not QFile.moveToTrash(str(path)):
            QMessageBox.warning(
                self.window, "移到废纸篓", "无法移动文件，可能已被占用或没有权限。"
            )
            return
        book_repository.delete_book(path)
        # 文件已移走，关闭标签时不再为未保存内容弹确认。
        editor.document().setModified(False)
        self.close_tab(index)
        self.persist_session()
        self.files_changed.emit()
        self.library_changed.emit()
        self.window.statusBar().showMessage(f"已将 {path.name} 移到废纸篓", 4000)

    def reveal_tab_file(self, index: int) -> None:
        """在系统文件管理器中定位当前文件。"""
        editor = self.area.widget(index)
        if not isinstance(editor, EditorWidget):
            return
        path = editor.document_state.path
        if path is None:
            return
        if not path.exists():
            self.window.statusBar().showMessage("文件不存在，无法在 Finder 中显示", 4000)
            return
        if sys.platform == "darwin":
            subprocess.run(["open", "-R", str(path)], check=False)
        else:
            QDesktopServices.openUrl(QUrl.fromLocalFile(str(path.parent)))

    def _sync_finder_comment(self, editor: EditorWidget) -> None:
        """关闭文件时把「主题」原文写进 Finder 注释；没有主题就不动已有注释。"""
        path = editor.document_state.path
        if path is None or not path.exists():
            return
        topic = metadata_parser.find_topic(self._head_text(editor))
        if not topic:
            return
        finder_metadata.set_comment(path, topic)

    def _flush_finder_comments(self) -> None:
        """退出应用时标签不会逐个关闭，这里补一遍，效果与关闭标签一致。"""
        for index in range(self.area.count()):
            editor = self.area.widget(index)
            if isinstance(editor, EditorWidget):
                self._sync_finder_comment(editor)

    @staticmethod
    def _head_text(editor: EditorWidget) -> str:
        """只取前十个块，避免为读元数据把整篇正文复制一遍。"""
        lines: list[str] = []
        block = editor.document().firstBlock()
        while block.isValid() and len(lines) < 10:
            lines.append(block.text())
            block = block.next()
        return "\n".join(lines)

    def _close_tabs(
        self,
        indices: list[int],
        *,
        ask: bool = True,
        drop_session_rows: bool = True,
    ) -> None:
        """批量关闭共用一次确认；换库时可跳过确认并保留刚写入的会话。"""
        editors: list[EditorWidget] = []
        for index in indices:
            widget = self.area.widget(index)
            if isinstance(widget, EditorWidget):
                editors.append(widget)
        if not editors:
            return

        unsaved = [editor for editor in editors if self._is_unsaved(editor)]
        if ask and unsaved:
            titles = [
                self.area.tab_title(editor)
                or (editor.document_state.path.name if editor.document_state.path else "未命名")
                for editor in unsaved
            ]
            decision = ask_close_unsaved(self.window, titles)
            if decision == "cancel":
                return
            if decision == "save":
                for editor in unsaved:
                    self.area.setCurrentWidget(editor)
                    if not self.save_current():
                        return

        self._flush_bookmarks()
        # 先把显示切到保留的标签，并在关闭期间跳过侧栏刷新；
        # 文档销毁与章节列表重建不再叠加在同一轮事件里。
        self._closing = True
        try:
            survivors = [
                self.area.widget(index)
                for index in range(self.area.count())
                if self.area.widget(index) not in editors
            ]
            if self.area.currentWidget() in editors and survivors:
                self.area.setCurrentWidget(survivors[0])
            for editor in editors:
                self._sync_finder_comment(editor)
                row_id = self._session_row_ids.pop(editor, None)
                if row_id is not None and drop_session_rows:
                    session_store.delete_tab(row_id)
                self._tracked_editors.discard(editor)
                self._restore_pending.pop(editor, None)
                self._chapter_models.pop(editor, None)
                self._chapter_versions.pop(editor, None)
                self._block_counts.pop(editor, None)
                self._dirty_bookmark_editors.discard(editor)
                self._progress_dirty.discard(editor)
                self._read_stamp_pending.discard(editor)
                dropped = [
                    task for task in self._stream_tasks if task.editor is editor
                ]
                self._stream_tasks = [
                    task for task in self._stream_tasks if task.editor is not editor
                ]
                for task in dropped:
                    if task.on_cancel is not None:
                        task.on_cancel()
                index = self.area.indexOf(editor)
                if index >= 0:
                    self.area.removeTab(index)
        finally:
            self._closing = False
        if self.area.count() == 0:
            # 允许关到空窗口：再开新标签由「新建」（Cmd/Ctrl+N）或打开文件决定，
            # 不再自动补一页关不掉的空白文档。
            self.close_find_bar()
        # 延后到下一轮事件再刷新侧栏，避免关闭卡顿。
        QTimer.singleShot(0, self._refresh_sidebar)

    def _is_unsaved(self, editor: EditorWidget) -> bool:
        document = editor.document_state
        return editor.document().isModified() or (
            document.path is None and bool(editor.toPlainText())
        )

    def _ask_save_path(self, document: Document) -> bool:
        suggested = str(Path(self._last_dir) / "未命名.txt")
        path_str, _ = QFileDialog.getSaveFileName(
            self.window,
            "保存小说",
            suggested,
            "文本文件 (*.txt)",
        )
        if not path_str:
            return False

        path = Path(path_str)
        if not path.suffix:
            path = path.with_name(path.name + ".txt")
        document.path = path
        return True

    def _write(self, editor: EditorWidget) -> bool:
        document = editor.document_state
        path = document.path
        if path is None:
            return False
        try:
            text = editor.toPlainText()
            text_codec.write_text(path, text)
        except OSError as exc:
            QMessageBox.warning(self.window, "保存失败", f"无法写入文件：{exc}")
            return False

        document.encoding = WORK_ENCODING
        editor.document().setModified(False)
        self._last_dir = str(path.parent)
        self._sync_metadata(editor, text)
        # 正文改动可能影响章节标题与行号，保存后按最新内容重提章节列表。
        self._start_chapter_parse(editor, text)
        if editor is self.area.current_editor():
            self._update_book_title()
            self._refresh_metadata_bar()
        self._sync_tab_title(editor)
        self.library_changed.emit()
        self.window.statusBar().showMessage(f"已保存 {path.name}", 5000)
        return True

    def _sync_metadata(self, editor: EditorWidget, text: str) -> None:
        document = editor.document_state
        if document.path is None:
            return
        document.book = book_repository.sync_metadata(document.path, text)

    def _update_book_title(self) -> None:
        editor = self.area.current_editor()
        book = editor.document_state.book if editor is not None else None
        self.window.set_book_title(book)

    def _sync_tab_title(self, editor: EditorWidget) -> None:
        """标签优先显示书名，书名为空时回退文件名；未命名草稿保持不变。"""
        if self.area.indexOf(editor) < 0:
            return
        document = editor.document_state
        book = document.book
        if book is not None and book.title:
            title = book.title
        elif document.path is not None:
            title = document.path.name
        else:
            return
        self.area.set_tab_title(editor, title)

    def _refresh_metadata_bar(self) -> None:
        editor = self.area.current_editor()
        # 关到空窗口时整条元数据栏一起收起，避免留下一条不可用的占位。
        self.metadata_bar.setVisible(editor is not None)
        book = editor.document_state.book if editor is not None else None
        self.metadata_bar.set_book(book)
        self._refresh_status_position()

    def _refresh_status_position(self) -> None:
        """状态栏阅读进度与书籍统计；空文档或没有标签时清空，避免残留上一本的数字。"""
        editor = self.area.current_editor()
        if editor is None or editor.document().isEmpty():
            self.window.set_reading_position(0, 0)
        else:
            line = editor.textCursor().blockNumber() + 1
            self.window.set_reading_position(line, editor.blockCount())
        self._refresh_status_stats()

    def _refresh_status_stats(self) -> None:
        """字数取最近一次解析入库的值，最近阅读时间取打开时写入的时间戳。"""
        editor = self.area.current_editor()
        book = editor.document_state.book if editor is not None else None
        if book is None:
            self.window.set_book_stats(0, None)
            return
        self.window.set_book_stats(book.word_count, book.last_read_at)

    def _commit_metadata_field(self, field: str, value: str) -> None:
        """元数据栏提交：改正文（可撤销）后重新解析，并同步数据库。"""
        editor = self.area.current_editor()
        if editor is None or self._locked:
            return
        if editor.is_loading():
            self.window.statusBar().showMessage("文档正在载入，请稍后再改", 3000)
            return
        document = editor.document_state
        if document.path is None:
            self._refresh_metadata_bar()
            return
        if field in ("title", "tags") and not value:
            # 空书名/空标签无法被解析规则识别，按放弃处理。
            self._refresh_metadata_bar()
            return

        text = editor.toPlainText()
        if field == "title":
            edit = metadata_writer.rewrite_header(text, title=value)
        elif field == "author":
            edit = metadata_writer.rewrite_header(
                text, author=value or "佚名"
            )
        elif field == "tags":
            edit = metadata_writer.rewrite_header(
                text, tags=metadata_parser.split_tags(value)
            )
        else:
            return

        if edit is None:
            self._refresh_metadata_bar()
            return

        editor.replace_range(edit.start, edit.end, edit.replacement)
        document.book = book_repository.sync_metadata(document.path, editor.toPlainText())
        self._sync_tab_title(editor)
        self._refresh_metadata_bar()
        self._update_book_title()
        self.library_changed.emit()
        labels = {"title": "书名", "author": "作者", "tags": "标签"}
        self.window.statusBar().showMessage(
            f"已更新{labels[field]}，保存后写入文件", 4000
        )

    def _commit_rating(self, rating: int) -> None:
        """评分只写数据库，不改正文。"""
        editor = self.area.current_editor()
        if editor is None or self._locked:
            return
        book = editor.document_state.book
        if book is None or book.book_id is None:
            return
        book_repository.set_rating(book.book_id, rating)
        book.rating = min(max(0, rating), 5)
        self.metadata_bar.set_book(book)
        self.library_changed.emit()

    def _on_loaded(self, path: Path, text: str, encoding: str) -> None:
        document = Document(path=path, encoding=encoding)
        editor = self.area.new_tab(document)
        self._track_editor(editor)
        # 先分片显示正文，元数据、书签与章节等重活放到载入完成后。
        self._stream_into(
            editor,
            text,
            path.name,
            lambda: self._finish_open(editor, path, text, encoding),
        )

    def _finish_open(
        self, editor: EditorWidget, path: Path, text: str, encoding: str
    ) -> None:
        document = editor.document_state
        self._sync_metadata(editor, text)
        self._sync_tab_title(editor)
        document.bookmarks = [
            bookmark
            for bookmark in bookmark_repository.list_bookmarks(path)
            if bookmark.line <= editor.blockCount()
        ]
        # 从书库书签点进来时记录的目标行，载入完成后再定位，避免落在文首。
        pending_line = self._pending_bookmark_jumps.pop(str(path), None)
        if pending_line is not None and editor is self.area.current_editor():
            self._jump_to_line(pending_line)
        if editor is self.area.current_editor():
            self._refresh_sidebar()
            self._update_book_title()
            self._refresh_metadata_bar()
        self._start_chapter_parse(editor)
        if self._mark_book_read(editor):
            self.library_changed.emit()
            if editor is self.area.current_editor():
                self._refresh_status_stats()
        message = f"已打开 {path.name}"
        if document.book is not None:
            encoding_label = encoding.upper().replace("_", "-")
            message += f" · {encoding_label}"
            if document.book.word_count:
                message += f" · {document.book.word_count:,} 字"
        self.window.statusBar().showMessage(message, 6000)

    def _on_load_failed(self, message: str) -> None:
        self.window.statusBar().clearMessage()
        QMessageBox.warning(self.window, "打开失败", message)
