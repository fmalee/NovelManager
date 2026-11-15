"""简繁转换：加载内置词表，按保守策略转换。

词表来自 OpenCC（Apache-2.0），放在 assets/dicts 下，纯文本、可随时增删：
st_characters / st_phrases 用于简转繁，ts_characters / ts_phrases 用于繁转简，
keep.txt 与 ambiguous.txt 是本应用自定义的保护词与多义字清单。

保守策略（优先保证不误改，而不是把所有字都换成目标字形）：
1. 保护词整词跳过，用于人名、地名等专名；
2. 词组按最长匹配优先，解决「干」在「干部／干燥」中该用幹还是乾的问题；
3. 单字表里一行有多个候选的，只有列入 ambiguous.txt 的字才保留原字并计入保留项
   （如干、发、后），其余按词表首选项转换（开、买、战这类只是生僻异体，不是歧义）；
4. 未收录的字（异体字如 勐）与目标字形一视同仁，原样输出、不计入保留项，
   否则会把全文中大量正常字误报成问题。

标准简繁表把「著／着」这类同字异义归入台湾变体表，本模块只做标准字形，
因此不做转换：宁可保留原字，也不把「著名」改成「着名」。
"""

from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

from novelmanager.services.text_convert import ConvertResult
from novelmanager.utils import paths

# 每个方向的两张表：单字表与词组表；保护词两个方向共用。
_DIRECTION_FILES = {
    "s2t": ("st_characters.txt", "st_phrases.txt"),
    "t2s": ("ts_characters.txt", "ts_phrases.txt"),
}


def to_traditional(text: str) -> ConvertResult:
    """简体转繁体，标准字形。"""
    return _table("s2t").convert(text)


def to_simplified(text: str) -> ConvertResult:
    """繁体转简体，标准字形。"""
    return _table("t2s").convert(text)


def _dict_dir() -> Path:
    """词表目录；单独抽成函数便于测试替换。"""
    return paths.assets_dir() / "dicts"


@dataclass(frozen=True)
class _Table:
    # 一对一单字映射。
    unique: dict[str, str]
    # 一对多单字：无法脱离上下文判断，保留原字。
    ambiguous: frozenset[str]
    # 保护词与词组都以首字为入口的字典树，节点用 None 键存放目标值。
    keep_trie: dict
    phrase_trie: dict

    def convert(self, text: str) -> ConvertResult:
        if not text:
            return ConvertResult(text)
        out: list[str] = []
        kept = 0
        kept_words = 0
        index = 0
        length = len(text)
        while index < length:
            hit = _longest_match(self.keep_trie, text, index)
            if hit is not None:
                word, target = hit
                out.append(target)
                index += len(word)
                kept_words += 1
                continue
            hit = _longest_match(self.phrase_trie, text, index)
            if hit is not None:
                word, target = hit
                out.append(target)
                index += len(word)
                continue
            char = text[index]
            target = self.unique.get(char)
            if target is not None:
                out.append(target)
            else:
                out.append(char)
                if char in self.ambiguous:
                    kept += 1
            index += 1
        return ConvertResult("".join(out), kept, kept_words)


def _longest_match(trie: dict, text: str, start: int) -> tuple[str, str] | None:
    """从 start 起在字典树里找最长命中，返回（原词，目标词）。"""
    node = trie
    best: tuple[str, str] | None = None
    cursor = start
    length = len(text)
    while cursor < length:
        node = node.get(text[cursor])
        if node is None:
            break
        cursor += 1
        target = node.get(None)
        if target is not None:
            best = (text[start:cursor], target)
    return best


@lru_cache(maxsize=2)
def _table(direction: str) -> _Table:
    char_file, phrase_file = _DIRECTION_FILES[direction]
    ambiguous_chars = _read_ambiguous_chars()
    unique: dict[str, str] = {}
    ambiguous: set[str] = set()
    for source, candidates in _read_entries(char_file):
        if len(candidates) == 1:
            unique[source] = candidates[0]
        elif source in ambiguous_chars:
            # 一字多义且无法由词组表判断，保留原字，由状态栏报告。
            ambiguous.add(source)
        else:
            # 多出的候选只是生僻异体（开/𫔭），按词表首选项转换。
            unique[source] = candidates[0]
    phrases = [
        (source, candidates[0]) for source, candidates in _read_entries(phrase_file)
    ]
    keep = [(word, word) for word in _read_keep_words()]
    return _Table(
        unique=unique,
        ambiguous=frozenset(ambiguous),
        keep_trie=_build_trie(keep),
        phrase_trie=_build_trie(phrases),
    )


def _read_entries(filename: str) -> list[tuple[str, tuple[str, ...]]]:
    """读取 OpenCC 词表：每行 `源<TAB>候选1 候选2 …`，# 开头为注释。"""
    path = _dict_dir() / filename
    if not path.exists():
        raise FileNotFoundError(f"缺少简繁转换词表：{path}")
    entries = []
    with path.open("r", encoding="utf-8") as handle:
        for line in handle:
            line = line.strip()
            if not line or line.startswith("#"):
                continue
            source, _, values = line.partition("\t")
            candidates = tuple(values.split())
            if source and candidates:
                entries.append((source, candidates))
    return entries


def _read_keep_words() -> list[str]:
    path = _dict_dir() / "keep.txt"
    if not path.exists():
        return []
    words = []
    with path.open("r", encoding="utf-8") as handle:
        for line in handle:
            word = line.strip()
            if word and not word.startswith("#"):
                words.append(word)
    return words


def _read_ambiguous_chars() -> set[str]:
    """读取不能自动判断的多义字清单；一行一个（也允许空格分隔多个）。"""
    path = _dict_dir() / "ambiguous.txt"
    if not path.exists():
        return set()
    chars: set[str] = set()
    with path.open("r", encoding="utf-8") as handle:
        for line in handle:
            line = line.strip()
            if not line or line.startswith("#"):
                continue
            chars.update(line.split())
    return chars


def _build_trie(entries: list[tuple[str, str]]) -> dict:
    """把词表建成按字符逐层展开的字典树，匹配时只看当前位置的最长命中。"""
    root: dict = {}
    for source, target in entries:
        node = root
        for char in source:
            node = node.setdefault(char, {})
        node[None] = target
    return root
