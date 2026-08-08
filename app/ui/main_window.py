# -*- coding: utf-8 -*-
"""主窗口：科目树 + 待上传预览 + 当前科目文件列表 + PDF 预览 + 工具栏 + 状态栏。"""
import os

import fitz
from PySide6.QtCore import Qt, QMimeData, QTimer, QUrl
from PySide6.QtGui import QAction, QColor, QDesktopServices, QImage, QPainter, QPixmap
from PySide6.QtWidgets import (QAbstractItemView, QApplication, QFileDialog,
                               QGroupBox, QHBoxLayout, QLabel, QListWidget,
                               QListWidgetItem, QMainWindow, QMenu,
                               QMessageBox, QPushButton, QSplitter,
                               QTreeWidget, QTreeWidgetItem, QVBoxLayout, QWidget)

from ..core.archive import archive_files
from ..core.data import DocTypeNode
from ..core.merge import build_book
from .dialogs import (DupReportDialog, SettingsDialog, input_text, info, confirm)


class ImageViewer(QLabel):
    """支持鼠标滚轮缩放、拖拽平移、双击重置的图像预览控件。"""

    MIN_SCALE, MAX_SCALE = 0.2, 8.0

    def __init__(self, parent=None):
        super().__init__(parent)
        self._pixmap = None
        self._scale = 1.0
        self._offset = [0, 0]
        self._dragging = False
        self._last_pos = None
        self.setAlignment(Qt.AlignCenter)
        self.setMinimumHeight(320)
        self.setMouseTracking(True)
        self.setStyleSheet("background:#f4f4f4;border:1px solid #d0d0d0;")

    def set_pixmap(self, pixmap):
        self._pixmap = pixmap
        self._scale = 1.0
        self._offset = [0, 0]
        self.update()

    def clear(self):
        self._pixmap = None
        self.update()

    def scale_factor(self):
        return self._scale

    def zoom(self, factor):
        self._scale = max(self.MIN_SCALE, min(self.MAX_SCALE, self._scale * factor))
        self.update()

    def reset_view(self):
        self._scale = 1.0
        self._offset = [0, 0]
        self.update()

    # ---- 事件 ----
    def wheelEvent(self, event):
        if self._pixmap is None:
            return
        delta = event.angleDelta().y()
        if delta == 0:
            return
        self.zoom(1.15 if delta > 0 else 1 / 1.15)
        event.accept()

    def mousePressEvent(self, event):
        if self._pixmap is not None and event.button() == Qt.LeftButton:
            self._dragging = True
            self._last_pos = event.pos()

    def mouseMoveEvent(self, event):
        if self._dragging and self._last_pos is not None:
            self._offset[0] += event.pos().x() - self._last_pos.x()
            self._offset[1] += event.pos().y() - self._last_pos.y()
            self._last_pos = event.pos()
            self.update()

    def mouseReleaseEvent(self, event):
        self._dragging = False
        self._last_pos = None

    def mouseDoubleClickEvent(self, event):
        self.reset_view()

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.fillRect(self.rect(), QColor("#f4f4f4"))
        if self._pixmap is None or self._pixmap.isNull():
            painter.setPen(QColor("#888"))
            painter.drawText(self.rect(), Qt.AlignCenter, "未选择文件")
            return
        pm = self._pixmap
        # 自动 fit 到控件大小（不超过 1.0）；用户主动放大时保留用户比例
        fw = max(1, self.width() - 8)
        fh = max(1, self.height() - 8)
        fit_scale = min(fw / pm.width(), fh / pm.height())
        actual = self._scale if self._scale > fit_scale else fit_scale
        sw = max(1, int(pm.width() * actual))
        sh = max(1, int(pm.height() * actual))
        scaled = pm.scaled(sw, sh, Qt.KeepAspectRatio, Qt.SmoothTransformation)
        if scaled.isNull():
            scaled = pm  # 兜底：缩放失败时显示原图
        x = (self.width() - scaled.width()) // 2 + self._offset[0]
        y = (self.height() - scaled.height()) // 2 + self._offset[1]
        painter.drawPixmap(x, y, scaled)


