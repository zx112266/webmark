# -*- coding: utf-8 -*-
"""
链接解析：把用户粘贴的链接或整段分享文案，变成一条结构化记录。

设计原则
--------
1. 纯链接和整段分享文案都要能吃。分享文案里往往直接包含标题，成功率最高。
2. 解析失败不是死路：返回 url + uid（能拿到的部分），让上层用占位标题先入库。
3. 每个平台都给出稳定的 uid，用于去重（同一视频换短链也能认出来）。
"""
import gzip
import hashlib
import html
import json
import re
import urllib.error
import urllib.request

UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36")
MOBILE_UA = ("Mozilla/5.0 (iPhone; CPU iPhone OS 17_0 like Mac OS X) "
             "AppleWebKit/605.1.15 (KHTML, like Gecko) Version/17.0 "
             "Mobile/15E148 Safari/604.1")

PLATFORMS = {"bilibili": "B站", "douyin": "抖音", "xhs": "小红书",
             "wechat": "公众号", "web": "网页"}

EP_PATTERNS = [
    r"第\s*(\d+)\s*[集话期回]",
    r"[Ee][Pp]\.?\s*(\d+)",
    r"[（(]\s*(\d+)\s*[)）]\s*$",
    r"\s(\d{1,4})\s*/\s*\d{1,4}\s*$",
]

MARKETING = ["复制此链接", "打开Dou音搜索", "直接观看视频", "打开抖音搜索",
             "复制打开抖音", "打开小红书", "查看笔记", "打开快手", "的图文作品"]


# ────────────────────────── 基础工具 ──────────────────────────
def http_get(url, referer=None, timeout=15, ua=None, retries=1, binary=False):
    headers = {
        "User-Agent": ua or UA,
        "Accept": "text/html,application/json,*/*",
        "Accept-Language": "zh-CN,zh;q=0.9",
        "Accept-Encoding": "gzip",
    }
    if referer:
        headers["Referer"] = referer
    last = None
    for _ in range(retries + 1):
        try:
            req = urllib.request.Request(url, headers=headers)
            with urllib.request.urlopen(req, timeout=timeout) as r:
                body = r.read()
                if r.headers.get("Content-Encoding") == "gzip":
                    try:
                        body = gzip.decompress(body)
                    except Exception:
                        pass
                final = r.geturl()
            return final, (body if binary else body.decode("utf-8", "replace"))
        except Exception as e:  # 网络抖动重试一次
            last = e
    raise last


def unesc(s):
    """处理 JSON 转义与 HTML 实体，避免中文乱码"""
    if not s:
        return s or ""
    if "\\u" in s:
        try:
            return json.loads('"' + s + '"')
        except Exception:
            pass
    return html.unescape(s)


def norm(s):
    return re.sub(r"\s+", " ", (s or "").replace("\u3000", " ")).strip()


def find_episode(*texts):
    for t in texts:
        if not t:
            continue
        for p in EP_PATTERNS:
            m = re.search(p, str(t))
            if m:
                return int(m.group(1))
    return None


def split_input(raw):
    """从一段文本里拆出 URL 和剩余文案"""
    raw = (raw or "").strip()
    urls = re.findall(r"https?://[^\s\u4e00-\u9fa5，。、！？\"']+", raw)
    url = urls[0].rstrip("/.,") if urls else None
    if not url:
        m = re.search(r"([a-z0-9-]+\.(?:com|cn|tv|me|net)/\S+)", raw, re.I)
        url = ("https://" + m.group(1)) if m else None
    rest = re.sub(r"https?://\S+", " ", raw)
    return url, norm(rest)


def detect(url):
    u = (url or "").lower()
    if re.search(r"bilibili\.com|b23\.tv|bili2233\.cn", u):
        return "bilibili"
    if re.search(r"xiaohongshu\.com|xhslink\.com", u):
        return "xhs"
    if re.search(r"douyin\.com|iesdouyin\.com", u):
        return "douyin"
    if re.search(r"mp\.weixin\.qq\.com|weixin\.qq\.com", u):
        return "wechat"
    return "web"


