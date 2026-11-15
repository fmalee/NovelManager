# AGENTS.md

本文件是项目实现约定的权威来源：新会话先读这里再动代码。只记录做对事所需的事实，不写背景故事。

## 项目定位

本地 TXT 小说管理与阅读应用（NovelManager），Python + PySide6。核心是编辑器——编辑器界面即阅读界面，不做 Web 渲染，视觉与交互参考 VSCode、Chrome 标签。

## 权限与数据边界（硬性）

- 只读写**项目目录**与**系统临时目录**。需要阅读、扫描、修改其他目录（用户真实书库、`~/Library`、`/Applications` 等）时，先说明用途并取得用户授权，不得擅自操作。
- 调试、验证一律在临时目录构造书库与数据；不打开、不扫描、不改写已打包的 `/Applications/NovelManager.app` 及其数据与文本目录，避免污染用户的真实数据与设置。
- 不做 `HOME=...` 之类的全局环境隔离（对 macOS `QSettings` 无效且有副作用），改用临时替换 `settings_store._settings`、`paths.data_dir` 与 `settings_store.set_library_root()`（见「验证方式」）。

## 技术栈

- Python + PySide6（`QPlainTextEdit`）+ SQLite3 + charset-normalizer；打包用 PyInstaller，依赖锁定在 `requirements.txt`／`requirements-dev.txt`。
- 已定：不迁移 Web 壳；不引入第三方 UI 框架，视觉全部由 `views/theme.py` 的设计令牌生成 QPalette 与全局 QSS。
- 新增依赖需流行可靠，说明理由并锁定版本。

## 架构与目录

MVC 分层：`views → models`；`controllers → views/services/models`；`services → models/utils`；`models`／`utils` 不反向依赖。视图不碰数据库与文件、不 import `services`；`services` 不依赖 `QtWidgets`；跨层用 models 对象，不用裸 dict／tuple。文件、模块 `snake_case`，一个文件一个主类。

```
main.py                    # 创建 QApplication
requirements*.txt  NovelManager.spec  scripts/{run,build}.sh
assets/icons(app.svg→png/icns)  assets/fonts  assets/dicts(OpenCC 四表+keep/ambiguous)
novelmanager/
├── app.py                 # 启动装配：翻译、设置、库、会话恢复、窗口
├── constants.py           # 全局常量（编码、缩进等）
├── models/                # 纯数据与 item model：book document search_rule chapter(+_model)
│                          #   bookmark(+_group) session shelf_model
├── services/              # 业务与 IO，可无界面单测
│   ├── database  book_repository  book_identity  bookmark_repository  session_store   # 库与记录
│   ├── library_scanner  library_search  chapter_parser  metadata_parser  metadata_writer
│   ├── text_codec  text_convert  chinese_convert  tidy  tidy_rules  search              # 文本处理
│   ├── finder_metadata    # Finder 注释与星级 xattr
│   └── settings_store     # QSettings
├── controllers/           # main / editor / library / palette
├── views/
│   ├── main_window.py  theme.py
│   ├── editor/            # editor_widget  editor_area  find_replace_bar  metadata_bar
│   ├── sidebar/           # chapter_panel  bookmark_panel  library_bookmark_panel
│   ├── library/           # shelf_panel  book_item_delegate  book_list_panel  tag_panel  rating_panel
│   ├── palette/           # command_palette
│   ├── dialogs/           # close_confirm
│   └── widgets/           # flared_tab_bar  section_title  star_rating（先复用，别新造）
└── utils/                 # paths.py（资源/当前书库/数据库路径）  text.py
```

- 新功能落点：业务与 IO → `services`，界面 → `views` 对应子目录，编排 → `controllers`，数据结构 → `models`，常量 → `constants.py`。
- 启动流程：`main.py` → `app.py` 装翻译、读设置、按书库根目录定位数据库并建表／迁移、恢复会话、装配窗口与控制器。

## 数据库、资源与书库

- `novelmanager.db` 放在**当前书库根目录**，与 TXT 并列、随目录搬迁；打开书库时读取，不存在则创建。无书库或目录不可写时回落到 `QStandardPaths.AppDataLocation/novelmanager.db` 并提示「已改用临时数据库」。
- `library/root` 指向的目录已不存在时，启动清掉该设置并提示重新选择（`utils/paths.usable_library()` + `app._open_database()`）。
- 当前书库由 `utils/paths.py` 的模块级 `_active_library` 记录，服务每次操作现取 `database_path()` 新建连接。
- 设置经 `settings_store`（`QSettings`）持久化；会话、阅读进度、书签、评分存当前书库数据库。旧全局库不迁移，可手动复制到书库目录。
- 静态资源统一经 `utils/paths.assets_dir()`：打包后先探 `sys._MEIPASS/assets`，再探 `.app/Contents/Resources/assets`。

