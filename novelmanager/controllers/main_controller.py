"""主流程编排：创建主窗口并打开初始编辑标签页。"""

from novelmanager.views.main_window import MainWindow


class MainController:
    def __init__(self) -> None:
        self.window = MainWindow()
        self.window.editor_area.new_tab()

    def show(self) -> None:
        self.window.show()