class PreviewPanel(QWidget):
    """PDF 预览面板：打开/复制/更多 + 放大/缩小/适应窗口 + 缩略图（可缩放拖拽）。"""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setMinimumWidth(240)
        self.setMaximumWidth(400)
        self._path = None
        self._render_timer = QTimer(self)
        self._render_timer.setSingleShot(True)
        self._render_timer.setInterval(180)
        self._render_timer.timeout.connect(self._do_render)

        v = QVBoxLayout(self)
        v.setContentsMargins(8, 8, 8, 8)
        v.setSpacing(6)

        # 工具栏：打开/复制/更多
        bar = QHBoxLayout()
        for label, slot in [("打开", self._open), ("复制", self._copy), ("更多", self._more)]:
            b = QPushButton(label)
            b.setFixedHeight(28)
            b.clicked.connect(slot)
            bar.addWidget(b)
        bar.addStretch()
        v.addLayout(bar)

        # 预览图（可缩放/拖拽）—— 先创建 self.image
        self.image = ImageViewer()

        # 缩放栏（缩放按钮 lambda 在点击时才解析 self.image）
        zoom_bar = QHBoxLayout()
        for label, slot in [("放大", lambda: self.image.zoom(1.25)),
                            ("缩小", lambda: self.image.zoom(1 / 1.25)),
                            ("适应窗口", self.image.reset_view)]:
            b = QPushButton(label)
            b.setFixedHeight(26)
            b.clicked.connect(slot)
            zoom_bar.addWidget(b)
        zoom_bar.addStretch()
        v.addLayout(zoom_bar)

        # 翻页栏
        page_bar = QHBoxLayout()
        self.btn_prev = QPushButton("◀ 上一页")
        self.btn_prev.setFixedHeight(26)
        self.btn_prev.clicked.connect(self._prev_page)
        self.page_label = QLabel("第 1 / 1 页")
        self.page_label.setAlignment(Qt.AlignCenter)
        self.btn_next = QPushButton("下一页 ▶")
        self.btn_next.setFixedHeight(26)
        self.btn_next.clicked.connect(self._next_page)
        page_bar.addWidget(self.btn_prev)
        page_bar.addWidget(self.page_label, 1)
        page_bar.addWidget(self.btn_next)
        v.addLayout(page_bar)

        v.addWidget(self.image, 1)

        self.info_label = QLabel("")
        self.info_label.setWordWrap(True)
        self.info_label.setStyleSheet("color:#555;")
        v.addWidget(self.info_label)

        # 翻页状态
        self._pages = 1
        self._page = 0

    def _update_page_ui(self):
        self.page_label.setText(f"第 {self._page + 1} / {self._pages} 页")
        self.btn_prev.setEnabled(self._page > 0)
        self.btn_next.setEnabled(self._page < self._pages - 1)

    def _prev_page(self):
        if self._page > 0:
            self._page -= 1
            self._update_page_ui()
            self._render_timer.start()

    def _next_page(self):
        if self._page < self._pages - 1:
            self._page += 1
            self._update_page_ui()
            self._render_timer.start()

    def show_file(self, path):
        self._path = path
        if not path or not os.path.isfile(path):
            self.image.clear()
            self._pages, self._page = 1, 0
            self._update_page_ui()
            self.info_label.setText("未选择文件")
            return
        try:
            size = os.path.getsize(path)
            doc = fitz.open(path)
            self._pages = doc.page_count
            doc.close()
            self._page = 0
            self._update_page_ui()
            self.info_label.setText(
                f"{os.path.basename(path)}\n{size/1024:.1f} KB  |  {self._pages} 页  |  缩放 {int(self.image.scale_factor()*100)}%")
        except Exception:  # noqa: BLE001
            self.info_label.setText(os.path.basename(path))
        self._render_timer.start()

    def _do_render(self):
        if not self._path or not os.path.isfile(self._path):
            return
        try:
            doc = fitz.open(self._path)
            if doc.page_count:
                idx = min(self._page, doc.page_count - 1)
                pix = doc[idx].get_pixmap(dpi=80)
                img = QImage(pix.samples, pix.width, pix.height,
                             pix.stride, QImage.Format_RGB888).copy()
                self.image.set_pixmap(QPixmap.fromImage(img))
                try:
                    self.info_label.setText(
                        f"{os.path.basename(self._path)}\n"
                f"{os.path.getsize(self._path)/1024:.1f} KB  |  {doc.page_count} 页  |  缩放 {int(self.image.scale_factor()*100)}%")
                except OSError:
                    pass
            doc.close()
        except Exception:  # noqa: BLE001
            pass

    def _open(self):
        if self._path and os.path.isfile(self._path):
            QDesktopServices.openUrl(QUrl.fromLocalFile(self._path))

    def _copy(self):
        if not self._path or not os.path.isfile(self._path):
            return
        md = QMimeData()
        md.setUrls([QUrl.fromLocalFile(self._path)])
        QApplication.clipboard().setMimeData(md)
        info(self, "已复制", f"已复制到剪贴板：\n{os.path.basename(self._path)}")

    def _more(self):
        if not self._path:
            return
        menu = QMenu(self)
        menu.addAction("在文件管理器中显示", self._show_in_folder)
        menu.exec(self.mapToGlobal(self.rect().topRight()))

    def _show_in_folder(self):
        if not self._path:
            return
        try:
            import subprocess
            subprocess.Popen(["explorer", "/select," + os.path.normpath(self._path)])
        except Exception:  # noqa: BLE001
            QDesktopServices.openUrl(QUrl.fromLocalFile(os.path.dirname(self._path)))


