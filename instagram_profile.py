#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Instagram 用户主页批量：无头 Chrome + CDP 枚举主页帖子短码，再复用 instagram.process() 下载。"""
from __future__ import annotations

import json
import re
import subprocess
import tempfile
import threading
import time
from pathlib import Path
from urllib.parse import urlsplit

import douyin
import douyin_browser as db
import x_profile as xp

_USER_RE = re.compile(r"[A-Za-z0-9._]{1,30}\Z")
_RESERVED = {"explore", "reels", "stories", "direct", "accounts", "about", "help", "p", "reel", "tv"}


def profile_username(raw: str) -> str:
    """把 Instagram 主页 URL、@用户名或纯用户名规范成用户名；非法输入抛 ValueError。"""
    value = raw.strip()
    if not value:
        raise ValueError("主页链接或用户名不能为空")
    if "://" in value or value.lower().startswith(("instagram.com/", "www.instagram.com/")):
        parts = urlsplit(value if "://" in value else f"https://{value}")
        if (parts.hostname or "").lower() not in {"instagram.com", "www.instagram.com"}:
            raise ValueError("只支持 instagram.com 的用户主页链接")
        segments = [p for p in parts.path.split("/") if p]
        if len(segments) != 1:
            raise ValueError("请粘贴用户主页链接，例如 https://www.instagram.com/instagram")
        username = segments[0].lstrip("@")
    else:
        username = value.strip("/").lstrip("@")
    if username.lower() in _RESERVED or not _USER_RE.fullmatch(username) or username.startswith(".") or username.endswith("."):
        raise ValueError("不是有效的 Instagram 用户名（1–30 位字母、数字、点或下划线）")
    return username


def _collect_js(username: str) -> str:
    return """
(() => {
  const prefix = '/' + %s + '/';
  const out = [];
  for (const a of document.querySelectorAll('a[href]')) {
    let p;
    try { p = new URL(a.getAttribute('href'), location.href).pathname; } catch (e) { continue; }
    if (!p.startsWith(prefix)) continue;
    const seg = p.slice(prefix.length).split('/').filter(Boolean);
    if (seg.length === 2 && ['p', 'reel', 'tv'].includes(seg[0])) out.push(seg[1]);
  }
  const text = document.body ? document.body.innerText : '';
  return JSON.stringify({
    ids: [...new Set(out)],
    h: document.documentElement.scrollHeight,
    textLen: text.length,
    login: /Log in|Sign up|登录 Instagram|登录Instagram|Sorry, this page|isn't available|页面不存在/i.test(text),
    href: location.href
  });
})()
""" % json.dumps(username)


def collect_posts(username: str, cookie_path: str, proxy: str = "",
                  max_items: int = 0, max_rounds: int = 40, timeout: float = 120,
                  cancel_event: threading.Event | None = None) -> list[str]:
    """从主页滚动枚举帖子短码（去重，新→旧）；不调用已失效的 web_profile_info API。"""
    xp._check_cancel(cancel_event)
    exe = db.find_browser()
    if not exe:
        raise RuntimeError("未找到 Chrome / Edge，Instagram 主页批量需要无头浏览器")
    cookies = xp.load_cookie_pairs(cookie_path)
    if not cookies:
        raise RuntimeError(f"Cookie 文件里没有可用行：{cookie_path}")
    port = db._free_port()
    profile = tempfile.mkdtemp(prefix="igcdp-")
    args = [exe, f"--remote-debugging-port={port}", f"--user-data-dir={profile}",
            "--headless=new", "--no-first-run", "--no-default-browser-check",
            "--disable-gpu", "--mute-audio", "--disable-blink-features=AutomationControlled",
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
        for name, value in cookies:
            cdp.wait_result(cdp.send("Network.setCookie", {
                "name": name, "value": value, "domain": ".instagram.com",
                "path": "/", "secure": True}), 10)
        cdp.send("Page.navigate", {"url": f"https://www.instagram.com/{username}/"})
        ids: list[str] = []
        prev_h = 0
        idle = 0
        js = _collect_js(username)
        for round_no in range(max_rounds):
            xp._check_cancel(cancel_event)
            xp._pause(5 if round_no == 0 else 2, cancel_event)
            try:
                st = json.loads(str(xp._eval(cdp, js) or "{}"))
            except ValueError:
                st = {}
            fresh = [i for i in st.get("ids") or [] if i not in ids]
            ids.extend(fresh)
            if max_items and len(ids) >= max_items:
                return ids[:max_items]
            h = int(st.get("h") or 0)
            if fresh or h > prev_h:
                idle = 0
            else:
                idle += 1
                if idle >= 4:
                    if not ids:
                        if st.get("login") or "/accounts/login" in str(st.get("href", "")):
                            raise RuntimeError("Instagram 要求登录或登录态失效；请重新导出 instagram_cookies.txt")
                        raise RuntimeError("主页没有找到帖子链接（私密账号、主页不存在或页面被拦截）")
                    break
            prev_h = max(prev_h, h)
            xp._eval(cdp, "window.scrollBy(0, window.innerHeight * 2)")
        if not ids:
            raise RuntimeError("主页没有找到帖子链接（私密账号、主页不存在或页面被拦截）")
        return ids[:max_items] if max_items else ids
    finally:
        if ws:
            ws.close()
        db._cleanup(proc, profile)


def process(username: str, out_dir: Path, cookie_path: str, proxy: str = "",
            max_items: int = 50, cancel_event: threading.Event | None = None) -> bool:
    """枚举主页帖子并逐条复用单帖下载；用户名应是 instagram_profile.profile_username 的返回值。"""
    if max_items < 0:
        raise ValueError("--max 不能小于 0")
    xp._check_cancel(cancel_event)
    print(f"  [*] 使用无头浏览器读取 Instagram 主页 @{username}（上限 {max_items or '不限'} 条）...")
    codes = collect_posts(username, cookie_path, proxy, max_items=max_items, cancel_event=cancel_event)
    print(f"  [*] 主页枚举到 {len(codes)} 条帖子，开始逐条下载...")
    user_dir = out_dir / douyin.sanitize(username)
    user_dir.mkdir(parents=True, exist_ok=True)
    import instagram
    ok = 0
    for i, code in enumerate(codes, 1):
        xp._check_cancel(cancel_event)
        print(f"\n  [{i}/{len(codes)}] {code}")
        if instagram.process(f"https://www.instagram.com/p/{code}/", user_dir,
                             cookie_path=cookie_path, proxy=proxy,
                             cancel_event=cancel_event):
            ok += 1
        if i < len(codes):
            xp._pause(2, cancel_event)
    print(f"  [✓] 主页批量完成 {ok}/{len(codes)} 条 → {user_dir}")
    return ok > 0
