#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Instagram 主页批量的离线路由/流程测试（不启动浏览器、不联网）。"""
from __future__ import annotations

import sys
import tempfile
import threading
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch
import io

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

import instagram
import instagram_profile as ip


class InstagramProfileTests(unittest.TestCase):
    def test_profile_username(self):
        for raw in ("natgeo", "@natgeo", "https://www.instagram.com/natgeo/",
                    "instagram.com/natgeo", "https://www.instagram.com/natgeo?x=1"):
            self.assertEqual(ip.profile_username(raw), "natgeo")
        for raw in ("", "https://www.instagram.com/p/CAbCDefGhIj/",
                    "https://www.instagram.com/natgeo/reels/", "https://evil.example/natgeo",
                    "explore", ".bad", "bad.", "a" * 31):
            with self.assertRaises(ValueError):
                ip.profile_username(raw)

    def test_process_uses_single_download_for_each_code(self):
        with tempfile.TemporaryDirectory(prefix="dsh-offline-test-") as d, \
             patch.object(ip, "collect_posts", return_value=["CodeOne", "CodeTwo"]) as collect, \
             patch.object(ip.xp, "_pause") as pause, \
             patch.object(instagram, "process", return_value=True) as single, \
             redirect_stdout(io.StringIO()):
            ok = ip.process("natgeo", Path(d), "fake-cookies.txt",
                            proxy="http://127.0.0.1:7890", max_items=2)
        self.assertTrue(ok)
        collect.assert_called_once_with("natgeo", "fake-cookies.txt",
                                        "http://127.0.0.1:7890", max_items=2, cancel_event=None)
        self.assertEqual(single.call_count, 2)
        for c in single.call_args_list:
            self.assertEqual(c.kwargs["cookie_path"], "fake-cookies.txt")
            self.assertEqual(c.kwargs["proxy"], "http://127.0.0.1:7890")
        pause.assert_called_once_with(2, None)

    def test_profile_process_routes_from_instagram_and_passes_cancel(self):
        with tempfile.TemporaryDirectory(prefix="dsh-offline-test-") as d:
            cookie = Path(d) / "fake_cookies.txt"
            cookie.write_text("", encoding="utf-8")
            ev = threading.Event()
            with patch.object(ip, "process", return_value=True) as routed, \
                 patch.object(instagram, "fetch_media_info") as api, \
                 redirect_stdout(io.StringIO()):
                ok = instagram.process("https://www.instagram.com/natgeo", Path(d),
                                       cookie_path=str(cookie), proxy="http://127.0.0.1:7890",
                                       cancel_event=ev)
            self.assertTrue(ok)
            routed.assert_called_once_with("natgeo", Path(d), str(cookie),
                                           proxy="http://127.0.0.1:7890", max_items=50,
                                           cancel_event=ev)
            api.assert_not_called()

    def test_cancel_before_collect(self):
        ev = threading.Event()
        ev.set()
        with tempfile.TemporaryDirectory(prefix="dsh-offline-test-") as d, \
             patch.object(ip, "collect_posts") as collect:
            with self.assertRaises(InterruptedError):
                ip.process("natgeo", Path(d), "fake.txt", cancel_event=ev)
        collect.assert_not_called()


if __name__ == "__main__":
    unittest.main(verbosity=2)
