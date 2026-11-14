"""书签模型：以行号为依据，允许随文本编辑漂移。"""

from dataclasses import dataclass


@dataclass(frozen=True)
class Bookmark:
    line: int
    note: str = ""
