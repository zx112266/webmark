# -*- coding: utf-8 -*-
"""备份：每日 JSON 快照 + 手动导入导出。目标是把"重装系统/崩溃"变成一次导入动作。"""
import glob
import json
import os
import shutil
import time
from datetime import datetime

from . import store


SNAP_PREFIX = "webmark"
# 改名前的前缀也认，否则老快照会从列表里消失
SNAP_PATTERNS = ("webmark-*.json", "watchmark-*.json")


def _snapshot_name():
    return "%s-%s.json" % (SNAP_PREFIX, datetime.now().strftime("%Y-%m-%d"))


def snapshots(d):
    """目录下所有快照（含改名前的），按文件名排序"""
    out = []
    for pat in SNAP_PATTERNS:
        out.extend(glob.glob(os.path.join(d, pat)))
    return sorted(set(out))


def dump(store_obj):
    """导出成可读的 JSON 结构"""
    items = []
    for r in store_obj.all_items():
        items.append({
            "id": r["id"], "uid": r["uid"], "platform": r["platform"],
            "title": r["title"], "progress": r["progress"], "note": r["note"],
            "status": r["status"], "url": r["url"], "cover": r["cover"],
            "created_at": r["created_at"], "updated_at": r["updated_at"],
            "links": [x["url"] for x in store_obj.links_of(r["id"])],
        })
    return {"app": store.APP_NAME, "version": 1,
            "exported_at": datetime.now().isoformat(timespec="seconds"),
            "count": len(items), "items": items}


def daily_snapshot(store_obj, cfg):
    """每天一份快照，只保留最近 N 份。

    同一天内会不断刷新覆盖（原子写入），不能"文件已存在就直接跳过"——
    否则当天第一次启动时如果库是空的，这一天的快照就永远是空的。
    """
    d = cfg["backup_dir"]
    os.makedirs(d, exist_ok=True)
    path = os.path.join(d, _snapshot_name())
    data = dump(store_obj)
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)
    os.replace(tmp, path)          # 原子替换：中途崩溃也不会留下半截 JSON
    # 轮转
    snaps = snapshots(d)
    keep = int(cfg.get("keep_snapshots", 30))
    for old in snaps[:-keep] if len(snaps) > keep else []:
        try:
            os.remove(old)
        except OSError:
            pass
    store_obj.set_meta("last_snapshot", time.strftime("%Y-%m-%d %H:%M"))
    return path


def export_to(store_obj, path):
    with open(path, "w", encoding="utf-8") as f:
        json.dump(dump(store_obj), f, ensure_ascii=False, indent=2)
    return path


def import_from(store_obj, path):
    """按 uid 合并：已有的更新（取较新的时间），没有的新增。不删除本地数据。"""
    with open(path, "r", encoding="utf-8") as f:
        data = json.load(f)
    items = data.get("items", []) if isinstance(data, dict) else data
    added = updated = skipped = 0
    for it in items:
        uid = it.get("uid")
        exist = None
        if uid:
            exist = store_obj.find_by_uid(uid)
        if not exist and not uid:
            exist = store_obj.find_by_title(it.get("title"))
        if exist:
            if int(it.get("updated_at", 0)) > int(exist["updated_at"]):
                # 导入时间取更早的那个：换电脑恢复后，导入时长接着原来的算
                created = int(exist["created_at"] or 0)
                inc_created = int(it.get("created_at") or 0)
                if inc_created and (not created or inc_created < created):
                    created = inc_created
                store_obj.update(exist["id"], title=it.get("title") or exist["title"],
                                 progress=it.get("progress") or exist["progress"],
                                 note=it.get("note") or exist["note"],
                                 status=it.get("status") or exist["status"],
                                 url=it.get("url") or exist["url"],
                                 created_at=created or None,
                                 updated_at=int(it.get("updated_at") or 0) or None)
                updated += 1
            else:
                skipped += 1
        else:
            new_id, _ = store_obj.upsert({
                "uid": uid, "platform": it.get("platform", "web"),
                "title": it.get("title") or "", "progress": it.get("progress") or "",
                "note": it.get("note") or "", "status": it.get("status", "watching"),
                "url": it.get("url") or "", "cover": it.get("cover") or "",
                "created_at": it.get("created_at")})
            for u in it.get("links", []):
                store_obj.add_link(new_id, u)
            added += 1
    return added, updated, skipped


def latest_snapshot(cfg):
    snaps = snapshots(cfg["backup_dir"])
    return snaps[-1] if snaps else None


def integrity_check(path=None):
    """启动自检：库文件损坏时返回 False，调用方可以提示从快照恢复"""
    p = path or store.db_path()
    try:
        import sqlite3
        c = sqlite3.connect(p)
        r = c.execute("PRAGMA integrity_check").fetchone()
        c.close()
        return bool(r) and r[0] == "ok"
    except Exception:
        return False


def restore_from_snapshot(store_obj, cfg):
    """库损坏时：把当前库改名留档，再建新库并导入最近快照"""
    snap = latest_snapshot(cfg)
    if not snap:
        return False
    bad = store.db_path() + ".corrupt-%s" % time.strftime("%Y%m%d%H%M%S")
    store_obj.close()
    try:
        shutil.move(store.db_path(), bad)
    except OSError:
        pass
    return snap, bad
