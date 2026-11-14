"""快速检索：一次性读入书目快照，输入时只在内存中过滤。

每次唤出面板才读一遍数据库，避免每敲一个键就全表重查；
条目预先存好小写字段，大库下逐条比较也不需要重复转换。
"""

from novelmanager.models.shelf_model import PaletteEntry
from novelmanager.services import book_repository
from novelmanager.services.book_identity import path_from_identity

DEFAULT_LIMIT = 50
# 空输入的默认列表比查询结果短，避免一打开就是一屏长列表。
DEFAULT_EMPTY_LIMIT = 20


def load_entries() -> list[PaletteEntry]:
    """读取全量书目快照；只查数据库，不访问磁盘。"""
    return [
        PaletteEntry(
            book=book,
            path=path_from_identity(book.filename, book.relative_path),
            title_lower=book.title.lower(),
            author_lower=book.author.lower(),
            tags_lower=tuple(tag.lower() for tag in book.tags),
        )
        for book in book_repository.list_all_books()
    ]


def query_entries(
    entries: list[PaletteEntry], text: str, limit: int = DEFAULT_LIMIT
) -> list[PaletteEntry]:
    """按书名、作者、标签匹配；空输入按快照顺序（最近阅读优先）返回。"""
    query = text.strip().lower()
    if not query:
        return entries[: min(limit, DEFAULT_EMPTY_LIMIT)]

    scored: list[tuple[int, int, PaletteEntry]] = []
    for index, entry in enumerate(entries):
        score = _match_score(entry, query)
        if score is not None:
            scored.append((score, index, entry))
    # 同分时保持快照顺序，也就是最近读过的仍排在前面。
    scored.sort(key=lambda item: (item[0], item[1]))
    return [entry for _, _, entry in scored[:limit]]


def _match_score(entry: PaletteEntry, query: str) -> int | None:
    """书名命中优先于作者与标签；同字段内前缀匹配优先于包含匹配。"""
    title = entry.title_lower
    if title == query:
        return 0
    if title.startswith(query):
        return 1
    if query in title:
        return 2
    if query in entry.author_lower:
        return 3
    if any(query in tag for tag in entry.tags_lower):
        return 4
    return None
