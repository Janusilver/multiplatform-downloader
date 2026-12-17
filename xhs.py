#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
小红书图文 / 视频下载器（建议带 xhs_cookies.txt，登录 Cookie 更稳）
=================================================================
流程：链接（xhslink 短链 / explore / discovery/item / user/profile）
→ 笔记 ID → 笔记页 HTML（curl_cffi 伪装 Chrome，带 Cookie）
→ 解析 __INITIAL_STATE__ → 提取无水印原图 / 原始视频 → 下载。

依赖：requests、curl_cffi（.venv 已装）
用法：
  python xhs.py "https://xhslink.com/xxxx/"           # 单条
  python xhs.py links.txt                             # 批量（每行一条）
  python xhs.py "链接" -o 保存目录                    # 指定目录
Cookie：浏览器扩展导出 xhs_cookies.txt 放项目根目录（可选，但强烈建议）。
"""
from __future__ import annotations

import argparse
import json
import os
import re
import subprocess
import sys
import tempfile
import time
from pathlib import Path
from urllib.parse import parse_qs, unquote, urlencode, urlsplit

from curl_cffi import requests as cr

import douyin  # 复用 UA / host_allowed / load_cookie_str / sanitize / download

UA = douyin.UA
URL_RE = re.compile(
    r"https?://(?:xhslink\.(?:com|cn)/\S+"
    r"|(?:www\.)?(?:xiaohongshu|rednote)\.com/(?:explore|discovery/item)/[0-9a-f]{20,}\S*"
    r"|(?:www\.)?(?:xiaohongshu|rednote)\.com/user/profile/[0-9a-z]+/[0-9a-f]{20,}\S*)"
)
ID_RE = re.compile(r"/(?:explore|item|profile/[0-9a-z]+)/([0-9a-f]{20,})")
SHORT_HOSTS = ("xhslink.com", "xhslink.cn")
HOSTS = SHORT_HOSTS + ("xiaohongshu.com", "rednote.com")


def extract_url(text: str) -> str | None:
    m = URL_RE.search(text)
    if m:
        return m.group(0).rstrip("/")
    m = re.search(r"https?://[^\s<>\"']+", text)   # 兜底：取第一个链接
    if not m:
        return None
    u = m.group(0).rstrip("),。；）")
    return u if douyin.host_allowed(u, HOSTS) else None   # 站外域名不放行，避免 Cookie 外发


def get(url: str, cookie: str, timeout: int = 25) -> cr.Response:
    """curl_cffi 伪装 Chrome（小红书对 TLS 指纹有风控）。"""
    h = {"User-Agent": UA, "Referer": "https://www.xiaohongshu.com/",
         "Accept-Language": "zh-CN,zh;q=0.9"}
    if cookie:
        h["Cookie"] = cookie
    return cr.get(url, headers=h, impersonate="chrome", timeout=timeout)


def load_cookie_file(path: str) -> str:
    """从同时含新旧域的导出文件中选真实登录态，避免同名 web_session 冲突。

    实测浏览器可能在新旧两个域都放 web_session：xiaohongshu.com 组带
    id_token/unread/webBuild（登录态），rednote.com 组只有游客 Cookie。故先选带
    id_token 的组，再回退到含 web_session 的组，最后任意可用组；不能盲目新域优先。
    """
    p = Path(path)
    if not p.exists():
        return ""
    cands = [douyin.load_cookie_str(str(p), host=h)
             for h in ("www.rednote.com", "www.xiaohongshu.com")]
    names = [[part.split("=", 1)[0] for part in ck.split("; ")]
             for ck in cands]
    for ck, keys in zip(cands, names):
        if ck and "id_token" in keys:
            return ck
    for ck, keys in zip(cands, names):
        if ck and "web_session" in keys:
            return ck
    return next((ck for ck in cands if ck), "")


def note_reference(url: str) -> tuple[str, str, str] | None:
    """从直达链接或登录跳转的 redirectPath 中取 (note_id, xsec_token, xsec_source)。"""
    todo = [url]
    seen = set()
    fallback = None
    while todo and len(seen) < 12:
        cur = todo.pop(0)
        if not cur or cur in seen:
            continue
        seen.add(cur)
        m = ID_RE.search(cur)
        if m:
            qs = parse_qs(urlsplit(cur).query)
            ref = (m.group(1),
                   (qs.get("xsec_token") or [""])[0],
                   (qs.get("xsec_source") or ["pc_feed"])[0])
            if ref[1]:
                return ref
            if fallback is None:
                fallback = ref
        qs = parse_qs(urlsplit(cur).query)
        for key in ("redirectPath", "redirect_uri", "redirect", "next", "url"):
            for val in qs.get(key) or []:
                nxt = unquote(val)
                if nxt not in seen:
                    todo.append(nxt)
    return fallback


def resolve_short_link(url: str, cookie: str = "") -> tuple[str, str, str, str]:
    """解析 xhslink 短链，返回 (最终 URL, note_id, xsec_token, xsec_source)。

    短链会经 xiaohongshu.com/discovery/item/<id>?xsec_token=… 再 302 到
    rednote.com/discovery/item 或 rednote.com/login；最终 URL 已不含笔记信息，
    因此必须从跳转链里拿最后一个带 token 的笔记 URL（不能只看 r.url）。
    """
    r = get(url, cookie)
    chain = [str(h.url) for h in (getattr(r, "history", None) or [])] + [str(r.url)]
    final = str(r.url)
    fallback = None
    for u in chain:
        ref = note_reference(u)
        if ref and ref[1]:
            return final, ref[0], ref[1], ref[2]
        if ref and fallback is None:
            fallback = ref
    if fallback:
        return final, fallback[0], fallback[1], fallback[2]
    return final, "", "", ""


def clean_js(raw: str) -> str:
    """__INITIAL_STATE__ 是 JS 赋值，混有 undefined / new Map([]) 等字面量，json.loads 前先清洗。"""
    raw = re.sub(r"\bundefined\b", "null", raw)
    raw = re.sub(r"\bNaN\b", "null", raw)
    raw = re.sub(r"-?Infinity", "null", raw)
    raw = re.sub(r"new (?:Map|Set)\(\[.*?\]\)", "{}", raw, flags=re.S)
    return raw


def parse_state(text: str) -> dict:
    m = re.search(r"window\.__INITIAL_STATE__\s*=\s*", text)
    if not m:
        return {}
    raw = text[m.end():]
    raw = raw[:raw.find("</script>")]
    raw = raw.rstrip().rstrip(";")
    try:
        return json.loads(clean_js(raw))
    except json.JSONDecodeError as e:
        print(f"  [!] __INITIAL_STATE__ JSON 解析失败: {e}")
        return {}


def is_blocked(r: cr.Response) -> bool:
    """被风控时跳转到 /404?source=/404/sec_xxx 或标题是「页面不见了」。"""
    return ("/404" in str(r.url)) or ("页面不见了" in r.text[:2000])


def _note_from_text(text: str, note_id: str) -> dict:
    st = parse_state(text)
    nmap = (st.get("note") or {}).get("noteDetailMap") or {}
    first = None
    for _k, v in nmap.items():
        note = v.get("note") or {}
        if first is None:
            first = note
        if note.get("noteId") == note_id:
            return note
    return first or {}


def fetch_homepage_xsec(note_id: str, cookie: str) -> tuple[str | None, str | None]:
    """详情页缺 xsec_token 时，从首页 feed 里借该笔记的 xsecToken（只对在推荐流里的笔记有效）。"""
    try:
        r = get("https://www.xiaohongshu.com/explore", cookie)
        st = parse_state(r.text)
        for item in (st.get("feed") or {}).get("feeds") or []:
            if not isinstance(item, dict) or item.get("id") != note_id:
                continue
            return item.get("xsecToken"), item.get("xsecSource") or "pc_feed"
    except Exception:
        pass
    return None, None


def fetch_note(note_id: str, cookie: str, xsec_token: str = "",
               xsec_source: str = "") -> dict:
    """笔记页 HTML → __INITIAL_STATE__ → noteDetailMap[noteId].note"""
    url = f"https://www.xiaohongshu.com/explore/{note_id}"
    if xsec_token:
        url += f"?xsec_token={xsec_token}&xsec_source={xsec_source or 'pc_feed'}"
    r = get(url, cookie)
    if r.status_code != 200:
        return {}
    if is_blocked(r) and not xsec_token:
        # 裸 explore 链接没有 xsec 会被风控：尝试从首页 feed 借 token 重试
        tok, src = fetch_homepage_xsec(note_id, cookie)
        if tok:
            print(f"  [*] 从首页 feed 借到 xsec_token，重试")
            return fetch_note(note_id, cookie, tok, src)
    return _note_from_text(r.text, note_id)


def fetch_public_note(note_id: str, xsec_token: str,
                      xsec_source: str = "app_share", timeout: int = 25) -> dict:
    """匿名 rednote 详情入口；部分响应会带登录态页面没有的原始档字段。

    这个入口可能被重定向到 /login，也可能只给转码流，因此只能作为补取候选的
    最佳努力，不能拿它代替带 Cookie 的主路径。调用方仍必须用字段存在性判断原档。
    """
    if not xsec_token:
        return {}
    qs = urlencode({"xsec_token": xsec_token,
                    "xsec_source": xsec_source or "app_share"})
    url = f"https://www.rednote.com/discovery/item/{note_id}?{qs}"
    try:
        r = get(url, "", timeout=timeout)
    except Exception as e:
        print(f"  [i] 匿名备用入口请求失败: {e}")
        return {}
    if r.status_code != 200 or "/login" in str(r.url):
        return {}
    return _note_from_text(r.text, note_id)


def image_token(url: str) -> str:
    """去掉 CDN 域名、参数和变换后缀，得到原图 token（无水印原图）。
    兼容三种形态：https://host/path、//host/path、host/path。"""
    u = url.split("?")[0].split("!")[0]
    u = re.sub(r"^https?://", "", u).lstrip("/")
    parts = u.split("/")
    if len(parts) > 1 and "." in parts[0]:   # 首段是域名
        parts = parts[1:]
    if len(parts) > 1 and re.fullmatch(r"\d{10,}", parts[0]):
        parts = parts[1:]                   # 网页预览 URL 可能带日期时间戳前缀
    return "/".join(parts)