def clean_share_text(text):
    """从分享文案里剥出标题：去掉口令码、作者标签、话题、营销套话"""
    t = re.sub(r"https?://\S+", " ", text or "")
    for kw in MARKETING:
        t = t.replace(kw, " ")
    t = re.sub(r"#[^\s#]+", " ", t)
    t = re.sub(r"[\U0001F300-\U0001FAFF\u2600-\u27BF]", " ", t)

    # 小红书格式：【标题 - 作者 | 小红书 - xxx】，标题就在方括号里
    m = re.search(r"【([^】]{2,300})】", t)
    if m and "小红书" in m.group(1):
        title = re.sub(r"\s*[-－]\s*[^-－|]{1,24}\s*\|\s*小红书.*$", "", m.group(1))
        title = re.sub(r"\s*\|\s*小红书.*$", "", title)
        return norm(title).strip("，。、 |【】：:！!,.")

    if "看看" in t:
        t = t.split("看看", 1)[1]
    t = re.sub(r"^\s*【[^】]{0,40}】", " ", t)
    t = re.sub(r"@[^\s，。]{1,20}", " ", t)
    toks = t.split()
    while toks and not re.search(r"[\u4e00-\u9fa5]", toks[0]):
        toks.pop(0)
    t = " ".join(toks)
    t = re.sub(r"[，,、]{2,}", "，", t)
    return norm(t).strip("，。、 |【】：:！!,.")


def _result(platform, url):
    return {"ok": False, "platform": platform, "uid": None, "title": "",
            "unit": None, "num": None, "total": None, "cover": None,
            "url": url, "source": "", "error": None}


# ────────────────────────── B站 ──────────────────────────
def _parse_bilibili(url, share):
    out = _result("bilibili", url)
    try:
        final, _ = http_get(url, referer="https://www.bilibili.com")
    except Exception as e:
        final = url
        out["error"] = "无法访问链接：%s" % e
    out["url"] = final

    pnum = None
    m = re.search(r"[?&]p=(\d+)", final or url)
    if m:
        pnum = int(m.group(1))

    bv = re.search(r"(BV[0-9A-Za-z]{10})", final or url)
    ep = re.search(r"/ep(\d+)", final or url)
    ss = re.search(r"/ss(\d+)", final or url)

    # 番剧 / 影视：能直接得到集号
    if ep or ss:
        out["uid"] = ("bili:ep" + ep.group(1)) if ep else ("bili:ss" + ss.group(1))
        key = ("ep_id=" + ep.group(1)) if ep else ("season_id=" + ss.group(1))
        try:
            _, body = http_get("https://api.bilibili.com/pgc/view/web/season?" + key,
                               referer="https://www.bilibili.com")
            d = json.loads(body)["result"]
            out["title"] = d.get("title") or d.get("season_title") or ""
            eps = d.get("episodes") or []
            out["total"] = len(eps) or None
            out["unit"] = "集"
            if ep:
                for i, e in enumerate(eps):
                    if str(e.get("id")) == ep.group(1):
                        mt = re.search(r"(\d+)", str(e.get("title") or ""))
                        out["num"] = int(mt.group(1)) if mt else i + 1
                        out["cover"] = e.get("cover")
                        out["episode_title"] = e.get("share_copy") or ""
                        break
            out["source"] = "B站番剧接口"
            out["ok"] = bool(out["title"])
        except Exception as e:
            out["error"] = "番剧接口失败：%s" % e
        return out

    # 普通视频 / 分P
    if bv:
        out["uid"] = "bili:" + bv.group(1)
        try:
            _, body = http_get(
                "https://api.bilibili.com/x/web-interface/view?bvid=" + bv.group(1),
                referer="https://www.bilibili.com")
            j = json.loads(body)
            if j.get("code") != 0:
                out["error"] = "接口返回 %s：%s" % (j.get("code"), j.get("message"))
                return out
            d = j["data"]
            out["title"] = d.get("title") or ""
            out["cover"] = d.get("pic")
            out["uploader"] = (d.get("owner") or {}).get("name")
            pages = d.get("pages") or []
            if len(pages) > 1:
                out["total"] = len(pages)
                idx = (pnum - 1) if pnum and 0 < pnum <= len(pages) else 0
                part = pages[idx].get("part") or ""
                out["part_name"] = part
                ep_num = find_episode(part)
                if ep_num:
                    out["num"] = ep_num
                    out["unit"] = "集"
                else:
                    out["num"] = idx + 1
                    out["unit"] = "P"
            else:
                ep_num = find_episode(out["title"])
                if ep_num:
                    out["num"] = ep_num
                    out["unit"] = "集"
            out["source"] = "B站视频接口"
            out["ok"] = bool(out["title"])
        except Exception as e:
            out["error"] = "视频接口失败：%s" % e
    return out


