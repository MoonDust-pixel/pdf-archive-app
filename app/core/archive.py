# -*- coding: utf-8 -*-
"""归档逻辑：查重（文件名+大小）、移动文件到科目目录、更新科目文件列表。"""
import os
import shutil

from .data import RAW_DIR


def _existing_set(raw_dir):
    result = set()
    if os.path.isdir(raw_dir):
        for f in os.listdir(raw_dir):
            p = os.path.join(raw_dir, f)
            if os.path.isfile(p):
                result.add((f, os.path.getsize(p)))
    return result


def _unique_dst(raw_dir, name):
    dst = os.path.join(raw_dir, name)
    if not os.path.exists(dst):
        return dst
    stem, ext = os.path.splitext(name)
    i = 1
    while os.path.exists(os.path.join(raw_dir, f"{stem}_{i}{ext}")):
        i += 1
    return os.path.join(raw_dir, f"{stem}_{i}{ext}")


def archive_files(data, doc_node, file_paths):
    """把 file_paths 归档到 doc_node 科目。

    返回 (archived, duplicates)：
      archived   [归档后的绝对路径]
      duplicates [{file, name, size}] 同名同大小跳过
    """
    raw = data.raw_dir_of(doc_node)
    os.makedirs(raw, exist_ok=True)
    existing = _existing_set(raw)
    archived, duplicates = [], []
    for fp in file_paths:
        fp = os.path.abspath(fp)
        if not os.path.isfile(fp):
            duplicates.append({"file": fp, "name": os.path.basename(fp), "size": -1,
                               "reason": "文件不存在"})
            continue
        if not fp.lower().endswith(".pdf"):
            duplicates.append({"file": fp, "name": os.path.basename(fp), "size": -1,
                               "reason": "非 PDF"})
            continue
        name = os.path.basename(fp)
        size = os.path.getsize(fp)
        if (name, size) in existing:
            duplicates.append({"file": fp, "name": name, "size": size, "reason": "重复"})
            continue
        dst = _unique_dst(raw, name)
        shutil.move(fp, dst)
        existing.add((os.path.basename(dst), os.path.getsize(dst)))
        archived.append(dst)
        # 同步到科目文件列表（追加到末尾）
        dst_name = os.path.basename(dst)
        if dst_name not in doc_node.files:
            doc_node.files.append(dst_name)
    return archived, duplicates
