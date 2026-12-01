# -*- coding: utf-8 -*-
"""lab_fill：按 parsed.json 的表头锚点 + 显式 inserts 指令，确定性写入 docx。

不猜结构：inserts 里每条都带段落号，段落号来自 lab_parse 的 outline/anchors。
"""
import json
import os
import sys

import docx
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.shared import Cm, Pt
from docx.text.paragraph import Paragraph

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from lab_common import pic_width_cm, run, set_run_font  # noqa: E402


def load_parsed(path):
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def apply_fields(doc, parsed, fields):
    """按锚点写表头，返回 (已填数量, issues)。"""
    filled, issues = 0, []
    covered = set()
    for field in parsed.get("header", {}).get("fields", []):
        key = field["key"]
        if key not in fields or fields[key] is None:
            continue
        covered.add(key)
        value = str(fields[key])
        anchor = field.get("anchor") or {}
        mode = anchor.get("mode")

        if mode == "table-cell":
            ti, ri, ci = anchor.get("table"), anchor.get("row"), anchor.get("cell")
            try:
                cell = doc.tables[ti].rows[ri].cells[ci]
            except Exception:  # noqa: BLE001
                issues.append(f"table anchor 越界：{key}")
                continue
            p = cell.paragraphs[0]
            r = p.add_run(value)
            set_run_font(r, 12)
            filled += 1
            continue

        idx, ri = anchor.get("paragraph"), anchor.get("run")
        if idx is None or not (0 <= idx < len(doc.paragraphs)):
            issues.append(f"paragraph anchor 越界：{key}")
            continue
        p = doc.paragraphs[idx]
        if mode in ("underline-run", "plain-run") and ri is not None and ri >= 0:
            if ri >= len(p.runs):
                issues.append(f"run 越界：{key} 段{idx} run{ri}")
                continue
            target = p.runs[ri]
            target.text = f" {value} "
            if mode == "underline-run":
                target.font.underline = True
            set_run_font(target, 12)
        else:
            r = p.add_run(f" {value} ")
            set_run_font(r, 12)
        filled += 1

    return filled, issues

def _code_paragraph(doc, text):
    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.LEFT
    pf = p.paragraph_format
    pf.space_before = Pt(2)
    pf.space_after = Pt(4)
    pf.line_spacing = 1.0
    pf.left_indent = Cm(0.2)
    lines = text.rstrip("\n").split("\n")
    for i, line in enumerate(lines):
        r = p.add_run(line)
        set_run_font(r, 8, "Courier New")
        if i < len(lines) - 1:
            p.add_run().add_break()
    return p


def _figure_paragraph(doc, path):
    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    pf = p.paragraph_format
    pf.line_spacing = 1.0
    pf.space_before = Pt(4)
    pf.space_after = Pt(2)
    pf.keep_with_next = True
    width = pic_width_cm(path)
    p.add_run().add_picture(path, width=Cm(width))
    return p


def _caption_paragraph(doc, text):
    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    pf = p.paragraph_format
    pf.line_spacing = 1.0
    pf.space_before = Pt(0)
    pf.space_after = Pt(8)
    pf.keep_together = True
    set_run_font(p.add_run(text), 10.5)
    return p


def _answer_paragraph(doc, text):
    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.JUSTIFY
    pf = p.paragraph_format
    pf.line_spacing = 1.5
    pf.first_line_indent = Cm(0.85)
    pf.space_before = Pt(0)
    pf.space_after = Pt(3)
    set_run_font(p.add_run(text), 12)
    return p


def handler(req):
    template_path = req["templatePath"]
    parsed = load_parsed(req["parsedPath"])
    out_path = req["outPath"]
    os.makedirs(os.path.dirname(os.path.abspath(out_path)), exist_ok=True)

    doc = docx.Document(template_path)
    fields = req.get("fields") or {}
    inserts = req.get("inserts") or []

    fields_filled, issues = apply_fields(doc, parsed, fields)

    # 先冻结锚点元素，插入后段落索引不再可靠
    anchors = {}
    para_list = list(doc.paragraphs)
    for ins in inserts:
        idx = ins.get("anchor")
        if idx is None:
            issues.append(f"{ins.get('kind')} 缺少 anchor")
            continue
        if not (0 <= idx < len(para_list)):
            issues.append(f"insert anchor 越界：段 {idx}")
            continue
        anchors.setdefault(idx, para_list[idx]._p)

    cursors = dict(anchors)
    applied = 0
    for ins in inserts:
        idx = ins.get("anchor")
        if idx not in cursors:
            continue
        kind = ins.get("kind")
        cursor = cursors[idx]
        if kind in ("code", "fullCode"):
            text = ins.get("text")
            if text is None and ins.get("codeFile"):
                with open(ins["codeFile"], encoding="utf-8") as f:
                    text = f.read()
            if not text:
                issues.append(f"缺代码内容：段 {idx}")
                continue
            p = _code_paragraph(doc, text)
            cursor.addnext(p._p)
            cursors[idx] = p._p
            applied += 1
        elif kind == "figure":
            path = ins.get("path")
            if not path or not os.path.exists(path):
                issues.append(f"图片不存在：{path}")
                continue
            p = _figure_paragraph(doc, path)
            cursor.addnext(p._p)
            cap = _caption_paragraph(doc, ins.get("caption") or "")
            p._p.addnext(cap._p)
            cursors[idx] = cap._p
            applied += 1
        elif kind == "answer":
            text = ins.get("text")
            if not text:
                issues.append(f"缺答案内容：段 {idx}")
                continue
            p = _answer_paragraph(doc, text)
            cursor.addnext(p._p)
            cursors[idx] = p._p
            applied += 1
        elif kind == "replace":
            text = ins.get("text")
            if not text:
                issues.append(f"缺替换内容：段 {idx}")
                continue
            p = Paragraph(cursor, doc)
            for r in list(p.runs):
                r._element.getparent().remove(r._element)
            p.alignment = WD_ALIGN_PARAGRAPH.JUSTIFY
            pf = p.paragraph_format
            pf.line_spacing = 1.5
            pf.first_line_indent = Cm(0.85)
            set_run_font(p.add_run(text), 12)
            cursors[idx] = p._p
            applied += 1
        else:
            issues.append(f"未知 insert 类型：{kind}")

    doc.save(out_path)
    return {
        "docxPath": out_path,
        "stats": {
            "fieldsFilled": fields_filled,
            "insertsApplied": applied,
            "paragraphs": len(doc.paragraphs),
        },
        "issues": issues,
    }


if __name__ == "__main__":
    raise SystemExit(run(handler))
