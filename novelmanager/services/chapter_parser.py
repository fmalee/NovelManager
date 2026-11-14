"""章节提取：复用规则库中的章节标题正则，按行扫描文本。"""

import re

from novelmanager.models.chapter import Chapter
from novelmanager.services.tidy_rules import EXTRACT_CHAPTERS

_PATTERN = re.compile(EXTRACT_CHAPTERS.pattern)


def parse_chapters(text: str) -> list[Chapter]:
    chapters: list[Chapter] = []
    for index, line in enumerate(text.split("\n"), start=1):
        if _PATTERN.match(line):
            chapters.append(Chapter(title=line.strip(), line=index))
    return chapters
