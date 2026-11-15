"""Finder 注释同步：把正文「主题」写入 macOS 的 kMDItemFinderComment。

Finder 的「注释」字段就是扩展属性 com.apple.metadata:kMDItemFinderComment，
内容必须是二进制 plist 编码的字符串，因此用 xattr 的十六进制写入方式。
"""

import plistlib
import subprocess
import sys
from pathlib import Path

_COMMENT_ATTR = "com.apple.metadata:kMDItemFinderComment"


def set_comment(path: Path, text: str) -> bool:
    """写入 Finder 注释；非 macOS 或写入失败返回 False，调用方据此静默跳过。"""
    if sys.platform != "darwin":
        return False
    payload = plistlib.dumps(text, fmt=plistlib.FMT_BINARY)
    try:
        result = subprocess.run(
            ["xattr", "-w", "-x", _COMMENT_ATTR, payload.hex(), str(path)],
            capture_output=True,
            check=False,
        )
    except OSError:
        return False
    return result.returncode == 0
