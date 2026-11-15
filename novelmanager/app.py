"""应用启动流程：初始化数据目录与数据库，装配主窗口。"""

import sqlite3
import sys

from PySide6.QtCore import QLibraryInfo, QTranslator
from PySide6.QtGui import QIcon
from PySide6.QtWidgets import QApplication

from novelmanager.constants import APP_DISPLAY_NAME, APP_NAME, ORG_NAME
from novelmanager.controllers.main_controller import MainController
from novelmanager.services import settings_store
from novelmanager.services.database import initialize
from novelmanager.utils import paths
from novelmanager.views import theme


def _install_chinese_translations(app: QApplication) -> None:
    """加载 Qt 自带中文翻译：编辑器右键菜单等标准控件随系统英文，需显式换成中文。"""
    path = QLibraryInfo.path(QLibraryInfo.LibraryPath.TranslationsPath)
    translator = QTranslator(app)
    if translator.load("qtbase_zh_CN", path):
        app.installTranslator(translator)


def _open_database() -> str | None:
    """按书库根目录打开数据库；目录失效时清掉设置，目录不可写时回落到应用数据目录。"""
    paths.set_active_library(None)
    stored = settings_store.library_root()
    root = paths.usable_library(stored)
    notice = None
    if stored is not None and root is None:
        # 书库被移动或删除后设置会一直留着，每次启动都静默用临时库；清掉并明确提示。
        settings_store.set_library_root(None)
        notice = f"上次的书库目录已不存在：{stored}，已清除该设置，请重新选择书架目录"
    if root is not None:
        paths.set_active_library(root)
    try:
        initialize(paths.database_path())
    except (OSError, sqlite3.Error) as exc:
        paths.set_active_library(None)
        initialize(paths.database_path())
        return f"无法在书架目录创建数据库，已改用临时数据库：{exc}"
    return notice


def run(argv: list[str] | None = None) -> int:
    app = QApplication(argv if argv is not None else sys.argv)
    # 应用名与组织名决定 QStandardPaths 解析出的数据目录，需在取路径前设置。
    app.setApplicationName(APP_NAME)
    app.setOrganizationName(ORG_NAME)
    app.setApplicationDisplayName(APP_DISPLAY_NAME)
    # 窗口与 Dock 图标；打包后 macOS 优先用 .app 里的 icns，这里保证源码运行也有图标。
    app.setWindowIcon(QIcon(str(paths.assets_dir() / "icons" / "app.png")))
    # 翻译要在任何窗口创建前装好，标准菜单与对话框按钮才会是中文。
    _install_chinese_translations(app)
    # 样式要在窗口创建前替换，标签栏的关闭按钮才会一次生成在右侧。
    theme.install_style(app)

    notice = _open_database()

    controller = MainController(notice)
    controller.show()
    return app.exec()
