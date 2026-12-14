#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""安全更新辅助：解析 Release、校验 SHA-256 并下载更新包，不修改正在运行的程序。"""
from __future__ import annotations

import hashlib
import os
import re
from contextlib import closing
from dataclasses import dataclass, replace
from pathlib import Path
from typing import Callable

RELEASES_LATEST = "https://api.github.com/repos/Janusilver/multiplatform-downloader/releases/latest"
PROXY_FALLBACK = {"http": "http://127.0.0.1:7890", "https": "http://127.0.0.1:7890"}
_HEX64 = re.compile(r"[0-9a-fA-F]{64}\Z")


@dataclass(frozen=True)
class ReleaseInfo:
    tag: str
    page_url: str
    asset_url: str | None = None
    asset_name: str | None = None
    asset_size: int | None = None
    sha256: str | None = None
    checksum_url: str | None = None


def parse_release(payload: dict) -> ReleaseInfo | None:
    """从 GitHub releases/latest JSON 提取 exe、摘要和校验和附件地址。"""
    tag = str(payload.get("tag_name") or "").strip().lstrip("v")
    page = str(payload.get("html_url") or "").strip()
    if not tag or not page:
        return None
    assets = [a for a in (payload.get("assets") or []) if isinstance(a, dict)]
    exe = next((a for a in assets if str(a.get("name") or "").lower() == "multiplatform-downloader.exe"), None)
    if exe is None:
        exe = next((a for a in assets if str(a.get("name") or "").lower().endswith(".exe")), None)
    checksum_url = next(
        (a.get("browser_download_url") for a in assets
         if str(a.get("name") or "").upper() in {"SHA256SUMS.TXT", "SHA256SUMS"}),
        None,
    )
    if exe is None:
        return ReleaseInfo(tag, page, checksum_url=checksum_url)
    digest = str(exe.get("digest") or "")
    sha = digest[7:].lower() if digest.lower().startswith("sha256:") and _HEX64.fullmatch(digest[7:]) else None
    size = exe.get("size")
    return ReleaseInfo(
        tag=tag, page_url=page,
        asset_url=exe.get("browser_download_url"),
        asset_name=exe.get("name"),
        asset_size=int(size) if isinstance(size, int) and size > 0 else None,
        sha256=sha, checksum_url=checksum_url,
    )


def parse_checksums(text: str, filename: str) -> str | None:
    """读取 `<sha256>  <filename>` 格式的 SHA256SUMS。"""
    for line in text.splitlines():
        m = re.match(r"^\s*([0-9a-fA-F]{64})\s+\*?(.+?)\s*$", line)
        if m and Path(m.group(2)).name == filename:
            return m.group(1).lower()
    return None


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def _http_get(url: str, proxies: dict | None, timeout: int, stream: bool = False):
    from curl_cffi import requests as cr
    return cr.get(url, impersonate="chrome", timeout=timeout, proxies=proxies, stream=stream,
                  headers={"User-Agent": "Mozilla/5.0", "Accept": "application/vnd.github+json"})


def fetch_latest(timeout: int = 8) -> ReleaseInfo | None:
    """查询最新 Release；优先读 API 自带 digest，缺失时再取 SHA256SUMS.txt。"""
    for proxies in (None, PROXY_FALLBACK):
        try:
            r = _http_get(RELEASES_LATEST, proxies, timeout)
            r.raise_for_status()
            info = parse_release(r.json())
            if info is None:
                return None
            if info.sha256 or not info.checksum_url or not info.asset_name:
                return info
            try:
                cr = _http_get(info.checksum_url, proxies, timeout)
                cr.raise_for_status()
                sha = parse_checksums(cr.text, info.asset_name)
                if sha:
                    return replace(info, sha256=sha)
            except Exception:
                pass
            return info
        except Exception:
            continue
    return None


def _proxy_candidates(proxy: str | None) -> list[dict | None]:
    candidates: list[dict | None] = [None]
    if proxy:
        candidates.insert(0, {"http": proxy, "https": proxy})
    if PROXY_FALLBACK not in candidates:
        candidates.append(PROXY_FALLBACK)
    return candidates


def download_verified(info: ReleaseInfo, dest_dir: Path, proxy: str | None = None,
                      progress: Callable[[int, int], None] | None = None) -> Path:
    """下载并校验更新 exe；哈希不匹配时抛异常并删除半成品。"""
    if not info.asset_url or not info.asset_name or not info.sha256:
        raise ValueError("该发布没有提供可验证的 exe 与 SHA-256，已拒绝自动下载")
    if not _HEX64.fullmatch(info.sha256):
        raise ValueError("SHA-256 格式无效")
    dest_dir.mkdir(parents=True, exist_ok=True)
    tag = re.sub(r"[^A-Za-z0-9._-]+", "_", info.tag)
    dest = dest_dir / f"multiplatform-downloader-{tag}.exe"
    if dest.exists() and sha256_file(dest).lower() == info.sha256.lower():
        return dest
    part = dest.with_name(dest.name + ".part")
    last_error: Exception | None = None
    for proxies in _proxy_candidates(proxy):
        try:
            # curl_cffi 的 Response 不是 context manager；用 closing() 确保连接释放。
            with closing(_http_get(info.asset_url, proxies, 60, stream=True)) as r:
                r.raise_for_status()
                total_header = r.headers.get("Content-Length") or r.headers.get("content-length")
                total = int(total_header) if total_header else (info.asset_size or 0)
                h = hashlib.sha256()
                got = 0
                with open(part, "wb") as f:
                    for chunk in r.iter_content(1 << 16):
                        if not chunk:
                            continue
                        f.write(chunk)
                        h.update(chunk)
                        got += len(chunk)
                        if progress:
                            progress(got, total)
                if got == 0:
                    raise ValueError("下载内容为空")
                if info.asset_size and got != info.asset_size:
                    raise ValueError(f"更新包大小不符：{got} != {info.asset_size}")
                actual = h.hexdigest()
                if actual.lower() != info.sha256.lower():
                    raise ValueError(f"SHA-256 不匹配：期望 {info.sha256}，实际 {actual}")
                os.replace(part, dest)
                return dest
        except Exception as e:
            last_error = e
            try:
                part.unlink(missing_ok=True)
            except OSError:
                pass
    raise RuntimeError(f"更新包下载/校验失败：{last_error}") from last_error
