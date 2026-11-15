# -*- mode: python ; coding: utf-8 -*-
"""PyInstaller 打包配置。

只保留应用真正用到的 Qt 模块、中文翻译与必要插件，避免把 QtPdf、
QtQuick/Qml、VirtualKeyboard 这类整包组件一起打进去。
"""

from pathlib import Path

repo_root = Path(SPECPATH)

# 应用只用到 QtCore／QtGui／QtWidgets（图标为 PNG，不依赖 QtSvg）。
_EXCLUDES = [
    "PySide6.QtDBus",
    "PySide6.QtNetwork",
    "PySide6.QtOpenGL",
    "PySide6.QtPdf",
    "PySide6.QtPdfWidgets",
    "PySide6.QtQml",
    "PySide6.QtQuick",
    "PySide6.QtQuickControls2",
    "PySide6.QtQuickWidgets",
    "PySide6.QtSvg",
    "PySide6.QtSvgWidgets",
    "PySide6.QtVirtualKeyboard",
    # 纯本地应用不联网，排除 OpenSSL 与相关标准库模块。
    "ssl",
    "_ssl",
    "_hashlib",
    "tkinter",
]

# 插件只留平台、样式、输入法与通用项；tls、imageformats、iconengines 都不用。
_KEEP_PLUGIN_DIRS = {"platforms", "styles", "generic", "platforminputcontexts"}

# QtGui 在 macOS 上链接 QtDBus，因此这几项必须保留，其余 Qt 框架全部丢掉。
_KEEP_QT_FRAMEWORKS = {"QtCore", "QtGui", "QtWidgets", "QtDBus"}


def _keep(dest: str) -> bool:
    """筛选 PyInstaller 收集到的资源与二进制。"""
    dest = dest.replace("\\", "/")
    if dest.startswith("PySide6/Qt/lib/"):
        framework = dest.split("/")[3]
        return framework.split(".")[0] in _KEEP_QT_FRAMEWORKS
    if dest.startswith("PySide6/Qt/translations/"):
        # 启动时只加载 qtbase_zh_CN，其余语言的 .qm 没有用处。
        return dest.endswith("qtbase_zh_CN.qm")
    if dest.startswith("PySide6/Qt/plugins/"):
        return dest.split("/")[3] in _KEEP_PLUGIN_DIRS
    return True


a = Analysis(
    [str(repo_root / "main.py")],
    pathex=[str(repo_root)],
    binaries=[],
    datas=[(str(repo_root / "assets"), "assets")],
    hiddenimports=[],
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=_EXCLUDES,
    noarchive=False,
    optimize=0,
)

a.binaries = [entry for entry in a.binaries if _keep(entry[0])]
a.datas = [entry for entry in a.datas if _keep(entry[0])]

pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name="NovelManager",
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,
    console=False,
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
    icon=str(repo_root / "assets/icons/app.icns"),
)

coll = COLLECT(
    exe,
    a.binaries,
    a.datas,
    strip=False,
    upx=False,
    upx_exclude=[],
    name="NovelManager",
)

app = BUNDLE(
    coll,
    name="NovelManager.app",
    icon=str(repo_root / "assets/icons/app.icns"),
    bundle_identifier="com.novelmanager.app",
)
