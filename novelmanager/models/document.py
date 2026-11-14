"""编辑文档状态：来源路径与检测到的编码。"""

from dataclasses import dataclass
from pathlib import Path


@dataclass
class Document:
    path: Path | None = None
    encoding: str | None = None

    @property
    def title(self) -> str:
        return self.path.name if self.path is not None else ""
