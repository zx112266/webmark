# -*- coding: utf-8 -*-
"""深色主题样式表，对齐原型配色"""

QSS = """
* {
    font-family: "Microsoft YaHei UI", "Microsoft YaHei", "PingFang SC", sans-serif;
    font-size: 13px;
    color: #e9e9ef;
    outline: none;
}
QWidget#root { background: #121215; border: 1px solid rgba(255, 255, 255, 0.05); }
QLabel { background: transparent; }
QLabel#appName { font-size: 16px; font-weight: 600; }
QLabel#tagline { color: #5d5d69; font-size: 11px; padding-left: 2px; }

/* ── 自绘标题栏 ── */
QFrame#titlebar {
    background: #121215;
    border-bottom: 1px solid rgba(255, 255, 255, 0.055);
}
QLabel#barName { font-size: 13px; font-weight: 600; }
QLabel#barTag { color: #5d5d69; font-size: 11px; }
QLineEdit#search {
    background: #1a1a1f;
    border: 1px solid rgba(255, 255, 255, 0.08);
    border-radius: 8px;
    padding: 0 10px;
    height: 30px;
    font-size: 12px;
}
QLineEdit#search:focus {
    background: #1d1d24;
    border: 1px solid rgba(124, 156, 255, 0.50);
}
QLabel#muted { color: #8d8d99; }
QLabel#faint { color: #5d5d69; font-size: 11px; }
QLabel#ver { color: #62626e; font-size: 11px; letter-spacing: 0.3px; }
QLabel#title { font-size: 14px; font-weight: 500; }
QLabel#sub { color: #5d5d69; font-size: 11px; }

/* ── 关于 ── */
QLabel#aboutName { font-size: 17px; font-weight: 600; }
QLabel#aboutVer { color: #5d5d69; font-size: 11px; }
QLabel#aboutDesc { color: #9a9aa8; font-size: 12px; line-height: 20px; }
QFrame#hr { background: rgba(255, 255, 255, 0.07); border: none; }

QLineEdit {
    background: #1a1a1f;
    border: 1px solid rgba(255, 255, 255, 0.09);
    border-radius: 9px;
    padding: 0 12px;
    height: 34px;
    selection-background-color: #3a4a7a;
}
QLineEdit:focus { border: 1px solid rgba(124, 156, 255, 0.55); }
QLineEdit#paste {
    background: #17171b;
    height: 44px;
    font-size: 14px;
    border-radius: 10px;
}

QPushButton {
    background: #212129;
    border: 1px solid rgba(255, 255, 255, 0.10);
    border-radius: 8px;
    padding: 0 14px;
    height: 32px;
}
QPushButton:hover { background: #282833; }
QPushButton:pressed { background: #1d1d24; }
QPushButton#primary {
    background: #7c9cff; color: #0d1020; border: none;
    font-weight: 600; height: 44px; padding: 0 22px; border-radius: 10px;
}
QPushButton#primary:hover { background: #8ea9ff; }
QPushButton#chip {
    background: transparent; border: 1px solid rgba(255, 255, 255, 0.08);
    color: #8d8d99; border-radius: 7px; height: 28px; padding: 0 12px;
}
QPushButton#chip:hover { color: #e9e9ef; }
QPushButton#chip:checked {
    background: rgba(124, 156, 255, 0.14);
    border: 1px solid rgba(124, 156, 255, 0.40);
    color: #b9c8ff;
}
QPushButton#mini {
    background: transparent; border: 1px solid rgba(255, 255, 255, 0.08);
    border-radius: 6px; padding: 0 9px; height: 26px;
    color: #9a9aa8; font-size: 12px;
}
QPushButton#mini:hover { background: #282833; color: #e9e9ef; }
QPushButton#miniDel:hover { color: #ff8080; border-color: rgba(255, 128, 128, 0.35); }

QFrame#card {
    background: #1a1a1f;
    border: 1px solid rgba(255, 255, 255, 0.07);
    border-radius: 11px;
}
QFrame#card:hover {
    background: #212129;
    border: 1px solid rgba(255, 255, 255, 0.14);
}
QFrame#panel {
    background: #1a1a1f;
    border: 1px solid rgba(255, 255, 255, 0.07);
    border-radius: 13px;
}

QScrollArea { border: none; background: transparent; }
QScrollArea > QWidget > QWidget { background: transparent; }
QScrollBar:vertical { background: transparent; width: 10px; margin: 0; }
QScrollBar::handle:vertical {
    background: #33333f; border-radius: 5px; min-height: 30px;
}
QScrollBar::handle:vertical:hover { background: #3f3f4d; }
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical { height: 0; }
QScrollBar::add-page:vertical, QScrollBar::sub-page:vertical { background: transparent; }
QScrollBar:horizontal { background: transparent; height: 6px; margin: 0; }
QScrollBar::handle:horizontal {
    background: #33333f; border-radius: 3px; min-width: 30px;
}
QScrollBar::handle:horizontal:hover { background: #3f3f4d; }
QScrollBar::add-line:horizontal, QScrollBar::sub-line:horizontal { width: 0; }
QScrollBar::add-page:horizontal, QScrollBar::sub-page:horizontal { background: transparent; }

QDialog {
    background: #17171b;
    border: 1px solid rgba(255, 255, 255, 0.10);
}
QComboBox {
    background: #1a1a1f; border: 1px solid rgba(255, 255, 255, 0.09);
    border-radius: 9px; padding: 0 10px; height: 34px;
}
QComboBox QAbstractItemView {
    background: #212129; border: 1px solid rgba(255, 255, 255, 0.12);
    selection-background-color: #2f3550; outline: none;
}
QToolTip {
    background: #282833; color: #e9e9ef;
    border: 1px solid rgba(255, 255, 255, 0.13); padding: 5px 8px;
}
"""
