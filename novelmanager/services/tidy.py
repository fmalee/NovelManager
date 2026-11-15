"""一键整理：编码统一、空白规范化、繁转简与自定义正则规则的顺序执行。"""

import re

from novelmanager.constants import WORK_ENCODING
from novelmanager.services import chinese_convert
from novelmanager.services.tidy_rules import TIDY_RULES

# 段落末尾除换行符以外的不可见字符（步骤 3）。
_TRAILING_INVISIBLE = re.compile(
    r"[ \t\u3000\x0b\x0c\u00a0\u200b-\u200f\ufeff]+$", re.MULTILINE
)


def tidy_text(text: str) -> str:
    """按固定顺序整理文本；顺序变更会影响结果，不要随意调整。"""
    text = _normalize_encoding(text)
    text = text.replace("\t", "\u3000").replace(" ", "\u3000")
    text = _TRAILING_INVISIBLE.sub("", text)
    # 繁转简放在正则规则之前：后续整理的规则只需按简体写法编写。
    # 词表缺失时让异常照常抛出，由调用方报「整理失败」，不静默跳过这一步。
    text = chinese_convert.to_simplified(text).text

    for rule in TIDY_RULES:
        if rule.replacement is None:
            continue
        text = re.sub(rule.pattern, rule.replacement, text, flags=re.MULTILINE)
    return text


def _normalize_encoding(text: str) -> str:
    """归一换行，并在工作编码下往返一次，确保保存时不会遇到不可编码字符。"""
    text = text.replace("\r\n", "\n").replace("\r", "\n")
    return text.encode(WORK_ENCODING, errors="replace").decode(WORK_ENCODING)
