# -*- coding: utf-8 -*-
"""演示数据 + 总册截图（PyMuPDF 渲染，中文正常）。"""
import os
import shutil
import sys
import tempfile

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import fitz  # noqa: E402

from app.core.archive import archive_files  # noqa: E402
from app.core.data import (AppData, CompanyNode, DocTypeNode,  # noqa: E402
                           MaterialNode)
from app.core.merge import build_book, find_cjk_font  # noqa: E402

DEMO_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "output")


def make_pdf(path, w, h, text, color=(0.1, 0.1, 0.1)):
    doc = fitz.open()
    page = doc.new_page(width=w, height=h)
    kw = {"fontfile": find_cjk_font(), "fontname": "cjk"} if find_cjk_font() else {}
    page.insert_text((24, 40), text, fontsize=13, color=color, **kw)
    y = 70
    for ln in text.split("\n"):
        page.insert_text((24, y), ln, fontsize=9, color=color, **kw)
        y += 16
    page.draw_rect(fitz.Rect(24, y, w - 24, y + (h - y - 40) * 0.8),
                   color=color, width=0.5, fill=(0.96, 0.96, 0.96))
    doc.save(path)
    doc.close()


def main():
    if os.path.exists(DEMO_DIR):
        for f in os.listdir(DEMO_DIR):
            p = os.path.join(DEMO_DIR, f)
            if os.path.isfile(p):
                os.remove(p)
    os.makedirs(DEMO_DIR)

    tmp = tempfile.mkdtemp(prefix="pdf_app_demo_")
    try:
        src = os.path.join(tmp, "src")
        os.makedirs(src)

        f1 = os.path.join(src, "发票_2025-01-05_A公司.pdf")
        make_pdf(f1, 595.28, 419.53, "增值税电子普通发票\n发票号码：12345678\n购买方：黄宇斌\n销售方：A公司\n货物：A材料\n金额：¥12,000", (0.2, 0.2, 0.8))
        f2 = os.path.join(src, "发票_2025-02-10_A公司.pdf")
        make_pdf(f2, 300, 900, "电子收据\n收据编号：R20250210\n销售方：A公司\n金额：¥3,500", (0.8, 0.3, 0.2))
        f3 = os.path.join(src, "对账单_2025-02-28_A公司.pdf")
        make_pdf(f3, 595.28, 841.89, "月度对账单\n对账期间：2025-01-01 至 2025-02-28\n期末余额：¥15,500", (0.1, 0.5, 0.2))
        f4 = os.path.join(src, "发票_2025-03-12_B公司.pdf")
        make_pdf(f4, 595.28, 419.53, "增值税电子普通发票\n发票号码：87654321\n购买方：黄宇斌\n销售方：B公司\n货物：A材料\n金额：¥6,000", (0.5, 0.2, 0.6))

        root = os.path.join(tmp, "黄宇斌")
        data = AppData(root)
        m1 = MaterialNode(number=data.next_material_number(), name="A材料")
        data.materials.append(m1)
        c1 = CompanyNode(number=data.next_company_number(m1), name="A公司")
        m1.companies.append(c1)
        d1 = DocTypeNode(number=data.next_doc_number(c1), name="发票")
        c1.doc_types.append(d1)
        d2 = DocTypeNode(number=data.next_doc_number(c1), name="对账单")
        c1.doc_types.append(d2)
        m2 = MaterialNode(number=data.next_material_number(), name="B材料")
        data.materials.append(m2)
        c2 = CompanyNode(number=data.next_company_number(m2), name="B公司")
        m2.companies.append(c2)
        d3 = DocTypeNode(number=data.next_doc_number(c2), name="发票")
        c2.doc_types.append(d3)
        data.save()

        archive_files(data, d1, [f1, f2])
        archive_files(data, d2, [f3])
        archive_files(data, d3, [f4])
        data.save()

        build_book(data)

        book_path = data.book_path
        demo_book = os.path.join(DEMO_DIR, "演示-归档总册.pdf")
        shutil.copy(book_path, demo_book)
        doc = fitz.open(demo_book)
        for idx, name in [(0, "演示-封面"), (1, "演示-第2页A5发票贴顶"), (2, "演示-第3页长条票据贴顶")]:
            if idx < doc.page_count:
                pix = doc[idx].get_pixmap(dpi=110)
                png = os.path.join(DEMO_DIR, f"{name}.png")
                pix.save(png)
                print("saved:", png)
        doc.close()
        print("book pages:", fitz.open(demo_book).page_count)
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


if __name__ == "__main__":
    main()