## 文本与编码

- 工作编码 `UTF-16LE`：打开时探测原编码（BOM、无 BOM UTF-16、GBK 误判复核）后转换，换行归一 `\n`，保存走临时文件替换。
- 回车补两个全角空格（`U+3000`）；`Shift+回车` 只换行不缩进。
- 一键整理顺序固定：统一 `UTF-16LE` → 制表符／半角空格转全角空格 → 删段末不可见字符 → 繁转简 → 按规则列表执行 `SearchRule.tidy_enabled=True` 的正则替换。规则集中在 `tidy_rules.py`。
- 简繁转换（`chinese_convert.py`）：OpenCC 四表 + `keep.txt` 保护词 + `ambiguous.txt` 多义字；策略为保护词 → 词组最长匹配 → 单字首选项 → 多义字保留并计数 → 未收录原样。只做标准繁体，不做「著／着」类台湾变体。选区优先，可撤销；UI 线程执行。

## 数据约定

- 元数据：名称取正文前两行书名号内，否则文件名；作者取前十行 `作者：`，否则「佚名」；标签取前十行 `主题：`，否则目录名（展示空格分隔、写回逗号）；评分 5 分制。
- 写回：名称／作者／标签先写正文前 10 行（缺失按「书名→作者→标签」补行），再同步库；一次最小区间替换、保留撤销栈与光标、触发未保存标记。评分只写库与文件星级。
- 评分与文件 `com.apple.metadata:kMDItemStarRating` 双向同步；标签评分存 `tag_ratings(tag, rating)`，只影响标签列表排序 `(-rating, -count, tag)`。
- 最近阅读 `books.last_read_at`（本地时间、秒级）：打开即写，位置变化 60 秒防抖。
- 关闭标签／退出时把 `主题：` 后的原文写入 Finder 注释（`kMDItemFinderComment`）；无主题则跳过。
- 数据库只用于展示与检索；打开文本后以文本为准回写。换库顺序：建新库 → 停旧库扫描 → 存档旧库会话 → 切活动库 → 恢复新库会话。

## 功能现状

已完整实现，改动时先确认不要破坏：

- 编辑器：多标签、大文件分片异步载入、`Cmd/Ctrl+N` 新建（不弹保存框，关掉最后一个标签留空窗口）、未保存黑点、关闭前确认、拖动排序；标签右键菜单（保存／关闭类复用文件菜单；重命名同步磁盘与数据库身份；删除移废纸篓；Finder 显示）。关闭按钮常驻开关在「视图」。
- 正文操作：缩进、锁定阅读（空格翻页）、右键「添加书签」与「转换」组（全角转半角、简转繁、繁转简，选区优先、可撤销）、「编辑 → 简繁转换」。
- 搜索替换：正则上／下一个、全部替换、内置小说正则；查找栏显示「当前序号 / 总数」，无匹配置灰。
- 侧栏：右栏「章节／书签／历史」；章节占上 2/3、书签下 1/3，打开后后台提取、保存后按新正文重提；书签按行号、两行条目、摘要 15 字（光标在空行则顺延到下一有字行，其后无正文不添加）；书签页按书分组列全库、点击跳转；历史按最近阅读倒序。
- 管理：左栏「书架／追更／标签／评分」，五处共用同一打开流程。书架是资源管理器式惰性树，只列目录与 TXT；追更＝标签精确匹配「追更」；标签三列（名称／数量／标签评分）点击星星改分、点标签列书；评分页五星筛选、慢速再点同分取消、未筛选列前 100 本（按评分、再按最近阅读）。换根目录即换书库。
- 快速检索（`Cmd/Ctrl+P`）：唤出时读一次数据库快照，120ms 防抖后内存过滤书名／作者／标签；空输入按最近阅读；回车打开、Esc 关闭。
- 元数据栏：标签页下方编辑名称／作者／标签／评分，点击即改、回车上屏、失焦取消；四类星星共用「再点同分清零」手势（`RatingClickTracker`）。
- 会话恢复：重启恢复标签顺序、草稿、阅读进度、最近阅读；恢复时一次建出全部标签，只载入当前标签正文（`_restore_pending` + `currentChanged`），`persist_session` 不覆盖未载入标签。
- 同一文件只开一个标签：统一走 `EditorController.open_path` + `book_identity.same_file()`（inode 优先）。
- 外观：浅色／深色／跟随系统（「视图 → 外观」），跟随系统监听 `colorSchemeChanged`；界面文案一律中文（`app.py` 装 `qtbase_zh_CN`）。状态栏是唯一状态出口：文件名／编码／字数、常驻「行 x / y」、字数与最近阅读。

