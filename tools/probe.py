#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
网络夹页 WebMark 链接解析探针
----------------------
用途：拿真实链接实测各平台到底能自动提取出什么，不做任何猜测。
用法：
    python probe.py "https://www.bilibili.com/video/BV1xx411c7mD?p=3"
    python probe.py "7.89 复制打开抖音，看看【某某的作品】标题在这里 https://v.douyin.com/xxxx/"
    python probe.py            # 交互模式，空行结束
"""
import sys, re, json, gzip, html, urllib.request, urllib.error

sys.stdout.reconfigure(encoding="utf-8", errors="replace")

UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36")

EP_PATTERNS = [
    r"第\s*(\d+)\s*[集话期回话]",
    r"[Ee][Pp]\.?\s*(\d+)",
    r"[（(]\s*(\d+)\s*[)）]\s*$",
    r"\s(\d{1,4})\s*/\s*\d{1,4}\s*$",
]


def http_get(url, referer=None, timeout=15, binary=False, retries=2):
    headers = {
        "User-Agent": UA,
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
        except Exception as e:
            last = e
    raise last



def unesc(s):
    """处理 JSON 转义（\\uXXXX）和 HTML 实体，避免中文变乱码"""
    if not s:
        return s
    if "\\u" in s:
        try:
            return json.loads('"' + s + '"')
        except Exception:
            pass
    return html.unescape(s)


MARKETING = ["复制此链接", "打开Dou音搜索", "直接观看视频", "打开抖音搜索",
             "复制打开抖音", "打开小红书", "查看笔记", "打开快手"]


def clean_share_text(text):
    """从分享文案里剥出标题：去掉口令码、作者标签、话题、营销套话"""
    t = re.sub(r"https?://\S+", " ", text)
    for kw in MARKETING:
        t = t.replace(kw, " ")
    t = re.sub(r"#[^\s#]+", " ", t)
    t = re.sub(r"[\U0001F300-\U0001FAFF\u2600-\u27BF]", " ", t)

    # 小红书：标题被包在【标题 - 作者 | 小红书 - xxx】里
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
    t = re.sub(r"\s+", " ", t)
    return norm(t).strip("，。、 |【】：:！!,.")


def norm(text):
    return text.replace("\u3000", " ").strip() if text else ""


def find_episode(*texts):
    """从标题/分P名里抽集数"""
    for t in texts:
        if not t:
            continue
        for p in EP_PATTERNS:
            m = re.search(p, t)
            if m:
                return m.group(1)
    return None


def split_input(raw):
    """支持整段分享文案：抽出 URL，并保留文案其余部分"""
    urls = re.findall(r"https?://[^\s\u4e00-\u9fa5，。、！？\"']+", raw)
    url = urls[0].rstrip("/") if urls else None
    if not url:
        m = re.search(r"([a-z0-9-]+\.(?:com|cn|tv|me|net)/\S+)", raw, re.I)
        url = ("https://" + m.group(1)) if m else None
    rest = re.sub(r"https?://\S+", " ", raw)
    rest = re.sub(r"[a-z0-9-]+\.(?:com|cn|tv|me|net)/\S*", " ", rest, flags=re.I)
    return url, norm(rest)


def detect(url):
    u = url.lower()
    if re.search(r"bilibili\.com|b23\.tv|bili2233\.cn", u):
        return "bilibili"
    if re.search(r"xiaohongshu\.com|xhslink\.com", u):
        return "xhs"
    if re.search(r"douyin\.com|iesdouyin\.com", u):
        return "douyin"
    return "web"


# ─────────────────────────── B站 ───────────────────────────
def parse_bilibili(url, share_text):
    out = {"platform": "B站"}
    try:
        final, _ = http_get(url, referer="https://www.bilibili.com")
        out["final_url"] = final
    except Exception:
        final = url

    pnum = None
    m = re.search(r"[?&]p=(\d+)", final or url)
    if m:
        pnum = int(m.group(1))

    bv = re.search(r"(BV[0-9A-Za-z]{10})", final or url)
    ep = re.search(r"/ep(\d+)", final or url)
    ss = re.search(r"/ss(\d+)", final or url)

    # 番剧 / 影视
    if ep or ss:
        out["id"] = ("bili:ep" + ep.group(1)) if ep else ("bili:ss" + ss.group(1))
        key = f"ep_id={ep.group(1)}" if ep else f"season_id={ss.group(1)}"
        api = f"https://api.bilibili.com/pgc/view/web/season?{key}"
        try:
            _, body = http_get(api, referer="https://www.bilibili.com")
            d = json.loads(body)["result"]
            out["title"] = d.get("title") or d.get("season_title")
            eps = d.get("episodes") or []
            out["total_eps"] = len(eps)
            if ep:
                for i, e in enumerate(eps):
                    if str(e.get("id")) == ep.group(1):
                        out["episode_index"] = i + 1
                        # 用番剧自己的集号，而不是数组下标（番剧列表里常含特别篇）
                        mt = re.search(r"(\d+)", str(e.get("title") or ""))
                        out["episode"] = mt.group(1) if mt else str(i + 1)
                        out["unit"] = "集"
                        out["episode_title"] = e.get("share_copy") or e.get("title")
                        out["cover"] = e.get("cover")
                        break
            out["source"] = "pgc 官方接口"
            out["ok"] = True
            return out
        except Exception as e:
            out["error"] = f"番剧接口失败: {e}"

    # 普通视频 / 分P
    if bv:
        out["id"] = "bili:" + bv.group(1)
        api = f"https://api.bilibili.com/x/web-interface/view?bvid={bv.group(1)}"
        try:
            _, body = http_get(api, referer="https://www.bilibili.com")
            j = json.loads(body)
            if j.get("code") != 0:
                out["error"] = f"接口返回 code={j.get('code')} {j.get('message')}"
                return out
            d = j["data"]
            out["title"] = d.get("title")
            out["up"] = (d.get("owner") or {}).get("name")
            out["cover"] = d.get("pic")
            out["duration"] = d.get("duration")
            pages = d.get("pages") or []
            out["total_parts"] = len(pages)
            if pages:
                idx = (pnum - 1) if pnum and 0 < pnum <= len(pages) else 0
                part = pages[idx].get("part")
                out["part_name"] = part
                out["episode_index"] = idx + 1
                ep_num = find_episode(part)
                if ep_num:
                    out["episode"] = ep_num
                    out["unit"] = "集"
                elif len(pages) > 1:
                    out["episode"] = str(idx + 1)
                    out["unit"] = "P"
            out["source"] = "view 官方接口"
            out["ok"] = True
        except Exception as e:
            out["error"] = f"视频接口失败: {e}"
    return out


# ─────────────────────────── 抖音 ───────────────────────────
def parse_douyin(url, share_text):
    out = {"platform": "抖音"}
    final = url
    try:
        final, _ = http_get(url, referer="https://www.douyin.com")
        out["final_url"] = final
    except Exception as e:
        out["redirect_note"] = f"跟随跳转失败: {e}"

    m = re.search(r"/(?:video|note|slides)/(\d{8,})", final or "")
    if m:
        out["item_id"] = m.group(1)
        out["id"] = "dy:" + m.group(1)

    # 1) 分享页 SSR 数据（无需签名）
    if out.get("item_id"):
        out["canonical"] = f"https://www.douyin.com/video/{out['item_id']}"
        try:
            _, body = http_get(
                f"https://www.iesdouyin.com/share/video/{out['item_id']}/",
                referer="https://www.douyin.com")
            mm = re.search(r'"desc"\s*:\s*"(.*?)"\s*,\s*"', body)
            if mm:
                out["title"] = unesc(mm.group(1))
                out["source"] = "分享页内嵌数据"
                out["ok"] = True
            else:
                mt = re.search(r"<title[^>]*>([^<]*)</title>", body)
                if mt and "抖音" not in mt.group(1):
                    out["title"] = norm(mt.group(1))
                    out["source"] = "分享页 title"
                    out["ok"] = True
        except Exception as e:
            out["share_page_error"] = str(e)

        # 2) 老接口，经常返回空但值得一试
        if not out.get("ok"):
            try:
                _, body = http_get(
                    "https://www.iesdouyin.com/web/api/v2/aweme/iteminfo/"
                    f"?item_ids={out['item_id']}", referer="https://www.douyin.com")
                j = json.loads(body)
                lst = j.get("item_list") or []
                if lst and lst[0].get("desc"):
                    out["title"] = lst[0]["desc"]
                    out["cover"] = ((lst[0].get("video") or {}).get("cover") or {}).get(
                        "url_list", [None])[0]
                    out["source"] = "iteminfo 老接口"
                    out["ok"] = True
            except Exception as e:
                out["iteminfo_error"] = str(e)

    # 3) 兜底：分享文案本身就是标题来源
    if not out.get("ok") and share_text:
        t = clean_share_text(share_text)
        if len(t) >= 4:
            out["title"] = t
            out["source"] = "分享文案文本"
            out["ok"] = True

    out["episode"] = find_episode(out.get("title"))
    return out


# ─────────────────────────── 小红书 ───────────────────────────
def parse_xhs(url, share_text):
    out = {"platform": "小红书"}
    try:
        final, _ = http_get(url, referer="https://www.xiaohongshu.com")
        out["final_url"] = final
    except Exception as e:
        final = url
        out["redirect_note"] = str(e)

    for cand in (final or "", url):
        m = re.search(r"/(?:explore|discovery/item)/([0-9a-f]{20,})", cand)
        if m:
            out["note_id"] = m.group(1)
            out["id"] = "xhs:" + m.group(1)
            break

    if "login" in (final or "").lower():
        out["error"] = "跳转到登录页，站点要求登录后才给内容"

    if "xiaohongshu.com" in (final or "") and "login" not in (final or "").lower():
        try:
            _, body = http_get(final, referer="https://www.xiaohongshu.com")
            mo = re.search(r'<meta[^>]+property="og:title"[^>]+content="([^"]+)"', body)
            if not mo:
                mo = re.search(r'"title"\s*:\s*"([^"]{2,120})"', body)
            if mo:
                out["title"] = unesc(mo.group(1))
                out["source"] = "页面 og:title / 内嵌数据"
                out["ok"] = True
            elif "验证" in body or "verify" in body.lower():
                out["error"] = "触发风控验证页"
        except Exception as e:
            out["page_error"] = str(e)

    if not out.get("ok") and share_text:
        t = clean_share_text(share_text)
        if len(t) >= 3:
            out["title"] = t
            out["source"] = "分享文案文本"
            out["ok"] = True

    out["episode"] = find_episode(out.get("title"))
    return out


# ─────────────────────────── 通用网页 ───────────────────────────
def parse_web(url, share_text):
    out = {"platform": "网页"}
    try:
        final, body = http_get(url)
        out["final_url"] = final
        mo = re.search(r'<meta[^>]+property="og:title"[^>]+content="([^"]*)"', body)
        if not mo:
            mo = re.search(r"<title[^>]*>([^<]*)</title>", body, re.S)
        if mo:
            out["title"] = norm(re.sub(r"\s+", " ", mo.group(1)))
            out["source"] = "og:title / <title>"
            out["ok"] = True
        else:
            out["error"] = "页面里没有标题标签（可能是 JS 渲染）"
    except Exception as e:
        out["error"] = str(e)
    out["episode"] = find_episode(out.get("title"))
    return out


def probe(raw):
    url, share_text = split_input(raw)
    if not url:
        return {"ok": False, "error": "没找到链接"}
    plat = detect(url)
    fn = {"bilibili": parse_bilibili, "douyin": parse_douyin,
          "xhs": parse_xhs, "web": parse_web}[plat]
    res = fn(url, share_text)
    if not res.get("episode"):
        ep = find_episode(res.get("title"), res.get("part_name"))
        if ep:
            res["episode"] = ep
    return res


def show(raw):
    print("\n" + "─" * 68)
    print("输入：", raw[:110] + ("…" if len(raw) > 110 else ""))
    r = probe(raw)
    print(f"平台：{r.get('platform', '?')}    自动识别成功：{'✅ 是' if r.get('ok') else '❌ 否'}")
    if r.get("id"):
        print(f"记录ID：{r['id']}（用于去重）")
    if r.get("title"):
        print(f"标题：{r['title']}")
    if r.get("part_name"):
        print(f"分P： {r['part_name']}")
    if r.get("episode"):
        unit = r.get("unit", "集")
        if unit == "P":
            print(f"进度：P{r['episode']}（共 {r.get('total_parts', '?')} P，自动算出）")
        else:
            print(f"进度：第 {r['episode']} 集（自动抽取）")
    if r.get("total_eps"):
        print(f"全剧：{r['total_eps']} 集")
    if r.get("total_parts") and r["total_parts"] > 1:
        print(f"分P数：{r['total_parts']}")
    if r.get("up"):
        print(f"UP主：{r['up']}")
    if r.get("cover"):
        print(f"封面：{r['cover'][:80]}")
    if r.get("canonical"):
        print(f"规范地址：{r['canonical']}")
    if r.get("final_url") and r.get("final_url") != raw:
        print(f"跳转后：{r['final_url'][:100]}")
    if r.get("source"):
        print(f"来源：{r['source']}")
    if r.get("error"):
        print(f"失败原因：{r['error']}")
    return r


if __name__ == "__main__":
    args = sys.argv[1:]
    if args:
        for a in args:
            show(a)
    else:
        print("粘贴链接或整段分享文案，回车解析（空行退出）：")
        while True:
            try:
                line = input("\n> ").strip()
            except (EOFError, KeyboardInterrupt):
                break
            if not line:
                break
            show(line)