def image_source_url(image: dict) -> str:
    """返回不带 imageView2/缩放/格式参数的 CDN 原始图片对象 URL。

    小红书图片没有类似视频 consumer.originVideoKey 的独立“原始上传档”字段；
    原始对象（实测为 JPEG）由图片 token 定位。优先用 fileId/traceId；旧版或 App 接口的
    snake_case 字段（fileid/trace_id）也兼容。urlDefault/url/urlPre 以及 App 的
    original 都带 imageView2 加工参数（例如 format/webp/q/90），不能直接当原图，
    只从中提取 token，再统一拼回不带任何变换参数的原始对象地址。
    """
    for field in ("fileId", "fileid", "traceId", "trace_id"):
        token = image_token(str(image.get(field) or ""))
        if token:
            return f"https://sns-img-bd.xhscdn.com/{token}"
    for field in ("urlOriginal", "urlDefault", "original", "url", "urlPre",
                  "url_size_large"):
        src = image.get(field) or ""
        if src:
            token = image_token(str(src))
            if token:
                return f"https://sns-img-bd.xhscdn.com/{token}"
    return ""


def image_extension(path: Path) -> str:
    """按文件魔数给原始图片定扩展名（CDN 可能返回 application/octet-stream）。"""
    with open(path, "rb") as f:
        head = f.read(32)
    if head.startswith(b"\xff\xd8\xff"):
        return ".jpg"
    if head.startswith(b"\x89PNG\r\n\x1a\n"):
        return ".png"
    if head.startswith((b"GIF87a", b"GIF89a")):
        return ".gif"
    if head[:4] == b"RIFF" and head[8:12] == b"WEBP":
        return ".webp"
    if len(head) >= 12 and head[4:8] == b"ftyp":
        brand = head[8:12]
        compat = head[8:32]
        if brand in (b"heic", b"heix", b"hevc", b"hevx") or b"heic" in compat:
            return ".heic"
        if brand in (b"avif", b"avis") or b"avif" in compat:
            return ".avif"
        return ".heif"
    return ".jpg"


