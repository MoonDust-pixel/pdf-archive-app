# -*- coding: utf-8 -*-
"""顶层应用入口（打包与脚本模式共用）。"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from app.main import main  # noqa: E402

if __name__ == "__main__":
    main()
