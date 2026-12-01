# -*- coding: utf-8 -*-
"""lab_archive：把 job 产物归档到 已完成/，打包源码 zip，追加 index.jsonl，清理收件箱。"""
import json
import os
import shutil
import sys
import zipfile

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from lab_common import run  # noqa: E402


def rel(path, workspace):
    try:
        return os.path.relpath(path, workspace)
    except ValueError:
        return path


def copy_tree_files(src, dst):
    """把 src 下的文件（不含目录层级以外的包装文件夹）复制到 dst，保持相对结构。"""
    os.makedirs(dst, exist_ok=True)
    for name in os.listdir(src):
        s = os.path.join(src, name)
        d = os.path.join(dst, name)
        if os.path.isdir(s):
            shutil.copytree(s, d, dirs_exist_ok=True)
        else:
            shutil.copy2(s, d)


def make_zip(src_dir, zip_path):
    with zipfile.ZipFile(zip_path, "w", zipfile.ZIP_DEFLATED) as z:
        for root, _dirs, files in os.walk(src_dir):
            for name in files:
                full = os.path.join(root, name)
                arc = os.path.relpath(full, src_dir)
                z.write(full, arc)


def unique_path(path):
    """目标已存在时在扩展名前加 _2、_3…，绝不覆盖或删除已有文件。"""
    if not os.path.exists(path):
        return path
    stem, ext = os.path.splitext(path)
    n = 2
    while os.path.exists(f"{stem}_{n}{ext}"):
        n += 1
    return f"{stem}_{n}{ext}"


def handler(req):
    job_dir = req["jobDir"]
    workspace = req["workspace"]
    done_dir = req["doneDir"]
    job_name = req["jobName"]
    course = req["course"]
    lab_no = req["labNo"]
    job_id = req["jobId"]
    docx_path = req.get("docxPath")
    preview_path = req.get("previewPath")
    zip_name = req["zipName"]
    originals_name = req["originalsName"]
    inbox_files = req.get("inboxFiles") or []
    problems = req.get("problems") or 0

    if not docx_path or not os.path.exists(docx_path):
        raise FileNotFoundError(f"成品 docx 不存在：{docx_path}")

    os.makedirs(done_dir, exist_ok=True)
    archive_dir = unique_path(os.path.join(done_dir, job_name))
    os.makedirs(archive_dir, exist_ok=True)

    # 1. 成品 docx 放 已完成 根下，重名时加计数
    final_docx = unique_path(os.path.join(done_dir, os.path.basename(docx_path)))
    if os.path.abspath(final_docx) != os.path.abspath(docx_path):
        shutil.copy2(docx_path, final_docx)

    # 2. 原始素材
    originals_src = os.path.join(job_dir, "originals")
    originals_dst = unique_path(os.path.join(done_dir, originals_name))
    if os.path.isdir(originals_src) and os.listdir(originals_src):
        copy_tree_files(originals_src, originals_dst)

    # 3. 源码目录 + zip
    code_src = os.path.join(job_dir, "code")
    zip_path = ""
    if os.path.isdir(code_src) and os.listdir(code_src):
        copy_tree_files(code_src, archive_dir)
        zip_path = unique_path(os.path.join(done_dir, zip_name))
        make_zip(code_src, zip_path)

    # 4. 效果图
    preview = ""
    if preview_path and os.path.exists(preview_path):
        preview = unique_path(os.path.join(done_dir, f"{job_name}_效果图.png"))
        shutil.copy2(preview_path, preview)

    index_line = {
        "jobId": job_id,
        "course": course,
        "labNo": lab_no,
        "title": job_name,
        "jobName": job_name,
        "problems": problems,
        "docx": rel(final_docx, workspace),
        "zip": rel(zip_path, workspace) if zip_path else "",
        "preview": rel(preview, workspace) if preview else "",
        "originalsDir": rel(originals_dst, workspace) if os.path.isdir(originals_dst) else "",
        "archivedAt": __import__("datetime").datetime.now().astimezone().isoformat(timespec="seconds"),
        "status": "ok",
    }
    index_file = os.path.join(done_dir, "index.jsonl")
    rows = []
    if os.path.exists(index_file):
        with open(index_file, encoding="utf-8") as f:
            for line in f:
                line = line.strip()
                if not line:
                    continue
                try:
                    row = json.loads(line)
                except json.JSONDecodeError:
                    continue
                if row.get("jobId") != job_id:
                    rows.append(row)
    rows.append(index_line)
    with open(index_file, "w", encoding="utf-8") as f:
        for row in rows:
            f.write(json.dumps(row, ensure_ascii=False) + "\n")

    # 5. 清理收件箱里的原文件（只在确实已归档后）
    cleared = []
    for path in inbox_files:
        if path and os.path.exists(path) and os.path.isfile(path):
            os.remove(path)
            cleared.append(path)

    return {
        "dir": archive_dir,
        "files": {
            "docx": final_docx,
            "zip": zip_path,
            "preview": preview,
            "originalsDir": originals_dst if os.path.isdir(originals_dst) else "",
        },
        "indexLine": index_line,
        "cleared": cleared,
    }


if __name__ == "__main__":
    raise SystemExit(run(handler))
