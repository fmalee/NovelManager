"""文本文件读写：编码探测、工作编码转换与换行归一。"""

import codecs
from dataclasses import dataclass
from pathlib import Path

from charset_normalizer import from_bytes

from novelmanager.constants import WORK_ENCODING

# UTF-32 的 BOM 以 UTF-16 的 BOM 开头，必须先匹配 UTF-32。
_BOMS = (
    (codecs.BOM_UTF32_LE, "utf-32"),
    (codecs.BOM_UTF32_BE, "utf-32"),
    (codecs.BOM_UTF8, "utf-8-sig"),
    (codecs.BOM_UTF16_LE, "utf-16"),
    (codecs.BOM_UTF16_BE, "utf-16"),
)

# charset-normalizer 对短文本易把 GBK 误判为韩、日或西欧编码；
# 项目面向中文小说，这类结果再用 GB18030 严格解码复核。
_SUSPECT_ENCODINGS = {
    "cp949",
    "euc_kr",
    "johab",
    "cp932",
    "shift_jis",
    "euc_jp",
    "cp1252",
    "latin_1",
    "iso8859_1",
}

_FALLBACK_ENCODINGS = ("utf-8", "gb18030", "big5")


@dataclass(frozen=True)
class LoadedText:
    text: str
    encoding: str


def read_text(path: Path) -> LoadedText:
    return decode_bytes(path.read_bytes())


def write_text(path: Path, text: str) -> None:
    """按工作编码写入；先写临时文件再替换，避免中断时破坏原文件。"""
    path.parent.mkdir(parents=True, exist_ok=True)
    normalized = text.replace("\r\n", "\n").replace("\r", "\n")
    temp_path = path.with_name(path.name + ".tmp")
    try:
        temp_path.write_bytes(normalized.encode(WORK_ENCODING))
        temp_path.replace(path)
    finally:
        temp_path.unlink(missing_ok=True)


def decode_bytes(data: bytes) -> LoadedText:
    if not data:
        return LoadedText("", "utf-8")

    encoding = detect_encoding(data)
    text = _decode_with_fallbacks(data, encoding)
    # BOM 已由解码器去除，这里兜底清掉残留的 ZERO WIDTH NO-BREAK SPACE。
    text = text.removeprefix("\ufeff")
    return LoadedText(_normalize_newlines(text), encoding)


def detect_encoding(data: bytes) -> str:
    for bom, encoding in _BOMS:
        if data.startswith(bom):
            return encoding

    best = from_bytes(data).best()
    encoding = best.encoding.lower() if best is not None else None
    if encoding and _can_decode(data, encoding):
        if encoding in _SUSPECT_ENCODINGS and _can_decode(data, "gb18030"):
            return "gb18030"
        return encoding

    for candidate in _FALLBACK_ENCODINGS:
        if _can_decode(data, candidate):
            return candidate
    return "utf-8"


def _decode_with_fallbacks(data: bytes, encoding: str) -> str:
    try:
        return data.decode(encoding)
    except (UnicodeDecodeError, LookupError):
        pass
    for candidate in _FALLBACK_ENCODINGS:
        try:
            return data.decode(candidate)
        except UnicodeDecodeError:
            continue
    # 仍失败时保留可读部分，避免整本书无法打开。
    return data.decode(encoding, errors="replace")


def _can_decode(data: bytes, encoding: str) -> bool:
    try:
        data.decode(encoding)
    except (UnicodeDecodeError, LookupError):
        return False
    return True


def _normalize_newlines(text: str) -> str:
    return text.replace("\r\n", "\n").replace("\r", "\n")
