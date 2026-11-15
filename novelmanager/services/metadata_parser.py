"""小说元数据解析：书名、作者、标签与字数。

只扫描正文前若干行，避免为解析元数据遍历大文件；
字数按非空白字符统计，空行与缩进不计入。
"""

import re
from pathlib import Path

from novelmanager.models.book import Book
from novelmanager.services.book_identity import book_key

_TITLE_PATTERN = re.compile(r"《([^》]+)》")
_AUTHOR_PATTERN = re.compile(r"^\s*作者\s*[：:]\s*(.+?)\s*$")
_TAGS_PATTERN = re.compile(r"^\s*主题\s*[：:]\s*(.+?)\s*$")
_TAG_SPLITTER = re.compile(r"[,，\s]+")


def _find_value(lines: list[str], pattern: re.Pattern[str]) -> str | None:
    for line in lines:
        match = pattern.match(line)
        if match:
            value = match.group(1).strip()
            if value:
                return value
    return None


def split_tags(value: str) -> list[str]:
    """标签在正文与数据库里用逗号分隔，编辑时也允许空格分隔。"""
    return [tag for tag in _TAG_SPLITTER.split(value) if tag]


def find_topic(text: str) -> str | None:
    """取正文前十行「主题：」后的原文；供同步 Finder 注释等需要原样的场景使用。"""
    return _find_value(text.split("\n", 10)[:10], _TAGS_PATTERN)


def parse(path: Path, text: str) -> Book:
    filename, relative = book_key(path)
    # 只切前 10 行，不扫描全文；元数据约定都位于开头。
    lines = text.split("\n", 10)[:10]

    title = None
    for line in lines[:2]:
        match = _TITLE_PATTERN.search(line)
        if match:
            title = match.group(1).strip()
            break

    tags_text = _find_value(lines, _TAGS_PATTERN)
    if tags_text:
        tags = split_tags(tags_text)
    else:
        directory = path.parent.name
        tags = [directory] if directory else []

    author = _find_value(lines, _AUTHOR_PATTERN) or "佚名"

    return Book(
        book_id=None,
        filename=filename,
        relative_path=relative,
        title=title or path.stem,
        author=author,
        tags=tags,
        rating=0,
        word_count=len("".join(text.split())),
    )
