"""主流程编排：创建主窗口与编辑器控制器，并打开初始编辑标签页。"""

from novelmanager.controllers.editor_controller import EditorController
from novelmanager.controllers.library_controller import LibraryController
from novelmanager.controllers.palette_controller import PaletteController
from novelmanager.services.tidy_rules import SEARCH_RULES
from novelmanager.views.main_window import MainWindow


class MainController:
    def __init__(self) -> None:
        self.window = MainWindow(SEARCH_RULES)
        self.editor_controller = EditorController(self.window)
        self.library_controller = LibraryController(
            self.window, self.editor_controller.open_path
        )
        self.editor_controller.library_changed.connect(
            self.library_controller.refresh_lists
        )
        self.palette_controller = PaletteController(
            self.window, self.editor_controller.open_path
        )
        if not self.editor_controller.restore_session():
            self.editor_controller.new_tab()

    def show(self) -> None:
        self.window.show()
