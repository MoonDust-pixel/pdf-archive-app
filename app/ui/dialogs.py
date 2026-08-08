# -*- coding: utf-8 -*-
"""对话框：科目树选择器、重复文件清单、设置、项目选择。"""
import json
import os

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (QDialog, QDialogButtonBox, QFileDialog, QHBoxLayout,
                               QInputDialog, QLabel, QLineEdit, QListWidget,
                               QListWidgetItem, QMessageBox, QPushButton,
                               QTreeWidget, QTreeWidgetItem, QVBoxLayout)

from ..core.data import DOC_TYPES, DocTypeNode


def _set_item_userrole(item, node):
    item.setData(0, Qt.UserRole, node)


class SubjectPickerDialog(QDialog):
    """科目树选择器：只允许选择叶子科目（单据类型）。"""

    def __init__(self, data, parent=None):
        super().__init__(parent)
        self.data = data
        self._selected = None
        self.setWindowTitle("选择归档科目")
        self.resize(420, 480)

        layout = QVBoxLayout(self)
        layout.addWidget(QLabel("请选择目标科目（只能选择叶子科目）："))

        self.tree = QTreeWidget()
        self.tree.setHeaderHidden(True)
        self.tree.itemDoubleClicked.connect(self._on_double_click)
        layout.addWidget(self.tree)

        btns = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        btns.accepted.connect(self._on_ok)
        btns.rejected.connect(self.reject)
        layout.addWidget(btns)

        self._build()

    def _build(self):
        self.tree.clear()
        for m in self.data.materials:
            mitem = QTreeWidgetItem([self.data.display_of(m=m)])
            _set_item_userrole(mitem, m)
            self.tree.addTopLevelItem(mitem)
            for c in m.companies:
                citem = QTreeWidgetItem([self.data.display_of(m=m, c=c)])
                _set_item_userrole(citem, c)
                mitem.addChild(citem)
                for d in c.doc_types:
                    ditem = QTreeWidgetItem([self.data.display_of(m=m, c=c, d=d)])
                    _set_item_userrole(ditem, d)
                    citem.addChild(ditem)
        self.tree.expandAll()

    def _on_double_click(self, item, column):
        node = item.data(0, Qt.UserRole)
        if isinstance(node, DocTypeNode):
            self._selected = node
            self.accept()

    def _on_ok(self):
        item = self.tree.currentItem()
        if item is None:
            QMessageBox.information(self, "提示", "请先选择科目。")
            return
        node = item.data(0, Qt.UserRole)
        if not isinstance(node, DocTypeNode):
            QMessageBox.information(self, "提示", "请选择叶子科目（单据类型）。")
            return
        self._selected = node
        self.accept()

    def selected(self):
        return self._selected


class DupReportDialog(QDialog):
    """已跳过文件清单（重复/无效等）。"""

    def __init__(self, skipped, parent=None):
        super().__init__(parent)
        self.setWindowTitle("已跳过的文件")
        self.resize(520, 360)
        layout = QVBoxLayout(self)
        layout.addWidget(QLabel(f"以下 {len(skipped)} 个文件被跳过（重复/非PDF/无效）："))
        lst = QListWidget()
        for d in skipped:
            reason = d.get("reason", "重复")
            lst.addItem(f"{d['name']}  [{reason}]  <- {d['file']}")
        layout.addWidget(lst)
        btns = QDialogButtonBox(QDialogButtonBox.Ok)
        btns.accepted.connect(self.accept)
        layout.addWidget(btns)


class SettingsDialog(QDialog):
    """设置：归档根目录 + 导入应用数据（恢复旧数据）。"""

    def __init__(self, data, parent=None):
        super().__init__(parent)
        self.data = data
        self.import_path = None  # 用户选择的 应用数据.json 路径
        self.setWindowTitle("设置")
        self.resize(520, 190)
        layout = QVBoxLayout(self)
        layout.addWidget(QLabel("归档根目录："))

        row = QHBoxLayout()
        self.root_edit = QLineEdit(data.root)
        row.addWidget(self.root_edit)
        btn = QPushButton("浏览…")
        btn.clicked.connect(self._browse)
        row.addWidget(btn)
        layout.addLayout(row)

        row2 = QHBoxLayout()
        self.btn_import = QPushButton("导入应用数据…")
        self.btn_import.clicked.connect(self._pick_import)
        row2.addWidget(self.btn_import)
        row2.addStretch()
        layout.addLayout(row2)
        layout.addWidget(QLabel("提示：选择旧的「应用数据.json」可恢复之前的科目与排序数据。"))

        btns = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        btns.accepted.connect(self.accept)
        btns.rejected.connect(self.reject)
        layout.addWidget(btns)

    def _browse(self):
        d = QFileDialog.getExistingDirectory(self, "选择归档根目录", self.root_edit.text())
        if d:
            self.root_edit.setText(d)

    def _pick_import(self):
        path, _ = QFileDialog.getOpenFileName(self, "选择应用数据文件", "",
                                              "应用数据 (*.json)")
        if not path:
            return
        try:
            with open(path, encoding="utf-8") as f:
                d = json.load(f)
            if "materials" not in d or not isinstance(d["materials"], list):
                raise ValueError("文件缺少 materials 字段")
        except Exception as e:  # noqa: BLE001
            QMessageBox.warning(self, "导入失败", f"无法解析该文件，请选择有效的「应用数据.json」。\n{e}")
            self.import_path = None
            return
        self.import_path = path
        QMessageBox.information(self, "已选择导入", "已选择导入文件，点击「确定」后恢复数据。")

    def root(self):
        return self.root_edit.text().strip()


