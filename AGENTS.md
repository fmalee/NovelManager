# AGENTS.md

本文件面向本仓库中的 AI 编码助手，约定项目目标、技术选型、实现约定与协作方式。随项目推进持续更新，重要决策以本文件为准。

## 项目定位

- 项目名：小说阅读（NovelManager）。
- 一个基于 Python 的本地 TXT 小说管理与阅读应用。
- 核心是编辑器：编辑器界面即阅读界面，不做 Web 渲染；交互与视觉以 VSCode 编辑器为参考。

## 技术栈与选型

- 语言与运行时：Python；GUI 框架 PySide6；本地存储 SQLite3；文件编码探测使用 charset-normalizer。
- 依赖选择标准：流行、维护活跃、可靠；新增或替换第三方库需说明理由并更新本节。
- 编辑器控件：初版使用 PySide6 的 `QPlainTextEdit`，理由是 PySide6 原生组件、无额外依赖、大文件加载可控；若后续出现语法高亮、更强编辑能力等硬需求，再评估 `QScintilla`，切换时在本节记录理由与影响范围。
- 已定决策：继续使用 PySide6，不迁移到 Web 壳（Electron／Tauri 等）。桌面原生容器足以支撑当前阅读与编辑需求，避免为视觉改造引入整套前端栈与包体成本。
- 已定决策：视觉采用「现代阅读风」的设计令牌方案，颜色、间距、圆角、字号由 `views/theme.py` 统一生成 QPalette 与全局 QSS，不引入第三方 UI 框架。

## 架构约定

- 采用 MVC／组件化的面向对象架构：数据与元信息归 Model，界面与渲染归 View，交互与业务流程归 Controller。
- 按职责拆分文件，单个模块保持易懂易维护；避免巨型文件与跨层直接访问。
- 关键逻辑（编码转换、整理规则、章节识别、元数据解析、数据库同步）需有适当注释说明意图，不写无信息量的注释。

## 目录结构与分层

目标结构如下，按需创建文件，不提交空的占位文件：

```
NovelManager/
├── main.py                      # 应用入口：创建 QApplication
├── requirements.txt             # 运行依赖（锁定版本）
├── requirements-dev.txt         # 开发与打包依赖：PyInstaller（锁定版本）
├── NovelManager.spec            # PyInstaller 配置：裁剪 Qt 模块、插件与翻译
├── scripts/
│   ├── run.sh                   # 启动脚本：设置 PYTHONPYCACHEPREFIX 后运行应用
│   └── build.sh                 # 打包脚本：PyInstaller 生成 dist/NovelManager.app
├── assets/                      # 随仓库分发的静态资源
│   ├── icons/                   # 应用图标：app.svg 源文件，app.png／app.icns 由它生成
│   ├── fonts/                   # 阅读字体
│   └── dicts/                   # 简繁转换词表：OpenCC 四表 + keep.txt／ambiguous.txt + LICENSE
├── novelmanager/                # 应用主包
│   ├── app.py                   # 启动流程：设置、数据库、会话恢复、装配窗口
│   ├── constants.py             # 全局常量与默认值（编码、缩进等）
│   ├── models/                  # 纯数据与 Qt item model，不含 IO 与业务
│   │   ├── book.py              # 小说元数据（名称/作者/标签/评分/字数/进度/最近阅读）
│   │   ├── document.py          # 编辑文档状态（来源路径、编码）
│   │   ├── search_rule.py       # 搜索／整理规则定义（标签、正则、替换、整理开关）
│   │   ├── chapter.py           # 章节条目（标题、行号）
│   │   ├── chapter_model.py     # 章节列表模型：按标签缓存，供右侧栏展示
│   │   ├── bookmark.py          # 书签（行号、备注）
│   │   ├── bookmark_group.py    # 书库书签分组：一本书及其全部书签
│   │   ├── session.py           # 标签会话与未保存草稿
│   │   └── shelf_model.py       # 历史／追更／标签共用的列表条目
│   ├── services/                # 业务与 IO，可脱离界面单测
│   │   ├── database.py          # SQLite 连接、建表与迁移
│   │   ├── book_repository.py   # 记录读写、路径变更同步、检索
│   │   ├── book_identity.py     # 书籍身份：文件名＋相对路径（书签与元数据共用）
│   │   ├── bookmark_repository.py # 书签按书籍记录读写
│   │   ├── library_scanner.py   # 目录递归扫描与入库
│   │   ├── text_codec.py        # 编码探测、UTF-16LE 转换与文本读写
│   │   ├── metadata_parser.py   # 名称／作者／标签解析
│   │   ├── metadata_writer.py   # 元数据写回正文：计算最小替换区间
│   │   ├── chapter_parser.py    # 章节提取
│   │   ├── finder_metadata.py   # Finder／Path Finder 元数据：注释与星级评分读写
│   │   ├── tidy.py              # 一键整理流程（含繁转简）
│   │   ├── tidy_rules.py        # 可追加的正则整理规则与内置搜索正则（`tidy_enabled` 决定是否参与一键整理）
│   │   ├── text_convert.py      # 文本转换：全角转半角等，以及共用的 ConvertResult
│   │   ├── chinese_convert.py   # 简繁转换：加载 assets/dicts 词表，保守策略
│   │   ├── search.py            # 正则编译、查找下一个／上一个与全部替换
│   │   ├── library_search.py    # 快速检索：书目快照与内存过滤
│   │   ├── settings_store.py    # 应用设置（书架根目录等跨启动状态）
│   │   └── session_store.py     # 会话与阅读进度持久化
│   ├── controllers/             # 交互编排：连接视图与服务
│   │   ├── main_controller.py
│   │   ├── editor_controller.py
│   │   ├── library_controller.py
│   │   └── palette_controller.py # 快速检索浮层的唤出、防抖查询与打开
│   ├── views/                   # 界面，仅依赖 Qt 与 models
│   │   ├── main_window.py       # 主窗口布局与菜单
│   │   ├── theme.py             # 设计令牌：颜色、间距、字号、圆角 → QPalette 与全局 QSS
│   │   ├── editor/
│   │   │   ├── editor_widget.py    # QPlainTextEdit 子类：缩进、锁定、空格翻页
│   │   │   ├── editor_area.py      # 多标签容器与未保存标记
│   │   │   ├── find_replace_bar.py # 正则搜索替换栏与内置正则入口
│   │   │   └── metadata_bar.py     # 标签页下方元数据编辑条
│   │   ├── sidebar/
│   │   │   ├── chapter_panel.py    # 章节侧栏
│   │   │   ├── bookmark_panel.py   # 当前书的书签侧栏
│   │   │   └── library_bookmark_panel.py # 书库书签：按书分组列全库书签
│   │   ├── library/
│   │   │   ├── shelf_panel.py      # 书架文件树：目录惰性展开，只列目录与 TXT 文件名
│   │   │   ├── book_item_delegate.py # 两行书籍条目与五星评分绘制委托
│   │   │   ├── book_list_panel.py  # 历史／追更／标签／评分书籍的两行单列列表
│   │   │   ├── tag_panel.py        # 标签页：标签、数量与评分三列，按评分与数量排序
│   │   │   └── rating_panel.py     # 评分页：点星星筛选书目，再慢速点同分取消
│   │   ├── palette/
│   │   │   └── command_palette.py  # Command Palette 检索与打开
│   │   ├── dialogs/
│   │   │   └── close_confirm.py    # 关闭未保存标签的确认对话框
│   │   └── widgets/                # 其它可复用控件
│   │       ├── flared_tab_bar.py   # 当前标签带外展圆弧的标签栏，编辑器与两侧栏共用
│   │       ├── section_title.py    # 面板小标题与次要文字样式
│   │       └── star_rating.py      # 五星评分控件与取消手势，各评分入口共用
│   └── utils/
│       ├── paths.py             # 资源目录、当前书库与数据库路径解析
│       └── text.py              # 与业务无关的文本工具
├── tests/                       # 与包结构对应的测试
└── .venv/                       # 本地虚拟环境，不入库
```

