"""书架条目：把数据库记录与磁盘路径绑定，供书架视图展示。"""

from dataclasses import dataclass
from pathlib import Path

from novelmanager.models.book import Book


@dataclass(frozen=True)
class ShelfEntry:
    book: Book
    path: Path
