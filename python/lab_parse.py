# -*- coding: utf-8 -*-
"""lab_parse：把模板 docx 解析成 parsed.json（表头锚点、题目/任务、代码/结果锚点、思考题、缺失项）。

不追求完美语义：识别不到的结构进 gaps，并输出 outline 供 agent 判断。
"""
import json
import os
import re
import sys

import docx

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from lab_common import (  # noqa: E402
    HEADER_TAGS, NUMBER_RE, TASK_RE, is_anchor, run, section_of,
)

LAB_PAT = re.compile(r"实验\s*(\d+)")
QUESTION_SECTIONS = ("思考题", "实验总结与思考", "总结与思考", "实验总结")
PROCESS_SECTIONS = ("求解过程", "实验过程", "实验步骤")
TASK_SECTIONS = ("实验题目", "实验内容", "实验任务")


def run_offsets(p):
    out, pos = [], 0
    for i, r in enumerate(p.runs):
        out.append((pos, pos + len(r.text), i))
        pos += len(r.text)
    return out


def clean_title(text):
    t = text.strip()
    for a, b in (("【", ""), ("】", ""), ("[", ""), ("]", "")):
        t = t.replace(a, "").replace(b, "")
    return t.strip()[:80]


def find_headers_in_paragraph(p, idx, used):
    """一段里可能有多个 '标签：值'，返回全部命中的字段。"""
    results = []
    text = p.text
    offs = run_offsets(p)
    for label, key in HEADER_TAGS:
        for m in re.finditer(re.escape(label), text):
            pos = m.start()
            if (id(p._p), pos) in used:
                continue
            used.add((id(p._p), pos))
            tag_end = m.end()
            anchor, value = None, ""
            candidates = [(s, e, ri) for s, e, ri in offs if s >= tag_end]
            for s, e, ri in candidates[:2]:
                r = p.runs[ri]
                if r.text.strip() == "" and not r.font.underline:
                    continue
                mode = "underline-run" if r.font.underline else "plain-run"
                anchor = {"paragraph": idx, "run": ri, "mode": mode}
                value = r.text.strip()
                break
            if anchor is None:
                anchor = {"paragraph": idx, "run": -1, "mode": "append"}
                value = text[tag_end:].strip().lstrip("：: ")
            results.append({"key": key, "label": label, "value": value, "anchor": anchor})
            break
    return results


def parse_tables(tables):
    fields = []
    for ti, table in enumerate(tables[:3]):
        for ri, row in enumerate(table.rows):
            for ci, cell in enumerate(row.cells):
                label_text = cell.text.strip().rstrip("：:")
                for label, key in HEADER_TAGS:
                    if label_text != label or ci + 1 >= len(row.cells):
                        continue
                    target = row.cells[ci + 1]
                    fields.append({
                        "key": key,
                        "label": label,
                        "value": target.text.strip(),
                        "anchor": {"table": ti, "row": ri, "cell": ci + 1, "mode": "table-cell"},
                    })
    return fields


def section_end(sections, start, default):
    for s in sections:
        if s["paragraph"] > start:
            return s["paragraph"]
    return default


