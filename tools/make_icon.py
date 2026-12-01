# -*- coding: utf-8 -*-
"""由 assets/webmark.svg 生成 PNG 与多尺寸 ICO（每个尺寸单独矢量渲染，小图不糊）。

用法：python tools/make_icon.py
输出：app/assets/webmark.png（256）、app/assets/webmark.ico（16~256）
"""
import os
import struct
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ASSETS = os.path.join(ROOT, "app", "assets")
SVG = os.path.join(ASSETS, "webmark.svg")

from PIL import Image                                          # noqa: E402
from PySide6.QtCore import QRectF, Qt                           # noqa: E402
from PySide6.QtGui import QImage, QPainter                      # noqa: E402
from PySide6.QtSvg import QSvgRenderer                          # noqa: E402
from PySide6.QtWidgets import QApplication                      # noqa: E402

SIZES = [16, 20, 24, 32, 40, 48, 64, 128, 256]


def render_png(size):
    """按目标尺寸直接从矢量渲染，返回 PNG 字节"""
    view = QSvgRenderer(SVG)
    img = QImage(size, size, QImage.Format_ARGB32)
    img.fill(Qt.transparent)
    p = QPainter(img)
    p.setRenderHint(QPainter.Antialiasing, True)
    p.setRenderHint(QPainter.SmoothPixmapTransform, True)
    view.render(p, QRectF(0, 0, size, size))
    p.end()
    buf = img.convertToFormat(QImage.Format_RGBA8888).bits().tobytes()
    pil = Image.frombytes("RGBA", (size, size), buf)
    import io
    out = io.BytesIO()
    pil.save(out, format="PNG", optimize=True)
    return out.getvalue()


def write_ico(path, blobs):
    """PNG-in-ICO：Windows Vista 以后原生支持，比缩放省事也更清晰"""
    head = struct.pack("<HHH", 0, 1, len(blobs))
    offset = 6 + 16 * len(blobs)
    entries, body = b"", b""
    for size, data in blobs:
        b = 0 if size >= 256 else size
        entries += struct.pack("<BBBBHHII", b, b, 0, 0, 1, 32, len(data), offset)
        body += data
        offset += len(data)
    with open(path, "wb") as f:
        f.write(head + entries + body)


def main():
    app = QApplication(sys.argv)                                # noqa: F841
    os.makedirs(ASSETS, exist_ok=True)
    blobs = [(s, render_png(s)) for s in SIZES]
    with open(os.path.join(ASSETS, "webmark.png"), "wb") as f:
        f.write(dict(blobs)[256])
    write_ico(os.path.join(ASSETS, "webmark.ico"), blobs)
    print("生成 webmark.png / webmark.ico", SIZES)


if __name__ == "__main__":
    main()
