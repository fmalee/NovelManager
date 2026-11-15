"""文本转换：字符宽度与后续同类转换都集中在这里。

转换规则的正则定义在 tidy_rules.py，本模块只负责按规则做字符换算，
两者分开是为了让「一键整理」与右键「转换」共用同一份模式。
"""

import re

from novelmanager.services.tidy_rules import TO_HALFWIDTH

# 全角符号区（U+FF01～U+FF5E）与对应半角字符的码位差。
_FULLWIDTH_OFFSET = 0xFEE0


def to_halfwidth(text: str) -> str:
    """按 TO_HALFWIDTH 规则把全角字母、数字、符号与全角空格转为半角。"""
    return re.sub(TO_HALFWIDTH.pattern, _halfwidth_char, text)


def _halfwidth_char(match: re.Match[str]) -> str:
    char = match.group()
    if char == "\u3000":
        return " "
    return chr(ord(char) - _FULLWIDTH_OFFSET)
