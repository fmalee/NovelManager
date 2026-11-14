"""书籍记录同步：打开或保存文本后，以文本内容回写元数据。"""

from contextlib import contextmanager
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
