"""会话持久化：标签顺序、活动标签、阅读行号与未保存草稿。

草稿以 gzip 压缩后存为 BLOB：中文长文本通常可压到原体积的三分之一左右，
既控制数据库膨胀，也不做截断，保证关闭再打开不丢字。
"""

import gzip
from contextlib import contextmanager
from pathlib import Path

from novelmanager.models.session import SessionState, SessionTab
from novelmanager.services.database import connect
from novelmanager.utils.paths import database_path

_COMPRESS_LEVEL = 6


@contextmanager
def _connection():
    conn = connect(database_path())
    try:
        yield conn
        conn.commit()
    finally:
        conn.close()


def _compress(text: str) -> bytes:
    return gzip.compress(text.encode("utf-8"), compresslevel=_COMPRESS_LEVEL)


def _decompress(blob: bytes | None) -> str | None:
    if blob is None:
        return None
    try:
        return gzip.decompress(blob).decode("utf-8")
    except (OSError, UnicodeDecodeError):
        # 个别草稿损坏时跳过内容，避免整个启动流程失败。
        return None


def save_session(state: SessionState) -> None:
    with _connection() as conn:
        conn.execute("DELETE FROM session_tabs")
        for position, tab in enumerate(state.tabs):
            draft = _compress(tab.draft) if tab.draft is not None else None
            conn.execute(
                """
                INSERT INTO session_tabs
                    (position, path, title, progress_line, modified, draft)
                VALUES (?, ?, ?, ?, ?, ?)
                """,
                (
                    position,
                    str(tab.path) if tab.path is not None else None,
                    tab.title,
                    tab.progress_line,
                    1 if tab.modified else 0,
                    draft,
                ),
            )
        conn.execute(
            """
            INSERT INTO session_state (id, active_index) VALUES (1, ?)
            ON CONFLICT (id) DO UPDATE SET active_index = excluded.active_index
            """,
            (state.active_index,),
        )


def load_session() -> SessionState:
    with _connection() as conn:
        rows = conn.execute(
            """
            SELECT id, path, title, progress_line, modified, draft
            FROM session_tabs
            ORDER BY position
            """
        ).fetchall()
        state_row = conn.execute(
            "SELECT active_index FROM session_state WHERE id = 1"
        ).fetchone()

    tabs = [
        SessionTab(
            path=Path(row["path"]) if row["path"] else None,
            title=row["title"],
            progress_line=row["progress_line"],
            modified=bool(row["modified"]),
            draft=_decompress(row["draft"]),
            row_id=row["id"],
        )
        for row in rows
    ]
    return SessionState(
        tabs=tabs,
        active_index=state_row["active_index"] if state_row is not None else 0,
    )


def update_progress(row_id: int, line: int) -> None:
    with _connection() as conn:
        conn.execute(
            "UPDATE session_tabs SET progress_line = ? WHERE id = ?",
            (line, row_id),
        )


def delete_tab(row_id: int) -> None:
    """关闭标签时立即移除记录，连带清理压缩草稿。"""
    with _connection() as conn:
        conn.execute("DELETE FROM session_tabs WHERE id = ?", (row_id,))
