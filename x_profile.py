#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
枚举 X 用户主页（/media）的推文与图片，批量下载 —— 真浏览器 + 注入导出的 Cookie（纯标准库）。

为什么需要（2026-12 实测）：yt-dlp 没有 X 主页提取器（`--flat-playlist` 直接
`ERROR: Unsupported URL`），而 x.com 的 HTML 直连被风控挡成「Something went wrong」
（Suspense 壳，无 tweet_results）。X 现在要浏览器现场生成的请求头，所以反过来：
起一个干净临时 profile 的浏览器、把导出的登录 Cookie 注入进去，让页面自己滚时间线，
我们只从 DOM 里收集 `/status/<id>` 和 `pbs.twimg.com/media/` 的图片直链。

图片取 `name=orig`（DOM 里给的是 `name=small` 缩略图）；视频仍逐条交 yt-dlp。

CDP 客户端复用 douyin_browser.py（同一套手写 WebSocket，不重复实现）。
"""
from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys
import tempfile
import threading
import time
from pathlib import Path
from urllib.parse import parse_qsl, urlsplit

import douyin_browser as db

# 一次求值同时收推文 ID 和图片直链，省去两趟滚动
JS_COLLECT = """
(() => {
  const ids = [];
  for (const a of document.querySelectorAll('a[href*="/status/"]')) {
    const m = a.getAttribute('href').match(/\\/status\\/(\\d+)/);
    if (m) ids.push(m[1]);
  }
  const imgs = [];
  for (const img of document.querySelectorAll('article img[src*="pbs.twimg.com/media/"]')) {
    if (img.closest('[data-testid="quoteTweet"]')) continue;   // 引用推文里的图不算他的
    imgs.push(img.src);
  }
  return JSON.stringify({ids: [...new Set(ids)], imgs: [...new Set(imgs)],
                         scrollH: document.documentElement.scrollHeight});
})()
"""

JS_SCROLL = """
(() => {
  const before = document.documentElement.scrollHeight;
  window.scrollBy(0, window.innerHeight * 2);
  return document.documentElement.scrollHeight !== before;
})()
"""

JS_STATE = """
(() => {
  const t = document.body ? document.body.innerText : '';
  return {
    len: t.length,
    wall: /Something went wrong|JavaScript is not available|Log in|Sign in to X/.test(t),
    head: t.slice(0, 120)
  };
})()
"""

_X_USER_RE = re.compile(r"[A-Za-z0-9_]{1,15}\Z")
_X_PROFILE_HOSTS = {
    "x.com", "www.x.com", "mobile.x.com",
    "twitter.com", "www.twitter.com", "mobile.twitter.com",
}
# 2026-12-15 实测：Chrome 158 默认 HeadlessChrome UA 请求 x.com 直接被 HTTP 403 拒绝；
# 加普通 Chrome UA 后同一 Cookie 可正常打开主页（标题、媒体时间线都在）。
_BROWSER_UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
               "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/158.0.0.0 Safari/537.36")
_X_RESERVED = {
    "home", "explore", "search", "i", "settings", "notifications",
    "messages", "compose", "login", "logout", "signup",
}


def profile_user(raw: str) -> str:
    """把 X / Twitter 主页 URL、@用户名或纯用户名规范成用户名；非法输入抛 ValueError。"""
    value = raw.strip()
    if not value:
        raise ValueError("主页链接或用户名不能为空")
    lower = value.lower()
    if "://" in value or lower.startswith(tuple(f"{host}/" for host in sorted(_X_PROFILE_HOSTS))):
        parts = urlsplit(value if "://" in value else f"https://{value}")
        if (parts.hostname or "").lower() not in _X_PROFILE_HOSTS:
            raise ValueError("只支持 X / Twitter 的用户主页链接")
        segments = [p for p in parts.path.split("/") if p]
        if len(segments) == 2 and segments[1].lower() == "media":
            segments = segments[:1]
        if len(segments) != 1:
            raise ValueError("只支持用户主页链接，例如 https://x.com/jack")
        username = segments[0].lstrip("@")
    else:
        username = value.strip("/").lstrip("@")
    if username.lower() in _X_RESERVED or not _X_USER_RE.fullmatch(username):
        raise ValueError("不是有效的 X 用户名（1–15 位字母、数字或下划线）")
    return username


def _check_cancel(cancel: threading.Event | None) -> None:
    if cancel is not None and cancel.is_set():
        raise InterruptedError("已取消")


def _pause(seconds: float, cancel: threading.Event | None) -> None:
    if cancel is not None:
        if cancel.wait(seconds):
            raise InterruptedError("已取消")
    else:
        time.sleep(seconds)


def load_cookie_pairs(path: str) -> list[tuple[str, str]]:
    """读扩展导出的 Netscape 格式 Cookie，返回 [(name, value)]。"""
    pairs = []
    with open(path, encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            if line.startswith("#HttpOnly_"):
                line = line[len("#HttpOnly_"):]
            elif line.startswith("#"):
                continue
            p = line.split("\t")
            if len(p) >= 7:
                pairs.append((p[5], p[6]))
    return pairs


def _eval(cdp: db._CDP, expr: str) -> object:
    r = cdp.wait_result(cdp.send("Runtime.evaluate",
                                 {"expression": expr, "returnByValue": True}), 30)
    return (r.get("result") or {}).get("value")


def media_name(url: str) -> tuple[str, str] | None:
    """从 pbs.twimg.com 的图片地址取 (媒体 ID, 格式)。非媒体图（头像/视频封面）返回 None。"""
    parts = urlsplit(url)
    if parts.netloc != "pbs.twimg.com" or not parts.path.startswith("/media/"):
        return None
    name = parts.path[len("/media/"):].split("/")[0]
    if not name:
        return None
    q = dict(parse_qsl(parts.query))
    return name, (q.get("format") or "jpg").lower()


def orig_url(url: str) -> str | None:
    """DOM 里是缩略图（`name=small`），换成 `name=orig` 取原图。"""
    got = media_name(url)
    if not got:
        return None
    name, fmt = got
    return f"https://pbs.twimg.com/media/{name}?format={fmt}&name=orig"


def collect(user: str, cookie_path: str, proxy: str = "",
            max_ids: int = 0, max_rounds: int = 60, timeout: float = 120,
            path: str = "media",
            cancel: threading.Event | None = None) -> tuple[list[str], list[str]]:
    """返回 (推文 ID 列表, 原图地址列表)，都是新→旧顺序。max_ids=0 表示不限。

    path="media" 收视频推文；path="" 走主页时间线收图片（`/media` 不含纯图推文）。
    """
    _check_cancel(cancel)
    exe = db.find_browser()
    if not exe:
        raise RuntimeError("未找到 Chrome / Edge")
    cookies = load_cookie_pairs(cookie_path)
    if not cookies:
        raise RuntimeError(f"Cookie 文件里没有可用行：{cookie_path}")

    port = db._free_port()
    profile = tempfile.mkdtemp(prefix="xcdp-")
    args = [exe, f"--remote-debugging-port={port}", f"--user-data-dir={profile}",
            "--headless=new", "--no-first-run", "--no-default-browser-check",
            "--disable-gpu", "--mute-audio", "--disable-blink-features=AutomationControlled",
            f"--user-agent={_BROWSER_UA}",
            "about:blank"]
    if proxy:
        args.insert(-1, f"--proxy-server={proxy}")
    proc = subprocess.Popen(args, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    ws = None
    try:
        ws = db._WS(db._page_ws_url(port, 25, proc), timeout=timeout)
        cdp = db._CDP(ws)
        cdp.send("Network.enable")
        cdp.send("Page.enable")
        for name, value in cookies:          # 注入登录态，页面才会给完整时间线
            cdp.wait_result(cdp.send("Network.setCookie", {
                "name": name, "value": value, "domain": ".x.com",
                "path": "/", "secure": True}), 10)
        cdp.send("Page.navigate", {"url": f"https://x.com/{user}" + (f"/{path}" if path else "")})

        ids: list[str] = []
        images: list[str] = []
        idle = 0
        prev_h = 0
        for _ in range(max_rounds):
            _check_cancel(cancel)
            _pause(1.6, cancel)
            try:
                st = json.loads(str(_eval(cdp, JS_COLLECT) or "{}"))
            except ValueError:
                st = {}
            fresh = [i for i in st.get("ids") or [] if i not in ids]
            ids.extend(fresh)
            added = 0
            for src in st.get("imgs") or []:
                u = orig_url(src)
                if u and u not in images:
                    images.append(u)
                    added += 1
            # 页面加载慢时前几轮什么都拿不到，不能当成"到底了"：只有内容与高度都不再增长才算停滞
            h = int(st.get("scrollH") or 0)
            if fresh or added or h > prev_h:
                idle = 0
            else:
                idle += 1
                if idle == 1 and not ids and not images:
                    state = _eval(cdp, JS_STATE) or {}
                    if state.get("wall"):
                        raise RuntimeError(f"页面被拦或要求登录：{state.get('head', '')!r}")
                if idle >= 6:                # 连续 6 轮无新内容：到底了
                    break
            prev_h = max(prev_h, h)
            if max_ids and len(ids) >= max_ids:
                break
            _eval(cdp, JS_SCROLL)
        return (ids[:max_ids] if max_ids else ids), images
    finally:
        if ws:
            ws.close()
        db._cleanup(proc, profile)


def download_images(urls: list[str], out_dir: Path, proxy: str = "",
                    cancel: threading.Event | None = None) -> int:
    """顺序下载原图，写 `<dest>.part` 后原子改名；已存在跳过。返回成功数。"""
    import requests

    _check_cancel(cancel)
    s = requests.Session()
    s.headers.update({"User-Agent": "Mozilla/5.0", "Referer": "https://x.com/"})
    if proxy:
        s.proxies = {"http": proxy, "https": proxy}
    ok = 0
    for n, url in enumerate(urls, 1):
        _check_cancel(cancel)
        got = media_name(url)
        if not got:
            continue
        name, fmt = got
        dest = out_dir / f"img_{name}.{fmt}"
        if dest.exists() and dest.stat().st_size > 0:
            print(f"  [{n}/{len(urls)}] 跳过 {dest.name}")
            ok += 1
            continue
        part = dest.with_name(dest.name + ".part")
        try:
            with s.get(url, timeout=(30, 120), stream=True) as r:
                if r.status_code != 200:
                    print(f"  [{n}/{len(urls)}] {r.status_code} {dest.name}")
                    continue
                with open(part, "wb") as f:
                    for chunk in r.iter_content(65536):
                        _check_cancel(cancel)
                        f.write(chunk)
            part.replace(dest)
            print(f"  [{n}/{len(urls)}] {dest.name}  {dest.stat().st_size // 1024} KB")
            ok += 1
        except requests.RequestException as e:
            print(f"  [{n}/{len(urls)}] 失败 {dest.name}: {e}")
        finally:
            if part.exists():
                part.unlink(missing_ok=True)
    return ok


def process(user: str, out_dir: Path, cookie_path: str, proxy: str = "",
            max_items: int = 0, videos_only: bool = False,
            images_only: bool = False, ids_only: bool = False,
            cancel: threading.Event | None = None) -> bool:
    """下载 X 主页媒体；``out_dir`` 是最终保存目录。返回整批是否全部成功。"""
    if videos_only and images_only:
        raise ValueError("--videos-only 与 --images-only 不能同时使用")
    if max_items < 0:
        raise ValueError("--max 不能小于 0")

    ids: list[str] = []
    images: list[str] = []
    if not images_only:
        ids, _ = collect(user, cookie_path, proxy, max_items, path="media", cancel=cancel)
    if not videos_only:
        _, images = collect(user, cookie_path, proxy, path="", cancel=cancel)
    print(f"  [*] {user}: {len(ids)} 条视频推文 / {len(images)} 张图")
    if ids_only:
        print("\n".join(ids))
        return True

    out_dir.mkdir(parents=True, exist_ok=True)
    if not videos_only and images:
        print(f"\n=== 图片 {len(images)} 张 ===")
        n_img = download_images(images, out_dir, proxy, cancel=cancel)
    else:
        n_img = 0

    if not images_only and ids:
        import twitter
        print(f"\n=== 视频 {len(ids)} 条 ===")
        n_vid = 0
        for n, tid in enumerate(ids, 1):
            _check_cancel(cancel)
            print(f"\n[{n}/{len(ids)}] {tid}")
            if twitter.process(f"https://x.com/{user}/status/{tid}", out_dir,
                               cookie_path=cookie_path, proxy=proxy,
                               cancel_event=cancel):
                n_vid += 1
            if n < len(ids):
                _pause(2, cancel)
    else:
        n_vid = 0

    print(f"\n完成：图 {n_img}/{len(images)}，视频 {n_vid}/{len(ids)} → {out_dir}")
    return n_img == len(images) and n_vid == len(ids)


def main() -> None:
    sys.stdout.reconfigure(encoding="utf-8")
    ap = argparse.ArgumentParser(description="X 用户主页批量下载（视频 + 原图）")
    ap.add_argument("input", help="主页链接、@用户名或用户名")
    ap.add_argument("-o", "--output", default=None, help="保存目录（默认 script/downloads/<用户名>）")
    ap.add_argument("-c", "--cookie", default="twitter_cookies.txt", help="Cookie 文件")
    ap.add_argument("--proxy", default="http://127.0.0.1:7890", help="代理（默认本机 7890）")
    ap.add_argument("--max", type=int, default=0, help="最多处理 N 条视频推文（0=不限）")
    mode = ap.add_mutually_exclusive_group()
    mode.add_argument("--videos-only", action="store_true", help="只下视频")
    mode.add_argument("--images-only", action="store_true", help="只下图")
    ap.add_argument("--ids-only", action="store_true", help="只打印推文 ID 与图片数，不下载")
    args = ap.parse_args()

    try:
        user = profile_user(args.input)
        if args.max < 0:
            raise ValueError("--max 不能小于 0")
    except ValueError as e:
        ap.error(str(e))
    base = Path(args.cookie)
    if not base.is_absolute():
        base = Path(__file__).resolve().parent / base
    out = Path(args.output) if args.output else Path(__file__).resolve().parent / "downloads" / user
    ok = process(user, out, str(base), args.proxy, args.max,
                 args.videos_only, args.images_only, args.ids_only)
    sys.exit(0 if ok else 1)


if __name__ == "__main__":
    main()
