"""可复用的正则规则库：搜索面板与后续一键整理共用同一处定义。"""

from novelmanager.models.search_rule import SearchRule

EXTRACT_CHAPTERS = SearchRule(
    key="extract_chapters",
    label="提取章节目录",
    pattern=r"^[ \t\u3000]*(?:第[0-9零〇一二三四五六七八九十百千万两]+[章回节卷集部篇][^\n]*|序章[^\n]*|楔子[^\n]*|卷首[^\n]*|尾声[^\n]*|后记[^\n]*|番外[^\n]*)$",
    description="匹配章、回、节、卷等标题行，用于查看或提取目录。",
)

BLANK_LINES = SearchRule(
    key="blank_lines",
    label="查找多余空行",
    pattern=r"(?:[ \t\u3000]*\n){3,}",
    replacement="\n\n",
    description="连续三个及以上换行视为多余空行，整理时压缩为一个空行。",
    tidy_enabled=True,
)

MULTIPLE_SPACES = SearchRule(
    key="multiple_spaces",
    label="查找多个空格",
    pattern=r"[ \t]{2,}",
    replacement="\u3000",
    description="匹配连续两个及以上的半角空格或制表符。",
)

ILLEGAL_CHARS = SearchRule(
    key="illegal_chars",
    label="查找非法／乱码字符",
    pattern=r"[\x00-\x08\x0b\x0c\x0e-\x1f\u200b-\u200f\ufeff\ufffd]",
    replacement="",
    description="匹配控制字符、零宽字符与替换符（乱码常见形态）。",
    tidy_enabled=True,
)

DIALOGUE = SearchRule(
    key="dialogue",
    label="查找对话内容",
    pattern=r'[“"「『][^”"」』\n]*[”"」』]',
    description="匹配中文引号或直角引号包裹的对话内容。",
)

# 转换类规则没有固定的替换文本，由 services/text_convert.py 按字符区间换算。
# 只收全角字母、数字与加减号：全角空格是正文缩进依据，中文标点也没有对应半角。
TO_HALFWIDTH = SearchRule(
    key="to_halfwidth",
    label="全角转半角",
    pattern=r"[ａ-ｚＡ-Ｚ０-９＋－]",
    description="把全角字母、数字与加减号转为半角，保留全角空格与中文标点。",
)

# 全部规则的定义顺序即一键整理的执行顺序。
_RULES = (
    EXTRACT_CHAPTERS,
    BLANK_LINES,
    MULTIPLE_SPACES,
    ILLEGAL_CHARS,
    DIALOGUE,
    TO_HALFWIDTH,
)

# 一键整理只执行显式开启 tidy_enabled 的规则；新增整理规则记得同时打开开关。
TIDY_RULES = tuple(rule for rule in _RULES if rule.tidy_enabled)

# 搜索面板可套用的常用正则，与整理规则引用同一批定义；转换类规则不放进查找下拉。
SEARCH_RULES = (EXTRACT_CHAPTERS, BLANK_LINES, MULTIPLE_SPACES, ILLEGAL_CHARS, DIALOGUE)
