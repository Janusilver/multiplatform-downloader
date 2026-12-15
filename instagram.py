#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Instagram 单条帖子/Reels / 用户主页 下载器（IG 私有 API 自研）
=============================================================
流程：shortcode → pk → i.instagram.com/api/v1/media/{pk}/info/ 拿完整媒体数据，
      carousel 图集里**图片(image_versions2.candidates 原图)+视频(video_versions)** 全部提取；
      用户主页走 feed/user/{uid} 分页拉取所有帖子，同样全媒体提取。
依赖：requests + douyin（复用 UA / load_cookie_str / sanitize / MIME_EXT）
Cookie（必需）：浏览器扩展导出 instagram_cookies.txt 放脚本目录（IG 匿名拿不到数据）。
用法：
  python instagram.py "https://www.instagram.com/<id 隐去>/"    # 单条帖子（图集全提取）
  python instagram.py "https://www.instagram.com/<id 隐去>/" # Reels
  python instagram.py "https://www.instagram.com/user/"           # 主页批量（默认最近 50 条）
"""
from __future__ import annotations

import argparse
import os
import re
import sys
import time
from pathlib import Path

import requests
from curl_cffi import requests as cr   # IG API 对 requests TLS 指纹风控（429），需伪装 Chrome

import douyin

# Windows 默认 GBK 控制台打不出 ✓ 等字符会 UnicodeEncodeError，强制 UTF-8
try:
    sys.stdout.reconfigure(encoding="utf-8")
    sys.stderr.reconfigure(encoding="utf-8")
except (AttributeError, ValueError, OSError):
    pass

# 2026-12-15 实测：i.instagram.com 的 media/info 返回 status=fail，主页 web_profile_info 已下线；
# www.instagram.com/api/v1 仍返回 items。用户主页改由 instagram_profile.py 用无头浏览器枚举帖子。
_API = "https://www.instagram.com/api/v1"
_APP_ID = "936619743392459"          # web app id，IG 私有 API 必需
_CHARS = 'ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789-_'

_SYSTEM_PATH = r"(?:p/|reel/|tv/|stories/|accounts/|direct/|explore/|about/|help/|web/|static/)"
URL_RE = re.compile(
    r"https?://(?:www\.)?instagram\.com/"
    r"(?:p/[A-Za-z0-9_-]+"                                        # 帖子
    r"|reel/[A-Za-z0-9_-]+"                                       # Reels
    r"|tv/[A-Za-z0-9_-]+"                                         # IGTV
    r"|(?!" + _SYSTEM_PATH + r")[A-Za-z0-9_][A-Za-z0-9_.]{0,29})"  # 用户主页
)
SINGLE_RE = re.compile(
    r"https?://(?:www\.)?instagram\.com/(?:p|reel|tv)/[A-Za-z0-9_-]+")


def extract_url(text: str) -> str | None:
    m = URL_RE.search(text)
    return m.group(0).rstrip("/") if m else None


def is_profile(url: str) -> bool:
    """True=用户主页（批量），False=单条帖子/Reels。URL 已 rstrip('/')。"""
    return bool(URL_RE.fullmatch(url)) and not SINGLE_RE.search(url)


def _shortcode_to_pk(shortcode: str) -> int:
    """IG shortcode（短码）是 base64（_CHARS 表）编码的数字媒体 id。"""
    n = 0
    for ch in shortcode:
        n = n * 64 + _CHARS.index(ch)
    return n


def _get_json(url: str, cookie: str, proxy: str = "", params: dict | None = None,
              extra: dict | None = None) -> dict:
    headers = {
        "X-IG-App-ID": _APP_ID,
        "User-Agent": douyin.UA,
        "Accept": "*/*",
        "Origin": "https://www.instagram.com",
        "Cookie": cookie,
    }
    if extra:
        headers.update(extra)
    # IG API 对 requests TLS 指纹风控（429），必须 curl_cffi 伪装 Chrome。
    # proxy 通过 curl_cffi 的 proxy 参数传（不带协议前缀 scheme 会报错，需补 http://）
    proxy_arg = None
    if proxy:
        proxy_arg = proxy if "://" in proxy else "http://" + proxy
    # 2026-12-15 实测：会话被平台注销时，请求会 302 到首页并回 Set-Cookie
    # `sessionid=deleted`；旧实现 allow_redirects=True 会一直跟随直到 TooManyRedirects。
    # 另一种情况是冷 Cookie 首次 302 带新 Set-Cookie，需要合并后重试一次同一 URL。
    for attempt in range(2):
        r = cr.get(url, headers=headers, params=params, proxy=proxy_arg,
                   impersonate="chrome", timeout=30, allow_redirects=False)
        if not (300 <= r.status_code < 400):
            break
        loc = r.headers.get("location") or ""
        set_cookies = [v for k, v in r.headers.multi_items() if k.lower() == "set-cookie"]
        deleted = any("sessionid=deleted" in v.lower() for v in set_cookies)
        home_wall = loc.rstrip("/") in {"https://www.instagram.com", "https://www.instagram.com/#"}
        if deleted or "/accounts/login" in loc or home_wall:
            raise RuntimeError("Instagram 登录态已失效（服务端返回 sessionid=deleted 或重定向到主页）；"
                               "请重新导出 instagram_cookies.txt")
        if attempt == 0 and set_cookies:
            jar = {}
            for part in cookie.split(";"):
                if "=" in part:
                    k, v = part.strip().split("=", 1)
                    jar[k] = v
            for sc in set_cookies:
                kv = sc.split(";", 1)[0].strip()
                if "=" not in kv:
                    continue
                k, v = kv.split("=", 1)
                if v.strip().lower() == "deleted" or "max-age=0" in sc.lower():
                    jar.pop(k, None)
                else:
                    jar[k] = v
            cookie = "; ".join(f"{k}={v}" for k, v in jar.items())
            headers["Cookie"] = cookie
            continue
        raise RuntimeError(f"Instagram 接口返回重定向（{r.status_code} → {loc[:80]}），请稍后重试或重新导出 Cookie")
    if 300 <= r.status_code < 400:
        loc = r.headers.get("location") or ""
        raise RuntimeError(f"Instagram 接口返回重定向（{r.status_code} → {loc[:80]}），请稍后重试或重新导出 Cookie")
    r.raise_for_status()
    return r.json()


def fetch_media_info(shortcode: str, cookie: str, proxy: str = "") -> dict:
    """单条帖子完整数据（items[0]）。"""
    pk = _shortcode_to_pk(shortcode)
    info = _get_json(f"{_API}/media/{pk}/info/", cookie, proxy)
    items = info.get("items") or []
    if not items:
        raise ValueError("帖子数据为空（可能已删除或私密）")
    return items[0]


def fetch_user_items(username: str, cookie: str, proxy: str = "", max_items: int = 50) -> list:
    """用户主页分页拉取帖子。先 web_profile_info 拿 uid，再 feed/user 翻页。"""
    # web_profile_info 需要完整浏览器头（X-Requested-With + Referer），朴素头会被 429 风控
    info = _get_json(f"{_API}/users/web_profile_info/?username={username}", cookie, proxy,
                     extra={"X-Requested-With": "XMLHttpRequest",
                            "Referer": f"https://www.instagram.com/{username}/"})
    uid = (info.get("data") or {}).get("user", {}).get("id")
    if not uid:
        raise ValueError(f"拿不到用户 @{username} 的信息（确认用户名正确、Cookie 有效）")
    items: list = []
    max_id = None
    while len(items) < max_items:
        params = {"count": 12}
        if max_id:
            params["max_id"] = max_id
        feed = _get_json(f"{_API}/feed/user/{uid}/", cookie, proxy, params=params)
        page = feed.get("items") or []
        if not page:
            break
        items.extend(page)
        max_id = feed.get("next_max_id")
        if not max_id:
            break
    return items[:max_items]


def extract_media(item: dict) -> list[tuple[str, str]]:
    """从单条帖子 item 提取全部媒体，递归处理图集。返回 [(kind, url)]，kind: 'image'/'video'。"""
    out: list = []
    media_type = item.get("media_type")        # 1=图 2=视频 8=图集
    if media_type == 8:
        for cm in item.get("carousel_media") or []:
            out.extend(extract_media(cm))
    elif media_type == 2:
        versions = item.get("video_versions") or []
        if versions:
            best = max(versions, key=_video_quality_key)
            out.append(("video", best["url"]))
    else:
        candidates = (item.get("image_versions2") or {}).get("candidates") or []
        if candidates:
            best = max(candidates, key=_image_quality_key)
            out.append(("image", best["url"]))
    return out


def _as_num(value) -> float:
    try:
        return float(value or 0)
    except (TypeError, ValueError):
        return 0.0


def _video_quality_key(candidate: dict) -> tuple:
    """分辨率优先，同分辨率再比帧率、码率、体积；不能只看面积让首项碰运气。"""
    return (
        _as_num(candidate.get("width")) * _as_num(candidate.get("height")),
        _as_num(candidate.get("fps") or candidate.get("frame_rate")),
        _as_num(candidate.get("bitrate") or candidate.get("avg_bitrate")
                or candidate.get("bandwidth")),
        _as_num(candidate.get("size") or candidate.get("filesize")),
    )


def _image_quality_key(candidate: dict) -> tuple:
    """图片按像素数取最大，同尺寸时用可得的码率/体积字段做二级排序。"""
    return (
        _as_num(candidate.get("width")) * _as_num(candidate.get("height")),
        _as_num(candidate.get("bitrate") or candidate.get("bandwidth")
                or candidate.get("size")),
    )


def _download(url: str, dest: Path, kind: str, proxy: str = "") -> tuple[bool, str]:
    """图片只带 UA；视频带 Referer（IG CDN 在海外，必须走代理）。"""
    headers = {"User-Agent": douyin.UA}
    if kind == "video":
        headers["Referer"] = "https://www.instagram.com/"
    proxies = {"http": proxy, "https": proxy} if proxy else None
    for attempt in range(3):
        try:
            r = requests.get(url, headers=headers, proxies=proxies, stream=True, timeout=(10, 120))
            r.raise_for_status()
            ctype = r.headers.get("Content-Type", "").split(";")[0].lower()
            with open(dest, "wb") as f:
                for chunk in r.iter_content(1 << 16):
                    if chunk:
                        f.write(chunk)
            if os.path.getsize(dest) == 0:
                raise ValueError("空文件（可能被限流）")
            return True, ctype
        except Exception as e:
            print(f"  [!] {dest.name} 第{attempt + 1}次下载失败: {e}")
            time.sleep(2 * (attempt + 1))
    return False, ""


def _download_one(item: dict, out_dir: Path, prefix: str = "", proxy: str = "") -> bool:
    """下载一个帖子的全部媒体（图片+视频）。prefix 用于单条命名（作者），主页批量子目录内为空。
    至少下到 1 个文件返回 True，无媒体或全部失败返回 False。"""
    media = extract_media(item)
    shortcode = item.get("code") or item.get("pk") or "post"
    if not media:
        print(f"  [!] 帖子 {shortcode} 没有可提取的媒体")
        return False
    n_img = sum(1 for k, _ in media if k == "image")
    n_vid = sum(1 for k, _ in media if k == "video")
    print(f"  [*] {shortcode}: {len(media)} 个媒体（{n_img} 图 + {n_vid} 视频）")
    got = 0
    for idx, (kind, url) in enumerate(media, 1):
        # 不用 Path.with_suffix：作者名含点（如 user.name）时它会把点后全当扩展名替换，
        # 导致多项目互相覆盖。用字符串拼接，文件名任何位置都能含点。
        base = out_dir / f"{prefix}{shortcode}_{idx:02d}"
        part = Path(f"{base}.part")
        ok, ctype = _download(url, part, kind, proxy)
        if not ok:
            continue
        ext = ".mp4" if kind == "video" else douyin.MIME_EXT.get(ctype, ".jpg")
        os.replace(part, Path(f"{base}{ext}"))
        print(f"      ✓ {idx:02d}{ext}")
        got += 1
    return got > 0


def process(url: str, out_dir: Path, cookie_path: str | None = None,
            proxy: str = "", max_items: int = 50, cancel_event=None) -> bool:
    """下载单条帖子/Reels 或用户主页。out_dir 需已存在。至少 1 个文件落盘返回 True。"""
    out_dir.mkdir(parents=True, exist_ok=True)
    if not proxy:
        proxy = douyin.detect_system_proxy()
        if proxy:
            print(f"  [*] 检测到系统代理：{proxy}")
    if proxy and "://" not in proxy:                     # 无 scheme 的代理（requests/curl 都要求）
        proxy = "http://" + proxy
    if not (cookie_path and Path(cookie_path).exists()):
        print("  [!] IG 需要登录 Cookie：请用浏览器扩展导出 instagram_cookies.txt 放到脚本目录")
        return False
    cookie = douyin.load_cookie_str(cookie_path)
    profile = is_profile(url)
    if cancel_event is not None and cancel_event.is_set():
        raise InterruptedError("已取消")
    try:
        if profile:
            username = url.rstrip("/").rsplit("/", 1)[-1]
            import instagram_profile
            return instagram_profile.process(
                username, out_dir, cookie_path, proxy=proxy,
                max_items=max_items, cancel_event=cancel_event)
        else:
            shortcode = url.rstrip("/").rsplit("/", 1)[-1]
            print(f"  [*] 获取帖子数据: {shortcode}")
            item = fetch_media_info(shortcode, cookie, proxy)
            uploader = (item.get("user") or {}).get("username") or ""
            if _download_one(item, out_dir, prefix=douyin.sanitize(uploader) + "_", proxy=proxy):
                print(f"  [✓] 已保存 → {out_dir}")
                return True
            print(f"  [!] 帖子 {shortcode} 无文件落盘")
            return False
    except Exception as e:
        print(f"  [!] 下载失败: {e}")
        return False


def main() -> None:
    ap = argparse.ArgumentParser(description="Instagram 单条帖子/Reels/主页批量下载器（IG API 自研）")
    ap.add_argument("input", help="帖子/Reels/主页链接，或含链接的文本")
    ap.add_argument("-o", "--output", default=None, help="保存目录（默认：脚本目录/downloads）")
    ap.add_argument("-c", "--cookie", default="instagram_cookies.txt", help="Cookie 文件路径")
    ap.add_argument("--proxy", default="", help="代理地址，如 http://127.0.0.1:7890（默认直连）")
    ap.add_argument("--max", type=int, default=50, help="主页批量上限（默认 50）")
    args = ap.parse_args()

    out_dir = Path(args.output) if args.output else Path(__file__).resolve().parent / "downloads"
    url = extract_url(args.input)
    if not url:
        sys.exit("[!] 未找到 Instagram 链接")
    print(f"  [*] 解析: {url}")
    ok = process(url, out_dir, cookie_path=args.cookie, proxy=args.proxy, max_items=args.max)
    sys.exit(0 if ok else 1)


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        print("\n已取消")
        sys.exit(130)
