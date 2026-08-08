# -*- coding: utf-8 -*-
"""总册生成：A4 统一（等比+贴顶+下方留白+左右居中）、完整目录封面、全册页码。

输出：{root}/成册/归档总册.pdf，每次重新生成覆盖。
"""
import os
from datetime import datetime

import fitz

from .data import BOOK_DIR, BOOK_NAME

A4_W, A4_H = 595.28, 841.89
PAGE_FOOTER_H = 30.0

_COLUMNS = [("编号", 78), ("材料", 118), ("公司", 128), ("单据类型", 88), ("张数", 66), ("起始页码", 88)]

# 目录表格版式常量（build_cover 与 cover_page_count 共用，保证分页一致）
ROW_H = 24.0
HEADER_H = 26.0
TOC_FIRST_Y = 190.0   # 第 1 页目录起始 y（标题/摘要下方）
TOC_CONT_Y = 70.0     # 续页目录起始 y
TOC_MAX_Y = A4_H - 70.0  # 页底边界（footer 上方）


def find_cjk_font():
    candidates = [
        "C:/Windows/Fonts/msyh.ttc",
        "C:/Windows/Fonts/msyh.ttf",
        "C:/Windows/Fonts/simhei.ttf",
        "C:/Windows/Fonts/simsun.ttc",
        "C:/Windows/Fonts/simfang.ttf",
    ]
    for c in candidates:
        if os.path.exists(c):
            return c
    return None


def _append_a4(dst, src_doc, pno):
    page = dst.new_page(width=A4_W, height=A4_H)
    src_page = src_doc[pno]
    w, h = src_page.rect.width, src_page.rect.height
    if w <= 0 or h <= 0:
        return page
    scale = min(A4_W / w, A4_H / h)
    tw, th = w * scale, h * scale
    x0 = (A4_W - tw) / 2.0
    rect = fitz.Rect(x0, 0, x0 + tw, th)  # 贴顶
    page.show_pdf_page(rect, src_doc, pno)
    return page


def _draw_footer(page, pno, total, fontfile):
    text = f"第 {pno} 页 / 共 {total} 页"
    rect = fitz.Rect(0, A4_H - PAGE_FOOTER_H, A4_W, A4_H - 6)
    page.insert_textbox(rect, text, fontsize=9, align=fitz.TEXT_ALIGN_CENTER,
                        fontname="cjk", fontfile=fontfile)