def image_urls(note: dict) -> list[tuple[str, str | None]]:
    """返回 [(CDN 原始图片 URL, 动图 URL 或 None)]。

    图片不再直接使用任何带 imageView2/format 的预览地址，统一走
    image_source_url() 的原始对象。动图（实况图）保持既有 stream masterUrl 选择。
    """
    out = []
    for im in note.get("imageList") or []:
        live = None
        streams = im.get("stream") or {}
        for codec in ("EF4", "h264", "EF6", "EF7", "h265"):
            lst = streams.get(codec) or []
            if lst and lst[0].get("masterUrl"):
                live = lst[0]["masterUrl"]
                break
        out.append((image_source_url(im), live))
    return out


def _as_int(value) -> int:
    try:
        return int(float(value or 0))
    except (TypeError, ValueError):
        return 0


def _media_v2(video: dict) -> dict:
    raw = video.get("mediaV2")
    if isinstance(raw, dict):
        return raw
    if not isinstance(raw, str) or not raw.strip():
        return {}
    try:
        data = json.loads(raw)
    except (TypeError, ValueError):
        return {}
    return data if isinstance(data, dict) else {}


def _https(url: str) -> str:
    return "https://" + url[len("http://"):] if url.startswith("http://") else url


def _video_identity(c: dict) -> tuple:
    if c["codec"] == "origin":
        return ("origin", c["url"])
    return (c["codec"], c["desc"], c["width"], c["height"],
            c["fps"], c["bitrate"], c["size"])


