"""书籍身份：文件名为主判断，相对路径用于区分同名文件。

书签与元数据同步共用这一套规则，避免出现两种判定。
"""

import os
from pathlib import Path


def same_file(left: Path, right: Path) -> bool:
    """判断两个路径是否指向同一个文件。

    先按 inode 比较（os.path.samefile），可同时覆盖符号链接、../ 相对路径与
    macOS 默认大小写不敏感文件系统上的大小写差异；文件缺失时 samefile 会失败，
    退回到 realpath 规范化比较。
    """
    if left == right:
        return True
    try:
        return os.path.samefile(left, right)
    except OSError:
        return os.path.realpath(left) == os.path.realpath(right)


def book_key(path: Path) -> tuple[str, str]:
    """返回（文件名，相对路径）；相对路径以用户主目录为基准。"""
    path = path.resolve()
    filename = path.name
    try:
        relative = path.relative_to(Path.home()).as_posix()
    except ValueError:
        relative = path.as_posix()
    return filename, relative


def path_from_identity(filename: str, relative: str) -> Path:
    """由库内记录还原绝对路径，用于判断旧路径是否仍然存在。"""
    stored = Path(relative)
    if stored.is_absolute():
        return stored
    return Path.home() / stored