def cover_page_count(n_rows):
    """根据目录行数估算目录页数（与 build_cover 的分页逻辑一致）。"""
    n1 = int((TOC_MAX_Y - TOC_FIRST_Y - HEADER_H) // ROW_H)
    n2 = int((TOC_MAX_Y - TOC_CONT_Y - HEADER_H) // ROW_H)
    if n_rows <= n1:
        return 1
    rest = n_rows - n1
    return 1 + -(-rest // n2)  # ceil(rest / n2)


def _cell_text(page, box, text, fontsize, fontfile):
    """在 box 内水平/垂直居中插入文本（insert_textbox 对长中文会放不下，改用 insert_text）。"""
    try:
        tw = fitz.get_text_length(text, fontname="cjk", fontfile=fontfile, fontsize=fontsize)
    except TypeError:  # 兼容旧 API
        tw = fontsize * len(text)
    x = box.x0 + max(1.0, (box.width - tw) / 2)
    y = (box.y0 + box.y1) / 2 + fontsize * 0.35
    page.insert_text(fitz.Point(x, y), text, fontsize=fontsize,
                     fontname="cjk", fontfile=fontfile)


def build_cover(doc, toc_rows, title, fontfile):
    """生成目录页（可跨多页，每页带表头），确保所有科目条目都在目录中。"""
    table_w = sum(w for _, w in _COLUMNS)
    x0 = (A4_W - table_w) / 2.0

    def draw_header(pg, y):
        pg.draw_rect(fitz.Rect(x0, y, x0 + table_w, y + HEADER_H),
                     color=(0, 0, 0), width=0.6)
        cx = x0
        for name, w in _COLUMNS:
            _cell_text(pg, fitz.Rect(cx, y, cx + w, y + HEADER_H), name, 11, fontfile)
            cx += w
        return y + HEADER_H

    def draw_row(pg, y, row):
        cells = [row["number"], row["material"], row["company"],
                 row["doc_type"], str(row["count"]), str(row["start"])]
        pg.draw_rect(fitz.Rect(x0, y, x0 + table_w, y + ROW_H),
                     color=(0, 0, 0), width=0.6)
        cx = x0
        for (name, w), val in zip(_COLUMNS, cells):
            _cell_text(pg, fitz.Rect(cx, y, cx + w, y + ROW_H), val, 10, fontfile)
            cx += w
        return y + ROW_H

    # 第 1 页：标题 + 摘要 + 目录表头
    page = doc.new_page(width=A4_W, height=A4_H)
    page.insert_textbox(fitz.Rect(40, 70, A4_W - 40, 130), title, fontsize=22,
                        align=fitz.TEXT_ALIGN_CENTER, fontname="cjk", fontfile=fontfile)
    today = datetime.now().strftime("%Y-%m-%d")
    page.insert_textbox(fitz.Rect(40, 128, A4_W - 40, 160),
                        f"归档日期：{today}　　科目条目：{len(toc_rows)} 个",
                        fontsize=11, align=fitz.TEXT_ALIGN_CENTER,
                        fontname="cjk", fontfile=fontfile)

    y = draw_header(page, TOC_FIRST_Y)
    for row in toc_rows:
        if y + ROW_H > TOC_MAX_Y:
            # 当前页放不下 → 新开一页目录（带表头）
            page = doc.new_page(width=A4_W, height=A4_H)
            y = draw_header(page, TOC_CONT_Y)
        y = draw_row(page, y, row)
    return page


def build_book(data):
    """按科目树顺序生成总册，返回统计 dict。

    生成前先同步磁盘文件（目录中新增/外部放入的 PDF 自动纳入，保留用户排序）。
    """
    fontfile = find_cjk_font()
    os.makedirs(os.path.dirname(data.book_path), exist_ok=True)
    data.sync_files()

    # 收集所有叶子科目（树序）及其文件
    groups = []
    for m in data.materials:
        for c in m.companies:
            for d in c.doc_types:
                raw = data.raw_dir_of(d)
                files = [f for f in d.files if os.path.isfile(os.path.join(raw, f))]
                groups.append({
                    "number": d.number, "material": m.name, "company": c.name,
                    "doc_type": d.name, "raw": raw, "files": files,
                })

    doc = fitz.open()
    try:
        src_pairs = []
        toc_rows = []
        cover_pages = cover_page_count(len(groups))
        cur_page = 1 + cover_pages  # 目录可能多页
        for g in groups:
            total_pages = 0
            for fname in g["files"]:
                sd = fitz.open(os.path.join(g["raw"], fname))
                src_pairs.append((fname, sd))
                total_pages += sd.page_count
            toc_rows.append({
                "number": g["number"], "material": g["material"],
                "company": g["company"], "doc_type": g["doc_type"],
                "count": len(g["files"]), "start": cur_page,
            })
            cur_page += total_pages
        total = cur_page - 1

        title = f"{os.path.basename(data.root.rstrip('/\\'))} 材料归档总册"
        build_cover(doc, toc_rows, title, fontfile)
        # 目录所有页都画页码
        for i in range(cover_pages):
            _draw_footer(doc[i], i + 1, total, fontfile)

        pno = cover_pages + 1
        for fname, sd in src_pairs:
            for i in range(sd.page_count):
                _append_a4(doc, sd, i)
                _draw_footer(doc[pno - 1], pno, total, fontfile)
                pno += 1

        doc.save(data.book_path, deflate=True, garbage=3)
        return {"book": data.book_path, "pages": total,
                "entries": len(toc_rows), "files": sum(r["count"] for r in toc_rows)}
    finally:
        for _, sd in src_pairs:
            sd.close()
        doc.close()
