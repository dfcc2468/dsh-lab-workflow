# -*- coding: utf-8 -*-
"""lab_compose：把多张截图拼成一张带标签的效果图（纵排、等宽、白底）。"""
import os
import sys

from PIL import Image, ImageDraw, ImageFont

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from lab_common import run  # noqa: E402


def font(size=20):
    for path in (r"C:\Windows\Fonts\msyh.ttc", r"C:\Windows\Fonts\simhei.ttf"):
        try:
            return ImageFont.truetype(path, size)
        except OSError:
            continue
    return ImageFont.load_default()


def handler(req):
    job_dir = req["jobDir"]
    name = req.get("name") or "效果图"
    shots = req.get("shots") or []
    if not shots:
        raise ValueError("shots 为空")
    max_width = int(req.get("maxWidth") or 1400)
    pad = 24
    label_h = 34

    items = []
    for item in shots:
        path = item["path"]
        if not os.path.exists(path):
            raise FileNotFoundError(f"图片不存在：{path}")
        im = Image.open(path).convert("RGB")
        if im.width > max_width:
            im = im.resize((max_width, round(im.height * max_width / im.width)), Image.LANCZOS)
        items.append((im, item.get("label") or ""))

    canvas_w = max_width + pad * 2
    total_h = pad + sum(im.height + label_h + pad for im, _ in items)
    canvas = Image.new("RGB", (canvas_w, total_h), (255, 255, 255))
    draw = ImageDraw.Draw(canvas)
    f = font(20)
    y = pad
    for im, label in items:
        if label:
            draw.text((pad, y + 4), label, fill=(60, 60, 60), font=f)
        y += label_h
        draw.rectangle([pad - 2, y - 2, pad + im.width + 1, y + im.height + 1], outline=(200, 200, 200))
        canvas.paste(im, (pad, y))
        y += im.height + pad

    out_dir = req.get("outDir") or os.path.join(job_dir, "shots")
    os.makedirs(out_dir, exist_ok=True)
    out = os.path.join(out_dir, f"{name}.png")
    canvas.save(out)
    return {"composePath": out, "width": canvas.width, "height": canvas.height, "shots": len(items)}


if __name__ == "__main__":
    raise SystemExit(run(handler))
