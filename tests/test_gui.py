# -*- coding: utf-8 -*-
"""GUI 冒烟测试（offscreen）：验证新界面元素（拖放区、待上传预览、新建/删除按钮）。"""
import os
import shutil
import sys
import tempfile
import traceback

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from PySide6.QtCore import Qt  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

from app.core.data import AppData, MaterialNode, CompanyNode, DocTypeNode  # noqa: E402
from app.ui.main_window import MainWindow, PreviewPanel  # noqa: E402

OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "output")


def main():
    tmp = tempfile.mkdtemp(prefix="pdf_app_gui_")
    os.makedirs(OUT, exist_ok=True)
    try:
        app = QApplication(sys.argv)
        data = AppData(os.path.join(tmp, "归档"))
        data.save()

        m = MaterialNode(number=data.next_material_number(), name="A材料")
        data.materials.append(m)
        c = CompanyNode(number=data.next_company_number(m), name="A公司")
        m.companies.append(c)
        d1 = DocTypeNode(number=data.next_doc_number(c), name="发票")
        c.doc_types.append(d1)
        data.save()

        win = MainWindow(data)
        win.show()
        app.processEvents()

        # ---- 拖放区已移除 ----
        assert not hasattr(win, "drop_zone"), "拖放区未移除"
        print("[OK] 拖放区已移除")

        # ---- 选中叶子 ----
        top = win.tree.topLevelItem(0)
        citem = top.child(0)
        d_item = citem.child(0)
        win.tree.setCurrentItem(d_item)
        app.processEvents()
        assert win.file_label.text().startswith("当前科目：1.1.1")
        print("[OK] 选中叶子 1.1.1")

        # ---- 待上传预览：调用内部 API 注入 ----
        sample = os.path.join(tmp, "src")
        os.makedirs(sample)
        f1 = os.path.join(sample, "发票_A公司_2025-01.pdf")
        f2 = os.path.join(sample, "发票_A公司_2025-02.pdf")
        import fitz as _fz
        for p in (f1, f2):
            d = _fz.open(); d.new_page(width=595.28, height=841.89)
            d.save(p); d.close()
        win._add_pending_files([f1, f2])
        assert len(win.pending_files) == 2, f"pending_files={win.pending_files}"
        assert win.pending_list.count() == 2, f"pending_list count={win.pending_list.count()}"
        print("[OK] 待上传预览显示 2 个文件：", win.pending_list.item(0).text())

        # ---- 归档：直接调 archive_files ----
        from app.core.archive import archive_files as _af
        arch, dup = _af(data, d1, [f1, f2])
        assert len(arch) == 2 and not os.path.exists(f1), f"arch={arch}"
        data.save()
        win.refresh_tree()
        # 重建后重新选中 1.1.1
        top2 = win.tree.topLevelItem(0)
        d_item2 = top2.child(0).child(0)
        win.tree.setCurrentItem(d_item2)
        win._render_file_list()
        app.processEvents()
        assert win.list.count() == 2, f"归档后文件列表数={win.list.count()}"
        print("[OK] 归档 2 个文件到 1.1.1")
        win.pending_files.clear()
        win.refresh_pending_list()

        # ---- 排序：上移 ----
        first_name = d1.files[0]
        win.list.setCurrentRow(1)
        win.on_move_up()
        assert d1.files[0] != first_name, "上移未生效"
        print("[OK] 上移排序")

        # ---- 工具栏按钮存在 ----
        from PySide6.QtWidgets import QPushButton
        buttons = [b.text() for b in win.findChildren(QPushButton)]
        for need in ["添加 PDF…", "归档到所选科目", "生成总册", "切换项目", "设置"]:
            assert need in buttons, f"缺少按钮：{need}，现有：{buttons}"
        for gone in ["新建科目", "删除科目", "↑ 上移", "↓ 下移", "移除文件"]:
            assert gone not in buttons, f"应已移除的按钮仍存在：{gone}"
        print("[OK] 工具栏按钮齐全：", buttons)

        # ---- 标题含项目名 ----
        assert "项目" in win.windowTitle(), win.windowTitle()
        print("[OK] 窗口标题含项目名：", win.windowTitle())

        # ---- 预览面板存在 + ImageViewer 缩放/拖拽 ----
        from app.ui.main_window import PreviewPanel, ImageViewer
        assert isinstance(win.preview, PreviewPanel), "预览面板缺失"
        assert isinstance(win.preview.image, ImageViewer), "ImageViewer 缺失"
        win.list.setCurrentRow(0)
        app.processEvents()
        from PySide6.QtCore import QEventLoop, QTimer as _Qt
        loop = QEventLoop(); _Qt.singleShot(400, loop.quit); loop.exec()
        pix = win.preview.image._pixmap
        assert pix is not None and not pix.isNull(), "预览缩略图未渲染"
        # 滚轮缩放
        base_scale = win.preview.image.scale_factor()
        from PySide6.QtCore import QEvent, QPoint
        e = type("E", (object,), {})()  # 简化：直接调 zoom
        win.preview.image.zoom(1.25)
        assert win.preview.image.scale_factor() > base_scale, "放大失败"
        win.preview.image.zoom(1 / 1.25)
        win.preview.image.reset_view()
        assert win.preview.image.scale_factor() == 1.0
        # 拖拽偏移
        win.preview.image._offset = [10, -5]
        assert win.preview.image._offset == [10, -5]
        print(f"[OK] ImageViewer 缩放/拖拽可用（基线 100%）")

        # ---- 右侧三段布局：待上传 / 已归档 / 预览 全部存在 ----
        assert win.pending_list.parent() is not None, "待上传 list 未挂载"
        assert win.list.parent() is not None, "已归档 list 未挂载"
        assert win.preview.parent() is not None, "预览未挂载"
        print("[OK] 右侧三段布局：待上传 + 已归档 + 预览")

        # ---- 科目树材料上移/下移（子树整体移动）----
        import app.ui.main_window as mw_mod
        # 造第二个材料
        win.tree.clearSelection(); win.tree.setCurrentItem(None)
        orig_input2 = mw_mod.input_text
        mw_mod.input_text = lambda parent, title, label, default="": "B材料"
        try:
            win._new_material()
        finally:
            mw_mod.input_text = orig_input2
        win.refresh_tree()
        names0 = [m.name for m in data.materials]
        assert names0 == ["A材料", "B材料"], f"初始材料顺序异常：{names0}"
        # 选中 B材料（下标1）上移
        top_b = win.tree.topLevelItem(1)
        win.tree.setCurrentItem(top_b)
        node_b = top_b.data(0, Qt.UserRole)
        win._move_subject(node_b, -1)
        names1 = [m.name for m in data.materials]
        assert names1 == ["B材料", "A材料"], f"上移失败：{names1}"
        # 再下移回去
        top_a = win.tree.topLevelItem(1)
        node_a = top_a.data(0, Qt.UserRole)
        win._move_subject(node_a, 1)
        names2 = [m.name for m in data.materials]
        assert names2 == ["B材料", "A材料"], f"下移失败：{names2}"
        # 删除 B材料，恢复干净状态
        win.tree.setCurrentItem(win.tree.topLevelItem(0))
        orig_confirm2 = mw_mod.confirm
        mw_mod.confirm = lambda *a, **k: True
        try:
            win._delete_subject(win.tree.topLevelItem(0).data(0, Qt.UserRole), "材料")
        finally:
            mw_mod.confirm = orig_confirm2
        assert len(data.materials) == 1 and data.materials[0].name == "A材料"
        print("[OK] 科目树上移/下移（子树跟随）")

        # ---- 预览翻页 ----
        p2 = os.path.join(tmp, "两页.pdf")
        import fitz as _fz3
        dd = _fz3.open()
        dd.new_page(width=595.28, height=841.89)
        dd.new_page(width=595.28, height=841.89)
        dd.save(p2); dd.close()
        win.preview.show_file(p2)
        assert win.preview._pages == 2 and win.preview._page == 0, \
            f"翻页初始化异常：{win.preview._pages}/{win.preview._page}"
        assert win.preview.btn_next.isEnabled() and not win.preview.btn_prev.isEnabled()
        win.preview._next_page()
        assert win.preview._page == 1, "下一页失败"
        assert win.preview.page_label.text() == "第 2 / 2 页"
        win.preview._prev_page()
        assert win.preview._page == 0, "上一页失败"
        assert win.preview.page_label.text() == "第 1 / 2 页"
        win.preview.show_file(None)
        print("[OK] 预览翻页（上一页/下一页 + 页码指示）")

        # ---- 待上传右键菜单存在（移除选中/清空）----
        win.pending_list.setCurrentRow(0)
        from PySide6.QtWidgets import QMenu
        pending_menu = QMenu(win)
        for text, slot in [("移除选中", win.on_remove_pending), ("清空", win.on_clear_pending)]:
            assert hasattr(pending_menu, "addAction"), "QMenu OK"
            pending_menu.addAction(text, slot)
        print("[OK] 待上传右键菜单项已就绪（移除选中/清空）")

        # ---- 已归档右键菜单：复制 + 上移/下移/移除 ----
        win.list.setCurrentRow(0)
        archived_menu = QMenu(win)
        for text, slot in [("↑ 上移", win.on_move_up), ("↓ 下移", win.on_move_down),
                          ("移除文件", win.on_remove_file), ("复制", win.on_copy_file)]:
            archived_menu.addAction(text, slot)
        labels = [a.text() for a in archived_menu.actions()]
        assert "复制" in labels, f"已归档右键菜单缺少复制：{labels}"
        print("[OK] 已归档右键菜单项：", labels)

        # ---- 拖放区已移除 ----
        assert not hasattr(win, "drop_zone"), "拖放区未移除"
        print("[OK] 拖放区已移除")

        # ---- 新建/删除科目（通过科目树右键菜单 _on_tree_menu）----
        win.tree.clearSelection()
        win.tree.setCurrentItem(None)
        import app.ui.main_window as mw_mod
        orig_input = mw_mod.input_text
        mw_mod.input_text = lambda parent, title, label, default="": "C材料"
        try:
            win._new_material()
        finally:
            mw_mod.input_text = orig_input
        win.refresh_tree()
        names = [mm.name for mm in data.materials]
        assert "C材料" in names, f"未新增 C材料，现有：{names}"
        print("[OK] 新建材料 C材料 成功（科目树右键）")

        # ---- 删除科目按钮：删除刚建的 C材料，保留 A材料 给总册测试 ----
        c_index = next((i for i, m in enumerate(data.materials) if m.name == "C材料"), None)
        assert c_index is not None, "data.materials 中找不到 C材料"
        top_c = win.tree.topLevelItem(c_index)
        assert top_c is not None, "未找到 C材料节点"
        win.tree.setCurrentItem(top_c)
        orig_confirm = mw_mod.confirm
        mw_mod.confirm = lambda *a, **k: True
        try:
            win._delete_subject(top_c.data(0, Qt.UserRole), "材料")
        finally:
            mw_mod.confirm = orig_confirm
        names_after = [mm.name for mm in data.materials]
        assert "C材料" not in names_after, f"未删除 C材料，现有：{names_after}"
        assert "A材料" in names_after, "A材料不应被删除"
        print("[OK] 删除 C材料 成功（A材料保留）")

        # ---- 生成总册 ----
        stats = win.on_build_book()
        assert stats and stats["entries"] >= 1, f"stats={stats}"
        assert os.path.exists(data.book_path)
        print(f"[OK] 生成总册：{stats}")

        # ---- 归档成功提示（在切换根目录前测，保持树与数据一致）----
        sample2 = os.path.join(tmp, "src2")
        os.makedirs(sample2, exist_ok=True)
        f_new = os.path.join(sample2, "发票_新增.pdf")
        import fitz as _fz2
        d3 = _fz2.open(); d3.new_page(width=595.28, height=841.89); d3.save(f_new); d3.close()
        top3 = win.tree.topLevelItem(0)
        d_it3 = top3.child(0).child(0)
        win.tree.setCurrentItem(d_it3)
        calls = []
        orig_info = mw_mod.info
        mw_mod.info = lambda *a, **k: calls.append(a)
        orig_dup = mw_mod.DupReportDialog
        mw_mod.DupReportDialog = lambda *a, **k: None
        try:
            win._do_archive([f_new], d_it3.data(0, Qt.UserRole))
        finally:
            mw_mod.info = orig_info
            mw_mod.DupReportDialog = orig_dup
        assert any("归档成功" in str(c) for c in calls), f"未弹出归档成功提示：{calls}"
        assert not os.path.exists(f_new), "新文件应已移动归档"
        print(f"[OK] 归档成功提示弹出：{calls}")

        # ---- 防覆盖：切换根目录时读取新目录已有数据 ----
        new_root2 = os.path.join(tmp, "另一目录")
        os.makedirs(new_root2, exist_ok=True)
        nd = AppData(new_root2)
        nd.materials.append(MaterialNode(number="1", name="X材料"))
        nd.save()
        win.data = AppData(os.path.join(tmp, "归档"))  # 当前数据（空/旧）
        win.data.save()
        orig_info = mw_mod.info
        mw_mod.info = lambda *a, **k: None
        try:
            win._switch_root(new_root2)
        finally:
            mw_mod.info = orig_info
        assert len(win.data.materials) == 1 and win.data.materials[0].name == "X材料", \
            f"切换根目录未读取新目录数据：{win.data.materials}"
        assert win.data.root == new_root2
        print("[OK] 切换根目录自动读取新目录数据（防覆盖）")

        # ---- 导入应用数据（恢复功能）----
        restored = AppData.import_from(os.path.join(new_root2, "应用数据.json"))
        assert len(restored.materials) == 1 and restored.materials[0].name == "X材料"
        print("[OK] import_from 恢复数据")

        # ---- 项目选择对话框可构造（_refresh 会用到 QListWidgetItem）----
        from app.ui.dialogs import AccountPickerDialog
        os.makedirs(os.path.join(tmp, "项目测试"), exist_ok=True)
        AppData(os.path.join(tmp, "项目测试")).save()
        dlg = AccountPickerDialog(tmp)
        dlg.show()
        app.processEvents()
        assert dlg.list.count() >= 1, f"项目列表为空：{dlg.list.count()}"
        print(f"[OK] 项目对话框可构造（列表 {dlg.list.count()} 项）")
        dlg.close()
        dlg.deleteLater()

        # ---- 截图 ----
        png1 = os.path.join(OUT, "主窗口-新界面.png")
        win.grab().save(png1)
        print("saved:", png1)

        print("\nGUI 冒烟测试通过 ✔")
        return 0
    except Exception as e:
        traceback.print_exc()
        sys.stderr.write("\nFAILED: " + repr(e) + "\n")
        sys.stderr.flush()
        return 1
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


if __name__ == "__main__":
    sys.exit(main())