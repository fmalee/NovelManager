"""小说元数据模型。"""

from dataclasses import dataclass, field


@dataclass
class Book:
    """一本 TXT 小说的元数据，对应数据库 books 表中的一行。"""

    book_id: int | None
    filename: str
    relative_path: str
    title: str = ""
    author: str = ""
    tags: list[str] = field(default_factory=list)
    rating: int = 0
    word_count: int = 0
    progress_line: int = 0
    # 最近阅读时间（本地时间，秒级）；None 表示从未打开过。
    last_read_at: str | None = None
