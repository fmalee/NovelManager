"""书架扫描：递归发现 TXT 文件，解析元数据并写入数据库。

扫描属于耗时 IO，调用方应放在后台线程执行，并通过回调报告进度。
"""

import os
from collections.abc import Callable, Iterator
from pathlib import Path

from novelmanager.models.book import Book
from novelmanager.services import book_repository, text_codec

ProgressCallback = Callable[[int, Path], None]
CancelCallback = Callable[[], bool]


def _iter_txt_files(root: Path) -> Iterator[Path]:
    """按名称排序递归遍历，保证扫描顺序稳定，便于界面显示进度。"""
    for dirpath, dirnames, filenames in os.walk(root):
        dirnames.sort()
        for name in sorted(filenames):
            # 统一按小写后缀判断，兼顾 Windows 上常见的 .TXT。
            if name.lower().endswith(".txt"):
                yield Path(dirpath) / name


def scan(
    root: Path,
    on_progress: ProgressCallback | None = None,
    should_continue: CancelCallback | None = None,
) -> list[Book]:
    """扫描目录下的 TXT，逐本解析入库；返回本次成功入库的书籍。"""
    books: list[Book] = []
    seen: set[Path] = set()
    for index, path in enumerate(_iter_txt_files(root), start=1):
        if should_continue is not None and not should_continue():
            break
        resolved = path.resolve()
        if resolved in seen:
            continue
        seen.add(resolved)
        try:
            text = text_codec.read_text(resolved).text
        except OSError:
            # 单个文件不可读（权限、删除等）不应中断整次扫描。
            continue
        books.append(book_repository.sync_metadata(resolved, text))
        if on_progress is not None:
            on_progress(index, resolved)
    return books
