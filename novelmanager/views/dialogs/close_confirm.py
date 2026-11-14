"""关闭未保存标签时的确认对话框。"""

from PySide6.QtWidgets import QMessageBox, QWidget


def ask_close_unsaved(parent: QWidget, titles: list[str]) -> str:
    """返回 save／discard／cancel；批量关闭只弹一次，避免连续打断用户。"""
    box = QMessageBox(parent)
    box.setIcon(QMessageBox.Icon.Warning)
    box.setWindowTitle("关闭标签")
    if len(titles) == 1:
        box.setText(f"「{titles[0]}」有未保存的修改。")
        box.setInformativeText("关闭前要保存吗？")
        save_label = "保存"
    else:
        box.setText(f"{len(titles)} 个标签有未保存的修改。")
        box.setInformativeText(
            "关闭前要全部保存吗？\n\n"
            + "\n".join(f"· {title}" for title in titles)
        )
        save_label = "全部保存"

    save_button = box.addButton(save_label, QMessageBox.ButtonRole.AcceptRole)
    box.addButton("不保存", QMessageBox.ButtonRole.DestructiveRole)
    cancel_button = box.addButton("取消", QMessageBox.ButtonRole.RejectRole)
    box.setDefaultButton(save_button)
    box.exec()

    clicked = box.clickedButton()
    if clicked is save_button:
        return "save"
    if clicked is cancel_button or clicked is None:
        return "cancel"
    return "discard"
