"""搜索与整理规则的定义模型。"""

from dataclasses import dataclass


@dataclass(frozen=True)
class SearchRule:
    key: str
    label: str
    pattern: str
    description: str = ""
    replacement: str | None = None
    # 是否参与「一键整理」：只有显式开启的规则才会被执行。
    tidy_enabled: bool = False