- 依赖方向：`views → models`，`controllers → views/services/models`，`services → models/utils`；`models`、`utils` 不反向依赖其余层。
- 视图不直接读写数据库与文件，也不 import `services`；数据与操作由 controller 注入或经信号请求。
- `services` 不依赖 `QtWidgets`（必要时仅用 `QtCore`），保证无界面可测。
- 跨层传递使用 `models` 中的模型对象，避免裸 dict／tuple。
- 新功能落点：业务规则与 IO 进 `services`，界面进 `views` 对应子目录，交互编排进 `controllers`，新数据结构或列表模型进 `models`，全局常量进 `constants.py`；先检查 `views/widgets` 是否已有可复用控件。
- 命名：文件与模块用 `snake_case`，一个文件一个主要类。

### 启动流程

`main.py` 创建 `QApplication` 并设置应用名与组织名（决定数据目录与设置存储位置）→ `app.py` 安装 Qt 中文翻译、加载常量与设置、按上次的书库根目录确定数据库位置并执行建表／迁移、恢复上次会话（标签、草稿、阅读进度）、构建主窗口与控制器并连接信号 → 进入事件循环。

### 数据库与资源位置

- 数据库文件为 `novelmanager.db`，放在当前书库的**根目录**下，与 TXT 并列、可见，随书库目录一起复制或搬迁；打开书库时自动读取该目录的数据库，不存在则创建。
- 没有配置书库、书库目录不可写时，回落到 `QStandardPaths.AppDataLocation/novelmanager.db`（macOS 为 `~/Library/Application Support/NovelManager/`），并在状态栏提示已改用临时数据库。
- 设置里的 `library.root` 指向的目录已不存在（被移动或删除）时，启动会清掉该设置并在状态栏提示「上次的书库目录已不存在……请重新选择书架目录」，由 `utils/paths.usable_library()` 判定、`app._open_database()` 清理；不清的话每次启动都会静默落到临时库，用户无从察觉。
- 当前书库由 `utils/paths.py` 的模块级 `_active_library` 记录，所有服务每次操作现取 `database_path()` 新建连接，因此换库只需改这一处。
- 应用设置由 `settings_store.py` 通过 `QSettings` 持久化（含 `library/root`）；会话与阅读进度存于当前书库的数据库。
- 静态资源位于仓库内 `assets/`，统一经 `utils/paths.py` 按包相对路径解析；打包后 `assets_dir()` 改从 `sys._MEIPASS/assets` 取，缺失时回落到 `.app/Contents/Resources/assets`。

### 界面与排版约定

