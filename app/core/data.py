# -*- coding: utf-8 -*-
"""数据模型：科目树（材料→公司→单据类型）、文件顺序、设置；json 持久化。

编号规则：存储在节点上，新增按同级最大序号 +1，删除不重排。

项目模型（类会计软件）：应用根目录下的每个子目录 = 一个项目，
子目录内含独立的 应用数据.json + 原始件/ + 成册/。
"""
import json
import os
import shutil
from dataclasses import dataclass, field

DOC_TYPES = ["合同", "发票", "对账单"]
DATA_FILE = "应用数据.json"
RAW_DIR = "原始件"
BOOK_DIR = "成册"
BOOK_NAME = "归档总册.pdf"
DATA_VERSION = 1  # 数据文件格式版本，未来结构升级时用于迁移


def _last_seg(number):
    return int(str(number).rsplit(".", 1)[-1])


# ==================== 项目管理（模块级） ====================
def account_names(root):
    """扫描 root 下所有含 应用数据.json 的子目录，返回项目名列表（排序）。"""
    if not os.path.isdir(root):
        return []
    names = []
    for d in os.listdir(root):
        p = os.path.join(root, d)
        if os.path.isdir(p) and os.path.exists(os.path.join(p, DATA_FILE)):
            names.append(d)
    return sorted(names)


def create_account(root, name):
    """新建项目（空科目树），返回其 AppData。"""
    adir = os.path.join(root, name)
    os.makedirs(adir, exist_ok=True)
    data = AppData(adir)
    data.save()
    return data


def migrate_legacy(root):
    """旧结构迁移：应用数据.json 直接放在 root 下时，自动迁移为项目子目录。

    移动 应用数据.json / 原始件 / 成册 到 root/<根目录名>/，并更新 root 字段。
    返回项目名；无需迁移返回 None。
    """
    legacy = os.path.join(root, DATA_FILE)
    if not os.path.exists(legacy):
        return None
    if account_names(root):
        return None  # 已有项目结构，不重复迁移
    name = os.path.basename(os.path.normpath(root)) or "默认项目"
    adir = os.path.join(root, name)
    os.makedirs(adir, exist_ok=True)
    for item in (DATA_FILE, RAW_DIR, BOOK_DIR):
        src = os.path.join(root, item)
        if os.path.exists(src):
            shutil.move(src, os.path.join(adir, item))
    # 读取迁移过去的 json（保留科目数据），再更新 root 并保存
    data = AppData.load(adir)
    data.set_root(adir)
    data.save()
    return name


def rename_account(root, old, new):
    """重命名项目（目录 + root 字段）。返回 (ok, err)。"""
    src = os.path.join(root, old)
    dst = os.path.join(root, new)
    if not os.path.isdir(src):
        return False, "项目不存在"
    if old != new and os.path.exists(dst):
        return False, "名称已存在"
    os.rename(src, dst)
    data = AppData(dst)
    data.set_root(dst)
    data.save()
    return True, None


def delete_account(root, name):
    """删除项目（连同其全部数据）。返回 (ok, err)。"""
    adir = os.path.join(root, name)
    if not os.path.isdir(adir):
        return False, "项目不存在"
    if not os.path.exists(os.path.join(adir, DATA_FILE)):
        return False, "不是项目目录"
    shutil.rmtree(adir)
    return True, None


@dataclass(eq=False)
class DocTypeNode:
    number: str
    name: str
    files: list = field(default_factory=list)  # 有序文件名（即用户排序结果）

    def to_dict(self):
        return {"number": self.number, "name": self.name, "files": list(self.files)}

    @classmethod
    def from_dict(cls, d):
        return cls(number=str(d["number"]), name=d["name"], files=list(d.get("files", [])))


@dataclass(eq=False)
class CompanyNode:
    number: str
    name: str
    doc_types: list = field(default_factory=list)  # [DocTypeNode]

    def to_dict(self):
        return {"number": self.number, "name": self.name,
                "doc_types": [d.to_dict() for d in self.doc_types]}

    @classmethod
    def from_dict(cls, d):
        return cls(number=str(d["number"]), name=d["name"],
                   doc_types=[DocTypeNode.from_dict(x) for x in d.get("doc_types", [])])


