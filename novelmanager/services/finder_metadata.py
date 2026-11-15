"""Finder／Path Finder 元数据读写：注释与星级评分都存在扩展属性里。

注释是 com.apple.metadata:kMDItemFinderComment，评分是
com.apple.metadata:kMDItemStarRating，两者都要求二进制 plist 编码的字符串／实数，
因此统一走 `xattr` 的十六进制读写，避免非 UTF-8 字节在命令行里被破坏。
"""

import plistlib
import subprocess
import sys
from pathlib import Path

_COMMENT_ATTR = "com.apple.metadata:kMDItemFinderComment"
_RATING_ATTR = "com.apple.metadata:kMDItemStarRating"


def _write_attribute(path: Path, name: str, value) -> bool:
    """写入二进制 plist 值；非 macOS 或写入失败返回 False，调用方据此静默跳过。"""
    if sys.platform != "darwin":
        return False
    payload = plistlib.dumps(value, fmt=plistlib.FMT_BINARY)
    try:
        result = subprocess.run(
            ["xattr", "-w", "-x", name, payload.hex(), str(path)],
            capture_output=True,
            check=False,
        )
    except OSError:
        return False
    return result.returncode == 0


def set_comment(path: Path, text: str) -> bool:
    """写入 Finder 注释。"""
    return _write_attribute(path, _COMMENT_ATTR, text)


def rating(path: Path) -> int | None:
    """读取 Path Finder／访达的星级评分：无属性按 0 分，非 macOS 返回 None。"""
    if sys.platform != "darwin":
        return None
    try:
        result = subprocess.run(
            ["xattr", "-px", _RATING_ATTR, str(path)],
            capture_output=True,
            text=True,
            check=False,
        )
    except OSError:
        return 0
    if result.returncode != 0:
        return 0
    try:
        raw = bytes.fromhex("".join(result.stdout.split()))
        value = float(plistlib.loads(raw))
    except (ValueError, TypeError, OverflowError, plistlib.InvalidFileException):
        return 0
    return min(max(int(round(value)), 0), 5)


def set_rating(path: Path, value: int) -> bool:
    """把 0～5 的星级写到 Path Finder／访达可读的评分元数据。"""
    return _write_attribute(path, _RATING_ATTR, float(min(max(int(value), 0), 5)))