- 视觉走「现代阅读风」：浅色为暖米白底、柔和棕调强调色，深色偏蓝灰；圆角 6～10px，靠留白与描边分层，不用生硬的方框。
- 颜色、间距、圆角、字号只在 `views/theme.py` 的 `LIGHT_COLORS`／`DARK_COLORS` 与 `METRICS` 中定义，视图里不得再写死颜色与边距；自绘控件用 `colors_for_palette()` 取同一套 token。
- 尺度基准：间距取 8～12px 级，控件高 30px，标签栏 token 34px（原生渲染 33px，左栏／右栏／编辑器三处底边对齐；通用标签补 1px 透明边框、`tab_min_height` 取 `tab_height - 14`，否则编辑器关闭按钮会把标签撑高 2～3px），单标签最小宽 90px（标题左右内边距 10px，标题短时不再被撑出大片空白），编辑器与两侧栏的标签左右都不留外边距、首尾标签各留 8px 给圆弧落点，当前标签底边处有 8px 的向外展开圆弧（`METRICS.tab_flare`，由 `FlaredTabBar._paint_current_flare` 补画，QSS 画不了这种凹角），列表行高 30px，书籍条目 56px（两行：书名 + 评分、作者 + 字数 + 最近阅读），书签条目 40px（两行：行号 + 摘要），面板内边距 12px，图标按钮点击区不小于 24px。
- 左右两栏（书库、章节与书签）宽度一致，统一取 `METRICS.library_width`；两侧都用标签页：左栏书架／追更／标签／评分，右栏章节／书签／历史。右栏的「章节」页里，章节占上方三分之二、本书书签固定在下三分之一；「书签」页按书分组列出整个书库的书签，同一本书的书签合并成一组，切走章节页时本书书签一并隐藏；「历史」页按最近阅读倒序列出有阅读记录的书。数量不并进标题文字，而是用 `role="tabCount"` 的小号字（`METRICS.font_tab_count` 11px、次要色）挂在右侧栏标签的右侧，只写数字、不加括号（标题与数量靠字号与颜色区分），右侧留 `METRICS.gap_s` 内边距避免数字贴住标签右缘，为 0 时移除按钮、只显示名称；本书书签的小节标题仍带数量（「本书书签（n）」）。两侧栏的标签条 objectName 为 `sideTabs`，左右内边距取更窄的 `METRICS.side_tab_padding_x`（10px），三个标签加数量后仍能落在 320px 栏宽内、不出现滚动箭头。两侧栏与编辑器共用 `FlaredTabBar`，只是填充色取面板色（`fill_role="panel"`），当前标签底边同样向外展开成圆弧；选中标签的底色因此取 `$panel`，圆弧才与下方面板接得上。收起按钮作为 `QTabWidget` 的角部件放在标签栏右端。用户拖动后的两栏宽度在关闭时写入设置（夹在 160～640），启动时恢复；收起状态关闭则保留上次宽度。
- 历史／追更／标签／评分书籍列表采用两行单列，书名优先、评分置于首行右侧；用自绘委托承载大量书目，不逐行嵌控件。
- 所有评分入口（元数据栏、书目行内星星、标签页星星、评分页筛选星星）共用 `views/widgets/star_rating.py` 的 `RatingClickTracker`：同一目标、同一分数在系统双击间隔之外再点一次即归零取消，快速双击只算一次点击；已有评分的第一次点击只重申该分数，不会直接清零。标签页改分后会整块重建列表，手势状态按标签保存在控件之外，重建后仍能识别「再点同分」。
- 编辑器标签关闭按钮默认常驻，可在「视图 → 始终显示标签关闭按钮」关闭（状态由 `settings_store` 持久化）；关闭后仅悬停或选中时显示。
- 正文排版以长时间阅读为准：字体族、字号 15pt、行距 150%、页边距 20px 由 `views/theme.py` 的 `READING_*` 常量定义，`editor_widget.py` 只引用。
- 外观由 `appearance.mode` 控制（跟随系统／浅色／深色），在「视图 → 外观」切换并持久化；跟随系统时监听 `colorSchemeChanged` 重新应用。
- 面板小标题与提示文字统一走 `views/widgets/section_title.py` 的 `SectionTitle`／`make_secondary`（以 `role` 属性交给全局 QSS）。
- 状态栏是状态提示的唯一出口：打开文件只报文件名、编码与字数，阅读进度以常驻的「行 x / y」显示，不逐次弹消息。
- 界面文案一律中文：启动时在 `app.py` 安装 Qt 自带的 `qtbase_zh_CN` 翻译（`QLibraryInfo.TranslationsPath` 下的 `qtbase_zh_CN.qm`），标准控件（编辑器右键菜单、对话框按钮）随之本地化；新增菜单与对话框也直接用中文，不依赖系统语言。右侧另有常驻的字数与最近阅读时间（如「1,234,567 字 · 最近阅读 2026-11-15 14:20」），取自当前标签的书籍记录，未命名标签留空；时间只显示到分钟，与书架列表一致。

## 文本与编码规范

- 默认工作编码为 `UTF-16LE`；打开文件时先探测原编码，再自动转换为 `UTF-16LE` 后载入。
- 回车自动缩进，默认缩进为两个全角空格（`U+3000`）；`Shift+回车` 只换行、不补缩进，用于写标题、分隔等不需要缩进的行。
- 一键整理按固定顺序执行，顺序不可随意调整：
  1. 编码统一为 `UTF-16LE`。
  2. 制表符与半角空格转换为全角空格。
  3. 删除段落末尾除换行符以外的所有不可见字符（制表符、空格等）。
  4. 繁体转简体（`chinese_convert.to_simplified`），整理后正文统一为简体。
  5. 按代码内定义的正则替换规则列表顺序执行，且只执行 `SearchRule.tidy_enabled=True` 的规则；规则集中定义在一处，便于后续自行追加。
