# -*- coding: utf-8 -*-
"""主窗口：粘贴 -> 解析 -> 入库 -> 找回。"""
import os
import time
from datetime import datetime

from PySide6.QtCore import (QEvent, QObject, QRunnable, Qt, QThreadPool, QTimer,
                            QUrl, Signal)
from PySide6.QtGui import (QColor, QDesktopServices, QKeySequence,
                           QPainter, QShortcut)
from PySide6.QtWidgets import (QButtonGroup, QComboBox, QDialog,
                               QDialogButtonBox, QFileDialog, QFormLayout, QFrame,
                               QHBoxLayout, QLabel, QLineEdit, QMainWindow, QMessageBox,
                               QPushButton, QScrollArea, QSizePolicy, QVBoxLayout, QWidget)

import version
from core import backup, parser, store
from . import icons
from .titlebar import TitleBar, attach_dialog

PLAT_META = {
    "bilibili": ("B", "#fb7299", "rgba(251,114,153,0.14)", "B站"),
    "douyin": ("抖", "#2ee6d6", "rgba(46,230,214,0.11)", "抖音"),
    "xhs": ("红", "#ff4d5e", "rgba(255,77,94,0.14)", "小红书"),
    "wechat": ("公", "#07c160", "rgba(7,193,96,0.13)", "公众号"),
    "web": ("网", "#9a9aa8", "rgba(154,154,168,0.13)", "网页"),
    "other": ("他", "#8b8b98", "rgba(139,139,152,0.13)", "其他"),
}

# 来源筛选的固定顺序；未知平台一律归到 other
PLAT_ORDER = ["bilibili", "xhs", "douyin", "wechat", "web", "other"]
KNOWN_PLATFORMS = set(PLAT_ORDER[:-1])


def plat_group(p):
    return p if p in KNOWN_PLATFORMS else "other"


def grouped_counts(raw):
    """把零散平台计数归到固定分组：未知来源合并进 other"""
    out = {}
    for p, c in (raw or {}).items():
        g = plat_group(p)
        out[g] = out.get(g, 0) + c
    return out

STATUS_STYLE = {
    "watching": ("#4ade80", "rgba(74,222,128,0.10)", "rgba(74,222,128,0.22)"),
    "paused":   ("#fbbf24", "rgba(251,191,36,0.10)", "rgba(251,191,36,0.22)"),
    "done":     ("#9ca3af", "rgba(156,163,175,0.10)", "rgba(156,163,175,0.20)"),
    "dropped":  ("#e07a7a", "rgba(224,122,122,0.09)", "rgba(224,122,122,0.20)"),
}


