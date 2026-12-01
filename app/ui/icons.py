# -*- coding: utf-8 -*-
"""应用图标：优先用 assets 里的 ico/png，缺文件时退化成内存里画一个"""
import os

from PySide6.QtCore import QRectF, QSize, Qt
from PySide6.QtGui import QColor, QIcon, QImage, QPainter, QPainterPath, QPixmap

from core import store

_cache = {}


def _fallback(size=256):
    """没有图标文件时手画一个（绿色圆角块 + 书签），保证任务栏不是白纸"""
    img = QImage(size, size, QImage.Format_ARGB32)
    img.fill(Qt.transparent)
    p = QPainter(img)
    p.setRenderHint(QPainter.Antialiasing, True)
    p.setPen(Qt.NoPen)
    p.setBrush(QColor("#6f8cf6"))
    p.drawRoundedRect(QRectF(0, 0, size, size), size * 0.23, size * 0.23)
    s = size / 256.0
    path = QPainterPath()
    path.addRoundedRect(QRectF(96 * s, 52 * s, 64 * s, 154 * s), 12 * s, 12 * s)
    p.setBrush(QColor("#ffffff"))
    p.drawPath(path)
    p.setBrush(QColor("#6f8cf6"))
    tri = QPainterPath()
    tri.moveTo(84 * s, 206 * s)
    tri.lineTo(128 * s, 164 * s)
    tri.lineTo(172 * s, 206 * s)
    tri.closeSubpath()
    p.drawPath(tri)
    p.end()
    return img


def app_icon():
    if "icon" in _cache:
        return _cache["icon"]
    ic = QIcon()
    for name in ("webmark.ico", "webmark.png"):
        path = os.path.join(store.asset_dir(), name)
        if os.path.exists(path):
            ic.addFile(path)
    if ic.isNull():
        for s in (16, 24, 32, 48, 64, 128, 256):
            ic.addPixmap(QPixmap.fromImage(_fallback(s)))
    _cache["icon"] = ic
    return ic


def logo_pixmap(size=20):
    """标题栏左上角的小图标：按 2x 生成再交给 Qt 缩放，避免发虚"""
    key = "logo%d" % size
    if key not in _cache:
        ic = app_icon()
        pm = ic.pixmap(QSize(size * 2, size * 2))
        pm.setDevicePixelRatio(2.0)
        _cache[key] = pm
    return _cache[key]
