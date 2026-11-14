"""SQLite 连接与表结构初始化。"""

import sqlite3
from pathlib import Path

_SCHEMA_VERSION = 2

# 表结构按需求演进时只追加迁移语句，不修改既有建表语句。
_SCHEMA = (
    """
    CREATE TABLE IF NOT EXISTS books (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        filename TEXT NOT NULL,
        relative_path TEXT NOT NULL,
        title TEXT NOT NULL DEFAULT '',
        author TEXT NOT NULL DEFAULT '',
        tags TEXT NOT NULL DEFAULT '',
        rating INTEGER NOT NULL DEFAULT 0 CHECK (rating BETWEEN 0 AND 5),
        word_count INTEGER NOT NULL DEFAULT 0,
        progress_line INTEGER NOT NULL DEFAULT 0,
        created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
        updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
        UNIQUE (filename, relative_path)
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS bookmarks (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        book_id INTEGER NOT NULL REFERENCES books(id) ON DELETE CASCADE,
        line INTEGER NOT NULL CHECK (line > 0),
        note TEXT NOT NULL DEFAULT '',
        created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
        UNIQUE (book_id, line)
    )
    """,
    """
    CREATE INDEX IF NOT EXISTS idx_bookmarks_book ON bookmarks (book_id)
    """,
    """
    CREATE TABLE IF NOT EXISTS session_state (
        id INTEGER PRIMARY KEY CHECK (id = 1),
        active_index INTEGER NOT NULL DEFAULT 0
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS session_tabs (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        position INTEGER NOT NULL,
        path TEXT,
        title TEXT NOT NULL DEFAULT '',
        progress_line INTEGER NOT NULL DEFAULT 1,
        modified INTEGER NOT NULL DEFAULT 0,
        draft BLOB
    )
    """,
    """
    CREATE INDEX IF NOT EXISTS idx_session_tabs_position ON session_tabs (position)
    """,
)


def connect(db_path: Path) -> sqlite3.Connection:
    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


def initialize(db_path: Path) -> None:
    """确保数据库文件与表结构存在；旧库通过 IF NOT EXISTS 增量补表。"""
    db_path.parent.mkdir(parents=True, exist_ok=True)
    conn = connect(db_path)
    try:
        for statement in _SCHEMA:
            conn.execute(statement)
        conn.execute(f"PRAGMA user_version = {_SCHEMA_VERSION}")
        conn.commit()
    finally:
        conn.close()
