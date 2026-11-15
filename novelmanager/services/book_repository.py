"""书籍记录同步：打开或保存文本后，以文本内容回写元数据。"""

from contextlib import contextmanager
from datetime import datetime
from pathlib import Path

from novelmanager.models.book import Book
from novelmanager.services import metadata_parser
from novelmanager.services.book_identity import book_key, path_from_identity
from novelmanager.services.database import connect
from novelmanager.utils.paths import database_path


@contextmanager
def _connection():
    conn = connect(database_path())
    try:
        yield conn
        conn.commit()
    finally:
        conn.close()


def _find_moved_book(conn, filename: str):
    """同名记录中若只有一条旧路径已不存在，视为文件被移动。"""
    rows = conn.execute(
        "SELECT id, relative_path, rating FROM books WHERE filename = ?", (filename,)
    ).fetchall()
    missing = [
        row
        for row in rows
        if not path_from_identity(filename, row["relative_path"]).exists()
    ]
    if len(rows) == 1:
        return missing[0] if missing else None
    # 同名多条时路径信息有歧义，只有唯一缺失项才认作移动，避免抢走别的书签。
    return missing[0] if len(missing) == 1 else None


def sync_metadata(path: Path, text: str) -> Book:
    """解析并写库；文件移动后沿用原记录并更新相对路径。"""
    metadata = metadata_parser.parse(path, text)
    filename, relative = book_key(path)
    tags = " ".join(metadata.tags)

    with _connection() as conn:
        row = conn.execute(
            "SELECT id, rating FROM books WHERE filename = ? AND relative_path = ?",
            (filename, relative),
        ).fetchone()

        if row is None:
            moved = _find_moved_book(conn, filename)
            if moved is not None:
                conn.execute(
                    """
                    UPDATE books
                    SET relative_path = ?, title = ?, author = ?, tags = ?,
                        word_count = ?, updated_at = CURRENT_TIMESTAMP
                    WHERE id = ?
                    """,
                    (
                        relative,
                        metadata.title,
                        metadata.author,
                        tags,
                        metadata.word_count,
                        moved["id"],
                    ),
                )
                metadata.book_id = int(moved["id"])
                metadata.rating = int(moved["rating"])
            else:
                cursor = conn.execute(
                    """
                    INSERT INTO books
                        (filename, relative_path, title, author, tags, rating, word_count)
                    VALUES (?, ?, ?, ?, ?, 0, ?)
                    """,
                    (
                        filename,
                        relative,
                        metadata.title,
                        metadata.author,
                        tags,
                        metadata.word_count,
                    ),
                )
                metadata.book_id = int(cursor.lastrowid)
            metadata.relative_path = relative
        else:
            # 评分由用户维护，打开文本时只同步正文可解析出的字段。
            conn.execute(
                """
                UPDATE books
                SET title = ?, author = ?, tags = ?, word_count = ?,
                    updated_at = CURRENT_TIMESTAMP
                WHERE id = ?
                """,
                (
                    metadata.title,
                    metadata.author,
                    tags,
                    metadata.word_count,
                    row["id"],
                ),
            )
            metadata.book_id = int(row["id"])
            metadata.rating = int(row["rating"])

    return metadata


def set_rating(book_id: int, rating: int) -> None:
    """评分由用户在书架直接修改，写入时限制在 0～5 分。"""
    value = min(max(0, rating), 5)
    with _connection() as conn:
        conn.execute(
            "UPDATE books SET rating = ?, updated_at = CURRENT_TIMESTAMP WHERE id = ?",
            (value, book_id),
        )


def rename_book(old_path: Path, new_path: Path) -> None:
    """文件改名后同步数据库身份；目标已存在时保留目标记录并删掉旧记录。"""
    old_key = book_key(old_path)
    new_key = book_key(new_path)
    if old_key == new_key:
        return
    with _connection() as conn:
        exists = conn.execute(
            "SELECT id FROM books WHERE filename = ? AND relative_path = ?",
            new_key,
        ).fetchone()
        if exists is not None:
            conn.execute(
                "DELETE FROM books WHERE filename = ? AND relative_path = ?",
                old_key,
            )
            return
        conn.execute(
            """
            UPDATE books
            SET filename = ?, relative_path = ?, updated_at = CURRENT_TIMESTAMP
            WHERE filename = ? AND relative_path = ?
            """,
            (*new_key, *old_key),
        )