def ago(ts):
    d = max(0, time.time() - int(ts or 0))
    if d < 3600:
        return "%d 分钟前" % max(1, int(d // 60))
    if d < 86400:
        return "%d 小时前" % int(d // 3600)
    if d < 86400 * 30:
        return "%d 天前" % int(d // 86400)
    return "%d 个月前" % int(d // (86400 * 30))


def short(s, n=46):
    s = s or ""
    return s if len(s) <= n else s[:n - 1] + "…"


def fmt_full(ts):
    """完整时间：2026-12-01 02:15"""
    if not ts:
        return "—"
    try:
        return datetime.fromtimestamp(int(ts)).strftime("%Y-%m-%d %H:%M")
    except (ValueError, OSError, OverflowError):
        return "—"


def fmt_time(ts):
    """卡片用的短时间：今年的省略年份"""
    if not ts:
        return "—"
    try:
        dt = datetime.fromtimestamp(int(ts))
    except (ValueError, OSError, OverflowError):
        return "—"
    return dt.strftime("%m-%d %H:%M") if dt.year == datetime.now().year \
        else dt.strftime("%Y-%m-%d")


def fmt_span(sec):
    """把“多久”说成人话：25 分钟 / 3 小时 / 3 天 5 小时 / 2 个月 / 1 年 2 个月"""
    s = int(max(0, sec or 0))
    if s < 60:
        return "不到 1 分钟"
    if s < 3600:
        return "%d 分钟" % (s // 60)
    if s < 86400:
        return "%d 小时" % (s // 3600)
    d, h = s // 86400, (s % 86400) // 3600
    if d < 7 and h:
        return "%d 天 %d 小时" % (d, h)
    if d < 60:
        return "%d 天" % d
    if d < 365:
        return "%d 个月" % (d // 30)
    y, m = d // 365, (d % 365) // 30
    return "%d 年 %d 个月" % (y, m) if m else "%d 年" % y


class ElidedLabel(QLabel):
    """按实际宽度省略号截断，避免长标题把卡片挤坏"""

    def __init__(self, text="", color="#e9e9ef", parent=None):
        super().__init__(parent)
        self._full = text or ""
        self._color = QColor(color)
        self.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)
        self.setMinimumWidth(0)
        super().setText(self._full)

    def setText(self, t):
        self._full = t or ""
        super().setText(self._full)
        self.update()

    def fullText(self):
        return self._full

    def paintEvent(self, e):
        painter = QPainter(self)
        painter.setPen(self._color)
        fm = self.fontMetrics()
        txt = fm.elidedText(self._full, Qt.ElideRight, max(0, self.width() - 2))
        painter.drawText(self.rect(), int(Qt.AlignLeft | Qt.AlignVCenter), txt)


class HScrollArea(QScrollArea):
    """横向滚动条容器：窗口变窄时可左右滑，鼠标滚轮也能横向滚"""

    def wheelEvent(self, e):
        bar = self.horizontalScrollBar()
        if bar.maximum() > 0:
            bar.setValue(bar.value() - e.angleDelta().y())
            e.accept()
        else:
            super().wheelEvent(e)


class Body(QWidget):
    """内容区：无边框窗口靠它做边缘拖拽缩放（边距区域里收得到鼠标）"""

    M = 6

    def __init__(self, win):
        super().__init__()
        self._win = win
        self.setMouseTracking(True)

    def _edges(self, pos):
        if self._win.isMaximized():
            return Qt.Edge(0)
        r, m = self.rect(), self.M
        e = Qt.Edge(0)
        if pos.x() <= m:
            e |= Qt.LeftEdge
        elif pos.x() >= r.width() - m:
            e |= Qt.RightEdge
        if pos.y() <= m:
            e |= Qt.TopEdge
        elif pos.y() >= r.height() - m:
            e |= Qt.BottomEdge
        return e

    def _cursor_for(self, e):
        left, right = bool(e & Qt.LeftEdge), bool(e & Qt.RightEdge)
        top, bottom = bool(e & Qt.TopEdge), bool(e & Qt.BottomEdge)
        if (left and top) or (right and bottom):
            return Qt.SizeFDiagCursor
        if (right and top) or (left and bottom):
            return Qt.SizeBDiagCursor
        if left or right:
            return Qt.SizeHorCursor
        if top or bottom:
            return Qt.SizeVerCursor
        return None

    def mouseMoveEvent(self, e):
        c = self._cursor_for(self._edges(e.position().toPoint()))
        if c is None:
            self.unsetCursor()
        else:
            self.setCursor(c)
        super().mouseMoveEvent(e)

    def leaveEvent(self, e):
        self.unsetCursor()
        super().leaveEvent(e)

    def mousePressEvent(self, e):
        if e.button() == Qt.LeftButton:
            edges = self._edges(e.position().toPoint())
            if edges:
                handle = self._win.windowHandle()
                if handle is not None:
                    handle.startSystemResize(edges)
                    e.accept()
                    return
        super().mousePressEvent(e)


class Bridge(QObject):
    parsed = Signal(object, int)


class ParseTask(QRunnable):
    def __init__(self, raw, item_id, bridge):
        super().__init__()
        self.raw, self.item_id, self.bridge = raw, item_id, bridge

    def run(self):
        try:
            res = parser.parse(self.raw)
        except Exception as e:
            res = {"ok": False, "platform": "web", "title": "", "url": "",
                   "error": "解析异常：%s" % e}
        try:
            self.bridge.parsed.emit(res, self.item_id)
        except RuntimeError:
            pass


class Card(QFrame):
    def __init__(self, row, on_open, on_edit, on_cycle, on_delete):
        super().__init__()
        self.row = row
        self.on_open = on_open
        self.setObjectName("card")
        self.setFixedHeight(68)
        self.setCursor(Qt.PointingHandCursor)

        h = QHBoxLayout(self)
        h.setContentsMargins(14, 10, 14, 10)
        h.setSpacing(12)

        plat = row["platform"] or "web"
        ab, color, bg, name = PLAT_META.get(plat_group(plat), PLAT_META["other"])
        badge = QLabel(ab)
        badge.setFixedSize(32, 32)
        badge.setAlignment(Qt.AlignCenter)
        badge.setStyleSheet("background:%s; color:%s; border-radius:9px;"
                            " font-weight:600; font-size:13px;" % (bg, color))
        h.addWidget(badge)

        col = QVBoxLayout()
        col.setSpacing(3)
        col.setContentsMargins(0, 0, 0, 0)
        title = ElidedLabel(row["title"] or "（未命名）", "#e9e9ef")
        title.setObjectName("title")
        title.setToolTip(row["title"] or "")
        created = int(row["created_at"] or row["updated_at"] or time.time())
        age = time.time() - created
        span = fmt_span(age)
        sub_txt = "%s · 导入 %s · %s" % (name, fmt_time(created),
                                         "刚导入" if age < 60 else "已存 " + span)
        if row["updated_at"] and int(row["updated_at"]) - created > 60:
            sub_txt += " · 上次 %s" % ago(row["updated_at"])
        if row["note"]:
            sub_txt += " · " + short(row["note"], 20)
        sub = ElidedLabel(sub_txt, "#5d5d69")
        sub.setObjectName("sub")
        sub.setToolTip("导入时间：%s\n导入时长：%s\n上次更新：%s"
                       % (fmt_full(created), span, fmt_full(row["updated_at"])))
        col.addWidget(title)
        col.addWidget(sub)
        h.addLayout(col, 1)

        prog = QLabel(row["progress"] or "—")
        prog.setStyleSheet("background:rgba(255,255,255,0.055); color:#c3c3d0;"
                           " border:1px solid rgba(255,255,255,0.07); border-radius:7px;"
                           " padding:3px 10px; font-size:12px;")
        prog.setToolTip(row["progress"] or "")
        h.addWidget(prog, 0)

        st = row["status"] or "watching"
        c, bg2, bd = STATUS_STYLE.get(st, STATUS_STYLE["watching"])
        st_btn = QPushButton(store.STATUS_LABELS.get(st, st))
        st_btn.setFixedHeight(24)
        st_btn.setCursor(Qt.PointingHandCursor)
        st_btn.setToolTip("点一下切换状态")
        st_btn.setStyleSheet(
            "QPushButton{background:%s;color:%s;border:1px solid %s;border-radius:12px;"
            "padding:0 10px;font-size:11px;}"
            "QPushButton:hover{border-color:%s;}" % (bg2, c, bd, c))
        st_btn.clicked.connect(lambda: on_cycle(row["id"]))
        h.addWidget(st_btn, 0)

        for text, tip, cb, name2 in (
                ("打开", "用浏览器打开上次的链接", lambda: on_open(row["id"]), "mini"),
                ("改", "编辑标题、进度、备注", lambda: on_edit(row["id"]), "mini"),
                ("删", "删除这条记录", lambda: on_delete(row["id"]), "miniDel")):
            b = QPushButton(text)
            b.setObjectName(name2)
            b.setToolTip(tip)
            b.setCursor(Qt.PointingHandCursor)
            b.clicked.connect(cb)
            h.addWidget(b)

        self.setToolTip("%s\n\n平台：%s\n导入时间：%s\n导入时长：%s\n上次更新：%s\n链接：%s"
                        % (row["title"] or "（未命名）", name, fmt_full(created), span,
                           fmt_full(row["updated_at"]), row["url"] or "—"))

    def mouseDoubleClickEvent(self, e):
        self.on_open(self.row["id"])


class EditDialog(QDialog):
    def __init__(self, row, parent=None):
        super().__init__(parent)
        self.setWindowFlag(Qt.FramelessWindowHint, True)
        self.setWindowTitle("编辑记录")
        self.setMinimumWidth(430)
        self.row = row
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(0)
        self.bar = attach_dialog(self, "编辑记录")

        inner = QWidget()
        v = QVBoxLayout(inner)
        v.setContentsMargins(20, 16, 20, 16)
        v.setSpacing(12)
        outer.addWidget(inner, 1)

        form = QFormLayout()
        form.setSpacing(10)
        form.setLabelAlignment(Qt.AlignRight | Qt.AlignVCenter)

        self.title = QLineEdit(row["title"] or "")
        self.progress = QLineEdit(row["progress"] or "")
        self.progress.setPlaceholderText("例如：第 601 集 / P14 / 看到一半")
        self.note = QLineEdit(row["note"] or "")
        self.url = QLineEdit(row["url"] or "")
        self.status = QComboBox()
        for k in store.STATUS_ORDER:
            self.status.addItem(store.STATUS_LABELS[k], k)
        idx = store.STATUS_ORDER.index(row["status"]) if row["status"] in store.STATUS_ORDER else 0
        self.status.setCurrentIndex(idx)

        form.addRow("作品名", self.title)
        form.addRow("进度", self.progress)
        form.addRow("备注", self.note)
        form.addRow("状态", self.status)
        form.addRow("链接", self.url)
        v.addLayout(form)

        created = int(row["created_at"] or row["updated_at"] or time.time())
        meta = QLabel("导入时间　%s　·　导入时长　%s\n上次更新　%s"
                      % (fmt_full(created), fmt_span(time.time() - created),
                         fmt_full(row["updated_at"])))
        meta.setObjectName("faint")
        meta.setWordWrap(True)
        v.addWidget(meta)

        box = QDialogButtonBox(QDialogButtonBox.Save | QDialogButtonBox.Cancel)
        box.button(QDialogButtonBox.Save).setText("保存")
        box.button(QDialogButtonBox.Save).setObjectName("primary")
        box.button(QDialogButtonBox.Cancel).setText("取消")
        box.accepted.connect(self.accept)
        box.rejected.connect(self.reject)
        v.addWidget(box)


class AboutDialog(QDialog):
    """关于：仓库地址 + 一句话说明 + 版本号"""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowFlag(Qt.FramelessWindowHint, True)
        self.setWindowTitle("关于 %s" % version.APP_CN)
        self.setWindowIcon(icons.app_icon())
        self.setFixedWidth(468)
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(0)
        self.bar = attach_dialog(self, "关于")

        inner = QWidget()
        v = QVBoxLayout(inner)
        v.setContentsMargins(22, 18, 22, 16)
        v.setSpacing(0)
        outer.addWidget(inner, 1)

        head = QHBoxLayout()
        head.setSpacing(13)
        logo = QLabel()
        logo.setPixmap(icons.logo_pixmap(44))
        logo.setFixedSize(44, 44)
        head.addWidget(logo, 0, Qt.AlignTop)
        col = QVBoxLayout()
        col.setSpacing(4)
        name = QLabel(version.APP_CN)
        name.setObjectName("aboutName")
        sub = QLabel("%s · v%s · %s 协议" % (version.APP_EN, version.VERSION, version.LICENSE))
        sub.setObjectName("aboutVer")
        col.addWidget(name)
        col.addWidget(sub)
        head.addLayout(col, 1)
        v.addLayout(head)

        v.addSpacing(15)
        desc = QLabel("手动粘贴链接，自动解析标题、集数与进度，记下「看到哪儿了」。\n"
                      "数据全部存在程序目录里，不登录、不上传，断网也能查。")
        desc.setObjectName("aboutDesc")
        desc.setWordWrap(True)
        v.addWidget(desc)

        v.addSpacing(16)
        cap = QLabel("项目仓库")
        cap.setObjectName("faint")
        v.addWidget(cap)
        v.addSpacing(7)
        row = QHBoxLayout()
        row.setSpacing(8)
        link = QLabel('<a href="%s" style="color:#8ea9ff; text-decoration:none">%s</a>'
                      % (version.REPO, version.REPO.split("//", 1)[-1]))
        link.setOpenExternalLinks(True)
        link.setCursor(Qt.PointingHandCursor)
        link.setToolTip(version.REPO)
        row.addWidget(link, 1)
        self.copy_btn = QPushButton("复制地址")
        self.copy_btn.setObjectName("mini")
        self.copy_btn.setCursor(Qt.PointingHandCursor)
        self.copy_btn.setToolTip(version.REPO)
        self.copy_btn.clicked.connect(self._copy_repo)
        row.addWidget(self.copy_btn)
        open_btn = QPushButton("打开仓库")
        open_btn.setObjectName("mini")
        open_btn.setCursor(Qt.PointingHandCursor)
        open_btn.clicked.connect(lambda: QDesktopServices.openUrl(QUrl(version.REPO)))
        row.addWidget(open_btn)
        v.addLayout(row)

        v.addSpacing(18)
        hr = QFrame()
        hr.setObjectName("hr")
        hr.setFixedHeight(1)
        v.addWidget(hr)
        v.addSpacing(12)

        foot = QHBoxLayout()
        foot.setSpacing(8)
        tip = QLabel("作者 @%s　·　遇到问题欢迎在仓库里提 Issue" % version.AUTHOR)
        tip.setObjectName("faint")
        foot.addWidget(tip, 1)
        close = QPushButton("关闭")
        close.setObjectName("mini")
        close.setCursor(Qt.PointingHandCursor)
        close.clicked.connect(self.accept)
        foot.addWidget(close)
        v.addLayout(foot)

        self.adjustSize()
        if parent is not None:
            g = parent.geometry()
            self.move(g.center().x() - self.width() // 2,
                      g.center().y() - self.height() // 2)

    def _copy_repo(self):
        QApplication.clipboard().setText(version.REPO)
        self.copy_btn.setText("已复制")
        QTimer.singleShot(1200, lambda: self.copy_btn.setText("复制地址"))


class Footer(QWidget):
    """底部栏：左右两组按布局排，版本号按窗口宽度真正居中（不受两侧长短影响）"""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.ver = QLabel("v%s" % version.VERSION, self)
        self.ver.setObjectName("ver")
        self.ver.setToolTip("%s %s · 点「关于」看仓库地址" % (version.APP_CN, version.VERSION))
        self.ver.adjustSize()

    def resizeEvent(self, e):
        super().resizeEvent(e)
        self.ver.adjustSize()
        self.ver.move((self.width() - self.ver.width()) // 2,
                      (self.height() - self.ver.height()) // 2)
        self.ver.raise_()


class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("网络夹页")
        self.setWindowFlag(Qt.FramelessWindowHint, True)
        self.setWindowIcon(icons.app_icon())
        self.resize(1080, 720)
        self.setMinimumSize(880, 560)

        self.store = store.Store()
        self.cfg = store.load_config()
        self.filter = "all"
        self.plat_filter = "all"
        self.plat_chips = {}
        self.pool = QThreadPool.globalInstance()
        self.bridge = Bridge()
        self.bridge.parsed.connect(self.on_parsed)
        self._pending = {}

        # 数据变动后延迟补写快照：写得太频繁没必要，但崩溃时最多只丢 6 秒的操作
        self._snap_timer = QTimer(self)
        self._snap_timer.setSingleShot(True)
        self._snap_timer.setInterval(6000)
        self._snap_timer.timeout.connect(self._write_snapshot)

        self._build()
        self._startup_check()
        self.refresh()
        self.url_edit.setFocus()

    # ────────────────────────── 界面搭建 ──────────────────────────
    def _build(self):
        root = QWidget()
        root.setObjectName("root")
        self.setCentralWidget(root)
        outer = QVBoxLayout(root)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(0)

        # 顶部：标题栏（图标 + 名称 + 搜索 + 窗口按钮）
        self.search = QLineEdit()
        self.search.setObjectName("search")
        self.search.setPlaceholderText("搜名称、进度或备注…")
        self.search.setFixedSize(244, 30)
        self.search.textChanged.connect(lambda _: self.refresh())
        self.titlebar = TitleBar(self)
        self.titlebar.set_search(self.search)
        outer.addWidget(self.titlebar)

        body = Body(self)
        v = QVBoxLayout(body)
        v.setContentsMargins(22, 16, 22, 14)
        v.setSpacing(12)
        outer.addWidget(body, 1)

        # 粘贴区
        panel = QFrame()
        panel.setObjectName("panel")
        pv = QVBoxLayout(panel)
        pv.setContentsMargins(14, 13, 14, 11)
        pv.setSpacing(8)

        row = QHBoxLayout()
        row.setSpacing(9)
        self.url_edit = QLineEdit()
        self.url_edit.setObjectName("paste")
        self.url_edit.setPlaceholderText("粘贴视频地址或整段分享文案，回车记录")
        self.url_edit.returnPressed.connect(self.add_from_input)
        btn = QPushButton("记录")
        btn.setObjectName("primary")
        btn.setCursor(Qt.PointingHandCursor)
        btn.clicked.connect(self.add_from_input)
        row.addWidget(self.url_edit, 1)
        row.addWidget(btn, 0)
        pv.addLayout(row)

        hint = QLabel("B站自动取标题和集数 · 抖音和小红书建议粘贴整段分享文案 · 数据全部存在本机")
        hint.setObjectName("faint")
        pv.addWidget(hint)
        v.addWidget(panel)

        # 来源筛选：横向可滑动的胶囊按钮，带条数（数据多了可以左右滑）
        srow = QHBoxLayout()
        srow.setSpacing(7)
        slabel = QLabel("来源")
        slabel.setObjectName("faint")
        slabel.setFixedWidth(28)
        srow.addWidget(slabel)
        self.plat_scroll = HScrollArea()
        self.plat_scroll.setFixedHeight(38)
        self.plat_scroll.setWidgetResizable(True)
        self.plat_scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAsNeeded)
        self.plat_scroll.setVerticalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.plat_scroll.setFrameShape(QFrame.NoFrame)
        ph = QWidget()
        self.plat_layout = QHBoxLayout(ph)
        self.plat_layout.setContentsMargins(0, 0, 0, 0)
        self.plat_layout.setSpacing(7)
        self.plat_layout.addStretch(1)
        self.plat_scroll.setWidget(ph)
        # 按钮只创建一次，后面只改文字和顺序，避免每帧重建产生残影
        self.plat_chips = {}
        self.plat_group = QButtonGroup(self)
        self.plat_group.setExclusive(True)
        for key in ["all"] + PLAT_ORDER:
            b = QPushButton("")
            b.setObjectName("chip")
            b.setCheckable(True)
            b.setCursor(Qt.PointingHandCursor)
            b.clicked.connect(lambda _=False, k=key: self.set_platform(k))
            self.plat_group.addButton(b)
            self.plat_chips[key] = b
            self.plat_layout.insertWidget(self.plat_layout.count() - 1, b)
        srow.addWidget(self.plat_scroll, 1)
        v.addLayout(srow)

        # 筛选
        fr = QHBoxLayout()
        fr.setSpacing(7)
        flabel = QLabel("状态")
        flabel.setObjectName("faint")
        flabel.setFixedWidth(28)
        fr.addWidget(flabel)
        self.group = QButtonGroup(self)
        self.group.setExclusive(True)
        self.chips = {}
        for key, label in (("all", "全部"), ("watching", "在看"),
                           ("paused", "搁置"), ("done", "看完")):
            b = QPushButton(label)
            b.setObjectName("chip")
            b.setCheckable(True)
            b.setCursor(Qt.PointingHandCursor)
            if key == "all":
                b.setChecked(True)
            b.clicked.connect(lambda _=False, k=key: self.set_filter(k))
            self.group.addButton(b)
            self.chips[key] = b
            fr.addWidget(b)
        fr.addStretch(1)
        self.info = QLabel("")
        self.info.setObjectName("faint")
        fr.addWidget(self.info)
        v.addLayout(fr)

        # 列表
        self.scroll = QScrollArea()
        self.scroll.setWidgetResizable(True)
        self.scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        holder = QWidget()
        self.list_layout = QVBoxLayout(holder)
        self.list_layout.setContentsMargins(0, 0, 6, 0)
        self.list_layout.setSpacing(8)
        self.list_layout.addStretch(1)
        self.scroll.setWidget(holder)
        v.addWidget(self.scroll, 1)

        # 底部：左计数、中版本号（Footer 里绝对居中）、右操作按钮
        self.footer = Footer()
        bar = QHBoxLayout(self.footer)
        bar.setContentsMargins(0, 0, 0, 0)
        bar.setSpacing(10)
        self.count_label = QLabel("共 0 条记录")
        self.count_label.setObjectName("faint")
        dot = QLabel("●")
        dot.setStyleSheet("color:#4ade80; font-size:9px;")
        self.snap_label = QLabel("")
        self.snap_label.setObjectName("faint")
        bar.addWidget(self.count_label)
        bar.addWidget(dot)
        bar.addWidget(self.snap_label)
        bar.addStretch(1)
        btns = []
        for text, cb in (("关于", self.open_about),
                         ("备份设置", self.open_settings),
                         ("导出备份", self.export_backup),
                         ("导入备份", self.import_backup)):
            b = QPushButton(text)
            b.setObjectName("mini")
            b.setCursor(Qt.PointingHandCursor)
            b.clicked.connect(cb)
            btns.append(b)
            bar.addWidget(b)
        # 统一宽度：两字的「关于」和四字的按钮看起来一样长
        w = max(b.sizeHint().width() for b in btns)
        for b in btns:
            b.setFixedWidth(w)
        v.addWidget(self.footer)

        sc = QShortcut(QKeySequence("Ctrl+F"), self)
        sc.activated.connect(lambda: self.search.setFocus())
        sc2 = QShortcut(QKeySequence("Escape"), self)
        sc2.activated.connect(self._esc)

    def _esc(self):
        if self.search.hasFocus():
            self.search.clear()
        else:
            self.url_edit.setFocus()

    # ────────────────────────── 启动自检 ──────────────────────────
    def _startup_check(self):
        if not backup.integrity_check(self.store.path):
            QMessageBox.warning(
                self, "数据库检查",
                "数据库文件可能损坏。\n\n备份目录：%s\n\n如果界面数据不正常，"
                "可以用「导入备份」恢复最近一份快照。" % self.cfg["backup_dir"])
        try:
            backup.daily_snapshot(self.store, self.cfg)
        except Exception:
            pass
        last = self.store.get_meta("last_snapshot") or "—"
        self.snap_label.setText("上次快照 %s" % last)

    # ────────────────────────── 数据 ──────────────────────────
    def set_filter(self, key):
        self.filter = key
        self.refresh()

    def set_platform(self, key):
        self.plat_filter = key
        self.refresh()

    def _rebuild_platform_chips(self, counts):
        """按条数降序重排来源按钮；全部固定第一；0 条的不显示（当前选中的除外）"""
        specs = [("all", "全部", sum(counts.values()))]
        for key in PLAT_ORDER:
            c = counts.get(key, 0)
            if c or key == self.plat_filter:
                specs.append((key, PLAT_META[key][3], c))
        head, rest = specs[:1], specs[1:]
        rest.sort(key=lambda x: -x[2])
        ordered = head + rest
        keep = {k for k, _, _ in ordered}

        for key, b in self.plat_chips.items():
            if key not in keep:
                self.plat_layout.removeWidget(b)
                b.setVisible(False)

        for i, (key, label, c) in enumerate(ordered):
            b = self.plat_chips[key]
            b.setText("%s（%d）" % (label, c))
            b.setToolTip("显示全部来源" if key == "all"
                         else "只看「%s」，共 %d 条" % (label, c))
            b.setChecked(key == self.plat_filter)
            self.plat_layout.removeWidget(b)
            b.setVisible(True)
            self.plat_layout.insertWidget(i, b)

    def refresh(self):
        items = self.store.all_items()
        q = self.search.text().strip().lower()

        def keep(r):
            if self.filter != "all" and r["status"] != self.filter:
                return False
            if self.plat_filter != "all" and plat_group(r["platform"]) != self.plat_filter:
                return False
            if not q:
                return True
            hay = " ".join((r["title"] or "", r["progress"] or "", r["note"] or ""))
            return q in hay.lower()

        rows = [r for r in items if keep(r)]

        while self.list_layout.count() > 1:
            it = self.list_layout.takeAt(0)
            w = it.widget()
            if w:
                w.hide()
                w.setParent(None)      # 立刻摘掉，避免旧卡片残影盖在新卡片上
                w.deleteLater()

        if not rows:
            empty = QLabel("还没有任何记录\n\n复制一个视频地址，粘贴到上面的框里，按回车"
                           if not items else "没有匹配的记录，换个关键词试试")
            empty.setAlignment(Qt.AlignCenter)
            empty.setObjectName("faint")
            empty.setMinimumHeight(180)
            self.list_layout.insertWidget(0, empty)
        else:
            for i, r in enumerate(rows):
                self.list_layout.insertWidget(
                    i, Card(r, self.open_item, self.edit_item,
                            self.cycle_status, self.delete_item))

        counts = self.store.counts()
        for k, b in self.chips.items():
            b.setText("%s（%d）" % ({"all": "全部", "watching": "在看",
                                     "paused": "搁置", "done": "看完"}[k], counts.get(k, 0)))
        # 来源按钮的数字跟随当前状态筛选，避免"按钮写 5 条、点进去 0 条"
        self._rebuild_platform_chips(
            grouped_counts(self.store.counts_by_platform(self.filter)))
        self.count_label.setText("共 %d 条记录" % counts.get("all", 0))
        self._snap_timer.start()

    def _write_snapshot(self):
        """把当前数据写进今天的快照，避免当天快照停留在"空库"状态"""
        try:
            backup.daily_snapshot(self.store, self.cfg)
            self.snap_label.setText("上次快照 %s" % (self.store.get_meta("last_snapshot") or "—"))
        except Exception:
            pass

    def set_info(self, text, ms=3200):
        self.info.setText(text)
        QTimer.singleShot(ms, lambda: self.info.setText(""))

    # ────────────────────────── 新增 ──────────────────────────
    def add_from_input(self):
        raw = self.url_edit.text().strip()
        if not raw:
            self.set_info("先粘贴一个链接")
            return
        self.url_edit.clear()
        url, _ = parser.split_input(raw)
        plat = parser.detect(url or "")
        item_id, _ = self.store.upsert({
            "uid": None, "platform": plat, "title": "解析中…",
            "progress": "", "url": url or "", "status": "watching"})
        self._pending[item_id] = time.time()
        self.refresh()
        self.pool.start(ParseTask(raw, item_id, self.bridge))
        self.url_edit.setFocus()

    def on_parsed(self, res, item_id):
        row = self.store.conn.execute("SELECT * FROM items WHERE id=?", (item_id,)).fetchone()
        if row is None:
            return
        uid = res.get("uid")
        prog = parser.format_progress(res) or ""

        # 同一个视频已经记过 -> 更新那条，删掉这次的占位
        if uid:
            exist = self.store.find_by_uid(uid)
            if exist and exist["id"] != item_id:
                self.store.update(exist["id"],
                                  title=res.get("title") or exist["title"],
                                  progress=prog or exist["progress"],
                                  cover=res.get("cover") or "",
                                  url=res.get("url") or exist["url"],
                                  platform=res.get("platform") or exist["platform"])
                self.store.delete(item_id)
                self._pending.pop(item_id, None)
                self.refresh()
                self.set_info("已更新《%s》到 %s" % (
                    short(res.get("title") or exist["title"], 16), prog or "原进度"))
                return

        title = res.get("title") or parser.placeholder_title(res)
        self.store.update(item_id,
                          uid=None if not uid else uid,
                          title=title,
                          progress=prog,
                          cover=res.get("cover") or "",
                          url=res.get("url") or row["url"],
                          platform=res.get("platform") or row["platform"])
        self._pending.pop(item_id, None)
        self.refresh()
        if res.get("ok"):
            src = res.get("source") or ""
            self.set_info("已记录《%s》%s%s" % (short(title, 16),
                                              (" · " + prog) if prog else "",
                                              ("（%s）" % src) if src else ""))
        else:
            self.set_info("没抓到标题，已先记下链接；双击卡片可以改名字")

    # ────────────────────────── 条目操作 ──────────────────────────
    def _row(self, item_id):
        return self.store.conn.execute("SELECT * FROM items WHERE id=?", (item_id,)).fetchone()

    def open_item(self, item_id):
        row = self._row(item_id)
        if not row:
            return
        url = row["url"]
        if not url:
            links = self.store.links_of(item_id)
            url = links[0]["url"] if links else ""
        if not url:
            self.set_info("这条没有链接")
            return
        QDesktopServices.openUrl(QUrl(url))
        self.store.touch(item_id)
        self.set_info("已在浏览器打开：%s" % short(row["title"], 16))

    def edit_item(self, item_id):
        row = self._row(item_id)
        if not row:
            return
        dlg = EditDialog(row, self)
        if dlg.exec():
            self.store.update(item_id,
                              title=dlg.title.text().strip() or row["title"],
                              progress=dlg.progress.text().strip(),
                              note=dlg.note.text().strip(),
                              status=dlg.status.currentData(),
                              url=dlg.url.text().strip())
            self.refresh()
            self.set_info("已保存")

    def cycle_status(self, item_id):
        row = self._row(item_id)
        if not row:
            return
        cur = row["status"] if row["status"] in store.STATUS_ORDER else "watching"
        nxt = store.STATUS_ORDER[(store.STATUS_ORDER.index(cur) + 1) % len(store.STATUS_ORDER)]
        self.store.update(item_id, status=nxt)
        self.refresh()
        self.set_info("状态改为「%s」" % store.STATUS_LABELS[nxt])

    def delete_item(self, item_id):
        row = self._row(item_id)
        if not row:
            return
        ok = QMessageBox.question(
            self, "删除记录",
            "删除《%s》？\n\n删除后仍可从备份快照恢复。" % short(row["title"], 20),
            QMessageBox.Yes | QMessageBox.No, QMessageBox.No)
        if ok == QMessageBox.Yes:
            self.store.delete(item_id)
            self.refresh()
            self.set_info("已删除")

    # ────────────────────────── 备份 ──────────────────────────
    def open_about(self):
        AboutDialog(self).exec()

    def open_settings(self):
        d = QFileDialog.getExistingDirectory(
            self, "选择备份目录（可以选 OneDrive / 坚果云的同步文件夹）",
            self.cfg["backup_dir"])
        if d:
            self.cfg["backup_dir"] = d
            store.save_config(self.cfg)
            try:
                backup.daily_snapshot(self.store, self.cfg)
            except Exception as e:
                self.set_info("备份失败：%s" % e)
                return
            self.snap_label.setText("上次快照 %s" % (self.store.get_meta("last_snapshot") or "—"))
            self.set_info("备份目录已改为：%s" % short(d, 40))

    def export_backup(self):
        default = os.path.join(
            os.path.expanduser("~"), "Documents",
            "webmark-backup-%s.json" % datetime.now().strftime("%Y%m%d-%H%M"))
        path, _ = QFileDialog.getSaveFileName(self, "导出备份", default, "JSON 文件 (*.json)")
        if not path:
            return
        try:
            backup.export_to(self.store, path)
            self.set_info("已导出到 %s" % short(path, 40))
        except Exception as e:
            QMessageBox.warning(self, "导出失败", str(e))

    def import_backup(self):
        path, _ = QFileDialog.getOpenFileName(
            self, "选择备份文件", self.cfg["backup_dir"], "JSON 文件 (*.json)")
        if not path:
            return
        try:
            added, updated, skipped = backup.import_from(self.store, path)
        except Exception as e:
            QMessageBox.warning(self, "导入失败", str(e))
            return
        self.refresh()
        QMessageBox.information(
            self, "导入完成",
            "新增 %d 条\n更新 %d 条\n跳过 %d 条（本地已有更新版本）" % (added, updated, skipped))

    def changeEvent(self, e):
        if e.type() == QEvent.WindowStateChange and getattr(self, "titlebar", None):
            self.titlebar.sync()
        super().changeEvent(e)

    def closeEvent(self, e):
        try:
            backup.daily_snapshot(self.store, self.cfg)
        except Exception:
            pass
        self.store.close()
        super().closeEvent(e)
