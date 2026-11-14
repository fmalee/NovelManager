"""章节条目模型。"""

from dataclasses import dataclass


@dataclass(frozen=True)
class Chapter:
    title: str
    line: int