def _rank_video_candidates(videos: list[dict]) -> list[dict]:
    origins = [c for c in videos if c["codec"] == "origin"]
    ranked = [c for c in videos if c["codec"] != "origin"]
    ranked.sort(key=lambda c: (c["width"] * c["height"], c["bitrate"],
                               c["fps"], c["size"]), reverse=True)
    return origins + ranked


def video_candidates(note: dict) -> list[dict]:
    """按画质从高到低返回视频流：先原始文件源，再按分辨率、码率、帧率、体积排序。

    小红书 stream 的 key 顺序和数组顺序都不是画质顺序：实测同一条视频里
    EF4[0] 是 720p，而 EF5 里还有 2160×3840；也有 EF5 的 1024×1920 高于 EF4 的 720p。
    不能按 codec/列表首项取，否则会像旧版一样把 720p 当最高清。

    EF5 是纯视频流（没有 audioCodec），下载后需配 audio_candidates() 的音轨，
    不能把 EF5 直接当带音频成片保存。EF4 内嵌音轨；原始档本身已含音轨。
    """
    vid = note.get("video") or {}
    out = []
    key = (vid.get("consumer") or {}).get("originVideoKey")
    if key:
        out.append({"url": f"https://sns-video-bd.xhscdn.com/{key}",
                    "width": 0, "height": 0, "fps": 0, "bitrate": 0, "size": 0,
                    "codec": "origin", "desc": "原始文件", "has_audio": True})
    ranked: list[dict] = []
    seen = set()

    def add(codec: str, it: dict, v2: bool = False) -> None:
        if not isinstance(it, dict):
            return
        if v2:
            url = it.get("master_url") or ""
            bitrate = _as_int(it.get("video_bitrate") or it.get("avg_bitrate"))
            desc = it.get("stream_desc") or ""
            has_audio = bool(it.get("audio_codec")
                             or _as_int(it.get("audio_bitrate")))
        else:
            url = it.get("masterUrl") or ""
            bitrate = _as_int(it.get("videoBitrate") or it.get("avgBitrate"))
            desc = it.get("streamDesc") or ""
            has_audio = bool(it.get("audioCodec")
                             or _as_int(it.get("audioBitrate")))
        if not url:
            return
        cand = {
            "url": _https(url),
            "width": _as_int(it.get("width")),
            "height": _as_int(it.get("height")),
            "fps": _as_int(it.get("fps")),
            "bitrate": bitrate,
            "size": _as_int(it.get("size")),
            "codec": codec,
            "desc": desc,
            "has_audio": has_audio,
        }
        ident = _video_identity(cand)
        if ident not in seen:
            seen.add(ident)
            ranked.append(cand)

    streams = (vid.get("media") or {}).get("stream") or {}
    for codec, arr in streams.items():
        if not isinstance(arr, list):
            continue
        for it in arr:
            add(codec, it)
    # mediaV2 与 media.stream 偶尔一方缺档；把 snake_case 的副本也并入并按规格去重。
    v2_streams = _media_v2(vid).get("stream") or {}
    for codec, arr in v2_streams.items():
        if isinstance(arr, list):
            for it in arr:
                add(codec, it, v2=True)
    return out + _rank_video_candidates(ranked)