## 界面约定

- 颜色、间距、圆角、字号只在 `theme.py` 的 `LIGHT_COLORS`／`DARK_COLORS`／`METRICS`／`READING_*` 定义，视图不写死数值；自绘控件用 `colors_for_palette()`。
- 风格：暖米白／蓝灰底，圆角 6～10px，靠留白与描边分层。控件高 30px；列表行 30px、书籍条目 56px（两行）、书签条目 40px；面板内边距 12px；图标点击区 ≥ 24px。
- 标签栏 token 34px（原生渲染 33px），左栏／右栏／编辑器三处底边对齐；通用标签补 1px 透明边框、`tab_min_height = tab_height - 14`；标签左右不留外边距，首尾各留 `METRICS.tab_flare`(8px) 圆弧落点；当前标签底边向外展开（`FlaredTabBar._paint_current_flare`）。三处共用 `FlaredTabBar`，侧栏 `fill_role="panel"`、选中底色 `$panel`；侧栏内边距取更窄的 `side_tab_padding_x`。
- 左右两栏同宽（`METRICS.library_width`），拖动宽度在关闭时写入设置（夹 160～640）。右栏标签右侧的数量用 `role="tabCount"` 小号字，只写数字、为 0 时移除。
- 书籍列表用自绘委托，不逐行嵌控件。面板小标题／次要文字走 `section_title.py`。
- 正文排版：字号 15pt、行距 150%、页边距 20px，由 `READING_*` 定义。

## 开发环境与验证

- 一律用项目 `.venv`；启动用 `./scripts/run.sh`（自动设 `PYTHONPYCACHEPREFIX` 到临时目录，仓库内不留 `__pycache__`）。其他导入项目模块的命令也带同一前缀。
- 打包：`./scripts/build.sh` → `dist/NovelManager.app`（只保证本机运行，未签名公证；先装 `requirements-dev.txt`）。
- **验证方式**（仓库无 tests 与 CI，靠临时脚本）：
  - 离屏冒烟：`QT_QPA_PLATFORM=offscreen .venv/bin/python /tmp/xxx.py`；脚本里替换 `settings_store._settings` 为临时 ini、`paths.data_dir` 为临时目录，`settings_store.set_library_root(tmpdir)` 后 `app_module._open_database()`，构造一本小 TXT 打开，最后 `window.grab().toImage()`。
  - 涉及原生样式或自绘：离屏平台是 Fusion 样式，看不到 macOS 原生绘制差异。改用真实样式：`window.setAttribute(Qt.WA_DontShowOnScreen, True)` → `show()` → `grab()`。
  - 对从未显示的控件直接 `grab()` 会把透明区画成黑色；真实窗口截图用 `QScreen.grabWindow(winId())`。核对像素用 `QImage.copy(...).scaled(...)` 放大。
  - 测试数据在脚本内构造（元数据用构造值，大文件用 `"内容" * n`），不打印正文、不进入对话上下文。
- 图标改 `assets/icons/app.svg` 后必须重新生成 `app.png` 与 `app.icns`（`QSvgRenderer` → 1024 PNG → iconset → `iconutil`），否则沿用旧图标。
- `build/`、`dist/` 已忽略；`NovelManager.spec` 入库。

## 协作与提交

- 先读相关文件再改；只做被要求的改动，不顺带重构、格式化无关文件；不确定先问。
- 新增依赖、改构建配置、调整目录结构等全局变更先说明理由并确认。
- 开发在 `dev` 分支，`master` 为默认分支；不直接向远端推送。
- 用户确认后自动提交：一次提交一件事，中文信息概括「为什么」；提交前查无关改动、调试代码、敏感信息；不提交生成物与本地环境文件。

## 已知坑与既定解法

标签栏：

- macOS 下 `QTabBar.setDocumentMode(True)` 让底座走系统原生绘制、不跟主题：已关闭，背景交 QSS。原生关闭按钮同样不跟主题且画到标签外：`EditorTabBar` 自绘 `_TabCloseButton`，位置靠 `SH_TabBar_CloseButtonPosition` 固定右侧。
- QSS `border-radius: 8px 8px 0 0` 四值简写在 Qt 里**四个角都生效**，选中标签底角会被圆成内收弧：底角必须用 `border-bottom-*-radius: 0` 单独置零，外展圆弧由 `_paint_current_flare` 补画。
- 标签左右不留外边距（`#editorTabs::tab`、`#sideTabs::tab`），否则圆弧与标签主体之间露出 2px 底色；首尾标签留 8px 给圆弧落点，`_paint_current_flare` 按「首标签左缩、尾标签右缩」取主体实际边。
- 圆弧画在标签矩形外，QTabBar 只重绘相关标签会残留旧弧线：`currentChanged` 与 `_update_close_buttons` 后整体 `update()`。
- macOS 原生样式给 `QTabBar` 画带竖向收边的底座（`PE_FrameTabBarBase`），首尾留出圆弧落点后这两段收边会露成两条竖线：`FlaredTabBar` 构造时 `setDrawBase(False)`，底边线只由 QSS 负责。
- `QTabBar` 不会因 tabButton（如数量 `QLabel`）文字或可见性变化重算标签宽度：每次同步新建 `QLabel` 再 `setTabButton()`，或 `unpolish`／`polish` 一次；运行时改 QSS 也不重算，样式必须在窗口创建前设好。