# ────────────────────────── 抖音 ──────────────────────────
def _parse_douyin(url, share):
    out = _result("douyin", url)
    final = url
    try:
        final, _ = http_get(url, referer="https://www.douyin.com",
                            ua=MOBILE_UA, retries=2)
        out["url"] = final
    except Exception as e:
        out["error"] = "跳转失败：%s" % e

    m = re.search(r"/(?:video|note|slides)/(\d{8,})", final or "")
    if m:
        out["uid"] = "dy:" + m.group(1)
        out["url"] = "https://www.douyin.com/video/" + m.group(1)

    # 抖音详情页是 JS 空壳，服务端不返回标题；标题只能来自分享文案
    if share:
        t = clean_share_text(share)
        if len(t) >= 3:
            out["title"] = t
            out["source"] = "分享文案"
            out["ok"] = True

    if not out["ok"]:
        out["error"] = out.get("error") or "抖音页面不返回标题，请粘贴整段分享文案"
    num = find_episode(out["title"])
    if num:
        out["num"] = num
        out["unit"] = "集"
    return out


# ────────────────────────── 小红书 ──────────────────────────
def _parse_xhs(url, share):
    out = _result("xhs", url)
    final = url
    try:
        final, _ = http_get(url, referer="https://www.xiaohongshu.com", ua=MOBILE_UA,
                            retries=2)
        out["url"] = final
    except Exception as e:
        out["error"] = "跳转失败：%s" % e

    for cand in (final or "", url):
        m = re.search(r"/(?:explore|discovery/item)/([0-9a-f]{20,})", cand)
        if m:
            out["uid"] = "xhs:" + m.group(1)
            break

    need_login = "login" in (final or "").lower()
    if need_login:
        out["error"] = "站点要求登录，已改用分享摘要"
    elif "xiaohongshu.com" in (final or ""):
        try:
            _, body = http_get(final, referer="https://www.xiaohongshu.com", ua=MOBILE_UA)
            mo = re.search(r'<meta[^>]+property="og:title"[^>]+content="([^"]+)"', body)
            if not mo:
                mo = re.search(r'"title"\s*:\s*"([^"]{2,120})"', body)
            if mo:
                out["title"] = unesc(mo.group(1))
                out["source"] = "页面元信息"
                out["ok"] = True
            elif "验证" in body:
                out["error"] = "触发风控验证"
        except Exception as e:
            out["error"] = "读取页面失败：%s" % e

    if not out["ok"] and share:
        t = clean_share_text(share)
        if len(t) >= 3:
            out["title"] = t
            out["source"] = "分享摘要"
            out["ok"] = True
            out["title_truncated"] = True

    num = find_episode(out["title"])
    if num:
        out["num"] = num
        out["unit"] = "集"
    return out


