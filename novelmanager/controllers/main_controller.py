"""主流程编排：创建主窗口与编辑器控制器，并打开初始编辑标签页。"""

from novelmanager.controllers.editor_controller import EditorController
from novelmanager.views.main_window import MainWindow


class MainController:
    def __init__(self) -> None:
        self.window = MainWindow()
        self.editor_controller = EditorController(self.window)
        self.editor_controller.new_tab()

    def show(self) -> None:
        self.window.show()
