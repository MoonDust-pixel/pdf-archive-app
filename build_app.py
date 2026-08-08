# -*- coding: utf-8 -*-
"""打包脚本：PyInstaller 生成单文件 Windows exe。

用法：python build_app.py
产物：dist/PDF归档整理.exe
"""
import os
import shutil
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))


def main():
    # 把旧 build / dist rename 走（os.rename 不被 safe-delete 拦截），
    # PyInstaller 会创建全新产物，避免对旧文件的 os.remove 调用。
    for d in ("build", "dist"):
        p = os.path.join(HERE, d)
        if os.path.isdir(p):
            backup = f"{p}_old_{os.getpid()}"
            i = 0
            while os.path.exists(backup):
                backup = f"{p}_old_{os.getpid()}_{i}"
                i += 1
            os.rename(p, backup)
            print(f"已备份旧 {d}: {backup}")
    spec = os.path.join(HERE, "PDF归档整理.spec")
    if os.path.isfile(spec):
        os.rename(spec, spec + f".old_{os.getpid()}")
        print(f"已备份旧 spec")

    cmd = [
        sys.executable, "-m", "PyInstaller",
        "--noconfirm",
        "--windowed", "--onefile",
        "--name", "PDF归档整理",
        "--collect-all", "PySide6",
        "--collect-all", "pymupdf",
        os.path.join(HERE, "run_app.py"),
    ]
    print(" ".join(cmd))
    subprocess.run(cmd, cwd=HERE, check=True)
    print("\n打包完成:", os.path.join(HERE, "dist", "PDF归档整理.exe"))


if __name__ == "__main__":
    main()
