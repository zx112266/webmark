# -*- coding: utf-8 -*-
"""本地存储：配置、SQLite 数据库。优先便携（程序目录 data/），不可写时退回 %APPDATA%\\WebMark。"""
import json
import os
import shutil
import sqlite3
import sys
import time

APP_NAME = "WebMark"
# 改名前用过的目录名，迁移时要一起找
LEGACY_APP_NAMES = ("WatchMark",)
STATUS_LABELS = {"watching": "在看", "paused": "搁置", "done": "看完", "dropped": "弃了"}
STATUS_ORDER = ["watching", "paused", "done", "dropped"]


def program_dir():
    """程序自己所在的位置：打包后是 exe 所在目录，源码运行时是 app/ 目录"""
    if getattr(sys, "frozen", False):
        return os.path.dirname(os.path.abspath(sys.executable))
    return os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def asset_dir():
    """图标等只读资源：打包后在一file解包目录，源码运行时在 app/assets"""
    if getattr(sys, "frozen", False):
        base = getattr(sys, "_MEIPASS", os.path.dirname(os.path.abspath(sys.executable)))
        return os.path.join(base, "assets")
    return os.path.join(program_dir(), "assets")


def _writable(d):
    try:
        os.makedirs(d, exist_ok=True)
        probe = os.path.join(d, ".write_test")
        with open(probe, "w", encoding="utf-8") as f:
            f.write("ok")
        os.remove(probe)
        return True
    except Exception:
        return False


def portable_dir():
    return os.path.join(program_dir(), "data")


def roaming_dir():
    base = os.environ.get("APPDATA") or os.path.expanduser("~")
    return os.path.join(base, APP_NAME)


def app_dir():
    """便携优先：数据放在程序目录下的 data 子目录；不可写时退回系统用户目录"""
    d = portable_dir()
    if _writable(d):
        return d
    d2 = roaming_dir()
    os.makedirs(d2, exist_ok=True)
    return d2


def migrate_legacy():
    """从旧的 %APPDATA% 位置搬一次数据过来（不删除原文件，只搬一次）"""
    target = portable_dir()
    if not _writable(target):
        return None
    marker = os.path.join(target, ".migrated")
    if os.path.exists(marker) or os.path.exists(os.path.join(target, "data.db")):
        return None
    # 依次找：当前目录名、改名前用过的目录名
    old = None
    for cand in [roaming_dir()] + [
            os.path.join(os.environ.get("APPDATA") or os.path.expanduser("~"), n)
            for n in LEGACY_APP_NAMES]:
        if os.path.exists(os.path.join(cand, "data.db")):
            old = cand
            break
    if not old:
        return None
    src = os.path.join(old, "data.db")
    try:
        shutil.copy2(src, os.path.join(target, "data.db"))
        for ext in ("-wal", "-shm"):
            if os.path.exists(src + ext):
                shutil.copy2(src + ext, os.path.join(target, "data.db" + ext))
        ob, tb = os.path.join(old, "backups"), os.path.join(target, "backups")
        if os.path.isdir(ob):
            shutil.copytree(ob, tb, dirs_exist_ok=True)
        cfg = os.path.join(old, "config.json")
        if os.path.exists(cfg):
            shutil.copy2(cfg, os.path.join(target, "config.json"))
        with open(marker, "w", encoding="utf-8") as f:
            f.write("migrated from " + old)
        return old
    except Exception:
        return None


def db_path():
    return os.path.join(app_dir(), "data.db")


SCHEMA = """
CREATE TABLE IF NOT EXISTS items (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    uid         TEXT UNIQUE,
    platform    TEXT NOT NULL DEFAULT 'web',
    title       TEXT NOT NULL DEFAULT '',
    progress    TEXT NOT NULL DEFAULT '',
    note        TEXT NOT NULL DEFAULT '',
    status      TEXT NOT NULL DEFAULT 'watching',
    url         TEXT NOT NULL DEFAULT '',
    cover       TEXT NOT NULL DEFAULT '',
    created_at  INTEGER NOT NULL,
    updated_at  INTEGER NOT NULL
);
CREATE TABLE IF NOT EXISTS links (
    id       INTEGER PRIMARY KEY AUTOINCREMENT,
    item_id  INTEGER NOT NULL,
    url      TEXT NOT NULL,
    added_at INTEGER NOT NULL
);
CREATE TABLE IF NOT EXISTS meta (k TEXT PRIMARY KEY, v TEXT);
CREATE INDEX IF NOT EXISTS idx_items_updated ON items(updated_at DESC);
"""


