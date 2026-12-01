# -*- coding: utf-8 -*-
"""lab_ingest：.doc → .docx（Word COM），素材 zip 解压到 job/materials。"""
import os
import subprocess
import sys
import zipfile

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from lab_common import run  # noqa: E402

PS_SAVE = r"""
param([string]$src,[string]$dst)
$ErrorActionPreference = 'Stop'
$word = New-Object -ComObject Word.Application
$word.Visible = $false
$word.DisplayAlerts = 0
try {
  $doc = $word.Documents.Open($src, $false, $true)
  $doc.SaveAs([ref]$dst, [ref]16)
  $doc.Close($false)
} finally {
  $word.Quit()
}
"""


def convert_doc(src, job_dir):
    stem = os.path.splitext(os.path.basename(src))[0]
    out = os.path.join(job_dir, "originals", stem + ".docx")
    os.makedirs(os.path.dirname(out), exist_ok=True)
    ps1 = os.path.join(job_dir, "convert-doc.ps1")
    with open(ps1, "w", encoding="ascii") as f:
        f.write(PS_SAVE)
    proc = subprocess.run(
        ["powershell.exe", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", ps1, src, out],
        capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=180,
    )
    if proc.returncode != 0 or not os.path.exists(out):
        raise RuntimeError(f".doc 转换失败：{proc.stderr.strip()[:400]}")
    return out


def extract_zip(src, job_dir):
    stem = os.path.splitext(os.path.basename(src))[0]
    target = os.path.join(job_dir, "materials", stem)
    os.makedirs(target, exist_ok=True)
    extracted = []
    with zipfile.ZipFile(src) as z:
        for info in z.infolist():
            name = os.path.normpath(info.filename)
            if name.startswith("..") or os.path.isabs(name):
                continue
            z.extract(info, target)
            extracted.append(name)
    return target, extracted


def handler(req):
    src = req["file"]
    job_dir = req["jobDir"]
    result = {"convertedPath": "", "materialsDir": "", "extracted": []}
    lower = src.lower()
    if lower.endswith(".doc"):
        result["convertedPath"] = convert_doc(src, job_dir)
    elif lower.endswith(".zip"):
        target, extracted = extract_zip(src, job_dir)
        result["materialsDir"] = target
        result["extracted"] = extracted
    return result


if __name__ == "__main__":
    raise SystemExit(run(handler))