- 简繁转换（`services/chinese_convert.py`）：词表为 OpenCC 官方表（Apache-2.0），放 `assets/dicts/`，纯文本可增删，改完重启生效。
  - `st_characters`／`st_phrases` 用于简转繁，`ts_characters`／`ts_phrases` 用于繁转简；`keep.txt` 是自定义保护词，整词原样跳过；`ambiguous.txt` 是自定义多义字，单字保留不转换。
  - 策略：保护词 → 词组最长匹配（按词长优先）→ 单字按词表首选项转换 → `ambiguous.txt` 里的多义字保留并计入保留项 → 未收录的字（如异体字 勐）原样输出。
  - 只做标准繁体，不叠加台湾／香港变体；标准表把「著／着」归入台湾变体，因此不做转换，属于「放弃转换」的既定方案，避免把「著名」改成「着名」。
  - 手动转换有选区转选区、否则转全文，可撤销；状态栏报告「保留 N 处多义字／保护词 N 处」。一键整理只做静默转换，不额外提示保留项。
  - 转换在 UI 线程执行（百万字约 1 秒）；超大文件会短暂卡顿，暂不后台化。

## 数据约定

- 使用 SQLite3 本地数据库存储元数据；表结构由实现时按需求设计并随代码更新。
- 小说主判断为 TXT 文件名，辅以相对路径区分同名文件：总目录可能迁移、文件可能移动，打开时需识别路径变化并同步更新数据库记录。
- 元数据字段至少包含：名称、作者、标签、评分、字数、阅读进度（行号）。
  - 名称：取正文前两行书名号内的内容，未发现则用文件名。
  - 作者：取正文前十行 `作者：` 前缀后的内容，未发现则用「佚名」。
  - 标签：取正文前十行 `主题：` 前缀后的内容，未发现则用所在目录名；展示时空格分隔，写回文本时用逗号分隔。
  - 评分：5 分制，与文件的 `com.apple.metadata:kMDItemStarRating`（Finder／Path Finder 的星级）双向同步：扫描或打开文本时以文件元数据为准写入数据库，没有属性按 0 分；库内改评分时同时写回文件元数据。
- 元数据编辑写回：书名／作者／标签改动先写正文前 10 行（缺失时按「书名 → 作者 → 标签」顺序补行），再同步数据库；写回采用一次最小区间替换，保留撤销栈并按位移还原光标，同时触发未保存标记。评分不改正文，只写数据库与文件的星级元数据。
- 关闭文件（关闭标签或退出应用）时，把正文前十行 `主题：` 之后的原文写入 macOS Finder 注释（`com.apple.metadata:kMDItemFinderComment`，二进制 plist 编码，用 `xattr -w -x` 写入）；没有 `主题：` 或内容为空时跳过，不改动已有注释。读取只取文档前十个块，不复制全文。
- 最近阅读时间存于 `books.last_read_at`（本地时间、秒级）：打开书籍立即写入，阅读位置变化用 60 秒防抖合并写入；旧库启动时自动补列。
- 标签评分存于 `tag_ratings(tag, rating)`，以标签名为键、随书库数据库存放；它只影响标签列表的排序与展示，与书籍评分及文件的 `kMDItemStarRating` 互不影响，也不写正文。标签列表排序键为 `(-rating, -count, tag)`：评分高的在前，同分按书目数量多的在前，再同则按名称。
- 数据库仅用于展示与快速检索；打开文本后以文本内容为准，并回写更新数据库记录。
- 书库与数据库一一对应：每本书库有自己的 `novelmanager.db` 与会话，切换书库时先确认、再建好新库、存档旧库会话并静默关闭全部标签，然后恢复新库会话。调试（源码运行）与日常使用只要指向不同书库目录，数据天然隔离，无需单独的调试 profile。
- 升级到该方案前已存在的全局数据库不做迁移：旧的 `~/Library/Application Support/NovelManager/novelmanager.db` 原样保留，历史／书签／评分不会自动带过来，可把该文件复制到书库根目录后重新打开，或依赖扫描与手工补录恢复。
- 编辑状态（打开的多标签、未保存内容、阅读进度）需持久化，重启后恢复。

## 功能范围

用于界定范围，不展开为需求文档：