def delete_book(path: Path) -> None:
    """文件删除后清理对应记录；书签单独删掉，不依赖外键级联是否开启。"""
    with _connection() as conn:
        row = conn.execute(
            "SELECT id FROM books WHERE filename = ? AND relative_path = ?",
            book_key(path),
        ).fetchone()
        if row is None:
            return
        conn.execute("DELETE FROM bookmarks WHERE book_id = ?", (int(row["id"]),))
        conn.execute("DELETE FROM books WHERE id = ?", (int(row["id"]),))


# 追更标签在库里以空格分隔存放；前后补空格后匹配，避免「追更中」被误判。
_FOLLOWING_TAG = "追更"


def mark_read(book_id: int) -> str:
    """记录最近阅读时间并返回写入值；时间统一存本地时间、精确到秒。"""
    stamp = datetime.now().isoformat(sep=" ", timespec="seconds")
    with _connection() as conn:
        conn.execute(
            "UPDATE books SET last_read_at = ? WHERE id = ?", (stamp, book_id)
        )
    return stamp


def list_history() -> list[Book]:
    """有阅读记录的书，按最近阅读时间倒序。"""
    with _connection() as conn:
        rows = conn.execute(
            """
            SELECT * FROM books
            WHERE last_read_at IS NOT NULL AND last_read_at != ''
            ORDER BY last_read_at DESC, id DESC
            """
        ).fetchall()
    return [_row_to_book(row) for row in rows]


def list_following() -> list[Book]:
    """标签中包含「追更」的书，按最近阅读时间倒序、未读的排后面。"""
    with _connection() as conn:
        rows = conn.execute(
            """
            SELECT * FROM books
            WHERE instr(' ' || tags || ' ', ?) > 0
            ORDER BY (last_read_at IS NULL), last_read_at DESC, title
            """,
            (f" {_FOLLOWING_TAG} ",),
        ).fetchall()
    return [_row_to_book(row) for row in rows]


def list_all_books() -> list[Book]:
    """快速检索用的全量书目快照，最近读过的排在前面。"""
    with _connection() as conn:
        rows = conn.execute(
            """
            SELECT * FROM books
            ORDER BY (last_read_at IS NULL), last_read_at DESC, title
            """
        ).fetchall()
    return [_row_to_book(row) for row in rows]


def list_tag_counts() -> list[tuple[str, int]]:
    """统计库中出现过的标签与书目数量：数量多的在前，同数量按名称排。"""
    with _connection() as conn:
        rows = conn.execute("SELECT tags FROM books").fetchall()
    counts: dict[str, int] = {}
    for row in rows:
        for tag in row["tags"].split(" "):
            if tag:
                counts[tag] = counts.get(tag, 0) + 1
    return sorted(counts.items(), key=lambda item: (-item[1], item[0]))


def list_books_by_tag(tag: str) -> list[Book]:
    """按单个标签精确匹配；库里标签以空格分隔，匹配方式与追更一致。"""
    with _connection() as conn:
        rows = conn.execute(
            """
            SELECT * FROM books
            WHERE instr(' ' || tags || ' ', ?) > 0
            ORDER BY (last_read_at IS NULL), last_read_at DESC, title
            """,
            (f" {tag} ",),
        ).fetchall()
    return [_row_to_book(row) for row in rows]


def _row_to_book(row) -> Book:
    return Book(
        book_id=int(row["id"]),
        filename=row["filename"],
        relative_path=row["relative_path"],
        title=row["title"],
        author=row["author"],
        tags=[tag for tag in row["tags"].split(" ") if tag],
        rating=int(row["rating"]),
        word_count=int(row["word_count"]),
        progress_line=int(row["progress_line"]),
        last_read_at=row["last_read_at"],
    )
