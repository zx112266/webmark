# -*- coding: utf-8 -*-
"""自绘标题栏：让窗口顶部和深色界面连成一片，同时保留拖动、双击最大化、系统菜单。

原生标题栏在 Win10 上只能整块变色，和界面色差明显；这里改成无边框 + 自绘，
图标、标题、搜索框、窗口按钮都排在同一行。
"""
from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QPainter, QPen
from PySide6.QtWidgets import QFrame, QHBoxLayout, QLabel, QPushButton, QWidget

from . import icons


class WinButton(QPushButton):
    """最小化 / 最大化 / 关闭：Win11 风格，悬停才浮出底色"""

    TIPS = {"min": "最小化", "max": "最大化", "restore": "向下还原", "close": "关闭"}

    def __init__(self, kind, parent=None):
        super().__init__(parent)
        self._kind = kind
        self._hover = False
        self.setFixedSize(46, 32)
        self.setFocusPolicy(Qt.NoFocus)
        self.setCursor(Qt.ArrowCursor)
        self.setToolTip(self.TIPS[kind])

    def set_kind(self, kind):
        if kind != self._kind:
            self._kind = kind
            self.setToolTip(self.TIPS[kind])
            self.update()

    def enterEvent(self, e):
        self._hover = True
        self.update()

    def leaveEvent(self, e):
        self._hover = False
        self.update()

    def paintEvent(self, e):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing, True)
        close = self._kind == "close"
        if self._hover:
            p.setPen(Qt.NoPen)
            p.setBrush(QColor("#c42b1c") if close else QColor(255, 255, 255, 22))
            p.drawRoundedRect(QRectF(2, 3, self.width() - 4, self.height() - 6), 6, 6)

        p.setPen(QPen(QColor("#ffffff") if (close and self._hover) else QColor("#b8b8c4"), 1.1))
        p.setBrush(Qt.NoBrush)
        cx, cy = self.width() / 2.0, self.height() / 2.0
        if self._kind == "min":
            p.drawLine(QPointF(cx - 5, cy + 0.5), QPointF(cx + 5, cy + 0.5))
        elif self._kind == "max":
            p.drawRect(QRectF(cx - 4.5, cy - 4.5, 9, 9))
        elif self._kind == "restore":
            p.drawRect(QRectF(cx - 5.5, cy - 3.5, 8, 8))
            p.drawLine(QPointF(cx - 3.5, cy - 5.5), QPointF(cx + 4.5, cy - 5.5))
            p.drawLine(QPointF(cx + 4.5, cy - 5.5), QPointF(cx + 4.5, cy + 2.5))
        else:
            p.drawLine(QPointF(cx - 4.5, cy - 4.5), QPointF(cx + 4.5, cy + 4.5))
            p.drawLine(QPointF(cx + 4.5, cy - 4.5), QPointF(cx - 4.5, cy + 4.5))


class TitleBar(QFrame):
    """窗口顶部条：图标 + 名称 + 一句话 + 搜索框 + 窗口按钮"""

    HEIGHT = 46

    def __init__(self, win, title="", simple=False):
        super().__init__(win)
        self._win = win
        self._simple = simple
        self.setObjectName("titlebar")
        self.setAttribute(Qt.WA_StyledBackground, True)
        self.setFixedHeight(self.HEIGHT)
        self.setFocusPolicy(Qt.NoFocus)

        lay = QHBoxLayout(self)
        lay.setContentsMargins(14, 0, 8, 0)
        lay.setSpacing(0)

        self.icon = QLabel(self)
        self.icon.setPixmap(icons.logo_pixmap(22))
        self.icon.setFixedSize(22, 22)
        self.icon.setAttribute(Qt.WA_TransparentForMouseEvents, True)
        lay.addWidget(self.icon, 0, Qt.AlignVCenter)
        lay.addSpacing(11)

        self.name = QLabel(title or win.windowTitle(), self)
        self.name.setObjectName("barName")
        self.name.setAttribute(Qt.WA_TransparentForMouseEvents, True)
        lay.addWidget(self.name, 0, Qt.AlignVCenter)

        self.tag = QLabel("记住你看到哪儿了", self)
        self.tag.setObjectName("barTag")
        self.tag.setAttribute(Qt.WA_TransparentForMouseEvents, True)
        if simple:
            self.tag.hide()
        else:
            lay.addSpacing(12)
            lay.addWidget(self.tag, 0, Qt.AlignVCenter)

        lay.addStretch(1)

        self.btns = QWidget(self)
        bh = QHBoxLayout(self.btns)
        bh.setContentsMargins(0, 0, 0, 0)
        bh.setSpacing(0)
        self.btn_min = self.btn_max = None
        if not simple:
            self.btn_min = WinButton("min", self.btns)
            self.btn_max = WinButton("max", self.btns)
            self.btn_min.clicked.connect(win.showMinimized)
            self.btn_max.clicked.connect(self.toggle_max)
            bh.addWidget(self.btn_min)
            bh.addWidget(self.btn_max)
        self.btn_close = WinButton("close", self.btns)
        self.btn_close.clicked.connect(self.close_clicked)
        bh.addWidget(self.btn_close)
        lay.addWidget(self.btns, 0, Qt.AlignVCenter)

    # ── 搜索框挂到窗口按钮左边 ──
    def set_search(self, widget):
        lay = self.layout()
        idx = lay.indexOf(self.btns)
        lay.insertWidget(idx, widget, 0, Qt.AlignVCenter)
        lay.insertSpacing(idx + 1, 12)

    def close_clicked(self):
        self._win.close()

    def toggle_max(self):
        if self._win.isMaximized():
            self._win.showNormal()
        else:
            self._win.showMaximized()
        self.sync()

    def sync(self):
        if self.btn_max is not None:
            self.btn_max.set_kind("restore" if self._win.isMaximized() else "max")

    # ── 拖动 / 双击最大化 ──
    def mousePressEvent(self, e):
        if e.button() == Qt.LeftButton:
            handle = self._win.windowHandle()
            if handle is not None:
                handle.startSystemMove()
                e.accept()
                return
        super().mousePressEvent(e)

    def mouseDoubleClickEvent(self, e):
        if e.button() == Qt.LeftButton and not self._simple:
            self.toggle_max()
            e.accept()
            return
        super().mouseDoubleClickEvent(e)


def attach_dialog(win, title):
    """给无边框对话框装上同款标题条"""
    bar = TitleBar(win, title=title, simple=True)
    lay = win.layout()
    lay.setContentsMargins(0, 0, 0, 0)
    lay.insertWidget(0, bar)
    return bar
