"""搜索与整理规则的定义模型。"""

from dataclasses import dataclass


@dataclass(frozen=True)
class SearchRule:
    key: str
    label: str
    pattern: str
    description: str = ""
    replacement: str | None = None