编辑器与布局：

- 快捷键盘：`QKeySequence("Ctrl+PageDown")` 解析为空串，必须写 `"Ctrl+PgDown"`／`"Ctrl+PgUp"`；macOS 上 `Ctrl`＝Command、`Alt`＝Option（`Cmd+Option+←/→` 写作 `Ctrl+Alt+...`）。
- 给全文套行距（`mergeBlockFormat`）算文档修改：载入、分片载入、整体替换后显式 `setModified(False)` 并按需清空撤销栈；`append_stream_chunk` 每次追加后立即复位，否则标签闪黑点。
- 打开文件去重不能比字符串路径：`same_file()` 优先 `os.path.samefile`（inode），缺失时退回 `realpath`；后台载入中的 `_pending_paths` 也去重，否则双击会建两个标签。
- `resizeDocks` 只在 `__init__` 调不够：首次显示会被 sizeHint 覆盖，需 `showEvent` 后 `QTimer.singleShot(0, ...)` 再校正。中栏最小宽度过大也会挤压两侧：元数据栏 `_ClickableLabel` 用 `QSizePolicy.Ignored` 画省略号（最小宽 `metadata_value_min_width`），完整值放 tooltip。
- 快速打开浮层不能用 `Qt.Popup`（macOS 无法成为 key window，输入法不附着）：用 `Qt.Dialog | FramelessWindowHint`，`WindowDeactivate` 收起，`show()` 后 `QTimer.singleShot(0, ...)` 重置焦点。
- `QTreeView::item` 的 QSS 内边距会把 `setItemWidget` 可用宽度左右各缩 10px，固定尺寸控件只会在右侧溢出被裁：标签页评分列宽按「星星总宽 + 左右内边距」预留（列表 16px 格子、元数据栏 20px）。

数据与换库：

- 数据库新增列在 `database.initialize()` 的 `_COLUMN_MIGRATIONS` 增量补齐，建表语句只对新库生效。
- 换库顺序必须「建新库 → 停扫描 → 存档旧会话 → 切活动库 → 恢复新会话」；`prepare_library_switch()` 要传 `drop_session_rows=False`、`ask=False`，否则刚存的会话被删、切回恢复不到标签。
- 换库与打开文件路径都要先 `resolve()`，否则同库判断失效、重复换库；`EditorController.is_busy()`（恢复或分片载入中）时直接拒绝换库。
- 旧设置域：`QSettings()` 的域由 `organizationDomain`（空则 `organizationName`）+ `applicationName` 拼成，应用键在 `com.novelmanager.NovelManager.plist`；`HOME=...` 不影响它，测试前备份该 plist、结束后恢复。
- macOS CPython 没有 `os.getxattr`／`os.setxattr`：读写 Finder 元数据走 `xattr` 命令，`-x` 传十六进制；`kMDItemStarRating` 是二进制 plist 实数，`kMDItemFinderComment` 是二进制 plist 字符串。

打包：

- PyInstaller 6 的 `.app` 数据在 `Contents/Resources/assets`，`_MEIPASS` 指向 `Contents/Frameworks`：`assets_dir()` 两处都探。
- PyInstaller 默认缓存写 `~/Library/Application Support/pyinstaller`，受限环境失败：`build.sh` 用 `PYINSTALLER_CONFIG_DIR` 指临时目录。
- PySide6 hook 会收集整个 Qt 与全部翻译，`--exclude-module` 去不掉：必须在 spec 里按白名单过滤 `a.binaries`／`a.datas`，否则多约 40 MB。`QtDBus` 不能删（`QtGui` 直接链接）；排除 `ssl`／`_ssl`／`_hashlib` 可省约 6 MB。

## 未完成／留待后续

- 打包只保证本机运行：未做 Developer ID 签名与公证，未产出 Universal 二进制。
- 无 `tests/`、自动化测试与 CI，验证靠临时离屏脚本。
