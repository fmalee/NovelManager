"""应用启动流程：初始化数据目录与数据库，装配主窗口。"""

import sys

from PySide6.QtWidgets import QApplication

from novelmanager.constants import APP_DISPLAY_NAME, APP_NAME, ORG_NAME
from novelmanager.controllers.main_controller import MainController
from novelmanager.services.database import initialize
from novelmanager.utils.paths import database_path
from novelmanager.views import theme


def run(argv: list[str] | None = None) -> int:
    app = QApplication(argv if argv is not None else sys.argv)
    # 应用名与组织名决定 QStandardPaths 解析出的数据目录，需在取路径前设置。
    app.setApplicationName(APP_NAME)
    app.setOrganizationName(ORG_NAME)
    app.setApplicationDisplayName(APP_DISPLAY_NAME)
    # 样式要在窗口创建前替换，标签栏的关闭按钮才会一次生成在右侧。
    theme.install_style(app)

    initialize(database_path())

    controller = MainController()
    controller.show()
    return app.exec()
