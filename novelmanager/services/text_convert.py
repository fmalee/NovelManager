"""文本转换：字符宽度与简繁转换共用的结果类型。

转换规则的正则定义在 tidy_rules.py，本模块只负责按规则做字符换算，
两者分开是为了让「一键整理」与右键「转换」共用同一份模式。
"""

import re
from dataclasses import dataclass

from novelmanager.services.tidy_rules import TO_HALFWIDTH

# 全角字符与对应半角字符的码位差（全角字母、数字、＋－ 都适用）。
_FULLWIDTH_OFFSET = 0xFEE0


@dataclass(frozen=True)
class ConvertResult:
    """一次转换的结果：替换文本，以及需要告知用户的保留项。

    保留项由简繁转换统计，宽度转换不会产生保留项，因此默认全为 0。
    """

    text: str
    kept: int = 0        # 因一字多义而保留原字的位置数
    kept_words: int = 0  # 命中保护词而整词保留的次数

    @property
    def note(self) -> str:
        """供状态栏拼接的附加说明；没有任何保留项时返回空串。"""
        parts = []
        if self.kept:
            parts.append(f"保留 {self.kept} 处多义字")
        if self.kept_words:
            parts.append(f"保护词 {self.kept_words} 处")
        return "，".join(parts)


def to_halfwidth(text: str) -> ConvertResult:
    """按 TO_HALFWIDTH 规则把全角字母、数字与加减号转为半角。

    全角空格是正文缩进依据，中文标点也没有等价的半角字符，两者都不在规则内。
    """
    return ConvertResult(re.sub(TO_HALFWIDTH.pattern, _halfwidth_char, text))


def _halfwidth_char(match: re.Match[str]) -> str:
    return chr(ord(match.group()) - _FULLWIDTH_OFFSET)
