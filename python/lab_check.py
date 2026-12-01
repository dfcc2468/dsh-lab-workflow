# -*- coding: utf-8 -*-
"""lab_check：docx → PDF（Word COM）→ 逐页 PNG（pymupdf）→ 自动排版检测。"""
import json
import os
import subprocess
import sys

import pymupdf

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from lab_common import run  # noqa: E402

PS_SCRIPT = r"""
param([string]$src,[string]$dst)
$ErrorActionPreference = 'Stop'
$word = New-Object -ComObject Word.Application
$word.Visible = $false
$word.DisplayAlerts = 0
try {
  $doc = $word.Documents.Open($src, $false, $true)
  $doc.SaveAs([ref]$dst, [ref]17)
  $doc.Close($false)
} finally {
  $word.Quit()
}
"""


def export_pdf(docx_path, pdf_path, work_dir):
    ps1 = os.path.join(work_dir, "export-pdf.ps1")
    with open(ps1, "w", encoding="ascii") as f:
        f.write(PS_SCRIPT)
    proc = subprocess.run(
        ["powershell.exe", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", ps1, docx_path, pdf_path],
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=180,
    )
    if proc.returncode != 0 or not os.path.exists(pdf_path):
        raise RuntimeError(f"Word 导出 PDF 失败：{proc.stderr.strip()[:500]}")
    return pdf_path


def text_blocks(page):
    return [b for b in page.get_text("blocks") if b[6] == 0]


def detect(pdf, pages_dir, dpi):
    issues = []
    pages = []
    for number, page in enumerate(pdf, start=1):
        text = page.get_text().strip()
        images = page.get_image_info()
        try:
            pix = page.get_pixmap(dpi=dpi)
            png = os.path.join(pages_dir, f"p{number}.png")
            pix.save(png)
        except Exception:  # noqa: BLE001
            png = ""

        blocks = text_blocks(page)
        pages.append({
            "pageNo": number,
            "png": png,
            "textLen": len(text),
            "images": len(images),
        })

        if not text and not images:
            issues.append({"kind": "blank-page", "page": number, "severity": "error", "detail": "空白页"})
        for info in images:
            box = info.get("bbox")
            if box and (box[3] - box[1]) > page.rect.height * 0.85:
                issues.append({
                    "kind": "image-too-tall",
                    "page": number,
                    "severity": "error",
                    "detail": f"图片高度 {box[3] - box[1]:.0f}pt 超过页高 85%",
                })
        if blocks and number < pdf.page_count:
            last_y = max(b[3] for b in blocks)
            if last_y < page.rect.height * 0.45:
                issues.append({
                    "kind": "bottom-gap",
                    "page": number,
                    "severity": "info",
                    "detail": f"页底留白较大（内容止于 {last_y:.0f}pt / {page.rect.height:.0f}pt）",
                })
        if blocks and not images:
            first = blocks[0][4].strip()
            if first.startswith("图") and len(first) < 40:
                issues.append({
                    "kind": "caption-split",
                    "page": number,
                    "severity": "warn",
                    "detail": f"图注留在页首：{first[:30]}",
                })
    return pages, issues


def handler(req):
    docx_path = req["docxPath"]
    job_dir = req["jobDir"]
    dpi = int(req.get("dpi") or 110)
    os.makedirs(job_dir, exist_ok=True)
    pdf_dir = os.path.join(job_dir, "final")
    pages_dir = os.path.join(job_dir, "pages")
    os.makedirs(pdf_dir, exist_ok=True)
    os.makedirs(pages_dir, exist_ok=True)

    stem = os.path.splitext(os.path.basename(docx_path))[0]
    pdf_path = os.path.join(pdf_dir, stem + ".pdf")
    export_pdf(docx_path, pdf_path, job_dir)

    pdf = pymupdf.open(pdf_path)
    try:
        pages, issues = detect(pdf, pages_dir, dpi)
        page_count = pdf.page_count
    finally:
        pdf.close()

    return {
        "pdfPath": pdf_path,
        "pageCount": page_count,
        "pagesDir": pages_dir,
        "pages": pages,
        "issues": issues,
    }


if __name__ == "__main__":
    raise SystemExit(run(handler))
