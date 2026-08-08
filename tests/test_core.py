# -*- coding: utf-8 -*-
"""core 无头测试：编号生成、科目唯一性、归档/查重、目录同步、排序、总册（A4/封面/页码）。"""
import json
import os
import shutil
import sys
import tempfile

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import fitz  # noqa: E402

from app.core.archive import archive_files  # noqa: E402
from app.core.data import (AppData, DOC_TYPES, MaterialNode, CompanyNode,  # noqa: E402
                           DocTypeNode, account_names, create_account,
                           migrate_legacy, rename_account, delete_account)
from app.core.merge import build_book, cover_page_count, find_cjk_font  # noqa: E402

FAILED = []
A4_W, A4_H = 595.28, 841.89


def check(name, cond, detail=""):
    mark = "PASS" if cond else "FAIL"
    print(f"[{mark}] {name}" + (f"  <- {detail}" if detail and not cond else ""))
    if not cond:
        FAILED.append(name)


def make_pdf(path, w, h, text):
    doc = fitz.open()
    page = doc.new_page(width=w, height=h)
    kw = {"fontfile": find_cjk_font(), "fontname": "cjk"} if find_cjk_font() else {}
    page.insert_text((20, 40), text, fontsize=10, **kw)
    doc.save(path)
    doc.close()