def audio_candidates(note: dict) -> list[dict]:
    """返回独立音轨候选（mediaV2.audio_stream），按平均码率降序。"""
    j2 = _media_v2(note.get("video") or {})
    out: list[dict] = []
    seen = set()
    for codec, arr in (j2.get("audio_stream") or {}).items():
        if not isinstance(arr, list):
            continue
        for it in arr:
            if not isinstance(it, dict):
                continue
            url = it.get("master_url") or ""
            if not url:
                continue
            size = _as_int(it.get("size"))
            duration = _as_int(it.get("audio_duration"))
            bitrate = _as_int(it.get("avg_bitrate") or it.get("audio_bitrate"))
            if not bitrate and size and duration:
                bitrate = int(size * 8 / (duration / 1000))
            cand = {
                "url": _https(url),
                "type": _as_int(it.get("stream_type")),
                "codec": str(codec),
                "profile": it.get("audio_profile") or "",
                "bitrate": bitrate,
                "size": size,
                "duration_ms": duration,
            }
            ident = (cand["type"], cand["codec"], cand["bitrate"], cand["size"])
            if ident not in seen:
                seen.add(ident)
                out.append(cand)
    out.sort(key=lambda c: (c["bitrate"], c["size"]), reverse=True)
    return out


def merge_video_candidates(notes: list[dict]) -> list[dict]:
    """合并多次/多入口响应里的视频候选；同规格只留一条（签名 URL 可能每次不同）。"""
    out: list[dict] = []
    seen = set()
    for note in notes:
        for cand in video_candidates(note):
            ident = _video_identity(cand)
            if ident not in seen:
                seen.add(ident)
                out.append(cand)
    return _rank_video_candidates(out)


def merge_audio_candidates(notes: list[dict]) -> list[dict]:
    out: list[dict] = []
    seen = set()
    for note in notes:
        for cand in audio_candidates(note):
            ident = (cand["type"], cand["codec"], cand["bitrate"], cand["size"])
            if ident not in seen:
                seen.add(ident)
                out.append(cand)
    out.sort(key=lambda c: (c["bitrate"], c["size"]), reverse=True)
    return out


