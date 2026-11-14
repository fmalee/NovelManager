"""主窗口：先只承载编辑器区域，后续再补侧栏、书架与菜单。"""

from PySide6.QtWidgets import QMainWindow

from novelmanager.constants import APP_DISPLAY_NAME
from novelmanager.views.editor.editor_area import EditorArea


class MainWindow(QMainWindow):
    def __init__(self) -> None:
        super().__init__()
        self.setWindowTitle(APP_DISPLAY_NAME)
        self.resize(1100, 760)

        self.editor_area = EditorArea(self)
        self.setCentralWidget(self.editor_area)
