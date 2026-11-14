"""编辑文档状态：来源路径、编码、章节与书签。"""

from dataclasses import dataclass, field
from pathlib import Path

from novelmanager.models.book import Book
from novelmanager.models.bookmark import Bookmark
from novelmanager.models.chapter import Chapter


@dataclass
class Document:
    path: Path | None = None
    encoding: str | None = None
    progress_line: int = 0
    book: Book | None = None
    chapters: list[Chapter] = field(default_factory=list)
    bookmarks: list[Bookmark] = field(default_factory=list)

    @property
    def title(self) -> str:
        return self.path.name if self.path is not None else ""