# ────────────────────────── 通用网页 ──────────────────────────
GENERIC_PAGE_NAMES = {"首页", "主页", "目录", "home", "index", "main page", "首頁"}

# 站点里那些"页面类型"词，本身不是内容标题，出现在开头要去掉
PAGE_PREFIXES = {"releases", "release", "issues", "issue", "pull requests", "pulls",
                 "actions", "wiki", "code", "commits", "tags", "milestones",
                 "discussions", "projects", "security", "insights", "settings",
                 "branches", "contributors", "stargazers", "forks", "activity",
                 "network", "pulse", "graphs", "compare", "blob", "tree", "raw"}

# 这些站点的名字加在标题后面纯属多余
NO_SITE_SUFFIX = {"github"}


def _url_key(url):
    u = re.sub(r"[?#].*$", "", url or "").rstrip("/").lower()
    return "web:" + hashlib.md5(u.encode("utf-8")).hexdigest()[:16]


def _strip_tags(s):
    return norm(html.unescape(re.sub(r"<[^>]+>", " ", s or "")))


def _short_site(s):
    """把 "碧蓝航线WIKI_BWIKI_哔哩哔哩" 这类站点名压成 "碧蓝航线WIKI" """
    s = _strip_tags(s)
    if not s:
        return ""
    s = re.split(r"[_|｜]", s)[0].strip()
    s = re.sub(r"\s*[-—]\s*(哔哩哔哩|bilibili|bw?iki|wiki|百科|官网).*$", "", s, flags=re.I)
    return s.strip()


GH_RESERVED = {"orgs", "topics", "sponsors", "features", "about", "marketplace",
               "login", "settings", "notifications", "explore", "trending", "pricing"}


def _parse_web(url, share):
    out = _result("web", url)
    out["uid"] = _url_key(url)

    # GitHub 仓库：直接从地址拿 owner/repo，比抓页面标题干净得多
    m = re.match(r"https?://(?:www\.)?github\.com/([A-Za-z0-9_.-]+)/([A-Za-z0-9_.-]+)",
                 url or "")
    if m and m.group(1).lower() not in GH_RESERVED:
        out["title"] = "%s/%s" % (m.group(1), m.group(2))
        out["source"] = "GitHub 仓库地址"
        out["ok"] = True
        return out

    try:
        final, body = http_get(url)
        out["url"] = final
        out["uid"] = _url_key(final)

        og = re.search(r'<meta[^>]+property="og:title"[^>]+content="([^"]*)"', body)
        site = re.search(r'<meta[^>]+property="og:site_name"[^>]+content="([^"]*)"', body)
        tt = re.search(r"<title[^>]*>([^<]*)</title>", body, re.S)
        h1 = re.search(r"<h1[^>]*>(.*?)</h1>", body, re.S)

        page = norm(unesc(og.group(1))) if og else ""
        heading = _strip_tags(h1.group(1)) if h1 else ""
        site_name = _short_site(unesc(site.group(1)) if site else "")
        doc_title = norm(unesc(tt.group(1))) if tt else ""
        if not site_name and doc_title:
            site_name = _short_site(doc_title)

        page_name = page or heading
        if page_name:
            parts = [x.strip() for x in re.split(r"[·|｜]\s*", page_name) if x.strip()]
            while len(parts) > 1 and parts[0].lower() in PAGE_PREFIXES:
                parts = parts[1:]
            if parts and site_name and parts[-1].lower() == site_name.lower():
                parts = parts[:-1]
            page_name = " · ".join(parts)
        if page_name and page_name.lower() not in GENERIC_PAGE_NAMES:
            # 具体页面：页面名 + 站点名，方便在列表里认出来
            add_site = (site_name and site_name.lower() not in NO_SITE_SUFFIX
                        and site_name not in page_name)
            out["title"] = ("%s · %s" % (page_name, site_name)) if add_site else page_name
        else:
            # "首页"这种空壳标题：退回站点名
            out["title"] = site_name or doc_title or page_name

        if out["title"]:
            out["source"] = "页面标题"
            out["ok"] = True
        else:
            out["error"] = "页面没有可用的标题"
    except Exception as e:
        out["error"] = "读取失败：%s" % e

    num = find_episode(out["title"])
    if num:
        out["num"] = num
        out["unit"] = "章" if "章" in (out["title"] or "") else "集"
    return out


