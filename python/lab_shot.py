# -*- coding: utf-8 -*-
"""lab_shot：Chrome headless 统一截图（2 倍图、按内容高度、裁白边）。

target.kind:
  url    —— 直接访问
  file   —— 本地 html 文件
  stdout —— value 指向 UTF-8 文本文件，渲染成终端风格页面再截
"""
import base64
import html
import os
import subprocess
import sys
import time

from PIL import Image, ImageChops

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from lab_common import run  # noqa: E402

TERM_TPL = """<!DOCTYPE html>
<html><head><meta charset="utf-8"><style>
  html, body {{ margin: 0; padding: 0; background: #ffffff; }}
  pre {{
    margin: 0; padding: 14px 18px;
    font-family: "NSimSun", SimSun, monospace;
    font-size: 15px; line-height: 1.35; color: #1a1a1a;
    white-space: pre;
  }}
</style></head><body><pre>{body}</pre></body></html>"""


def trim_white(path, pad=12, min_width=600):
    """裁掉上下空白；右侧空白超过一半才裁，内容很窄时保留整宽，避免图被裁得很小。"""
    im = Image.open(path).convert("RGB")
    bg = Image.new("RGB", im.size, (255, 255, 255))
    bbox = ImageChops.difference(im, bg).getbbox()
    if not bbox:
        return im.size
    top = max(bbox[1] - pad, 0)
    bottom = min(bbox[3] + pad, im.height)
    right = bbox[2] + pad
    if right < im.width * 0.5 or right < min_width:
        right = im.width
    right = min(right, im.width)
    im = im.crop((0, top, right, bottom))
    im.save(path)
    return im.size


def make_terminal_html(text, path):
    with open(path, "w", encoding="utf-8") as f:
        f.write(TERM_TPL.format(body=html.escape(text)))
    return path


WIN_PS = r"""
param([string]$title,[string]$out)
$ErrorActionPreference = 'Stop'
Add-Type -AssemblyName System.Drawing
Add-Type @"
using System;
using System.Runtime.InteropServices;
public class WinCap {
  [DllImport("user32.dll", CharSet = CharSet.Unicode)] public static extern IntPtr FindWindow(string cls, string name);
  [DllImport("user32.dll")] public static extern bool GetWindowRect(IntPtr hWnd, out RECT rect);
  [DllImport("user32.dll")] public static extern bool SetForegroundWindow(IntPtr hWnd);
  [StructLayout(LayoutKind.Sequential)] public struct RECT { public int Left; public int Top; public int Right; public int Bottom; }
}
"@
$h = [WinCap]::FindWindow($null, $title)
if ($h -eq [IntPtr]::Zero) { throw "window not found: $title" }
[WinCap]::SetForegroundWindow($h) | Out-Null
Start-Sleep -Milliseconds 400
$r = New-Object WinCap+RECT
[WinCap]::GetWindowRect($h, [ref]$r) | Out-Null
$w = $r.Right - $r.Left
$hh = $r.Bottom - $r.Top
if ($w -le 0 -or $hh -le 0) { throw "bad window rect" }
$bmp = New-Object System.Drawing.Bitmap($w, $hh)
$g = [System.Drawing.Graphics]::FromImage($bmp)
$g.CopyFromScreen($r.Left, $r.Top, 0, 0, $bmp.Size)
$bmp.Save($out, [System.Drawing.Imaging.ImageFormat]::Png)
$g.Dispose()
$bmp.Dispose()
"""


def window_shot(title, out_path, work_dir):
    ps1 = os.path.join(work_dir, "window-shot.ps1")
    with open(ps1, "w", encoding="ascii") as f:
        f.write(WIN_PS)
    proc = subprocess.run(
        ["powershell.exe", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", ps1, title, out_path],
        capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=60,
    )
    if proc.returncode != 0 or not os.path.exists(out_path):
        raise RuntimeError(f"窗口截图失败：{proc.stderr.strip()[:400]}")
    return Image.open(out_path).size


def shot(url, out_path, width, scale=2, wait=1.0, js=None):
    from selenium import webdriver
    from selenium.webdriver.chrome.options import Options

    options = Options()
    options.add_argument("--headless=new")
    options.add_argument("--hide-scrollbars")
    options.add_argument("--disable-gpu")
    options.add_argument("--no-sandbox")
    options.add_argument("--lang=zh-CN")

    driver = webdriver.Chrome(options=options)
    try:
        driver.execute_cdp_cmd("Emulation.setDeviceMetricsOverride", {
            "width": width, "height": 600, "deviceScaleFactor": 1, "mobile": False,
        })
        driver.get(url)
        time.sleep(wait)
        if js:
            driver.execute_script(js)
            time.sleep(0.5)
        height = driver.execute_script("""
        let m = 0;
        for (const el of document.querySelectorAll('body *')) {
            const r = el.getBoundingClientRect();
            if (r.bottom > m) m = r.bottom;
        }
        return Math.max(m, document.body.getBoundingClientRect().height) + 8;
        """)
        height = max(int(height), 40)
        png = driver.execute_cdp_cmd("Page.captureScreenshot", {
            "format": "png",
            "captureBeyondViewport": True,
            "clip": {"x": 0, "y": 0, "width": width, "height": height, "scale": scale},
        })
        with open(out_path, "wb") as f:
            f.write(base64.b64decode(png["data"]))
    finally:
        driver.quit()
    return trim_white(out_path)


def handler(req):
    job_dir = req["jobDir"]
    name = req["name"]
    target = req["target"]
    out_dir = req.get("outDir") or os.path.join(job_dir, "shots")
    os.makedirs(out_dir, exist_ok=True)
    out_path = os.path.join(out_dir, f"{name}.png")

    kind = target.get("kind", "url")
    value = target["value"]
    width = int(target.get("width") or 1000)
    wait = float(target.get("waitMs") or 1000) / 1000.0
    script = target.get("script")

    if kind == "url":
        url = value
    elif kind == "file":
        url = "file:///" + os.path.abspath(value).replace("\\", "/")
    elif kind == "stdout":
        text = value
        if os.path.exists(value):
            with open(value, encoding="utf-8") as f:
                text = f.read()
        page = make_terminal_html(text, os.path.join(out_dir, f"_{name}.html"))
        url = "file:///" + page.replace("\\", "/")
        if not target.get("width"):
            width = 820
    elif kind == "window":
        window_shot(value, out_path, out_dir)
        size = trim_white(out_path)
        return {"shotPath": out_path, "width": size[0], "height": size[1]}
    else:
        raise ValueError(f"未知 target.kind：{kind}")

    size = shot(url, out_path, width, wait=wait, js=script)
    return {"shotPath": out_path, "width": size[0], "height": size[1]}


if __name__ == "__main__":
    raise SystemExit(run(handler))