class MainWindow(QMainWindow):
    def __init__(self, data):
        super().__init__()
        self.data = data
        self.pending_files = []
        self.resize(1080, 720)
        self.setAcceptDrops(True)
        self._update_title()
        self._build_ui()
        self.refresh_tree()
        self.refresh_pending_list()
        self.refresh_book_status()

    def _update_title(self):
        name = os.path.basename(os.path.normpath(self.data.root))
        self.setWindowTitle(f"PDF 归档整理 - 项目：{name}")
        if hasattr(self, "statusBar"):
            self.statusBar().showMessage(f"当前项目：{name}")

    # ---------------- UI ----------------
    def _build_ui(self):
        central = QWidget()
        self.setCentralWidget(central)
        layout = QVBoxLayout(central)

        # 工具栏（不包含新建/删除科目按钮——通过右键）
        bar = QHBoxLayout()
        for label, slot in [
            ("添加 PDF…", self.on_add_files),
            ("归档到所选科目", self.on_archive_to_selected),
            ("生成总册", self.on_build_book),
            ("切换项目", self.on_switch_account),
        ]:
            b = QPushButton(label)
            b.clicked.connect(slot)
            bar.addWidget(b)
        bar.addStretch()
        bset = QPushButton("设置")
        bset.clicked.connect(self.on_settings)
        bar.addWidget(bset)
        layout.addLayout(bar)

        # 主分割：左/中/右 —— 中间再垂直分上下（待上传+已归档），右侧预览（竖长条）
        main_splitter = QSplitter(Qt.Horizontal)

        # 左侧：科目树
        left = QWidget()
        lv = QVBoxLayout(left)
        lv.addWidget(QLabel("科目树"))
        self.tree = QTreeWidget()
        self.tree.setHeaderHidden(True)
        self.tree.setContextMenuPolicy(Qt.CustomContextMenu)
        self.tree.customContextMenuRequested.connect(self._on_tree_menu)
        self.tree.currentItemChanged.connect(self._on_tree_select)
        lv.addWidget(self.tree)
        main_splitter.addWidget(left)

        # 中间：上下分（待上传 / 已归档）
        middle_splitter = QSplitter(Qt.Vertical)

        self.pending_list = QListWidget()
        self.pending_list.setSelectionMode(QAbstractItemView.SingleSelection)
        self.pending_list.setContextMenuPolicy(Qt.CustomContextMenu)
        self.pending_list.customContextMenuRequested.connect(self._on_pending_menu)
        pending_box = QGroupBox("待上传文件（本次上传预览）")
        pv = QVBoxLayout(pending_box)
        pv.addWidget(self.pending_list)
        middle_splitter.addWidget(pending_box)

        self.file_label = QLabel("当前科目：")
        self.list = QListWidget()
        self.list.setSelectionMode(QAbstractItemView.SingleSelection)
        self.list.setContextMenuPolicy(Qt.CustomContextMenu)
        self.list.customContextMenuRequested.connect(self._on_archived_menu)
        self.list.currentRowChanged.connect(self.on_preview_refresh)
        archived_box = QGroupBox("当前科目文件（已归档）")
        av = QVBoxLayout(archived_box)
        av.addWidget(self.file_label)
        av.addWidget(self.list)
        middle_splitter.addWidget(archived_box)
        middle_splitter.setSizes([180, 360])

        main_splitter.addWidget(middle_splitter)

        # 右侧：预览（竖长条）
        preview_box = QGroupBox("预览")
        prv = QVBoxLayout(preview_box)
        self.preview = PreviewPanel()
        prv.addWidget(self.preview)
        main_splitter.addWidget(preview_box)
        main_splitter.setSizes([280, 460, 340])

        layout.addWidget(main_splitter)
        self.statusBar().showMessage("就绪")

    # ---------------- 拖放（整窗口） ----------------
    def dragEnterEvent(self, event):
        if event.mimeData().hasUrls():
            event.acceptProposedAction()

    def dropEvent(self, event):
        paths = [u.toLocalFile() for u in event.mimeData().urls()
                 if u.toLocalFile().lower().endswith(".pdf")]
        if paths:
            self._add_pending_files(paths)
            event.acceptProposedAction()

    # ---------------- 待上传预览 ----------------
    def _add_pending_files(self, paths):
        for p in paths:
            ap = os.path.abspath(p)
            if ap not in self.pending_files:
                self.pending_files.append(ap)
        self.refresh_pending_list()

    def refresh_pending_list(self):
        self.pending_list.clear()
        for p in self.pending_files:
            name = os.path.basename(p)
            try:
                size = os.path.getsize(p)
            except OSError:
                size = -1
            label = f"{name}  ({size:,} B)" if size >= 0 else f"{name}  (无法访问)"
            item = QListWidgetItem(label)
            item.setData(Qt.UserRole, p)
            item.setToolTip(p)
            self.pending_list.addItem(item)

    def _on_pending_menu(self, pos):
        menu = QMenu(self)
        a1 = menu.addAction("移除选中", self.on_remove_pending)
        a2 = menu.addAction("清空", self.on_clear_pending)
        a1.setEnabled(self.pending_list.currentItem() is not None)
        a2.setEnabled(self.pending_list.count() > 0)
        menu.exec(self.pending_list.viewport().mapToGlobal(pos))

    def on_remove_pending(self):
        item = self.pending_list.currentItem()
        if not item:
            return
        p = item.data(Qt.UserRole)
        self.pending_files = [x for x in self.pending_files if x != p]
        self.refresh_pending_list()

    def on_clear_pending(self):
        self.pending_files.clear()
        self.refresh_pending_list()

    # ---------------- 科目树 ----------------
    def refresh_tree(self):
        self.tree.blockSignals(True)
        self.tree.clear()
        for m in self.data.materials:
            mitem = QTreeWidgetItem([self.data.display_of(m=m)])
            mitem.setData(0, Qt.UserRole, m)
            self.tree.addTopLevelItem(mitem)
            for c in m.companies:
                citem = QTreeWidgetItem([self.data.display_of(m=m, c=c)])
                citem.setData(0, Qt.UserRole, c)
                mitem.addChild(citem)
                for d in c.doc_types:
                    ditem = QTreeWidgetItem([self.data.display_of(m=m, c=c, d=d)])
                    ditem.setData(0, Qt.UserRole, d)
                    citem.addChild(ditem)
        self.tree.expandAll()
        self.tree.blockSignals(False)

    def _current_node(self):
        item = self.tree.currentItem()
        return item.data(0, Qt.UserRole) if item else None

    def _current_leaf(self):
        node = self._current_node()
        return node if isinstance(node, DocTypeNode) else None

    def _on_tree_select(self, current, previous):
        self._render_file_list()

    # ---------------- 当前科目文件 ----------------
    def _render_file_list(self):
        node = self._current_node()
        self.list.clear()
        if node is None:
            self.file_label.setText("当前科目：")
        elif isinstance(node, DocTypeNode):
            self.file_label.setText(f"当前科目：{self.data.display_of(d=node)}")
            for f in node.files:
                item = QListWidgetItem(f)
                item.setData(Qt.UserRole, f)
                item.setToolTip(os.path.join(self.data.raw_dir_of(node), f))
                self.list.addItem(item)
        else:
            self.file_label.setText(
                f"{self.data.display_of(c=node) if hasattr(node, 'doc_types') else self.data.display_of(m=node)}（非叶子科目）")
        # 预览刷新由 self.list.currentRowChanged 信号触发，不再此处清空

    def _selected_file(self):
        item = self.list.currentItem()
        return item.data(Qt.UserRole) if item else None

    def _swap(self, i, j):
        leaf = self._current_leaf()
        if leaf and 0 <= i < len(leaf.files) and 0 <= j < len(leaf.files):
            leaf.files[i], leaf.files[j] = leaf.files[j], leaf.files[i]
            self.data.save()
            self._render_file_list()
            self.list.setCurrentRow(j)

    def on_move_up(self):
        self._swap(self.list.currentRow(), self.list.currentRow() - 1)

    def on_move_down(self):
        self._swap(self.list.currentRow(), self.list.currentRow() + 1)

    def on_remove_file(self):
        leaf = self._current_leaf()
        fname = self._selected_file()
        if not leaf or not fname:
            return
        if confirm(self, "移除文件", f"将「{fname}」从科目中移除（磁盘文件保留）："):
            leaf.files = [f for f in leaf.files if f != fname]
            self.data.save()
            self._render_file_list()
            self.refresh_book_status()

    def on_copy_file(self):
        """复制当前选中文件到系统剪贴板（可在文件管理器粘贴）。"""
        leaf = self._current_leaf()
        fname = self._selected_file()
        if not leaf or not fname:
            return
        path = os.path.join(self.data.raw_dir_of(leaf), fname)
        if not os.path.isfile(path):
            info(self, "复制失败", f"文件不存在：{path}")
            return
        md = QMimeData()
        md.setUrls([QUrl.fromLocalFile(path)])
        QApplication.clipboard().setMimeData(md)
        info(self, "已复制", f"已复制到剪贴板：\n{path}")

    # ---------------- 预览 ----------------
    def on_preview_refresh(self, idx):
        leaf = self._current_leaf()
        if not leaf or idx is None or idx < 0 or idx >= self.list.count():
            self.preview.show_file(None)
            return
        fname = self.list.item(idx).data(Qt.UserRole)
        path = os.path.join(self.data.raw_dir_of(leaf), fname)
        self.preview.show_file(path)

    # ---------------- 归档 ----------------
    def _do_archive(self, file_paths, doc_node):
        if not file_paths or doc_node is None:
            return
        archived, duplicates = archive_files(self.data, doc_node, file_paths)
        self.data.save()
        target = self.data.display_of(d=doc_node)
        if archived and duplicates:
            DupReportDialog(duplicates, self).exec()
            info(self, "归档成功（部分）",
                 f"成功归档 {len(archived)} 份文件到「{target}」\n"
                 f"重复/无效 {len(duplicates)} 份（已跳过，详见重复清单）")
        elif archived:
            info(self, "归档成功",
                 f"成功归档 {len(archived)} 份文件到「{target}」")
        elif duplicates:
            DupReportDialog(duplicates, self).exec()
            info(self, "未归档",
                 f"没有新文件归档到「{target}」\n"
                 f"{len(duplicates)} 份文件重复或无效（已跳过）")
        self.statusBar().showMessage(
            f"归档成功 {len(archived)} 份 -> {target}"
            + (f"（重复 {len(duplicates)} 份）" if duplicates else ""))
        self.refresh_tree()
        self._render_file_list()
        self.refresh_book_status()

    def on_add_files(self):
        paths, _ = QFileDialog.getOpenFileNames(self, "选择 PDF 文件", "",
                                                "PDF 文件 (*.pdf)")
        if paths:
            self._add_pending_files(paths)

    def on_archive_to_selected(self):
        leaf = self._current_leaf()
        if leaf is None:
            info(self, "提示", "请先在左侧选择叶子科目（单据类型）。")
            return
        if not self.pending_files:
            info(self, "提示", "请先添加 PDF 文件：拖入主窗口，或点「添加 PDF…」。")
            return
        self._do_archive(list(self.pending_files), leaf)
        self.pending_files.clear()
        self.refresh_pending_list()

    # ---------------- 科目树右键（保留新建/重命名/删除） ----------------
    def _on_tree_menu(self, pos):
        item = self.tree.itemAt(pos)
        node = item.data(0, Qt.UserRole) if item else None
        menu = QMenu(self)
        if node is None:
            menu.addAction("新建材料", self._new_material)
        elif hasattr(node, "companies"):
            menu.addAction("新建公司", lambda: self._new_company(node))
            menu.addAction("上移", lambda: self._move_subject(node, -1))
            menu.addAction("下移", lambda: self._move_subject(node, 1))
            menu.addAction("重命名", lambda: self._rename(node, "材料"))
            menu.addAction("删除", lambda: self._delete_subject(node, "材料"))
        elif hasattr(node, "doc_types"):
            menu.addAction("新建单据类型", lambda: self._new_doc_type(node))
            menu.addAction("上移", lambda: self._move_subject(node, -1))
            menu.addAction("下移", lambda: self._move_subject(node, 1))
            menu.addAction("重命名", lambda: self._rename(node, "公司"))
            menu.addAction("删除", lambda: self._delete_subject(node, "公司"))
        else:
            menu.addAction("上移", lambda: self._move_subject(node, -1))
            menu.addAction("下移", lambda: self._move_subject(node, 1))
            menu.addAction("重命名", lambda: self._rename(node, "单据类型"))
            menu.addAction("删除", lambda: self._delete_subject(node, "科目"))
        menu.exec(self.tree.viewport().mapToGlobal(pos))

    def _move_subject(self, node, delta):
        """同级上移(-1)/下移(+1)，子节点随父整体移动。"""
        if hasattr(node, "companies"):
            lst = self.data.materials
        elif hasattr(node, "doc_types"):
            lst = None
            for m in self.data.materials:
                if node in m.companies:
                    lst = m.companies
                    break
        else:
            lst = None
            for m in self.data.materials:
                for c in m.companies:
                    if node in c.doc_types:
                        lst = c.doc_types
                        break
                if lst is not None:
                    break
        if lst is None:
            return
        i = lst.index(node)
        j = i + delta
        if not (0 <= j < len(lst)):
            return
        lst[i], lst[j] = lst[j], lst[i]
        self.data.save()
        self.refresh_tree()
        self._select_node_in_tree(node)
        self.refresh_book_status()  # 顺序影响总册目录，自动重建

    def _select_node_in_tree(self, node):
        """在重建后的树中选中指定节点。"""
        def find(items):
            for it in items:
                if it.data(0, Qt.UserRole) is node:
                    return it
                r = find([it.child(k) for k in range(it.childCount())])
                if r is not None:
                    return r
            return None
        items = [self.tree.topLevelItem(k) for k in range(self.tree.topLevelItemCount())]
        it = find(items)
        if it is not None:
            self.tree.setCurrentItem(it)
            self.tree.scrollToItem(it)

    # ---------------- 已归档文件右键 ----------------
    def _on_archived_menu(self, pos):
        leaf = self._current_leaf()
        has_file = self._selected_file() is not None
        menu = QMenu(self)
        a_up = menu.addAction("↑ 上移", self.on_move_up)
        a_dn = menu.addAction("↓ 下移", self.on_move_down)
        a_rm = menu.addAction("移除文件", self.on_remove_file)
        a_cp = menu.addAction("复制", self.on_copy_file)
        for a in (a_up, a_dn, a_rm, a_cp):
            a.setEnabled(leaf is not None and has_file)
        menu.exec(self.list.viewport().mapToGlobal(pos))

    def _new_material(self):
        name = input_text(self, "新建材料", "材料名称：")
        if not name:
            return
        if self.data.find_material(name):
            info(self, "提示", f"材料「{name}」已存在。")
            return
        from ..core.data import MaterialNode
        node = MaterialNode(number=self.data.next_material_number(), name=name)
        self.data.materials.append(node)
        self.data.save()
        self.refresh_tree()

    def _new_company(self, material):
        name = input_text(self, "新建公司", f"在「{material.name}」下新建公司名称：")
        if not name:
            return
        from ..core.data import CompanyNode
        node = CompanyNode(number=self.data.next_company_number(material), name=name)
        material.companies.append(node)
        self.data.save()
        self.refresh_tree()

    def _new_doc_type(self, company):
        from ..core.data import DOC_TYPES, DocTypeNode
        existing = {d.name for d in company.doc_types}
        avail = [t for t in DOC_TYPES if t not in existing]
        if not avail:
            info(self, "提示", "该公司下三种单据类型均已存在。")
            return
        from PySide6.QtWidgets import QInputDialog
        name, ok = QInputDialog.getItem(self, "新建单据类型",
                                        f"在「{company.name}」下选择单据类型：",
                                        avail, 0, False)
        if not ok:
            return
        node = DocTypeNode(number=self.data.next_doc_number(company), name=name)
        company.doc_types.append(node)
        self.data.save()
        self.refresh_tree()

    def _rename(self, node, kind):
        name = input_text(self, f"重命名{kind}", f"新的{kind}名称：", node.name)
        if not name or name == node.name:
            return
        node.name = name
        self.data.save()
        self.refresh_tree()

    def _delete_subject(self, node, kind):
        if confirm(self, f"删除{kind}", f"确定删除「{node.name}」？\n\n其下科目与文件列表将被移除，磁盘 PDF 文件保留不删除。"):
            self._remove_node(node)
            self.data.save()
            self.refresh_tree()

    def _remove_node(self, node):
        if hasattr(node, "companies"):
            self.data.materials = [m for m in self.data.materials if m is not node]
        elif hasattr(node, "doc_types"):
            for m in self.data.materials:
                m.companies = [c for c in m.companies if c is not node]
        else:
            for m in self.data.materials:
                for c in m.companies:
                    c.doc_types = [d for d in c.doc_types if d is not node]

    # ---------------- 总册 / 设置 ----------------
    def on_switch_account(self):
        from .dialogs import AccountPickerDialog
        app_root = os.path.dirname(os.path.normpath(self.data.root))
        self.data.save()
        dlg = AccountPickerDialog(app_root, self)
        if dlg.exec():
            self.data = dlg.selected_data()
            self._update_title()
            self.refresh_tree()
            self._render_file_list()
            self.refresh_pending_list()
            self.refresh_book_status()
            info(self, "切换项目",
                 f"已切换到项目：{os.path.basename(os.path.normpath(self.data.root))}")

    def on_build_book(self):
        return self.refresh_book_status(force=True)

    def refresh_book_status(self, force=False):
        try:
            stats = build_book(self.data)
            self.statusBar().showMessage(
                f"总栏：{stats['book']} ｜ 共 {stats['pages']} 页 ｜ 科目 {stats['entries']} 个 ｜ 文件 {stats['files']} 个 ｜ 已生成"
                if False else
                f"总册：{stats['book']} ｜ 共 {stats['pages']} 页 ｜ 科目 {stats['entries']} 个 ｜ 文件 {stats['files']} 个 ｜ 已生成")
            return stats
        except Exception as e:  # noqa: BLE001
            self.statusBar().showMessage(f"总册生成失败：{e}")

    def on_settings(self):
        dlg = SettingsDialog(self.data, self)
        if dlg.exec():
            new_root = dlg.root()
            imported = False
            if dlg.import_path:
                imported = self._import_appdata(dlg.import_path)
            if new_root and new_root != self.data.root:
                self._switch_root(new_root)
                self.data.save()
                self.refresh_tree()
                self.refresh_book_status()

    def _switch_root(self, new_root):
        import os as _os
        from ..core.data import AppData
        new_data_path = _os.path.join(new_root, "应用数据.json")
        if _os.path.exists(new_data_path):
            nd = AppData.load(new_root)
            self.data.materials = nd.materials
            self.data.set_root(new_root)
            info(self, "设置", f"已切换到：{new_root}\n检测到该目录已有应用数据，已自动读取恢复。")
        else:
            self.data.set_root(new_root)
            info(self, "设置", f"归档根目录已改为：{new_root}")

    def _import_appdata(self, json_path):
        try:
            from ..core.data import AppData
            restored = AppData.import_from(json_path)
            self.data.materials = restored.materials
            self.data.set_root(restored.root)
            self.data.save()
            info(self, "导入成功",
                 f"已从 {json_path} 恢复 {len(restored.materials)} 个材料科目。\n"
                 f"归档根目录已切换为：{restored.root}")
            return True
        except Exception as e:  # noqa: BLE001
            info(self, "导入失败", f"无法导入：{e}")
            return False