- 编辑器：新建时直接打开空白编辑页，不弹出保存对话框；仅在保存时让用户选择目录与名称，并自动补 `.txt`。记住最后保存目录、正常编辑操作、大文件快速加载、多标签页、未保存标签黑点标记、关闭时的标签与进度恢复；「文件 → 新建」（`Cmd/Ctrl+N`）随时开新页，关闭最后一个标签后保持空窗口而不是自动补一页。右键菜单提供添加书签与「转换」分组（全角转半角、简体转繁体、繁体转简体，选区优先，否则全文）；「编辑」菜单另有「简繁转换」子菜单。
- 标签右键菜单：保存、关闭、关闭其他、关闭全部（复用「文件」菜单的既有动作），以及重命名、删除、在 Finder 中显示。重命名改磁盘文件名，并同步标签标题、会话与数据库身份；删除移到废纸篓（可从系统恢复）、关闭标签并清理数据库记录；未命名标签禁用后三项。
- 搜索替换：正则搜索与替换，内置小说常用正则（提取章节目录、查找多余空行、查找多个空格、查找非法／乱码字符、查找对话内容）。查找栏用图标承载上一个／下一个与关闭，并显示「当前序号 / 匹配总数」；无匹配时显示「无匹配」且两个箭头置灰不可点。
- 一键整理（含繁体转简体）、一键锁定（锁定后不可编辑，空格键翻页）。
- 章节与书签侧栏：右侧栏用标签页分「章节」「书签」两页；章节页内章节在上、本书书签在下（约占三分之一），打开文本后立即提取章节并显示，书签以行号为依据同样显示在下方。添加书签时光标在空行则顺延到下一个有文字的行，收录该行行号与摘要；其后没有正文时不添加。
- 书签页：按书分组列出整个书库的书签（同一本书合并为一组，组名显示书名与条数），点击条目打开对应书籍并跳到该行，书已打开时直接跳转；文件缺失时在状态栏提示。
- 管理：左侧栏以标签页放书架、追更、标签、评分四个列表，右侧栏在「章节」「书签」之后放「历史」，五处共用同一套打开流程与数据库记录。书架是资源管理器式的树形文件列表：只列目录名与 TXT 文件名（目录按需展开、惰性读取下一层），不显示作者／字数／评分等元数据；更换根目录即切换书库（数据库随目录、会话各自独立），确认后立即铺出目录树，元数据由后台线程慢慢扫描入库。历史列出有阅读记录的书并按最近阅读时间倒序，显示最近阅读时间；追更列出标签中含「追更」的书（按单个标签精确匹配，不做子串判断）；标签页用三列列出库中出现过的标签、各自书目数量与标签评分，点击星星改评分，列表按评分高低、再按数量综合排序，点击标签展开该标签下的书；评分页顶部是五星筛选控件，点第几颗星就只列该评分的书，隔一会儿再点同一分数取消筛选（快速双击不会取消），列表按评分高低、再按最近阅读时间排序，未筛选时列出全部有评分的书并最多显示 100 本。
- 快速检索（Command Palette）：`Ctrl+P`（macOS 为 `Cmd+P`）唤出浮层，唤出时只读一次数据库快照，输入停止 120ms 后在内存中过滤书名／作者／标签，避免逐键全表查询；空输入按最近阅读优先给出默认列表；上下键选择、回车打开、Esc 关闭；命中文件缺失时明确提示。
- 元数据编辑：名称、作者、标签、评分显示在编辑器标签页下方，点击即改，回车上屏、失焦取消；评分再点同一分数可清零。

## 开发环境

- 使用 `venv` 虚拟环境（项目根目录下 `.venv`），不污染系统环境；所有命令在激活虚拟环境后执行。
- 启动应用统一使用 `./scripts/run.sh`。该脚本入库，重建 `.venv` 后无需额外配置即可复现：它把 `PYTHONPYCACHEPREFIX` 指向 `${TMPDIR:-/tmp}/novelmanager-pycache`，让字节码缓存写入系统临时目录，不在仓库内生成 `__pycache__`。
- 当前 `.venv/bin/activate` 已在本地追加同样的导出，激活后直接 `python main.py` 也生效；但该文件不入库，重建环境后如需激活方式，按 `scripts/run.sh` 中的写法重新追加。
- 其他导入项目模块的命令（如测试）也应带上同一 `PYTHONPYCACHEPREFIX`；仓库内不保留 `__pycache__` 与 `.pyc`，忽略规则已在 `.gitignore` 中覆盖。
- 依赖清单随实现补充，新增依赖需在清单中锁定版本。
- 打包 macOS 应用使用 `./scripts/build.sh`（PyInstaller），产物为 `dist/NovelManager.app`；打包工具单独放在 `requirements-dev.txt`，首次执行前先 `pip install -r requirements-dev.txt`。
- 打包配置集中在仓库根的 `NovelManager.spec`：排除未使用的 Qt 模块与 `ssl`／`_ssl`／`_hashlib`，只保留 QtCore／QtGui／QtWidgets／QtDBus 四个框架、`qtbase_zh_CN.qm` 与平台／样式／输入法／通用插件，把包体从 105 MB 压到约 62 MB。
- `build.sh` 先清空 `build/`、`dist/`，再调用 spec 打包，结束打印 ad-hoc 签名命令；产物只保证本机运行，未做 Developer ID 签名与公证。
- 应用图标以 `assets/icons/app.svg` 为源：源码运行用 `app.png`（`QApplication.setWindowIcon`），打包用 `app.icns`。改图标后需重新生成两者：用 PySide6 的 `QSvgRenderer` 渲染 1024 的 PNG，再按 `icon_16x16`～`icon_512x512@2x` 写出 iconset，最后 `iconutil -c icns` 合成；不做这一步会继续沿用旧图标。
- `build/`、`dist/` 已在 `.gitignore` 中忽略；`NovelManager.spec` 是源文件，需要入库。
- 测试数据在脚本内本地生成，不经过模型，也不进入对话上下文：书目数量、字数等元数据用构造值（如 `word_count=1234567`）即可，不必写满对应长度的正文；需要大文件时用重复字符串（如 `"内容" * n`）在临时目录生成，只断言耗时、行数和关键元数据，输出不打印正文。

## 分支与提交

- 开发在 `dev` 分支进行；`master` 为默认分支，不直接在上面做开发提交。
- 每次修改经用户确认后自动创建 Git 提交；提交信息使用中文，概括「为什么」做这次改动。
- 一次提交聚焦一件事；提交前自查是否有无关改动、调试代码、敏感信息（密钥、令牌、本地路径）。
- 不提交生成物与本地环境文件；`.DS_Store` 已由全局忽略规则覆盖，不要新增忽略规则或删除它。
- 未经明确要求不要推送远端。

