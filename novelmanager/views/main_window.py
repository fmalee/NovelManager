"""主窗口：承载编辑器区域与文件菜单。"""

from PySide6.QtCore import Signal
from PySide6.QtGui import QAction, QKeySequence
from PySide6.QtWidgets import QMainWindow

from novelmanager.constants import APP_DISPLAY_NAME
from novelmanager.views.editor.editor_area import EditorArea


class MainWindow(QMainWindow):
    open_requested = Signal()
    save_requested = Signal()

    def __init__(self) -> None:
        super().__init__()
        self.setWindowTitle(APP_DISPLAY_NAME)
        self.resize(1100, 760)

        self.editor_area = EditorArea(self)
        self.setCentralWidget(self.editor_area)
        self._build_menu()

    def _build_menu(self) -> None:
        file_menu = self.menuBar().addMenu("文件")

        self.open_action = QAction("打开…", self)
        self.open_action.setShortcut(QKeySequence.StandardKey.Open)
        self.open_action.triggered.connect(lambda: self.open_requested.emit())
        file_menu.addAction(self.open_action)

        self.save_action = QAction("保存", self)
        self.save_action.setShortcut(QKeySequence.StandardKey.Save)
        self.save_action.triggered.connect(lambda: self.save_requested.emit())
        file_menu.addAction(self.save_action)
