"""主窗口：承载编辑器区域、查找替换面板与菜单。"""

from PySide6.QtCore import Signal
from PySide6.QtGui import QAction, QKeySequence
from PySide6.QtWidgets import QMainWindow, QVBoxLayout, QWidget

from novelmanager.constants import APP_DISPLAY_NAME
from novelmanager.models.search_rule import SearchRule
from novelmanager.views.editor.editor_area import EditorArea
from novelmanager.views.editor.find_replace_bar import FindReplaceBar


class MainWindow(QMainWindow):
    open_requested = Signal()
    save_requested = Signal()
    find_requested = Signal()
    tidy_requested = Signal()

    def __init__(self, search_rules: tuple[SearchRule, ...] = ()) -> None:
        super().__init__()
        self.setWindowTitle(APP_DISPLAY_NAME)
        self.resize(1100, 760)

        self.editor_area = EditorArea(self)
        self.find_bar = FindReplaceBar(search_rules, self)
        self.find_bar.hide()

        central = QWidget(self)
        layout = QVBoxLayout(central)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)
        layout.addWidget(self.editor_area, 1)
        layout.addWidget(self.find_bar)
        self.setCentralWidget(central)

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

        edit_menu = self.menuBar().addMenu("编辑")

        self.find_action = QAction("查找替换…", self)
        self.find_action.setShortcut(QKeySequence.StandardKey.Find)
        self.find_action.triggered.connect(lambda: self.find_requested.emit())
        edit_menu.addAction(self.find_action)

        self.tidy_action = QAction("一键整理", self)
        self.tidy_action.triggered.connect(lambda: self.tidy_requested.emit())
        edit_menu.addAction(self.tidy_action)
