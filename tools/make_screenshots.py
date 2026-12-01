# -*- coding: utf-8 -*-
"""生成 README 用的界面截图（不打开窗口，直接离屏渲染）。

用法：python tools/make_screenshots.py
输出：docs/screenshots/*.png

注意：截图用的是演示数据，会临时写到 app/data，跑完自动清掉，不碰真实数据。
"""
import os
import shutil
import sys
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
APP = os.path.join(ROOT, "app")
OUT = os.path.join(ROOT, "docs", "screenshots")
sys.path.insert(0, APP)

from PySide6.QtCore import Qt                                    # noqa: E402
from PySide6.QtGui import QFont                                  # noqa: E402
from PySide6.QtWidgets import QApplication                       # noqa: E402

from ui.main_window import AboutDialog, EditDialog, MainWindow     # noqa: E402
from ui.theme import QSS                                          # noqa: E402

DEMO = [
    # (平台, 标题, 进度, 状态, 导入于几天前, 上次观看于几小时前, 备注)
    ("bilibili", "名侦探柯南（中配）", "第 612 集 / 共 1284 集", "watching", 26, 2, "看到基德出场那集"),
    ("bilibili", "第一次看《明侦》reaction S2-《2046》哇，案中案", "P19 / 45", "watching", 3, 20, ""),
    ("xhs", "微信占了80G不敢删？亲测免费全导出来了", "", "watching", 12, 30, ""),
    ("douyin", "180元南美风烤肉，这肉能降维打击吗", "", "watching", 1, 5, ""),
    ("wechat", "我老公四十来岁，忽然被公司裁了，离开时拿了30万补偿金", "", "paused", 8, 96, ""),
    ("web", "碧蓝航线WIKI", "第 3 章", "done", 40, 300, "演习编队那节"),
    ("zhihu", "如何评价 2026 年的显卡市场？", "", "watching", 2, 12, ""),
]


def settle(app, n=40):
    for _ in range(n):
        app.processEvents()
        time.sleep(0.02)


def main():
    os.makedirs(OUT, exist_ok=True)
    shutil.rmtree(os.path.join(APP, "data"), ignore_errors=True)

    app = QApplication(sys.argv)
    app.setStyleSheet(QSS)
    app.setFont(QFont("Microsoft YaHei UI", 10))

    win = MainWindow()
    win.setAttribute(Qt.WA_DontShowOnScreen, True)
    win.resize(1120, 860)
    win.show()

    now = int(time.time())
    for i, (plat, title, prog, status, days, hours, note) in enumerate(DEMO):
        item_id, _ = win.store.upsert({
            "uid": "demo:%d" % i, "platform": plat, "title": title,
            "progress": prog, "status": status, "note": note,
            "url": "https://example.com/%d" % i,
            "created_at": now - 86400 * days - 3600 * (i + 1)})
        # upsert 会把更新时间设成"现在"，这里改成更自然的相对时间
        win.store.update(item_id, updated_at=now - 3600 * hours - 60 * (i * 7))
    win.refresh()
    settle(app)
    win.grab().save(os.path.join(OUT, "main.png"))
    print("main.png")

    # 「按来源筛选」这张要让人一眼看出筛选效果：临时补两条 B站，凑到 4 条再拍
    extra = [
        ("bilibili", "进击的巨人 最终季 第 5 集", "第 5 集 / 共 16 集", "watching", 5, 8),
        ("bilibili", "Rust 入门到放弃 第 12 讲", "P12 / 32", "paused", 15, 200),
    ]
    extra_ids = []
    for j, (plat, title, prog, status, days, hours) in enumerate(extra):
        iid, _ = win.store.upsert({
            "uid": "demo:extra:%d" % j, "platform": plat, "title": title,
            "progress": prog, "status": status, "url": "https://example.com/e%d" % j,
            "created_at": now - 86400 * days})
        win.store.update(iid, updated_at=now - 3600 * hours)
        extra_ids.append(iid)

    win.resize(1120, 700)
    win.set_platform("bilibili")
    settle(app)
    win.grab().save(os.path.join(OUT, "filter.png"))
    print("filter.png")

    for iid in extra_ids:
        win.store.delete(iid)
    win.resize(1120, 860)

    win.set_platform("all")
    settle(app)
    row = win.store.conn.execute(
        "SELECT * FROM items WHERE platform='bilibili' ORDER BY id LIMIT 1").fetchone()
    dlg = EditDialog(row)
    dlg.setAttribute(Qt.WA_DontShowOnScreen, True)
    dlg.show()
    settle(app, 20)
    dlg.grab().save(os.path.join(OUT, "edit.png"))
    print("edit.png")

    about = AboutDialog(win)
    about.setAttribute(Qt.WA_DontShowOnScreen, True)
    about.show()
    settle(app, 20)
    about.grab().save(os.path.join(OUT, "about.png"))
    print("about.png")

    win.store.close()
    shutil.rmtree(os.path.join(APP, "data"), ignore_errors=True)
    print("输出目录:", OUT)


if __name__ == "__main__":
    main()
