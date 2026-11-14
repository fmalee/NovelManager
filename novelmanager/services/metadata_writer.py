"""元数据写回：把书名、作者、标签改写进正文开头。

只改动前 10 行，并返回一处最小的文本替换区间，
便于编辑器用一次可撤销的编辑应用，不破坏撤销栈与光标位置。
"""

import re
from dataclasses import dataclass

_TITLE_PATTERN = re.compile(r"《[^》]*》")
_AUTHOR_PATTERN = re.compile(r"^\s*作者\s*[：:]\s*(.*?)\s*$")
_TAGS_PATTERN = re.compile(r"^\s*主题\s*[：:]\s*(.*?)\s*$")
_HEADER_LINES = 10


@dataclass(frozen=True)
class TextEdit:
    """编辑器需要替换的字符区间。"""

    start: int
    end: int
    replacement: str


def _title_line_index(lines: list[str]) -> int | None:
    for index, line in enumerate(lines[:2]):
        if _TITLE_PATTERN.search(line):
            return index
    return None


def _matching_index(lines: list[str], pattern: re.Pattern[str]) -> int | None:
    for index, line in enumerate(lines):
        if pattern.match(line):
            return index
    return None


def _line_starts(lines: list[str]) -> list[int]:
    starts: list[int] = []
    offset = 0
    for line in lines:
        starts.append(offset)
        offset += len(line) + 1
    return starts


def rewrite_header(
    text: str,
    *,
    title: str | None = None,
    author: str | None = None,
    tags: list[str] | None = None,
) -> TextEdit | None:
    """按解析规则把字段写进正文头部；无变化时返回 None。"""
    lines = text.split("\n")
    old_header = lines[:_HEADER_LINES]
    header = list(old_header) or [""]

    title_index = _title_line_index(header)
    if title is not None:
        if title_index is None:
            # 书名必须出现在前两行才能被解析，缺省时补在正文最前面。
            header.insert(0, f"《{title}》")
            title_index = 0
        else:
            header[title_index] = _TITLE_PATTERN.sub(
                f"《{title}》", header[title_index], count=1
            )

    author_index = _matching_index(header, _AUTHOR_PATTERN)
    if author is not None:
        if author_index is None:
            # 解析只认前 10 行的作者行，紧随书名行补入即可。
            anchor = title_index + 1 if title_index is not None else 0
            header.insert(anchor, f"作者：{author}")
            author_index = anchor
        else:
            header[author_index] = f"作者：{author}"

    if tags is not None:
        tags_index = _matching_index(header, _TAGS_PATTERN)
        value = "主题：" + ",".join(tags)
        if tags_index is None:
            if author_index is not None:
                anchor = author_index + 1
            elif title_index is not None:
                anchor = title_index + 1
            else:
                anchor = 0
            header.insert(anchor, value)
        else:
            header[tags_index] = value

    if header == old_header:
        return None

    prefix = 0
    while (
        prefix < min(len(old_header), len(header))
        and old_header[prefix] == header[prefix]
    ):
        prefix += 1
    suffix = 0
    while (
        suffix < min(len(old_header), len(header)) - prefix
        and old_header[-1 - suffix] == header[-1 - suffix]
    ):
        suffix += 1

    old_block = old_header[prefix : len(old_header) - suffix]
    new_block = header[prefix : len(header) - suffix]
    starts = _line_starts(old_header)
    if prefix < len(old_header):
        start = starts[prefix]
    else:
        start = starts[-1] + len(old_header[-1])
    end = start + len("\n".join(old_block))

    if old_block:
        replacement = "\n".join(new_block)
    elif prefix > 0:
        # 追加在既有行之后，先补一个换行再写新行。
        replacement = "\n" + "\n".join(new_block)
    else:
        # 插在正文最前面，新行后需要一个换行与下文分隔。
        replacement = "\n".join(new_block) + "\n"
    return TextEdit(start=start, end=end, replacement=replacement)
