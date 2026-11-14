"""搜索与替换的匹配逻辑，供面板与后续整理复用。"""

import re


def compile_pattern(
    pattern: str, use_regex: bool, case_sensitive: bool = False
) -> re.Pattern[str]:
    source = pattern if use_regex else re.escape(pattern)
    flags = re.MULTILINE
    if not case_sensitive:
        flags |= re.IGNORECASE
    return re.compile(source, flags)


def find_next(
    text: str, pattern: str, use_regex: bool, start: int, case_sensitive: bool = False
) -> tuple[int, int] | None:
    regex = compile_pattern(pattern, use_regex, case_sensitive)
    match = regex.search(text, start)
    if match is None and start > 0:
        match = regex.search(text, 0, start)
    while match is not None and match.end() == match.start():
        # 跳过零宽匹配，避免查找在原地打转。
        match = regex.search(text, match.end() + 1)
        if match is None and start > 0:
            match = regex.search(text, 0, start)
            start = 0
    return match.span() if match is not None else None


def find_previous(
    text: str, pattern: str, use_regex: bool, start: int, case_sensitive: bool = False
) -> tuple[int, int] | None:
    regex = compile_pattern(pattern, use_regex, case_sensitive)
    last: re.Match[str] | None = None
    for match in regex.finditer(text, 0, start):
        if match.end() > match.start():
            last = match
    if last is None:
        for match in regex.finditer(text):
            if match.end() > match.start():
                last = match
    return last.span() if last is not None else None


def replace_all(
    text: str, pattern: str, replacement: str, use_regex: bool
) -> tuple[str, int]:
    regex = compile_pattern(pattern, use_regex)
    return regex.subn(replacement, text)
