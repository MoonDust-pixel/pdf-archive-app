# -*- coding: utf-8 -*-
"""打包脚本：PyInstaller 生成单文件 Windows exe。

用法：python build_app.py
产物：dist/PDF归档整理.exe（成功后自动清理旧备份）
"""
import glob
import os
import shutil
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))

# 本应用只用 QtWidgets/QtGui/QtCore，以下 PySide6 模块体积大且用不到，
# 排除可显著缩小 exe（从 addons 包里减掉 WebEngine/3D/多媒体等）。
EXCLUDE_MODULES = [
    "PySide6.QtWebEngineCore", "PySide6.QtWebEngineWidgets",
    "PySide6.Qt3DCore", "PySide6.Qt3DRender", "PySide6.Qt3DInput",
    "PySide6.QtCharts", "PySide6.QtDataVisualization",
    "PySide6.QtMultimedia", "PySide6.QtMultimediaWidgets",
    "PySide6.QtSql", "PySide6.QtTest", "PySide6.QtLocation",
    "PySide6.QtPositioning", "PySide6.QtQuick", "PySide6.QtQml",
    "PySide6.QtQuickWidgets", "PySide6.QtSensors",
    "PySide6.QtSerialPort", "PySide6.QtBluetooth",
]


def _backup(name):
    """把旧 build/dist rename 走，PyInstaller 会创建全新产物。"""
    p = os.path.join(HERE, name)
    if not os.path.isdir(p):
        return
    backup = f"{p}_old_{os.getpid()}"
    i = 0
    while os.path.exists(backup):
        backup = f"{p}_old_{os.getpid()}_{i}"
        i += 1
    os.rename(p, backup)
    print(f"已备份旧 {name}: {backup}")


def _cleanup_old():
    """仅在打包成功后清理历史备份，避免磁盘残留堆积。"""
    for pat in ("build_old_*", "dist_old_*", "*.spec.old_*"):
        for p in glob.glob(os.path.join(HERE, pat)):
            try:
                if os.path.isdir(p):
                    shutil.rmtree(p)
                else:
                    os.remove(p)
                print(f"已清理: {p}")
            except OSError as e:
                print(f"清理失败（保留）: {p}: {e}")


def main():
    _backup("build")
    _backup("dist")
    spec = os.path.join(HERE, "PDF归档整理.spec")
    if os.path.isfile(spec):
        os.rename(spec, spec + f".old_{os.getpid()}")
        print("已备份旧 spec")

    cmd = [
        sys.executable, "-m", "PyInstaller",
        "--noconfirm",
        "--windowed", "--onefile",
        "--name", "PDF归档整理",
        "--collect-all", "PySide6",
        "--collect-all", "pymupdf",
    ]
    for mod in EXCLUDE_MODULES:
        cmd += ["--exclude-module", mod]
    cmd.append(os.path.join(HERE, "run_app.py"))

    print(" ".join(cmd))
    subprocess.run(cmd, cwd=HERE, check=True)
    _cleanup_old()  # 只有打包成功才清理旧备份
    print("\n打包完成:", os.path.join(HERE, "dist", "PDF归档整理.exe"))


if __name__ == "__main__":
    main()