def main():
    tmp = tempfile.mkdtemp(prefix="pdf_app_core_")
    try:
        root = os.path.join(tmp, "归档")
        data = AppData(root)

        # ---- 编号生成 ----
        m1 = MaterialNode(number=data.next_material_number(), name="A材料")
        data.materials.append(m1)
        m2 = MaterialNode(number=data.next_material_number(), name="B材料")
        data.materials.append(m2)
        check("材料编号 1,2", m1.number == "1" and m2.number == "2")

        c1 = CompanyNode(number=data.next_company_number(m1), name="A公司")
        m1.companies.append(c1)
        check("公司编号 1.1", c1.number == "1.1")

        d1 = DocTypeNode(number=data.next_doc_number(c1), name="发票")
        c1.doc_types.append(d1)
        d2 = DocTypeNode(number=data.next_doc_number(c1), name="对账单")
        c1.doc_types.append(d2)
        check("单据编号 1.1.1, 1.1.2", d1.number == "1.1.1" and d2.number == "1.1.2")

        c2 = CompanyNode(number=data.next_company_number(m2), name="C公司")
        m2.companies.append(c2)
        d3 = DocTypeNode(number=data.next_doc_number(c2), name="合同")
        c2.doc_types.append(d3)
        check("B材料下公司 2.1 / 单据 2.1.1", c2.number == "2.1" and d3.number == "2.1.1")

        # ---- 单据类型唯一性 ----
        check("发票唯一性检查", data.doc_type_exists(c1, "发票") and not data.doc_type_exists(c1, "合同"))

        # ---- 归档 + 查重 ----
        src = os.path.join(tmp, "src")
        os.makedirs(src)
        f1 = os.path.join(src, "发票_2025-01.pdf")
        f2 = os.path.join(src, "发票_2025-02.pdf")
        make_pdf(f1, 595.28, 419.53, "INV-01 A5")
        make_pdf(f2, 300, 900, "INV-02 LONG")
        archived, dups = archive_files(data, d1, [f1, f2])
        check("归档2份成功", len(archived) == 2 and len(dups) == 0, str((archived, dups)))
        check("文件已移动", not os.path.exists(f1))
        check("原始件目录存在", os.path.isdir(os.path.join(root, "原始件", "1.1.1")))
        check("科目文件列表同步", sorted(d1.files) == ["发票_2025-01.pdf", "发票_2025-02.pdf"])

        dup_src = os.path.join(tmp, "dup")
        os.makedirs(dup_src)
        dup_f = os.path.join(dup_src, "发票_2025-01.pdf")
        shutil.copy(os.path.join(root, "原始件", "1.1.1", "发票_2025-01.pdf"), dup_f)
        archived2, dups2 = archive_files(data, d1, [dup_f])
        check("重复被识别并跳过", len(archived2) == 0 and len(dups2) == 1, str(dups2))
        check("重复文件未被移动", os.path.exists(dup_f))

        # ---- 目录同步：外部放入文件 ----
        ext = os.path.join(root, "原始件", "1.1.1", "外部放入.pdf")
        make_pdf(ext, 595.28, 841.89, "EXT A4")
        data.sync_files()
        check("外部文件被同步", "外部放入.pdf" in d1.files and len(d1.files) == 3)

        # ---- 排序 + 保存/加载 ----
        d1.files = ["外部放入.pdf", "发票_2025-01.pdf", "发票_2025-02.pdf"]
        data.save()
        data2 = AppData.load(root)
        m, c, d = data2.find_doc_by_number("1.1.1")
        check("保存/加载一致", d is not None and d.files == d1.files, str(d.files if d else None))
        check("查找编号 2.1.1", data2.find_doc_by_number("2.1.1")[2] is not None)

        # ---- 总册 ----
        stats = build_book(data2)
        check("总册生成", os.path.exists(data2.book_path), str(stats))
        check("总册统计", stats["entries"] == 3 and stats["files"] == 3, str(stats))
        doc = fitz.open(data2.book_path)
        # 正文仅 1.1.1 有 3 个文件；1.1.2 与 2.1.1 为空 -> 1封面+3正文=4页
        check("总册页数=1封面+3正文", doc.page_count == 4, str(doc.page_count))
        sizes = {(round(p.rect.width, 2), round(p.rect.height, 2)) for p in doc}
        check("全部页面 A4", sizes == {(A4_W, A4_H)}, str(sizes))
        cover = doc[0].get_text().replace("\xa0", " ")
        check("封面含标题", "材料归档总册" in cover, cover[:60])
        check("封面目录含1.1.1", "1.1.1" in cover and "A材料" in cover and "A公司" in cover)
        check("封面1.1.1起始页=2", "1.1.1\nA材料\nA公司\n发票\n3\n2" in cover, cover[:300])
        check("封面空科目张数=0", "1.1.2\nA材料\nA公司\n对账单\n0\n5" in cover and
              "2.1.1\nB材料\nC公司\n合同\n0\n5" in cover, cover[:300])
        check("页脚页码", "第 1 页 / 共 4 页" in cover, cover[-80:])
        # 排序生效：正文第2页应为外部放入.pdf
        check("排序后第2页为外部文件", "EXT" in doc[1].get_text(), doc[1].get_text()[:40])
        doc.close()

        # ---- 导入应用数据（恢复功能）----
        restored = AppData.import_from(os.path.join(root, "应用数据.json"))
        check("import_from 恢复材料数", len(restored.materials) == 2,
              str([m.name for m in restored.materials]))
        check("import_from 根目录跟随", restored.root == root, restored.root)
        rm_, rc_, rd_ = restored.find_doc_by_number("1.1.1")
        check("import_from 文件顺序一致", rd_ is not None and rd_.files == d1.files,
              str(rd_.files if rd_ else None))

        # ---- 项目管理 ----
        root2 = os.path.join(tmp, "根目录")
        os.makedirs(root2)
        # 模拟旧结构：应用数据.json 直接放 root2
        old = AppData(root2)
        old.materials.append(MaterialNode(number="1", name="旧材料"))
        old.save()
        os.makedirs(os.path.join(root2, "原始件"), exist_ok=True)
        migrated = migrate_legacy(root2)
        check("旧数据迁移为项目", migrated == "根目录" and "根目录" in account_names(root2),
              f"migrated={migrated} accounts={account_names(root2)}")
        mig_data = AppData.load(os.path.join(root2, "根目录"))
        check("迁移后数据完整", len(mig_data.materials) == 1 and mig_data.materials[0].name == "旧材料",
              str([m.name for m in mig_data.materials]))
        check("迁移后 root 正确", mig_data.root == os.path.join(root2, "根目录"), mig_data.root)

        create_account(root2, "新项目")
        check("新建项目可扫描", "新项目" in account_names(root2) and len(account_names(root2)) == 2,
              str(account_names(root2)))
        okr, errr = rename_account(root2, "新项目", "改名项目")
        check("项目重命名", okr and "改名项目" in account_names(root2) and "新项目" not in account_names(root2),
              f"{errr} {account_names(root2)}")
        okd, _ = delete_account(root2, "改名项目")
        check("项目删除", okd and "改名项目" not in account_names(root2), str(account_names(root2)))
        check("根项目仍在", "根目录" in account_names(root2))

        # ---- 多页目录（>23 行自动分页，所有公司都入目录）----
        check("cover_page_count(4)=1", cover_page_count(4) == 1, str(cover_page_count(4)))
        check("cover_page_count(60)=3", cover_page_count(60) == 3, str(cover_page_count(60)))
        root3 = os.path.join(tmp, "多页")
        data3 = AppData(root3)
        for i in range(60):
            mm = MaterialNode(number=str(i + 1), name=f"材料{i+1}")
            data3.materials.append(mm)
            cc = CompanyNode(number=f"{i+1}.1", name=f"公司{i+1}")
            mm.companies.append(cc)
            dd = DocTypeNode(number=f"{i+1}.1.1", name="发票")
            cc.doc_types.append(dd)
        data3.save()
        stats3 = build_book(data3)
        check("60科目目录3页", stats3["pages"] == 3, str(stats3))
        d3 = fitz.open(data3.book_path)
        check("总册页数=3（全目录）", d3.page_count == 3, str(d3.page_count))
        toc_text = "".join(d3[i].get_text() for i in range(d3.page_count))
        missing = [f"公司{i+1}" for i in range(60) if f"公司{i+1}" not in toc_text]
        check("所有公司名都在目录", len(missing) == 0, f"缺失前5: {missing[:5]}")
        check("目录续页带表头", "编号" in d3[1].get_text() and "材料" in d3[1].get_text(),
              d3[1].get_text()[:60])
        check("正文起始页码=4", "1.1.1" in toc_text and "4" in toc_text)
        d3.close()

        print("\n===== 测试结果 =====")
        if FAILED:
            print("失败项:", FAILED)
            sys.exit(1)
        print("全部通过 ✔")
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


if __name__ == "__main__":
    main()