def input_text(parent, title, label, default=""):
    text, ok = QInputDialog.getText(parent, title, label, text=default)
    return text.strip() if ok else None


def confirm(parent, title, text):
    return QMessageBox.question(parent, title, text,
                                QMessageBox.Yes | QMessageBox.No) == QMessageBox.Yes


def info(parent, title, text):
    QMessageBox.information(parent, title, text)


class AccountPickerDialog(QDialog):
    """项目选择对话框（类会计软件）：列表 + 新建/重命名/删除 + 确定进入。"""

    def __init__(self, root, parent=None):
        super().__init__(parent)
        self.root = root
        self._data = None
        self.setWindowTitle("选择项目")
        self.resize(460, 400)
        layout = QVBoxLayout(self)
        layout.addWidget(QLabel(f"归档根目录：{root}"))

        self.list = QListWidget()
        self.list.itemDoubleClicked.connect(lambda _item: self._on_ok())
        layout.addWidget(self.list)

        btn_row = QHBoxLayout()
        for label, slot in [
            ("新建项目", self._new),
            ("重命名", self._rename),
            ("删除项目", self._delete),
        ]:
            b = QPushButton(label)
            b.clicked.connect(slot)
            btn_row.addWidget(b)
        btn_row.addStretch()
        layout.addLayout(btn_row)

        btns = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        btns.accepted.connect(self._on_ok)
        btns.rejected.connect(self.reject)
        layout.addWidget(btns)

        self._refresh()

    # ---------- 列表 ----------
    def _refresh(self, select=None):
        from ..core.data import account_names
        self.list.clear()
        for name in account_names(self.root):
            item = QListWidgetItem(name)
            item.setData(Qt.UserRole, name)
            self.list.addItem(item)
            if select and name == select:
                self.list.setCurrentItem(item)

    def _current_name(self):
        item = self.list.currentItem()
        return item.data(Qt.UserRole) if item else None

    # ---------- 管理 ----------
    def _new(self):
        from ..core.data import create_account
        name = input_text(self, "新建项目", "项目名称：")
        if not name:
            return
        if os.path.exists(os.path.join(self.root, name)):
            QMessageBox.warning(self, "提示", "该名称已存在。")
            return
        create_account(self.root, name)
        self._refresh(select=name)
        self._data = None

    def _rename(self):
        from ..core.data import rename_account
        old = self._current_name()
        if not old:
            QMessageBox.information(self, "提示", "请先选择一个项目。")
            return
        new = input_text(self, "重命名项目", "新的项目名称：", old)
        if not new or new == old:
            return
        ok, err = rename_account(self.root, old, new)
        if not ok:
            QMessageBox.warning(self, "重命名失败", err)
            return
        self._refresh(select=new)
        self._data = None

    def _delete(self):
        from ..core.data import delete_account
        name = self._current_name()
        if not name:
            QMessageBox.information(self, "提示", "请先选择一个项目。")
            return
        if not confirm(self, "删除项目",
                       f"确定删除项目「{name}」？\n\n"
                       f"将删除该项目的全部数据（科目、原始件、总册），不可恢复！"):
            return
        ok, err = delete_account(self.root, name)
        if not ok:
            QMessageBox.warning(self, "删除失败", err)
        self._refresh()
        self._data = None

    # ---------- 进入 ----------
    def _on_ok(self):
        from ..core.data import AppData
        name = self._current_name()
        if not name:
            QMessageBox.information(self, "提示", "请选择一个项目。")
            return
        data = AppData.load(os.path.join(self.root, name))
        data.sync_files()
        data.save()
        self._data = data
        self.accept()

    def selected_data(self):
        return self._data