def collect_video_notes(primary: dict, note_id: str, cookie: str,
                        xsec_token: str, xsec_source: str) -> list[dict]:
    """补齐视频候选：EF4-only 响应重取一次；仍无原档时尝试匿名 rednote 入口。

    小红书同一笔记的媒体档位会随入口/响应变化。主响应只给 EF4 时直接选档会漏掉
    EF5；带登录 Cookie 的页面又不一定带 originVideoKey。这里只做有限补取并合并。
    """
    notes = [primary] if primary else []
    if primary and not any(c["codec"] == "origin" for c in video_candidates(primary)):
        only_ef4 = all(c["codec"] in ("origin", "EF4")
                       for c in video_candidates(primary))
        if only_ef4:
            print("  [*] 本次响应只有 EF4，重新请求一次完整候选…")
            time.sleep(0.6)
            try:
                again = fetch_note(note_id, cookie, xsec_token, xsec_source)
            except Exception as e:
                again = {}
                print(f"  [i] 重取候选失败: {e}")
            if again:
                notes.append(again)
    has_origin = any(c["codec"] == "origin"
                     for note in notes for c in video_candidates(note))
    if not has_origin and xsec_token:
        print("  [*] 尝试匿名 rednote 备用入口补取原始档…")
        anon = fetch_public_note(note_id, xsec_token, xsec_source)
        if anon:
            notes.append(anon)
        else:
            print("  [i] 匿名入口未返回笔记/原始档，沿用当前候选")
    return notes


def video_urls(note: dict) -> list[str]:
    return [c["url"] for c in video_candidates(note)]


def _mux_video_audio(video: Path, audio: Path, dest: Path,
                     ffmpeg: Path | None = None) -> bool:
    """把纯视频与独立音轨按原码流封装进 MP4，不重编码。"""
    if ffmpeg is None:
        ffmpeg = douyin.find_ffmpeg(Path(__file__).resolve().parent)
    if ffmpeg is None:
        print("  [!] 未找到 ffmpeg，无法把纯视频轨与独立音轨合并")
        return False
    tmp = dest.with_name(dest.stem + ".part" + dest.suffix)
    cmd = [str(ffmpeg), "-hide_banner", "-loglevel", "error", "-nostdin", "-y",
           "-i", str(video), "-i", str(audio),
           "-map", "0:v:0", "-map", "1:a:0", "-c", "copy",
           "-movflags", "+faststart", str(tmp)]
    try:
        try:
            r = subprocess.run(cmd, capture_output=True, text=True,
                               encoding="utf-8", errors="replace", timeout=600)
        except (OSError, subprocess.SubprocessError) as e:
            print(f"  [!] 音视频合并失败: {e}")
            return False
        if r.returncode != 0 or not tmp.is_file() or tmp.stat().st_size == 0:
            detail = (r.stderr or "").strip().splitlines()
            print(f"  [!] 音视频合并失败: {detail[-1] if detail else r.returncode}")
            return False
        os.replace(tmp, dest)
        return True
    finally:
        try:
            tmp.unlink()
        except OSError:
            pass


def _download_muxed(video_cand: dict, audios: list[dict],
                    dest: Path, out_dir: Path) -> bool:
    """下载纯视频候选，再依次尝试最高独立音轨并无损合并；临时文件全部清理。"""
    with tempfile.TemporaryDirectory(prefix=".xhs-mux-", dir=str(out_dir)) as td:
        work = Path(td)
        video_path = work / "video.mp4"
        ok, _ = douyin.download(video_cand["url"], video_path, label="视频轨",
                                timeout=(30, 600))
        if not ok:
            return False
        for j, audio in enumerate(audios):
            audio_path = work / f"audio_{j}.m4a"
            ok, _ = douyin.download(audio["url"], audio_path, label=f"音轨{j + 1}",
                                    timeout=(30, 300))
            if not ok:
                continue
            output = work / "output.mp4"
            if _mux_video_audio(video_path, audio_path, output):
                try:
                    os.replace(output, dest)
                    return True
                except OSError as e:
                    print(f"  [!] 保存合并文件失败: {e}")
                    return False
    return False


