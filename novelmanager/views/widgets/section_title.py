"""界面小件：统一的小标题与次要文字样式，减少侧栏视觉噪声。"""

from PySide6.QtWidgets import QLabel


def _repolish(label: QLabel) -> None:
    """属性变化后重新 polish，让全局 QSS 的选择器立即生效。"""
    style = label.style()
    style.unpolish(label)
    style.polish(label)


def make_secondary(label: QLabel) -> None:
    """标记为次要文字；具体颜色与字号由全局主题样式统一给出。"""
    label.setProperty("role", "secondary")
    _repolish(label)


class SectionTitle(QLabel):
    """面板标题：字号略小、加粗、次要色，避免和内容抢注意力。"""

    def __init__(self, text: str, parent=None) -> None:
        super().__init__(text, parent)
        self.setProperty("role", "sectionTitle")
        _repolish(self)
