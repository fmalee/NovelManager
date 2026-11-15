"""主流程编排：创建主窗口与编辑器控制器，并打开初始编辑标签页。"""

from PySide6.QtWidgets import QApplication

from novelmanager.constants import APPEARANCE_MODE_SYSTEM
from novelmanager.controllers.editor_controller import EditorController
from novelmanager.controllers.library_controller import LibraryController
from novelmanager.controllers.palette_controller import PaletteController
from novelmanager.services import settings_store
from novelmanager.services.tidy_rules import SEARCH_RULES
from novelmanager.views import theme
from novelmanager.views.main_window import MainWindow
from novelmanager.views.theme import METRICS


class MainController:
    def __init__(self, startup_notice: str | None = None) -> None:
        self.window = MainWindow(SEARCH_RULES)
        if startup_notice:
            self.window.statusBar().showMessage(startup_notice, 8000)
        self.editor_controller = EditorController(self.window)
        self.library_controller = LibraryController(
            self.window,
            self.editor_controller.open_path,
            self.editor_controller.prepare_library_switch,
            self._restore_library_session,
        )
        self.editor_controller.library_changed.connect(
            self.library_controller.refresh_lists
        )
        self.editor_controller.files_changed.connect(self.library_controller.refresh_tree)
        self.palette_controller = PaletteController(
            self.window, self.editor_controller.open_path
        )

        self._appearance_mode = settings_store.appearance_mode()
        self.window.set_appearance_mode(self._appearance_mode)
        self._apply_appearance()
        self.window.appearance_changed.connect(self._change_appearance)
        self.window.set_close_buttons_always_visible(
            settings_store.always_show_close_buttons()
        )
        self.window.close_buttons_always_changed.connect(
            settings_store.set_always_show_close_buttons
        )
        self.window.set_side_widths(
            *settings_store.side_widths(METRICS.library_width)
        )
        self.window.dock_widths_changed.connect(settings_store.set_side_widths)
        app = QApplication.instance()
        if isinstance(app, QApplication):
            app.styleHints().colorSchemeChanged.connect(
                self._system_appearance_changed
            )

        if not self.editor_controller.restore_session():
            self.editor_controller.new_tab()

    def show(self) -> None:
        self.window.show()

    def _restore_library_session(self) -> None:
        """换库后恢复新库自己的会话；新库为空时保持一页空白。"""
        if not self.editor_controller.restore_session():
            self.editor_controller.new_tab()

    def _apply_appearance(self) -> None:
        app = QApplication.instance()
        if isinstance(app, QApplication):
            theme.apply_appearance(app, self._appearance_mode)

    def _change_appearance(self, mode: str) -> None:
        """菜单切换外观：先持久化，再立即套用，无需重启。"""
        self._appearance_mode = mode
        settings_store.set_appearance_mode(mode)
        self.window.set_appearance_mode(mode)
        self._apply_appearance()

    def _system_appearance_changed(self, _scheme) -> None:
        # 仅在「跟随系统」时响应系统深浅色变化。
        if self._appearance_mode == APPEARANCE_MODE_SYSTEM:
            self._apply_appearance()