## 协作与改动规范

- 改动前先读相关文件，理解现有实现；不确定的地方先询问，不要凭猜测实现。
- 只做被要求的改动，避免顺带重构、格式化无关文件。
- 新增依赖、修改构建配置、调整目录结构等影响全局的变更，先说明理由并征得确认。
- 不要编造命令、框架或版本号；无法确认的信息先询问或标注为待定。
- 技术选型、目录约定等决策落地后同步更新本文件。

## 待定事项

- 运行、构建、测试与代码检查的具体命令：确定后补充到「开发环境」。
- 代码风格与格式化工具：确定后补充；在此之前保持与既有代码一致。
- 数据库表结构与迁移方式：实现时设计并记录。

## 当前状态与已知坑

本节只记录已经落地的客观事实，供新会话不依赖历史对话直接接手。

### 已完成的能力

- 编辑器：多标签、大文件分片异步载入、回车自动缩进（两个全角空格）、`Shift+回车` 不缩进换行、未保存黑点、关闭前确认、标签拖动排序、`Cmd/Ctrl+N` 新建、关闭最后一个标签后保持空窗口、标签关闭按钮常驻开关、标签右键菜单（关闭类动作复用文件菜单；重命名同步磁盘与数据库身份，删除走废纸篓，可在 Finder 中显示）。
- 编辑器右键菜单：Qt 标准编辑动作之后依次是「添加书签」与独立的「转换」分组；转换分组有「全角转半角」（只换全角字母、数字与＋－，保留全角空格与中文标点）以及「简体转繁体」「繁体转简体」，有选区转选区、否则转全文，写入可撤销，锁定或载入中禁用；「编辑 → 简繁转换」是同一组动作的菜单入口。
- 简繁转换：内置 OpenCC（Apache-2.0）四张词表与自定义 `keep.txt`／`ambiguous.txt`，保守策略为保护词 → 词组最长匹配 → 单字首选项 → 多义字保留并报告；不处理「著／着」这类被 OpenCC 归入台湾变体的同字异义，未收录异体字原样保留。
- 编码：打开时探测原编码（BOM、无 BOM UTF-16、GBK 误判复核），统一转换为 `utf-16-le` 工作并按该编码保存，换行归一为 `\n`，写文件走临时文件替换。
- 搜索替换：正则查找上一个／下一个、全部替换，内置小说常用正则（章节目录、多余空行、多个空格、乱码字符、对话内容）。
- 一键整理：统一编码 → 制表符／半角空格转全角空格 → 清段落末尾不可见字符 → 繁体转简体 → 按规则列表正则替换，后台线程执行。
- 锁定阅读：菜单项与状态栏按钮共用同一状态，锁定后只读、空格键翻页。
- 章节与书签侧栏：右侧栏用标签页分「章节」「书签」「历史」三页；章节页把章节（上，三分之二）与本书书签（下，三分之一）上下排布，数量分别以小号字显示在标签右侧与「本书书签」小节标题上；打开后后台提取章节，保存后按最新正文重新提取并刷新；书签按行号记录，两行条目，摘要截到 15 字。
- 书签页：按书分组列出全库书签，组名为「书名（n）」，组内是「第 n 行 · 摘要」；点击打开对应书籍并跳到该行（已打开则直接跳转），行号漂移与增删书签后自动刷新。
- 会话与草稿：重启恢复标签顺序、未保存草稿、阅读进度与最近阅读时间（后两者防抖写库）。恢复时先按会话一次性建出全部标签（文件标签只带标题、置为载入态），窗口一次成型不再逐个弹出；正文只读当前标签，其余标签等切过去时再读（`_restore_pending` 记录待载入标签，`currentChanged` 触发），省掉后台标签占用的内存；`persist_session` 对尚未载入的标签原样写回会话记录，避免把磁盘上的书当成空草稿覆盖。标签在恢复途中被关闭不会卡住流程（分片载入的取消回调负责收尾）。
- 数据库随书库目录：`novelmanager.db` 放在书架根目录，打开书库时自动读取或创建；无书库或目录不可写时回落到应用数据目录并在状态栏提示，目录已不存在则清除设置并提示重新选择。更换书库会先建好新库（失败则原库与标签不变）、停掉旧库扫描、把当前标签会话存入旧库并静默关闭，再切到新库恢复它自己的会话。
- 管理：左栏书架（资源管理器式文件树，目录按需展开、只显示目录名与 TXT 文件名，不展示数据库元数据；换目录后立即出树、后台扫描入库）、追更（标签精确匹配「追更」）、标签（标签、数量、评分三列，点击星星给标签评分，列表按评分高低、再按数量排序，选中后按标签列书）、评分（点星星筛出该分数的书，慢速再点同分取消，排序为评分优先、最近阅读次之，未筛选列前 100 本），右栏「书签」之后另有「历史」（按最近阅读倒序），共用同一打开流程。
- 快速检索：`Cmd/Ctrl+P` 唤出浮层，唤出时只读一次数据库快照，输入防抖后在内存过滤书名／作者／标签。
- 元数据编辑：标签页下方编辑名称／作者／标签／评分；前三项先写回正文前 10 行再同步数据库，评分写数据库并同步文件的星级元数据；书目行、标签页、评分页与元数据栏的星星都支持「再点同一分数清零」。
- Finder 注释：关闭标签或退出应用时，把 `主题：` 后的原文同步到文件的 Finder「注释」；没有主题则略过。
- 评分同步：扫描与打开文本时读取 `kMDItemStarRating` 覆盖库内评分（无属性记 0），书架或元数据栏改评分时同时写回该属性。
- 主题与外观：浅色／深色／跟随系统，颜色与尺寸只由 `views/theme.py` 的 token 生成 QPalette 与全局 QSS，自绘控件用 `colors_for_palette()`；跟随系统时监听 `colorSchemeChanged`。
- 应用图标：暖米白圆角底 + 棕色摊开书本与文字行／插入光标，取主题的 `window`、`accent`、`border` 色；源码运行由 `app.py` 设 `QIcon`，打包时写入 `.app` 的 `app.icns`。
- 同一文件只开一个标签：所有打开入口统一走 `EditorController.open_path`，用 `book_identity.same_file()` 归一化判断，命中已有标签则切换并保留阅读位置。