def process(link: str, out_dir: Path, cookie: str) -> bool:
    url = extract_url(link)
    if not url:
        print(f"  [!] 未找到小红书链接: {link[:50]}")
        return False
    print(f"  [*] 解析: {url}")

    note_id = xsec_token = xsec_source = ""
    # 短链会跳到 rednote.com/login；从跳转链里保留带 note_id/xsec_token 的中间 URL
    if douyin.host_allowed(url, SHORT_HOSTS):
        try:
            # 短链跳转不传 Cookie：xsec_token 是短链自带的时效凭证，不依赖登录态；
            # 且跳转会跨 host，Cookie 头不按域隔离，跟着跳到哪发到哪。
            final, note_id, xsec_token, xsec_source = resolve_short_link(url, "")
            print(f"  [*] 跳转: {final[:80]}")
            if note_id:
                print("  [*] 已从跳转链提取 note_id 与 xsec_token")
        except Exception as e:
            print(f"  [!] 短链跳转失败: {e}")
            return False
    else:
        ref = note_reference(url)
        if ref:
            note_id, xsec_token, xsec_source = ref

    if not note_id:
        print("  [!] 无法识别笔记 ID")
        return False
    note = fetch_note(note_id, cookie, xsec_token, xsec_source)
    if not note and xsec_token:
        print("  [*] 主入口未返回笔记，尝试匿名备用入口…")
        note = fetch_public_note(note_id, xsec_token, xsec_source)
    if not note:
        print("  [!] 笔记数据获取失败（可能被风控/需登录 Cookie/笔记已删除）")
        return False

    title = note.get("title") or note.get("desc") or ""
    author = (note.get("user") or {}).get("nickname") or "未知"
    base = douyin.sanitize(f"{author}_{title}")

    imgs = image_urls(note)
    ntype = note.get("type") or "normal"
    if ntype == "video":
        # 视频笔记（imageList 里的 1 张是封面，不下载）
        notes = collect_video_notes(note, note_id, cookie, xsec_token, xsec_source)
        videos = merge_video_candidates(notes)
        audios = merge_audio_candidates(notes)
        if not videos:
            print("  [!] 未找到视频地址")
            return False
        if videos[0]["codec"] != "origin":
            print("  [!] 该视频无原始文件源，网页流可能带小红书号水印")
        dest = out_dir / f"{base}.mp4"
        print(f"  [*] 视频: {title[:40] or '(无标题)'} by {author}")
        chosen = videos[0]
        if chosen["width"] and chosen["height"]:
            br = f" {chosen['bitrate'] / 1_000_000:.1f}Mbps" if chosen["bitrate"] else ""
            fps = f" {chosen['fps']}fps" if chosen["fps"] else ""
            tag = f"{chosen['codec']}/{chosen['desc']}" if chosen["desc"] else chosen["codec"]
            audio_note = ""
            if not chosen.get("has_audio"):
                if audios:
                    a = audios[0]
                    audio_note = f"；纯视频轨，将配独立音轨 {a['codec']} {a['bitrate'] / 1000:.0f}kbps"
                else:
                    audio_note = "；纯视频轨，响应中无独立音轨"
            print(f"  [*] 选流: {chosen['width']}×{chosen['height']}{fps}{br}（{tag}{audio_note}）")
        else:
            print("  [*] 选流: 原始文件源")
        if dest.exists() and dest.stat().st_size > 0:
            print(f"  [=] 已存在，跳过：{dest}")
            print("  [!] 已有文件不会自动覆盖（低画质旧文件也不会自动替换）；要取最高清请先自行删除后重跑")
            return True
        silent_candidates: list[dict] = []
        for i, cand in enumerate(videos):
            if cand["codec"] != "origin" and not cand.get("has_audio"):
                if not audios:
                    silent_candidates.append(cand)
                    continue
                print(f"  [*] {cand['codec']} 是纯视频轨，下载并合并最高独立音轨（不重编码）…")
                done = _download_muxed(cand, audios, dest, out_dir)
            else:
                done, _ = douyin.download(cand["url"], dest, label="视频", timeout=(10, 600))
            if done:
                print(f"  [✓] 已保存 → {dest}")
                return True
            if i + 1 < len(videos):
                print(f"  [!] 第{i + 1}档下载失败，尝试下一档…")
        if silent_candidates:
            print("  [!] 未找到任何独立音轨数据，仅按画质顺序尝试保存纯视频档（无声）")
            for j, cand in enumerate(silent_candidates, 1):
                done, _ = douyin.download(cand["url"], dest, label="无声视频",
                                          timeout=(10, 600))
                if done:
                    print(f"  [✓] 已保存（无声） → {dest}")
                    return True
                if j < len(silent_candidates):
                    print(f"  [!] 无声档第{j}档下载失败，尝试下一档…")
        print("  [!] 视频下载失败")
        return False
    elif imgs:
        print(f"  [*] 图文原图: {len(imgs)} 张（CDN 原始图片对象，不走 webp 预览参数）")
        sub = out_dir / base
        sub.mkdir(parents=True, exist_ok=True)
        ok = 0
        for i, (u, live) in enumerate(imgs, 1):
            if u:
                done, _ = douyin.download(u, sub / f"{i:02d}.tmp", label=f"图片{i}",
                                          timeout=(10, 300))
                if done:
                    tmp = sub / f"{i:02d}.tmp"
                    ext = image_extension(tmp)
                    tmp.replace(sub / f"{i:02d}{ext}")
                    ok += 1
            if live:  # 动图（Live Photo）附带的短视频
                done, _ = douyin.download(live, sub / f"{i:02d}.mp4", label=f"动图{i}",
                                          timeout=(10, 300))
                if done:
                    ok += 1
            time.sleep(0.5)
        if ok:
            print(f"  [✓] 已保存 {ok}/{len(imgs)} 项（动图含 mp4） → {sub}")
            return True
        print(f"  [!] 图集 {len(imgs)} 项全部下载失败")
        return False
    else:
        print("  [!] 既无图集也无视频地址")
        return False