# ────────────────────────── 公众号 ──────────────────────────
WX_BAD_TITLES = {"微信公众平台", "微信", "公众号", "微信公众平台."}


def _parse_wechat(url, share):
    """公众号文章：标题在 og:title / msg_title / rich_media_title 里，
    正文要登录才能看，但我们只关心标题，不需要登录。"""
    out = _result("wechat", url)

    # 稳定 uid：老链接有 sn，新链接是 /s/<slug>
    m = re.search(r"[?&]sn=([0-9a-f]{8,})", url or "")
    if not m:
        m = re.search(r"/s/([A-Za-z0-9_-]{6,})", url or "")
    out["uid"] = ("wx:" + m.group(1)) if m else _url_key(url)

    try:
        final, body = http_get(url, referer="https://mp.weixin.qq.com/")
        out["url"] = final
        for pat in (r'<meta[^>]+property="og:title"[^>]+content="([^"]+)"',
                    r'var\s+msg_title\s*=\s*[\'"](.+?)[\'"]',
                    r'<h1[^>]*rich_media_title[^>]*>(.*?)</h1>',
                    r"<title[^>]*>([^<]*)</title>"):
            mm = re.search(pat, body, re.S)
            if not mm:
                continue
            t = _strip_tags(unesc(mm.group(1)))
            if t and t not in WX_BAD_TITLES and len(t) >= 2:
                out["title"] = t
                out["source"] = "公众号页面"
                out["ok"] = True
                break
        nick = re.search(r'var\s+nickname\s*=\s*[\'"](.+?)[\'"]', body)
        if nick:
            out["uploader"] = _strip_tags(unesc(nick.group(1)))
        if not out["ok"]:
            out["error"] = "页面没给出文章标题（链接可能已失效，或需要从 App 内打开）"
    except Exception as e:
        out["error"] = "读取失败：%s" % e

    if not out["ok"] and share:
        t = clean_share_text(share)
        if len(t) >= 3:
            out["title"] = t
            out["source"] = "分享文案"
            out["ok"] = True

    num = find_episode(out["title"])
    if num:
        out["num"] = num
        out["unit"] = "章" if "章" in (out["title"] or "") else "集"
    return out


# ────────────────────────── 对外入口 ──────────────────────────
def parse(raw):
    url, share = split_input(raw)
    if not url:
        return {"ok": False, "platform": "web", "uid": None, "title": "",
                "unit": None, "num": None, "total": None, "cover": None,
                "url": "", "source": "", "error": "没有识别到链接"}
    plat = detect(url)
    fn = {"bilibili": _parse_bilibili, "douyin": _parse_douyin,
          "xhs": _parse_xhs, "wechat": _parse_wechat, "web": _parse_web}[plat]
    return fn(url, share)


def format_progress(rec):
    """把解析结果变成列表里显示的一行进度文字"""
    unit, num, total = rec.get("unit"), rec.get("num"), rec.get("total")
    if num is None:
        return rec.get("progress") or ""
    if unit == "P":
        return "P%s / %s" % (num, total) if total else "P%s" % num
    if unit == "章":
        return "第 %s 章" % num
    txt = "第 %s 集" % num
    if total:
        txt += " / 共 %s 集" % total
    return txt


def placeholder_title(rec):
    """解析不到标题时，给一个能认出来的占位名"""
    from datetime import datetime
    name = PLATFORMS.get(rec.get("platform"), "网页")
    return "%s %s" % (name, datetime.now().strftime("%m-%d %H:%M"))