@dataclass(eq=False)
class MaterialNode:
    number: str
    name: str
    companies: list = field(default_factory=list)  # [CompanyNode]

    def to_dict(self):
        return {"number": self.number, "name": self.name,
                "companies": [c.to_dict() for c in self.companies]}

    @classmethod
    def from_dict(cls, d):
        return cls(number=str(d["number"]), name=d["name"],
                   companies=[CompanyNode.from_dict(x) for x in d.get("companies", [])])


class AppData:
    def __init__(self, root):
        self.root = root
        self.materials = []  # [MaterialNode]
        self.data_path = os.path.join(root, DATA_FILE)

    # ---------- 持久化 ----------
    def to_dict(self):
        return {"version": DATA_VERSION, "root": self.root,
                "materials": [m.to_dict() for m in self.materials]}

    def save(self):
        os.makedirs(self.root, exist_ok=True)
        # 原子写：先写临时文件再替换，避免崩溃损坏既有数据
        tmp = self.data_path + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(self.to_dict(), f, ensure_ascii=False, indent=2)
        os.replace(tmp, self.data_path)

    @classmethod
    def load(cls, root):
        data = cls(root)
        path = os.path.join(root, DATA_FILE)
        if os.path.exists(path):
            with open(path, encoding="utf-8") as f:
                d = json.load(f)
            # 以传入目录为准：无视 json 里可能过期的绝对 root
            # （项目被移动/拷贝后，旧路径会指向错误位置）
            for m in d.get("materials", []) or []:
                data.materials.append(MaterialNode.from_dict(m))
        return data

    @classmethod
    def import_from(cls, json_path):
        """从指定 应用数据.json 恢复数据（科目树）。

        根目录以 json 所在目录为准（原始件/成册 与其同级），
        避免恢复后仍指向旧的绝对路径。
        """
        with open(json_path, encoding="utf-8") as f:
            d = json.load(f)
        root = os.path.dirname(os.path.abspath(json_path))
        data = cls(root)
        data.materials = [MaterialNode.from_dict(m) for m in d.get("materials", []) or []]
        return data

    # ---------- 路径 ----------
    def raw_dir_of(self, doc_node):
        return os.path.join(self.root, RAW_DIR, doc_node.number)

    @property
    def book_path(self):
        return os.path.join(self.root, BOOK_DIR, BOOK_NAME)

    def set_root(self, root):
        self.root = root
        self.data_path = os.path.join(root, DATA_FILE)

    # ---------- 编号生成 ----------
    def next_material_number(self):
        n = max([_last_seg(m.number) for m in self.materials], default=0) + 1
        return str(n)

    def next_company_number(self, material):
        n = max([_last_seg(c.number) for c in material.companies], default=0) + 1
        return f"{material.number}.{n}"

    def next_doc_number(self, company):
        n = max([_last_seg(d.number) for d in company.doc_types], default=0) + 1
        return f"{company.number}.{n}"

    # ---------- 查找 ----------
    def find_material(self, name):
        for m in self.materials:
            if m.name == name:
                return m
        return None

    def find_doc_by_number(self, number):
        """返回 (material, company, doc_node) 或 (None,None,None)。"""
        for m in self.materials:
            for c in m.companies:
                for d in c.doc_types:
                    if d.number == number:
                        return m, c, d
        return None, None, None

    # ---------- 目录同步：外部放入的文件自动纳入，保留用户顺序 ----------
    def sync_files(self):
        for m in self.materials:
            for c in m.companies:
                for d in c.doc_types:
                    raw = self.raw_dir_of(d)
                    if not os.path.isdir(raw):
                        d.files = []
                        continue
                    disk = [f for f in os.listdir(raw)
                            if f.lower().endswith(".pdf")
                            and os.path.isfile(os.path.join(raw, f))]
                    ordered = [f for f in d.files if f in disk]
                    new = [f for f in disk if f not in ordered]
                    new.sort(key=lambda f: os.path.getmtime(os.path.join(raw, f)))
                    d.files = ordered + new

    # ---------- 科目显示 ----------
    def display_of(self, m=None, c=None, d=None):
        if d is not None:
            if m is None or c is None:
                m, c, _ = self.find_doc_by_number(d.number)
            return f"{d.number} {m.name}-{c.name}-{d.name}"
        if c is not None:
            return f"{c.number} {c.name}"
        if m is not None:
            return f"{m.number} {m.name}"
        return ""

    @staticmethod
    def doc_type_exists(company, name):
        return any(d.name == name for d in company.doc_types)