### 已知坑与既定解法

- macOS 下 `QTabBar.setDocumentMode(True)` 会让标签栏底座按系统外观原生绘制，切回浅色主题仍残留深色条：已关闭 documentMode，背景交给 QSS；原生关闭按钮同样不跟主题且会画到标签外，改为 `EditorTabBar` 自绘按钮，位置用 `ReadingStyle` 的 `SH_TabBar_CloseButtonPosition` 固定到右侧。
- QSS 的 `border-radius: 8px 8px 0 0` 四值简写在 Qt 里四个角都会生效，选中标签的底角被圆成内收弧，看起来像悬浮卡片：底角必须用 `border-bottom-left-radius: 0`／`border-bottom-right-radius: 0` 单独置零，再由 `FlaredTabBar._paint_current_flare` 补画向两侧展开的四分之一圆；编辑器（`#editorTabs`）与左右侧栏（`#sideTabs`）的标签栏都继承 `FlaredTabBar`，绘制代码只此一份。
- 标签现在左右不留外边距（`QTabBar#editorTabs::tab`、`QTabBar#sideTabs::tab`），否则外展圆弧与标签主体之间会露出 2px 标签栏底色，看起来像两条独立的内弧；首尾标签用 `:first`／`:last` 各留 `METRICS.tab_flare` 外边距给圆弧落点，否则首尾标签的外侧圆弧会被标签栏边界裁掉，`_paint_current_flare` 里按「首标签左缩、尾标签右缩 `tab_flare`」取标签主体的实际左右边。
- 当前标签的向外展开圆弧画在标签矩形之外，而 QTabBar 切换当前页或悬停时只重绘相关标签的矩形，旧弧线会残留：`FlaredTabBar` 在 `currentChanged` 时整体 `update()` 一次，`EditorTabBar._update_close_buttons` 在按钮可见性变化后也整体 `update()`，圆弧随之重画。
- macOS 原生样式会给 `QTabBar` 画一条带竖向收边的「底座」（`PE_FrameTabBarBase`）：首尾标签留出 `tab_flare` 外边距后，这两段收边露在标签栏两端，看起来像两条竖线阴影。`FlaredTabBar` 构造时 `setDrawBase(False)` 关掉底座，底边线只由 QSS 负责（`#editorTabs` 的 `border-bottom`），侧栏本来就不需要底边线。
- `QKeySequence("Ctrl+PageDown")` 解析为空串，必须写 `"Ctrl+PgDown"`／`"Ctrl+PgUp"`；macOS 上 Qt 把 Ctrl 映射为 Command、Alt 映射为 Option，所以 `Cmd+Option+←/→` 在代码里写作 `Ctrl+Alt+...`，PgUp/PgDn 保留为附加快捷键。
- 给全文套行距（`mergeBlockFormat`）会被计入文档修改：载入、分片载入与整体替换后都显式复位 `setModified(False)` 并按需清空撤销栈，否则刚打开的书会被标成未保存。分片追加同样会短暂置位 modified，表现为标签上闪一下黑点，因此 `append_stream_chunk` 每次追加后立即复位，`_apply_tab_text` 在载入期间也不画黑点。
- 打开同一文件去重不能比字符串路径：`same_file()` 优先用 `os.path.samefile` 按 inode 比较，可合并符号链接、`../` 相对路径与大小写差异，文件缺失时退回 `realpath`；后台载入中的路径（`_pending_paths`）同样去重，否则双击的第二次请求会在载入完成前再建一个标签。
- 分栏宽度不能只在 `MainWindow.__init__` 里 `resizeDocks`：窗口首次显示时 QMainWindow 会按内容 sizeHint 重新分配，可能把一侧压到最小宽度；需在 `showEvent` 后用 `QTimer.singleShot(0, ...)` 再校正一次，两侧才稳定同为 `METRICS.library_width`。
- `resizeDocks` 的宽度只是请求，中间列的**最小宽度**过大时会被强制压缩：元数据栏里的书名／作者／标签用 QLabel 直接显示全文，长文本会把中栏最小宽度撑到八九百像素，表现为「打开书本后两侧栏突然变窄、右栏尤其窄」。因此 `_ClickableLabel` 横向用 `QSizePolicy.Ignored`、按可用宽度画省略号（最小宽 `METRICS.metadata_value_min_width`），完整值放 tooltip。
- 快速打开浮层不能用 `Qt.Popup`：macOS 上 popup 窗口无法成为 key window，键盘事件仍发给编辑器、输入法也不附着到输入框，表现为有标签时点不进输入框且打不出中文，关掉所有标签后才正常；改用 `Qt.Dialog | FramelessWindowHint`，用 `WindowDeactivate` 收起以替代 Popup 的点击外部关闭，并在 `show()` 之后用 `QTimer.singleShot(0, ...)` 再设一次焦点，避免被主窗口的焦点恢复覆盖。
- 真实窗口截图验证用 `QScreen.grabWindow(window.winId()).toImage()`；对未显示的控件直接 `grab()` 会把透明区画成黑色。
- 数据库新增列在 `database.initialize()` 的 `_COLUMN_MIGRATIONS` 里增量补齐（如 `books.last_read_at`），建表语句只对新库生效。
- `QTreeView::item` 的 QSS 内边距（`6px 10px`）会把 `setItemWidget` 的可用宽度左右各缩 10px，而固定尺寸的控件不会被压缩、只会在单元格右侧溢出被裁；因此标签页评分列宽必须按「星星格子总宽 + 左右内边距」预留（列表里星星用 16px 格子、元数据栏仍用 20px）。
- `QTabBar` 不会因 tabButton（如标签后的小号数量 `QLabel`）的文字或可见性变化重算标签宽度：`label.setText()`、`setTabText()` 换成别的文字、零宽空格、`updateGeometry()` 都无效，表现为数量变了但标签宽度不动、要么留白要么被裁。可行做法是每次同步都新建一个 `QLabel` 再 `setTabButton()`（QTabBar 会回收旧按钮并重新计算宽度），或对标签栏 `unpolish`／`polish` 一次；`setTabVisible` 切换也能触发但会带来切页副作用。运行时再改 QSS 同样不会重算，样式必须在窗口创建前设好。
- 换库必须按「建新库 → 停扫描 → 存档旧会话 → 切活动库 → 恢复新会话」的顺序：旧目录的扫描线程仍在写库，不停掉就切活动库会把新书库的路径写进旧库；建新库放在最前面则失败时当前标签与旧库都不受影响。
- 换库后恢复会话前不能沿用关闭标签的默认清理：`_close_tabs()` 默认会 `session_store.delete_tab()` 删掉刚写入的会话行，`prepare_library_switch()` 必须传 `drop_session_rows=False`（同时 `ask=False` 跳过未保存确认），否则切回来就恢复不到标签。
- 换库与打开文件一样要求路径先 `resolve()`：`settings_store` 里存的是绝对路径，符号链接或 `..` 不归一化会让 `switch_root()` 的同库判断失效，重复触发换库。
- 换库在 `EditorController.is_busy()`（恢复会话或分片载入中）时直接拒绝并提示，避免中途切库丢掉尚未落库的标签。
- PyInstaller 6 的 macOS `.app` 把数据文件放在 `Contents/Resources/assets`，而 `sys._MEIPASS` 指向 `Contents/Frameworks`，两者不是同一处；`paths.assets_dir()` 先探 `_MEIPASS/assets`，再探 `.app/Contents/Resources/assets`，换打包模式或目录布局都不会丢词表。
- PyInstaller 默认把二进制缓存写到 `~/Library/Application Support/pyinstaller`，受限环境下无写权限会直接失败；`build.sh` 用 `PYINSTALLER_CONFIG_DIR` 指到系统临时目录。
- PyInstaller 的 PySide6 hook 会连带收集整个 Qt（QtPdf、QtQuick、QtQml、VirtualKeyboard）和全部语言翻译，单靠 `--exclude-module` 去不掉框架与数据文件；必须在 spec 里过滤 `a.binaries`／`a.datas`（按 `PySide6/Qt/lib`、`PySide6/Qt/translations`、`PySide6/Qt/plugins` 三项白名单），否则包体多出约 40 MB。
- 裁剪 Qt 框架时 `QtDBus` 不能删：macOS 上的 `QtGui` 直接链接它，删掉会在启动时找不到动态库。
- 纯本地应用排除 `ssl`／`_ssl`／`_hashlib` 可去掉 OpenSSL（约 6 MB）；`gzip` 与 SQLite 都不依赖它。
- 测试不要用 `HOME=...` 隔离 `QSettings`：macOS 下它走 CFPreferences，仍写真实域 `~/Library/Preferences/com.novelmanager.NovelManager.plist`，`fileName()` 只返回计算出的路径、不代表真实写入位置；验证设置相关逻辑前先备份该 plist，结束后恢复，否则会把用户的书库路径覆盖成临时目录。
- macOS 上 `QSettings()` 的域由 `organizationDomain`（为空时用 `organizationName`）与 `applicationName` 拼成，与本应用无关的 bundle 标识不影响读写位置；`com.novelmanager.app.plist` 里只有 AppKit 写的内容（如 `NSOSPLastRootDirectory`），应用自己的键在 `com.novelmanager.NovelManager.plist`。
- macOS 的 CPython 没有 `os.getxattr`／`os.setxattr`，读写 Finder／Path Finder 元数据只能走 `xattr` 命令：值用 `-x` 十六进制传入／读出，`kMDItemStarRating` 是二进制 plist 的实数，`kMDItemFinderComment` 是二进制 plist 字符串。

### 未完成／留待后续

- 已能用 `./scripts/build.sh` 打本机运行的 `NovelManager.app`；未做 Developer ID 签名与公证，也未产出 Universal 二进制（架构取决于本机 Python）。
- 仓库没有 `tests/` 目录与自动化测试／CI，改动验证靠临时离屏（`QT_QPA_PLATFORM=offscreen`）冒烟脚本。

本文件是实现约定的权威来源，新会话先读这里再动代码。
