#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
B站命令行下载器（Windows / Linux 通用）
支持完整链接或裸 BV/av 号 / b23.tv 短链；yt-dlp 下载并用 ffmpeg 合并音视频。
B站是国内站，固定直连（不读系统代理），避免 Clash 等海外节点返回 412。
"""
from __future__ import annotations

import argparse
import re
import shutil
import sys
from pathlib import Path

import douyin


def normalize_url(text: str) -> str:
    """完整 URL 原样保留；裸 BV/av 号与 b23.tv 短链补成完整 URL。"""
    s = text.strip()
    if not s:
        return ""
    m = re.search(r"https?://[^\s<>\"']+", s)
    if m:
        return m.group(0).rstrip("),。；）")
    if re.fullmatch(r"(?i)BV[0-9A-Za-z]{10}", s):
        return f"https://www.bilibili.com/video/{s}"
    if re.fullmatch(r"(?i)av\d+", s):
        return f"https://www.bilibili.com/video/{s}"
    if re.match(r"(?i)(?:b23\.tv|bili2233\.cn)/\S+", s):
        return f"https://{s}"
    if re.match(r"(?i)(?:www\.)?bilibili\.com/video/\S+", s):
        return f"https://{s}"
    return s


def _format_options() -> dict:
    """与 GUI/bat 共用 youtube 的画质优先/排序常量；旧版 youtube 没有时退回 H.264 兼容档。"""
    import youtube

    opts: dict = {
        "format": getattr(youtube, "QUALITY_FORMAT", "bv*[vcodec^=avc1]+ba[ext=m4a]/bv*+ba/b"),
    }
    sort = getattr(youtube, "FORMAT_SORT", None)
    if sort:
        opts["format_sort"] = list(sort)
    return opts


def process(url: str, out_dir: Path, cookie_path: Path | str | None = None) -> bool:
    import yt_dlp

    url = normalize_url(url)
    if not url:
        print("  [!] 未找到 B站链接")
        return False
    out_dir.mkdir(parents=True, exist_ok=True)
    opts: dict = {
        "noplaylist": True,
        "outtmpl": str(out_dir / "%(title)s [%(id)s].%(ext)s"),
        "quiet": True,
        "no_warnings": True,
        "proxy": "",
        "retries": 3,
        "fragment_retries": 3,
    }
    opts.update(_format_options())

    ffmpeg = douyin.find_ffmpeg(Path(__file__).resolve().parent)
    if ffmpeg is not None:
        opts["ffmpeg_location"] = str(ffmpeg)
    else:
        print("  [!] 未找到 ffmpeg，B站将无法合并音视频（请安装 ffmpeg 到 PATH 或放到项目 ffmpeg/ 目录）")

    cookie = Path(cookie_path) if cookie_path else None
    tmp_dir = None
    if cookie and cookie.is_file():
        tmp_dir, tmp_ck = douyin.temp_cookie_copy(str(cookie))
        if tmp_ck is not None:
            opts["cookiefile"] = str(tmp_ck)

    from youtube import _cleanup_partial, _snapshot

    before = _snapshot(out_dir)
    try:
        with yt_dlp.YoutubeDL(opts) as ydl:
            ydl.download([url])
    except BaseException:
        _cleanup_partial(out_dir, before)
        raise
    finally:
        if tmp_dir:
            shutil.rmtree(tmp_dir, ignore_errors=True)
    print(f"  [✓] B站下载完成 → {out_dir}")
    return True


def main() -> None:
    ap = argparse.ArgumentParser(description="B站下载器（yt-dlp，Windows/Linux 通用）")
    ap.add_argument("input", help="B站链接 / BV 号 / av 号 / b23.tv 短链")
    ap.add_argument("-o", "--output", default=None, help="保存目录（默认：脚本所在目录/downloads）")
    ap.add_argument("-c", "--cookie", default="bilibili_cookies.txt",
                    help="Cookie 文件路径（可选；4K / 1080P60 需要大会员 Cookie）")
    args = ap.parse_args()

    out_dir = Path(args.output) if args.output else Path(__file__).resolve().parent / "downloads"
    cookie_path = Path(args.cookie)
    if not cookie_path.is_file():
        print(f"[*] 未找到 Cookie 文件 {cookie_path}，按未登录下载（最高 1080P）")
    ok = False
    try:
        ok = process(args.input, out_dir, cookie_path if cookie_path.is_file() else None)
    except KeyboardInterrupt:
        print("\n已取消")
        sys.exit(130)
    except Exception as e:
        print(f"  [!] B站下载失败: {e}")
    sys.exit(0 if ok else 1)


if __name__ == "__main__":
    main()
