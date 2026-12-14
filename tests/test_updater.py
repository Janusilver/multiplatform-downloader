#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""更新解析/下载校验的离线测试；HTTP 响应均为内存假数据。"""
from __future__ import annotations

import hashlib
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

import updater


class FakeResponse:
    def __init__(self, payload: bytes, status: int = 200):
        self.payload = payload
        self.headers = {"Content-Length": str(len(payload))}
        self.status = status

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False

    def raise_for_status(self):
        if self.status >= 400:
            raise RuntimeError(f"HTTP {self.status}")

    def iter_content(self, size):
        for i in range(0, len(self.payload), size):
            yield self.payload[i:i + size]


class UpdaterParsingTests(unittest.TestCase):
    def test_parse_release_prefers_exe_and_digest(self):
        sha = "a" * 64
        payload = {
            "tag_name": "v1.7.0", "html_url": "https://example.invalid/release",
            "assets": [
                {"name": "SHA256SUMS.txt", "browser_download_url": "https://example.invalid/sums"},
                {"name": "multiplatform-downloader.exe", "browser_download_url": "https://example.invalid/app.exe",
                 "size": 1234, "digest": "sha256:" + sha},
            ],
        }
        info = updater.parse_release(payload)
        self.assertEqual(info.tag, "1.7.0")
        self.assertEqual(info.asset_url, "https://example.invalid/app.exe")
        self.assertEqual(info.asset_name, "multiplatform-downloader.exe")
        self.assertEqual(info.asset_size, 1234)
        self.assertEqual(info.sha256, sha)
        self.assertEqual(info.checksum_url, "https://example.invalid/sums")

    def test_missing_asset_still_returns_page_only(self):
        info = updater.parse_release({"tag_name": "v1.7.0", "html_url": "https://example.invalid/release", "assets": []})
        self.assertIsNotNone(info)
        self.assertIsNone(info.asset_url)
        self.assertIsNone(updater.parse_release({}))

    def test_parse_checksums_matches_filename(self):
        sha = "b" * 64
        text = f"{'c' * 64}  other.exe\n{sha} *multiplatform-downloader.exe\n"
        self.assertEqual(updater.parse_checksums(text, "multiplatform-downloader.exe"), sha)
        self.assertIsNone(updater.parse_checksums(text, "missing.exe"))


class UpdaterDownloadTests(unittest.TestCase):
    def test_download_verified_success_and_skip_existing(self):
        payload = b"fake-update-payload" * 100
        sha = hashlib.sha256(payload).hexdigest()
        info = updater.ReleaseInfo(
            "1.7.0", "https://example.invalid/release", "https://example.invalid/app.exe",
            "multiplatform-downloader.exe", len(payload), sha)
        seen = []
        with tempfile.TemporaryDirectory(prefix="dsh-offline-test-") as d, \
             patch.object(updater, "_http_get", return_value=FakeResponse(payload)) as http:
            path = updater.download_verified(info, Path(d), progress=lambda a, b: seen.append((a, b)))
            self.assertTrue(path.exists())
            self.assertEqual(path.read_bytes(), payload)
            self.assertFalse(path.with_name(path.name + ".part").exists())
            self.assertEqual(http.call_count, 1)
            self.assertEqual(seen[-1], (len(payload), len(payload)))
            again = updater.download_verified(info, Path(d))
            self.assertEqual(again, path)
            self.assertEqual(http.call_count, 1)

    def test_hash_mismatch_removes_partial_and_raises(self):
        payload = b"tampered update"
        info = updater.ReleaseInfo(
            "1.7.0", "https://example.invalid/release", "https://example.invalid/app.exe",
            "multiplatform-downloader.exe", len(payload), "0" * 64)
        with tempfile.TemporaryDirectory(prefix="dsh-offline-test-") as d, \
             patch.object(updater, "_http_get", return_value=FakeResponse(payload)), \
             patch.object(updater, "PROXY_FALLBACK", None):
            with self.assertRaises(RuntimeError):
                updater.download_verified(info, Path(d))
            self.assertEqual(list(Path(d).iterdir()), [])

    def test_missing_digest_refuses_download(self):
        info = updater.ReleaseInfo("1.7.0", "page", "https://example.invalid/app.exe", "a.exe", 1, None)
        with tempfile.TemporaryDirectory(prefix="dsh-offline-test-") as d:
            with self.assertRaises(ValueError):
                updater.download_verified(info, Path(d))

if __name__ == "__main__":
    unittest.main(verbosity=2)
