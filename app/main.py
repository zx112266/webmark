# -*- coding: utf-8 -*-
"""
网络夹页 / WebMark - 记住你看到哪儿了
运行： python main.py
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from PySide6.QtCore import QTimer
from PySide6.QtGui import QFont
from PySide6.QtWidgets import QApplication

from core import store
from ui.main_window import MainWindow
from ui.theme import QSS


def main():
    app = QApplication(sys.argv)
    app.setApplicationName("WebMark")
    app.setApplicationDisplayName("网络夹页")
    app.setStyleSheet(QSS)

    font = QFont("Microsoft YaHei UI", 10)
    app.setFont(font)

    store.migrate_legacy()
    win = MainWindow()
    win.show()

    if "--selftest" in sys.argv:
        QTimer.singleShot(1200, app.quit)

    return app.exec()


if __name__ == "__main__":
    sys.exit(main())
