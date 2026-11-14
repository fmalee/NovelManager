"""书库条目：把数据库记录与磁盘路径绑定，供书架、历史与快速检索展示。"""

from dataclasses import dataclass
from pathlib import Path

from novelmanager.models.book import Book


@dataclass(frozen=True)
class ShelfEntry:
    book: Book
    path: Path


@dataclass(frozen=True)
class PaletteEntry:
    """快速检索条目：预存小写字段，输入时不必反复做大小写转换。"""

    book: Book
    path: Path
    title_lower: str
    author_lower: str
    tags_lower: tuple[str, ...]
