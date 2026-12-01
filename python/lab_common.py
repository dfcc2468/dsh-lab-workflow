# -*- coding: utf-8 -*-
"""python 侧共用：JSON 请求/响应协议、docx 遍历、字体与图片宽度工具。

约定：脚本从 stdin 读一个 JSON 对象，向 stdout 写一个 JSON 对象
{"ok": true, "data": {...}} 或 {"ok": false, "error": "..."}。
业务日志一律走 stderr，stdout 只留最终 JSON。
"""
import json
import os
import re
import sys


def read_request():
    """优先读 argv[1] 指向的 JSON 文件（手工测试方便），否则读 stdin。"""
    if len(sys.argv) > 1 and os.path.isfile(sys.argv[1]):
        with open(sys.argv[1], encoding="utf-8") as f:
            return json.load(f)
    raw = sys.stdin.buffer.read()
    if not raw.strip():
        return {}
    return json.loads(raw.decode("utf-8"))


def _write(payload):
    sys.stdout.write(json.dumps(payload, ensure_ascii=False))
    sys.stdout.flush()


def run(handler):
    """所有脚本的统一入口。"""
    try:
        req = read_request()
    except Exception as exc:  # noqa: BLE001
        _write({"ok": False, "error": f"bad request: {exc}"})
        return 1
    saved = sys.stdout
    sys.stdout = sys.stderr
    try:
        data = handler(req)
        payload = {"ok": True, "data": data}
        code = 0
    except Exception as exc:  # noqa: BLE001
        import traceback

        traceback.print_exc(file=sys.stderr)
        payload = {"ok": False, "error": f"{type(exc).__name__}: {exc}"}
        code = 1
    finally:
        sys.stdout = saved
    _write(payload)
    return code


# ---------- docx 文字规则 ----------

ANCHOR_WORDS = (
    "相关代码",
    "完整代码",
    "运行结果",
    "运行截图",
    "结果截图",
    "代码",
    "结果",
    "截图",
    "图表",
)

HEADER_TAGS = (
    ("年级专业", "major"),
    ("专业", "major"),
    ("班级", "class"),
    ("学号", "studentNo"),
    ("姓名", "name"),
    ("指导教师", "teacher"),
    ("实验地点", "place"),
    ("实验日期", "date"),
    ("实验时间", "date"),
    ("日期", "date"),
    ("课程", "course"),
)

SECTION_WORDS = (
    "实验目的和要求",
    "实验目的",
    "实验要求",
    "评分标准",
    "实验题目",
    "实验内容",
    "实验任务",
    "求解过程",
    "实验过程",
    "实验步骤",
    "实验结果",
    "结果",
    "结论",
    "思考题",
    "实验总结与思考",
    "实验总结",
    "总结与思考",
    "实验心得",
)

NUMBER_RE = re.compile(r"^\s*(?:题\s*|第\s*)?(\d+)\s*[\.、．:：]")
TASK_RE = re.compile(r"^【?(?:实验)?任务\s*[一二三四五六七八九十\d]+")
BRACKET_RE = re.compile(r"^[【\[]+\s*|\s*[】\]]+$")


def _clean(text):
    t = text.strip()
    t = BRACKET_RE.sub("", t)
    return t.strip().rstrip("：:")


def is_anchor(text):
    t = _clean(text)
    if not t or len(t) > 24:
        return None
    for word in ANCHOR_WORDS:
        if t == word or t in (word + "：", word + ":") or t.startswith(word + "：") or t.startswith(word + ":"):
            return word
    return None


def section_of(text):
    t = _clean(text).rstrip("：:")
    if not t or len(t) > 18:
        return None
    for word in SECTION_WORDS:
        if t == word:
            return word
    return None


def set_run_font(run, size_pt, name="宋体", bold=None, underline=None):
    from docx.oxml.ns import qn
    from docx.shared import Pt

    run.font.size = Pt(size_pt)
    run.font.name = name
    rpr = run._element.get_or_add_rPr()
    rpr.rFonts.set(qn("w:eastAsia"), name)
    if bold is not None:
        run.font.bold = bold
    if underline is not None:
        run.font.underline = underline


def pic_width_cm(path, min_cm=8.0, max_cm=13.0, dpi=192):
    from PIL import Image

    px = Image.open(path).width
    return max(min_cm, min(max_cm, px / dpi * 2.54))