def handler(req):
    docx_path = req["docxPath"]
    job_dir = req["jobDir"]
    os.makedirs(job_dir, exist_ok=True)

    doc = docx.Document(docx_path)
    paras = list(doc.paragraphs)
    n_para = len(paras)

    # ---- 表头 ----
    used = set()
    header_fields, seen_keys = [], set()
    for i, p in enumerate(paras[:60]):
        for field in find_headers_in_paragraph(p, i, used):
            if field["key"] not in seen_keys:
                header_fields.append(field)
                seen_keys.add(field["key"])
    for field in parse_tables(doc.tables):
        if field["key"] not in seen_keys:
            header_fields.append(field)
            seen_keys.add(field["key"])

    # ---- 章节与大纲 ----
    sections = []
    outline = []
    for i, p in enumerate(paras):
        t = p.text.strip()
        if not t:
            continue
        word = section_of(p.text)
        if word:
            sections.append({"heading": word, "paragraph": i, "text": t})
            outline.append({"kind": "section", "paragraph": i, "text": t})
        elif TASK_RE.match(t):
            outline.append({"kind": "task", "paragraph": i, "text": clean_title(t)})
        elif is_anchor(t):
            outline.append({"kind": "anchor", "paragraph": i, "text": t})

    # ---- 题目/任务 ----
    task_starts = []
    for s in sections:
        if s["heading"] in TASK_SECTIONS:
            a = s["paragraph"] + 1
            b = section_end(sections, s["paragraph"], n_para)
            cand = [i for i in range(a, b) if NUMBER_RE.match(paras[i].text.strip()) or TASK_RE.match(paras[i].text.strip())]
            task_starts = [i for i in cand if TASK_RE.match(paras[i].text.strip())] or [
                i for i in cand if NUMBER_RE.match(paras[i].text.strip())
            ]
            break
    if not task_starts:
        for s in sections:
            if s["heading"] in PROCESS_SECTIONS:
                a = s["paragraph"] + 1
                b = section_end(sections, s["paragraph"], n_para)
                cand = [i for i in range(a, b) if TASK_RE.match(paras[i].text.strip())]
                if not cand:
                    cand = [i for i in range(a, b) if NUMBER_RE.match(paras[i].text.strip())]
                task_starts = cand
                break
    if not task_starts:
        task_starts = [i for i, p in enumerate(paras) if TASK_RE.match(p.text.strip())][:8]

    problems = []
    for n, si in enumerate(task_starts):
        ni = task_starts[n + 1] if n + 1 < len(task_starts) else section_end(sections, si, n_para)
        title = clean_title(paras[si].text)
        body = " ".join(paras[k].text.strip() for k in range(si + 1, ni) if paras[k].text.strip())[:600]
        no = n + 1
        m = NUMBER_RE.match(paras[si].text.strip())
        if m:
            no = int(m.group(1))
        problems.append({
            "no": no,
            "title": title,
            "body": body,
            "kind": "text",
            "anchors": {"code": [], "result": [], "fullCode": [], "figure": []},
            "range": [si, ni],
        })

    # ---- 锚点 ----
    for i, p in enumerate(paras):
        word = is_anchor(p.text)
        if not word:
            continue
        if word in ("代码", "相关代码"):
            kind = "code"
        elif word == "完整代码":
            kind = "fullCode"
        else:
            kind = "result"
        target = None
        for prob in problems:
            if prob["range"][0] <= i < prob["range"][1]:
                target = prob
                break
        if target is not None:
            target["anchors"][kind].append(i)

    for prob in problems:
        for k in ("code", "result", "fullCode", "figure"):
            prob["anchors"][k] = sorted(set(prob["anchors"].get(k, [])))
        has_code = bool(prob["anchors"]["code"] or prob["anchors"]["fullCode"])
        has_fig = bool(prob["anchors"]["result"] or prob["anchors"]["figure"])
        prob["kind"] = "mixed" if has_code and has_fig else "code" if has_code else "image" if has_fig else "text"
        prob.pop("range", None)

    # ---- 思考题 ----
    questions = []
    q_start = None
    for s in sections:
        if s["heading"] in QUESTION_SECTIONS:
            q_start = s["paragraph"] + 1
            break
    if q_start is not None:
        q_end = n_para
        for s in sections:
            if s["paragraph"] > q_start and s["heading"] in ("实验心得", "实验总结"):
                q_end = min(q_end, s["paragraph"])
        for i in range(q_start, q_end):
            t = paras[i].text.strip()
            if t and ("？" in t or "?" in t) and not t.startswith("答："):
                questions.append({"no": len(questions) + 1, "text": t[:300], "paragraph": i})

    # ---- gaps ----
    all_text = "\n".join(p.text for p in paras[:60]) + "\n" + "\n".join(
        c.text for t in doc.tables[:3] for row in t.rows for c in row.cells
    )
    gaps = []
    defaults = req.get("defaults") or {}
    for label, key in HEADER_TAGS:
        if key not in seen_keys and label in all_text:
            gaps.append({
                "key": f"header.{key}",
                "question": f"请补充{label}",
                "default": str(defaults.get(key, "")),
            })
    if not problems:
        gaps.append({"key": "problems", "question": "未识别到实验题目/任务，请确认模板结构", "default": ""})
    if q_start is not None and not questions:
        gaps.append({"key": "questions", "question": "思考题章节未找到问句", "default": ""})

    lab_no = None
    if req.get("labNo"):
        lab_no = int(req["labNo"])
    else:
        m = LAB_PAT.search(os.path.basename(docx_path))
        if m:
            lab_no = int(m.group(1))

    brief_lines = [f"实验号：{lab_no}"] if lab_no else []
    if header_fields:
        brief_lines.append("表头：" + "  ".join(f"{f['key']}={f['value'] or '?'}" for f in header_fields))
    brief_lines.append(f"题目数：{len(problems)}")
    for prob in problems:
        brief_lines.append(f"- 题{prob['no']}：{prob['title']}")
        for k in ("code", "result", "fullCode"):
            if prob["anchors"].get(k):
                brief_lines.append(f"    锚点 {k}：段 {prob['anchors'][k]}")
    if questions:
        brief_lines.append(f"思考题：{len(questions)} 个")
    if gaps:
        brief_lines.append("缺失：" + "；".join(g["question"] for g in gaps))
    brief_lines.append("大纲：" + " | ".join(f"{o['paragraph']}:{o['kind']}:{o['text'][:18]}" for o in outline[:40]))

    parsed = {
        "version": 1,
        "source": {"path": os.path.abspath(docx_path), "hash": req.get("docHash", ""), "paragraphs": n_para, "pages": 0},
        "header": {"fields": header_fields},
        "sections": sections,
        "outline": outline,
        "problems": problems,
        "questions": questions,
        "gaps": gaps,
        "labNo": lab_no,
        "brief": "\n".join(brief_lines),
    }
    parsed_path = os.path.join(job_dir, "parsed.json")
    with open(parsed_path, "w", encoding="utf-8") as f:
        json.dump(parsed, f, ensure_ascii=False, indent=2)

    return {
        "parsedPath": parsed_path,
        "labNo": lab_no,
        "header": {"fields": header_fields},
        "problems": [
            {"no": p["no"], "title": p["title"], "kind": p["kind"], "anchors": p["anchors"], "figureCaptions": []}
            for p in problems
        ],
        "questions": questions,
        "gaps": gaps,
        "brief": parsed["brief"],
    }


if __name__ == "__main__":
    raise SystemExit(run(handler))
