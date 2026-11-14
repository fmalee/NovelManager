"""书签持久化：以文件名＋相对路径定位书籍记录，书签挂在书籍之下。"""

from contextlib import contextmanager
from pathlib import Path

from novelmanager.models.bookmark import Bookmark
from novelmanager.services.book_identity import book_key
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


def _ensure_book(conn, path: Path) -> int:
    filename, relative = book_key(path)
    conn.execute(
        """
        INSERT INTO books (filename, relative_path, title)
        VALUES (?, ?, ?)
        ON CONFLICT (filename, relative_path) DO NOTHING
        """,
        (filename, relative, path.stem),
    )
    row = conn.execute(
        "SELECT id FROM books WHERE filename = ? AND relative_path = ?",
        (filename, relative),
    ).fetchone()
    return int(row["id"])


def list_bookmarks(path: Path) -> list[Bookmark]:
    filename, relative = book_key(path)
    with _connection() as conn:
        rows = conn.execute(
            """
            SELECT m.line, m.note
            FROM bookmarks AS m
            JOIN books AS b ON b.id = m.book_id
            WHERE b.filename = ? AND b.relative_path = ?
            ORDER BY m.line
            """,
            (filename, relative),
        ).fetchall()
    return [Bookmark(line=row["line"], note=row["note"]) for row in rows]


def add_bookmark(path: Path, line: int, note: str = "") -> None:
    with _connection() as conn:
        book_id = _ensure_book(conn, path)
        conn.execute(
            """
            INSERT INTO bookmarks (book_id, line, note)
            VALUES (?, ?, ?)
            ON CONFLICT (book_id, line) DO UPDATE SET note = excluded.note
            """,
            (book_id, line, note),
        )


def replace_bookmarks(path: Path, bookmarks: list[Bookmark]) -> None:
    """整体回写某本书的书签，用于行号漂移后的合并写入。"""
    with _connection() as conn:
        book_id = _ensure_book(conn, path)
        conn.execute("DELETE FROM bookmarks WHERE book_id = ?", (book_id,))
        seen: set[int] = set()
        rows = []
        for bookmark in bookmarks:
            if bookmark.line in seen:
                continue
            seen.add(bookmark.line)
            rows.append((book_id, bookmark.line, bookmark.note))
        conn.executemany(
            "INSERT INTO bookmarks (book_id, line, note) VALUES (?, ?, ?)",
            rows,
        )


def remove_bookmark(path: Path, line: int) -> None:
    filename, relative = book_key(path)
    with _connection() as conn:
        conn.execute(
            """
            DELETE FROM bookmarks
            WHERE line = ?
              AND book_id IN (
                  SELECT id FROM books WHERE filename = ? AND relative_path = ?
              )
            """,
            (line, filename, relative),
        )
