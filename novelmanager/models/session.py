"""标签会话与草稿模型。"""

from dataclasses import dataclass, field
from pathlib import Path


@dataclass
class SessionTab:
    path: Path | None = None
    title: str = ""
    progress_line: int = 1
    modified: bool = False
    draft: str | None = None
    row_id: int | None = None


@dataclass
class SessionState:
    tabs: list[SessionTab] = field(default_factory=list)
    active_index: int = 0
