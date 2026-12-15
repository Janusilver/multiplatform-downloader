#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Linux 基础 CLI 回归：B站入口的 URL 归一、直连/临时 Cookie/清理，以及浏览器 PATH 发现。"""
from __future__ import annotations

import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

import bilibili
import douyin_browser


class BilibiliCliTests(unittest.TestCase):
    def test_normalize_url(self):
        cases = {
            "BV1xx411c7mD": "https://www.bilibili.com/video/BV1xx411c7mD",
            "av123456": "https://www.bilibili.com/video/av123456",
            "b23.tv/abc123": "https://b23.tv/abc123",
            "www.bilibili.com/video/BV1xx411c7mD": "https://www.bilibili.com/video/BV1xx411c7mD",
            "https://www.bilibili.com/video/BV1xx411c7mD": "https://www.bilibili.com/video/BV1xx411c7mD",
            "分享标题 https://b23.tv/abc123 快看": "https://b23.tv/abc123",
            "": "",
        }
        for raw, expected in cases.items():
            with self.subTest(raw=raw):
                self.assertEqual(bilibili.normalize_url(raw), expected)

    def test_format_options_reuses_youtube_quality_constants(self):
        import youtube

        self.assertEqual(bilibili._format_options(), {
            "format": youtube.QUALITY_FORMAT,
            "format_sort": list(youtube.FORMAT_SORT),
        })

    def test_process_forces_direct_uses_temp_cookie_and_cleans_it(self):
        seen: dict = {}

        class FakeYDL:
            def __init__(self, opts):
                seen["opts"] = opts

            def __enter__(self):
                return self

            def __exit__(self, *exc):
                return False

            def download(self, urls):
                seen["urls"] = urls
                ck = Path(seen["opts"]["cookiefile"])
                seen["cookie_during"] = ck.read_text(encoding="utf-8")
                seen["cookie_path"] = ck

        with tempfile.TemporaryDirectory(prefix="mpd-bili-test-") as d:
            root = Path(d)
            out = root / "out"
            ck = root / "bilibili_cookies.txt"
            ck.write_text("# Netscape HTTP Cookie File\nfake\tvalue\n", encoding="utf-8")
            original = ck.read_text(encoding="utf-8")
            with patch("yt_dlp.YoutubeDL", FakeYDL), \
                 patch.object(bilibili, "_format_options",
                              return_value={"format": "fake-format", "format_sort": ["res"]}):
                ok = bilibili.process("BV1xx411c7mD", out, ck)
            self.assertTrue(ok)
            self.assertEqual(ck.read_text(encoding="utf-8"), original)
            self.assertEqual(seen["urls"], ["https://www.bilibili.com/video/BV1xx411c7mD"])
            self.assertEqual(seen["opts"]["proxy"], "")
            self.assertTrue(seen["opts"]["noplaylist"])
            self.assertEqual(seen["opts"]["format"], "fake-format")
            self.assertEqual(seen["opts"]["format_sort"], ["res"])
            self.assertIn("%(title)s", seen["opts"]["outtmpl"])
            self.assertIn("%(id)s", seen["opts"]["outtmpl"])
            self.assertEqual(seen["cookie_during"], original)
            self.assertNotEqual(seen["cookie_path"], ck)
            self.assertFalse(seen["cookie_path"].exists(), "临时 Cookie 目录应被清理")

    def test_process_cleans_new_partial_on_failure(self):
        class BoomYDL:
            def __init__(self, opts):
                self.opts = opts

            def __enter__(self):
                return self

            def __exit__(self, *exc):
                return False

            def download(self, urls):
                Path(self.opts["outtmpl"].replace("%(title)s", "x")
                     .replace("%(id)s", "y").replace("%(ext)s", "mp4.part")).write_bytes(b"half")
                raise RuntimeError("boom")

        with tempfile.TemporaryDirectory(prefix="mpd-bili-fail-") as d:
            root = Path(d)
            out = root / "out"
            with patch("yt_dlp.YoutubeDL", BoomYDL), \
                 patch.object(bilibili, "_format_options", return_value={"format": "fake"}):
                with self.assertRaises(RuntimeError):
                    bilibili.process("BV1xx411c7mD", out, None)
            self.assertEqual(list(out.glob("*.part")), [])


class LinuxBrowserDiscoveryTests(unittest.TestCase):
    def test_find_browser_falls_back_to_path_entries(self):
        with patch.object(douyin_browser.os.path, "exists", return_value=False), \
             patch.object(douyin_browser.shutil, "which",
                          side_effect=lambda name: "/usr/bin/chromium" if name == "chromium" else None):
            self.assertEqual(douyin_browser.find_browser(), "/usr/bin/chromium")

    def test_snap_and_linux_paths_are_known(self):
        self.assertIn("/snap/bin/chromium", douyin_browser.BROWSERS)
        self.assertIn("/usr/bin/google-chrome", douyin_browser.BROWSERS)


if __name__ == "__main__":
    unittest.main()