class Store:
    def __init__(self, path=None):
        self.path = path or db_path()
        self.conn = sqlite3.connect(self.path)
        self.conn.row_factory = sqlite3.Row
        self.conn.execute("PRAGMA journal_mode=WAL")
        self.conn.executescript(SCHEMA)
        self.conn.commit()

    # ── 记录 ──
    def upsert(self, rec):
        """按 uid 去重：同一个视频再次记录时更新进度，而不是新增一条。
        返回 (item_id, created: bool)"""
        now = int(time.time())
        uid = rec.get("uid")
        exist = self.find_by_uid(uid) if uid else None
        if exist:
            self.conn.execute(
                "UPDATE items SET title=?, progress=?, cover=COALESCE(NULLIF(?,''),cover),"
                " url=?, platform=?, updated_at=?, status=CASE WHEN status IN ('done','dropped')"
                " THEN 'watching' ELSE status END WHERE id=?",
                (rec.get("title") or exist["title"], rec.get("progress") or exist["progress"],
                 rec.get("cover") or "", rec.get("url") or exist["url"],
                 rec.get("platform") or exist["platform"], now, exist["id"]))
            self.conn.commit()
            return exist["id"], False

        # 导入时间：正常导入用当前时间；从备份恢复时沿用原始导入时间，时长才不会被清零
        try:
            created = int(rec.get("created_at") or now)
        except (TypeError, ValueError):
            created = now
        if created <= 0 or created > now + 86400:
            created = now

        cur = self.conn.execute(
            "INSERT INTO items (uid, platform, title, progress, note, status, url, cover,"
            " created_at, updated_at) VALUES (?,?,?,?,?,?,?,?,?,?)",
            (uid, rec.get("platform", "web"), rec.get("title") or "",
             rec.get("progress") or "", rec.get("note") or "",
             rec.get("status", "watching"), rec.get("url") or "", rec.get("cover") or "",
             created, now))
        self.conn.commit()
        return cur.lastrowid, True

    def find_by_uid(self, uid):
        if not uid:
            return None
        return self.conn.execute("SELECT * FROM items WHERE uid=?", (uid,)).fetchone()

    def find_by_title(self, title):
        return self.conn.execute(
            "SELECT * FROM items WHERE lower(title)=lower(?) ORDER BY updated_at DESC LIMIT 1",
            ((title or "").strip(),)).fetchone()

    def all_items(self):
        return self.conn.execute(
            "SELECT * FROM items ORDER BY updated_at DESC").fetchall()

    def update(self, item_id, **kw):
        allowed = {"uid", "title", "progress", "note", "status", "url", "cover",
                   "platform", "created_at", "updated_at"}
        fields = {k: v for k, v in kw.items() if k in allowed}
        if not fields:
            return
        # 导入/合并时可以指定更新时间，避免旧记录被误标成“刚刚看过”
        fields["updated_at"] = int(kw.get("updated_at") or time.time())
        keys = ", ".join("%s=?" % k for k in fields)
        self.conn.execute("UPDATE items SET %s WHERE id=?" % keys,
                          list(fields.values()) + [item_id])
        self.conn.commit()

    def touch(self, item_id):
        self.conn.execute("UPDATE items SET updated_at=? WHERE id=?",
                          (int(time.time()), item_id))
        self.conn.commit()

    def delete(self, item_id):
        self.conn.execute("DELETE FROM links WHERE item_id=?", (item_id,))
        self.conn.execute("DELETE FROM items WHERE id=?", (item_id,))
        self.conn.commit()

    def add_link(self, item_id, url):
        if not url:
            return False
        dup = self.conn.execute("SELECT 1 FROM links WHERE item_id=? AND url=?",
                                (item_id, url)).fetchone()
        if dup:
            return False
        self.conn.execute("INSERT INTO links (item_id, url, added_at) VALUES (?,?,?)",
                          (item_id, url, int(time.time())))
        self.conn.commit()
        return True

    def links_of(self, item_id):
        return self.conn.execute(
            "SELECT url FROM links WHERE item_id=? ORDER BY added_at DESC",
            (item_id,)).fetchall()

    def counts(self):
        rows = self.conn.execute(
            "SELECT status, COUNT(*) c FROM items GROUP BY status").fetchall()
        out = {r["status"]: r["c"] for r in rows}
        out["all"] = sum(out.values())
        return out

    def counts_by_platform(self, status=None):
        """按来源统计条数；传 status 时只统计该状态下的（用于来源按钮上的数字）"""
        if status and status != "all":
            rows = self.conn.execute(
                "SELECT platform, COUNT(*) c FROM items WHERE status=? "
                "GROUP BY platform", (status,)).fetchall()
        else:
            rows = self.conn.execute(
                "SELECT platform, COUNT(*) c FROM items GROUP BY platform").fetchall()
        return {r["platform"]: r["c"] for r in rows}

    def get_meta(self, k, default=None):
        r = self.conn.execute("SELECT v FROM meta WHERE k=?", (k,)).fetchone()
        return r["v"] if r else default

    def set_meta(self, k, v):
        self.conn.execute("INSERT INTO meta (k,v) VALUES (?,?) "
                          "ON CONFLICT(k) DO UPDATE SET v=excluded.v", (k, str(v)))
        self.conn.commit()

    def close(self):
        try:
            self.conn.close()
        except Exception:
            pass


# ────────────────────────── 配置 ──────────────────────────
DEFAULT_CONFIG = {
    "backup_dir": "",        # 空 = 默认 <程序目录>\data\backups
    "keep_snapshots": 30,
    "open_in_browser": True,
}


def config_path():
    return os.path.join(app_dir(), "config.json")


def load_config():
    cfg = dict(DEFAULT_CONFIG)
    try:
        with open(config_path(), "r", encoding="utf-8") as f:
            cfg.update(json.load(f))
    except Exception:
        pass
    if not cfg.get("backup_dir"):
        cfg["backup_dir"] = os.path.join(app_dir(), "backups")
    os.makedirs(cfg["backup_dir"], exist_ok=True)
    return cfg


def save_config(cfg):
    with open(config_path(), "w", encoding="utf-8") as f:
        json.dump(cfg, f, ensure_ascii=False, indent=2)