def main() -> None:
    ap = argparse.ArgumentParser(description="小红书无水印下载器（建议带 xhs_cookies.txt）")
    ap.add_argument("input", help="分享链接 / 含链接的文本 / txt 文件（每行一条）")
    ap.add_argument("-o", "--output", default=None,
                    help="保存目录（默认：脚本所在目录/downloads）")
    ap.add_argument("-c", "--cookie", default="xhs_cookies.txt", help="Cookie 文件路径")
    args = ap.parse_args()

    # 默认固定到脚本目录，避免从别处运行把下载散落到当前目录
    out_dir = Path(args.output) if args.output else Path(__file__).resolve().parent / "downloads"
    out_dir.mkdir(parents=True, exist_ok=True)
    cookie = load_cookie_file(args.cookie)
    if not cookie:
        print("[!] 未找到 xhs_cookies.txt —— 匿名可用，但可能被风控；建议登录后导出 Cookie")

    if Path(args.input).exists():
        links = [l.strip() for l in Path(args.input).read_text(encoding="utf-8").splitlines() if l.strip()]
    else:
        links = [args.input]
    print(f"[*] 共 {len(links)} 条链接")
    all_ok = True
    for i, link in enumerate(links, 1):
        print(f"[{i}/{len(links)}]")
        if not process(link, out_dir, cookie):
            all_ok = False
        if i < len(links):
            time.sleep(2)   # 限速避免触发风控
    sys.exit(0 if all_ok else 1)


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        print("\n已取消")
        sys.exit(130)
