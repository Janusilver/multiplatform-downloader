#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""离线检查 Netscape 格式 Cookie 文件：只读名称/过期时间，不联网、不输出 Cookie 值。"""
from __future__ import annotations

import time
from pathlib import Path
from typing import NamedTuple


class Report(NamedTuple):
    level: str                 # ok / warn / optional / bad
    detail: str


COOKIE_SPECS = {
    "douyin": {
        "label": "抖音 Cookie（必需）", "file": "douyin_cookies.txt",
        "login": ("sessionid",), "optional": False,
        "site": "https://www.douyin.com/",
        "missing": "未找到，导出后放到程序旁：douyin_cookies.txt",
    },
    "xhs": {
        "label": "小红书 Cookie（建议）", "file": "xhs_cookies.txt",
        "login": ("web_session",), "optional": True,
        "site": "https://www.xiaohongshu.com/",
        "missing": "未导出（匿名可用但易风控；建议登录后导出）",
    },
    "bili": {
        "label": "B站 Cookie（可选 4K）", "file": "bilibili_cookies.txt",
        "login": ("SESSDATA",), "optional": True,
        "site": "https://www.bilibili.com/",
        "missing": "未导出；不登录最高 1080P，4K / 1080P60 才需要大会员",
    },
    "youtube": {
        "label": "YouTube Cookie（可选）", "file": "youtube_cookies.txt",
        "login": ("SID", "SAPISID", "__Secure-1PSID", "__Secure-3PSID"), "optional": True,
        "site": "https://www.youtube.com/",
        "missing": "未导出（公开视频通常不需要；会员或受限内容才需要）",
    },
    "twitter": {
        "label": "X Cookie（单条可选 / 主页必需）", "file": "twitter_cookies.txt",
        "login": ("auth_token", "ct0"), "optional": True,
        "site": "https://x.com/",
        "missing": "未导出（单条可匿名尝试；主页批量必需）",
    },
    "instagram": {
        "label": "Instagram Cookie（单条必需）", "file": "instagram_cookies.txt",
        "login": ("sessionid", "ds_user_id"), "optional": False,
        "site": "https://www.instagram.com/",
        "missing": "未找到，导出后放到程序旁：instagram_cookies.txt",
    },
}


def _read_names_and_expiry(text: str) -> list[tuple[str, int]]:
    """只保留 Cookie 名称与过期时间（不保留值），供过期/完整性检查使用。"""
    rows: list[tuple[str, int]] = []
    for raw in text.splitlines():
        line = raw.strip()
        if not line:
            continue
        if line.startswith("#HttpOnly_"):
            line = line[len("#HttpOnly_"):]
        elif line.startswith("#"):
            continue
        parts = line.split("\t")
        if len(parts) < 7 or not parts[5].strip() or not parts[6].strip():
            continue
        try:
            expiry = int(float(parts[4].strip() or "0"))
        except ValueError:
            expiry = 0
        rows.append((parts[5].strip(), expiry))
    return rows


def check_cookie(path: Path | str, platform: str, now: float | None = None) -> Report:
    """返回离线状态。``ok`` 只表示文件格式/过期时间没明显问题，不等于服务端一定接受。"""
    spec = COOKIE_SPECS[platform]
    path = Path(path)
    if not path.exists():
        return Report("optional" if spec["optional"] else "bad", spec["missing"])
    try:
        text = path.read_text(encoding="utf-8", errors="replace")
    except OSError as e:
        return Report("bad", f"无法读取 Cookie 文件：{e.strerror or e}")
    rows = _read_names_and_expiry(text)
    if not rows:
        return Report("bad", "Cookie 文件为空或不是 Netscape 导出格式；请登录后重新导出")
    current = time.time() if now is None else now
    expected = set(spec["login"])
    named = [(name, expiry) for name, expiry in rows if name in expected]
    found = {name for name, _ in named}
    if not named:
        return Report("warn", f"文件可读（{len(rows)} 条），但未发现常见登录 Cookie 名；若下载失败请重新登录后导出")
    active = {name for name, expiry in named if expiry == 0 or expiry > current}
    expired = {name for name, expiry in named if expiry > 0 and expiry <= current}
    missing = expected - found
    if not active:
        return Report("bad", "登录 Cookie 已过期，请重新登录后导出")
    if missing:
        return Report("warn", f"Cookie 不完整，缺少：{', '.join(sorted(missing))}；若下载失败请重新登录后导出")
    if expired:
        return Report("warn", f"部分登录 Cookie 已过期：{', '.join(sorted(expired))}；建议重新导出")
    expiries = [expiry for name, expiry in named if name in active and expiry > 0]
    if expiries:
        remaining = min(expiries) - current
        if remaining < 3 * 24 * 3600:
            return Report("warn", f"登录 Cookie 即将过期（约 {max(1, int(remaining // 3600))} 小时内），请重新导出")
    return Report("ok", f"文件格式正常，{len(rows)} 条 Cookie，登录 Cookie 未过期；能否使用以实际下载为准")
