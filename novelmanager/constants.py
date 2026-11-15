"""全局常量与默认值。"""

APP_NAME = "NovelManager"
APP_DISPLAY_NAME = "小说阅读"
ORG_NAME = "NovelManager"

# 统一工作编码，打开文件时先探测原编码再转换为此编码。
WORK_ENCODING = "utf-16-le"

# 回车自动缩进的默认缩进：两个全角空格。
DEFAULT_INDENT = "\u3000\u3000"

DEFAULT_AUTHOR = "佚名"

DATABASE_FILENAME = "novelmanager.db"

# 评分页未筛选时最多列出的书目数量：全库有评分的书可能上万本，只铺最近的高分书。
RATED_LIST_LIMIT = 100

# 外观模式：跟随系统、浅色、深色；存于设置项 appearance.mode。
APPEARANCE_MODE_SYSTEM = "system"
APPEARANCE_MODE_LIGHT = "light"
APPEARANCE_MODE_DARK = "dark"
APPEARANCE_MODES = (
    APPEARANCE_MODE_SYSTEM,
    APPEARANCE_MODE_LIGHT,
    APPEARANCE_MODE_DARK,
)
