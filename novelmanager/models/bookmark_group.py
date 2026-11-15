"""书库书签分组：同一本书的书签合并成一组展示。"""

from dataclasses import dataclass, field
from pathlib import Path

from novelmanager.models.bookmark import Bookmark


@dataclass
class BookmarkGroup:
    """一本书及其全部书签；path 用于打开书籍并跳转。"""

    path: Path
    title: str
    bookmarks: list[Bookmark] = field(default_factory=list)
