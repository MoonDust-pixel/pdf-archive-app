# -*- coding: utf-8 -*-
"""渲染主窗口布局图（offscreen，中文需手动加载字体），让用户确认布局再决定是否打包。

用法：python demo/render_layout.py
产物：tests/output/layout_preview.png
"""
import os
import shutil
import sys
import tempfile

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import fitz  # noqa: E402
from PySide6.QtCore import QEventLoop, QTimer  # noqa: E402
from PySide6.QtGui import QFont, QFontDatabase  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

from app.core.archive import archive_files  # noqa: E402
from app.core.data import (AppData, CompanyNode, DocTypeNode,  # noqa: E402
                           MaterialNode)
from app.ui.main_window import MainWindow  # noqa: E402

OUT = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                   "tests", "output", "layout_preview.png")
CJK = "C:/Windows/Fonts/msyh.ttc"


def make_pdf(path, w, h, title):
    d = fitz.open()
    p = d.new_page(width=w, height=h)
    if os.path.exists(CJK):
        p.insert_text((50, 50), title, fontsize=18,
                      fontname="cjk", fontfile=CJK)
    else:
        p.insert_text((50, 50), title, fontsize=18)
    d.save(path)
    d.close()


def main():
    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    tmp = tempfile.mkdtemp(prefix="layout_render_")
    try:
        app = QApplication(sys.argv)
        # 加载中文字体（关键，否则 QLabel 中文会豆腐块）
        fid = QFontDatabase.addApplicationFont(CJK)
        fams = QFontDatabase.applicationFontFamilies(fid)
        if fams:
            app.setFont(QFont(fams[0], 10))

        root = os.path.join(tmp, "项目文件整理")
        data = AppData(root)
        # 造数据：钢材 → A公司 → 发票（3 份不同尺寸 PDF）+ 待上传 2 份
        m = MaterialNode(number="1", name="钢材")
        data.materials.append(m)
        c = CompanyNode(number="1.1", name="桐乡市仁巨合经贸有限公司")
        m.companies.append(c)
        d1 = DocTypeNode(number="1.1.1", name="发票")
        c.doc_types.append(d1)
        d2 = DocTypeNode(number="1.1.2", name="对账单")
        c.doc_types.append(d2)
        m2 = MaterialNode(number="2", name="混凝土")
        data.materials.append(m2)
        c2 = CompanyNode(number="2.1", name="桐乡市六合混凝土股份有限公司")
        m2.companies.append(c2)
        d3 = DocTypeNode(number="2.1.1", name="发票")
        c2.doc_types.append(d3)
        data.save()

        src = os.path.join(tmp, "src")
        os.makedirs(src)
        f_a4 = os.path.join(src, "发票_2025-01_A公司.pdf")
        f_a5 = os.path.join(src, "发票_2025-02_A公司.pdf")
        f_long = os.path.join(src, "对账单_2025-02.pdf")
        f_up1 = os.path.join(src, "发票_2025-03-待归.pdf")
        f_up2 = os.path.join(src, "发票_2025-04-待归.pdf")
        make_pdf(f_a4, 595.28, 841.89, "增值税专用发票 2025-01 A4")
        make_pdf(f_a5, 595.28, 419.53, "电子发票 A5 横向 2025-02")
        make_pdf(f_long, 300, 900, "对账单 长条 2025-02")
        make_pdf(f_up1, 595.28, 841.89, "待上传发票 2025-03")
        make_pdf(f_up2, 595.28, 841.89, "待上传发票 2025-04")
        archive_files(data, d1, [f_a4, f_a5])
        archive_files(data, d2, [f_long])
        archive_files(data, d3, [])  # 空叶子示例
        data.save()

        win = MainWindow(data)
        win.resize(1280, 720)
        win.show()
        app.processEvents()

        # 选叶子 1.1.1 触发预览
        top = win.tree.topLevelItem(0)  # 钢材
        d_item = top.child(0).child(0)  # 1.1.1
        win.tree.setCurrentItem(d_item)
        # 注入待上传
        win.pending_files = [f_up1, f_up2]
        win.refresh_pending_list()
        app.processEvents()
        # 强制选第一个文件以触发预览
        if win.list.count() > 0:
            win.list.setCurrentRow(0)
        app.processEvents()

        # 等预览渲染（定时器 180ms + 缓冲）
        loop = QEventLoop()
        QTimer.singleShot(1500, loop.quit)
        loop.exec()
        app.processEvents()
        # 强制重绘（grab 不递归触发子 widget paintEvent）
        from PySide6.QtGui import QPixmap
        pix = QPixmap(win.size())
        win.render(pix)
        pix.save(OUT)
        print(f"saved: {OUT}")
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


if __name__ == "__main__":
    main()