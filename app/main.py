# -*- coding: utf-8 -*-
"""应用入口：项目选择 → 加载数据 → 启动主窗口。"""
import os
import sys

from PySide6.QtGui import QFont, QFontDatabase
from PySide6.QtWidgets import QApplication, QMessageBox

from .core.data import AppData, account_names, create_account, migrate_legacy
from .ui.dialogs import AccountPickerDialog
from .ui.main_window import MainWindow

DEFAULT_ROOT = "E:/黄宇斌/项目文件整理"

_CJK_FONTS = [
    "C:/Windows/Fonts/msyh.ttc",
    "C:/Windows/Fonts/msyh.ttf",
    "C:/Windows/Fonts/simhei.ttf",
    "C:/Windows/Fonts/simsun.ttc",
]


def _setup_cjk_font(app):
    """加载系统中文字体，避免无字体环境下中文豆腐块。"""
    for path in _CJK_FONTS:
        if not os.path.exists(path):
            continue
        fid = QFontDatabase.addApplicationFont(path)
        fams = QFontDatabase.applicationFontFamilies(fid)
        if fams:
            app.setFont(QFont(fams[0], 9))
            return
    for name in ("Microsoft YaHei", "SimHei", "SimSun"):
        app.setFont(QFont(name, 9))


def _pick_data(root):
    """项目选择：迁移旧数据 → 扫描项目 → 单选直接进 / 多选弹对话框。"""
    os.makedirs(root, exist_ok=True)
    migrate_legacy(root)  # 旧结构自动迁移为项目（一次性）
    names = account_names(root)
    if not names:
        # 全新环境：创建默认项目（根目录名）
        name = os.path.basename(os.path.normpath(root)) or "默认项目"
        data = create_account(root, name)
    elif len(names) == 1:
        data = AppData.load(os.path.join(root, names[0]))
        data.sync_files()
        data.save()
    else:
        dlg = AccountPickerDialog(root)
        if dlg.exec():
            data = dlg.selected_data()
        else:
            sys.exit(0)
    return data


def main():
    app = QApplication(sys.argv)
    app.setApplicationName("PDF归档整理")
    _setup_cjk_font(app)

    data = _pick_data(DEFAULT_ROOT)
    win = MainWindow(data)
    win.show()
    sys.exit(app.exec())


if __name__ == "__main__":
    main()
