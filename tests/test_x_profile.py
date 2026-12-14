#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""X 主页批量的离线测试：不联网、不启动浏览器、不读取任何真实 Cookie。"""
from __future__ import annotations

import io
import sys
import tempfile
import threading
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import call, patch

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

import x_profile as xp

try:
    import gui
except ImportError:              # Linux CI 没装 tkinter 时仍可测纯 x_profile 逻辑
    gui = None


class XProfileHelpers(unittest.TestCase):
    def test_profile_user_accepts_supported_forms(self):
        for raw in (
            "jack", "@jack", "https://x.com/jack", "https://x.com/jack/",
            "https://www.x.com/jack?s=20#top", "x.com/jack",
            "https://twitter.com/@jack", "https://mobile.twitter.com/jack/media",
        ):
            with self.subTest(raw=raw):
                self.assertEqual(xp.profile_user(raw), "jack")

    def test_profile_user_rejects_non_profile_inputs(self):
        for raw in (
            "", "@", "bad-name", "a" * 16, "home",
            "https://evil.example/jack", "https://x.com/",
            "https://x.com/jack/status/123", "https://x.com/jack/followers",
            "https://x.com.evil.example/jack",
        ):
            with self.subTest(raw=raw), self.assertRaises(ValueError):
                xp.profile_user(raw)

    def test_media_name_and_original_url(self):
        thumb = "https://pbs.twimg.com/media/EgFakeMedia?format=png&name=small"
        self.assertEqual(xp.media_name(thumb), ("EgFakeMedia", "png"))
        self.assertIsNone(xp.media_name("https://pbs.twimg.com/profile_images/1/a.jpg"))
        self.assertIsNone(xp.media_name("https://evil.example/media/EgFakeMedia?format=png"))
        self.assertEqual(
            xp.orig_url(thumb),
            "https://pbs.twimg.com/media/EgFakeMedia?format=png&name=orig",
        )
        self.assertIsNone(xp.orig_url("https://pbs.twimg.com/profile_images/1/a.jpg"))

    def test_load_cookie_pairs_with_fake_netscape_data(self):
        with tempfile.TemporaryDirectory(prefix="x-profile-test-") as d:
            p = Path(d) / "fake_cookies.txt"
            p.write_text(
                "# Netscape HTTP Cookie File\n"
                "domain\tTRUE\t/\tTRUE\t0\tignored\tignored\n"
                ".x.com\tTRUE\t/\tTRUE\t0\tplain\tfake-value-1\n"
                "#HttpOnly_.x.com\tTRUE\t/\tTRUE\t0\tauth_token\tfake-value-2\n"
                "# a comment\n",
                encoding="utf-8",
            )
            self.assertEqual(
                xp.load_cookie_pairs(str(p)),
                [("ignored", "ignored"), ("plain", "fake-value-1"),
                 ("auth_token", "fake-value-2")],
            )


class XProfileFlow(unittest.TestCase):
    def test_process_downloads_images_and_videos(self):
        with tempfile.TemporaryDirectory(prefix="x-profile-test-") as d:
            out = Path(d)
            image = "https://pbs.twimg.com/media/Aa?format=jpg&name=orig"
            with patch.object(xp, "collect", side_effect=[
                    (["1900000000000000001", "1900000000000000002"], []),
                    ([], [image]),
                ]) as collect, \
                 patch.object(xp, "download_images", return_value=1) as get_images, \
                 patch.object(xp, "_pause") as pause, \
                 patch("twitter.process", return_value=True) as get_video, \
                 redirect_stdout(io.StringIO()):
                ok = xp.process("jack", out, "fake-cookie.txt",
                                proxy="http://127.0.0.1:7890", max_items=2)

            self.assertTrue(ok)
            self.assertEqual(collect.call_args_list, [
                call("jack", "fake-cookie.txt", "http://127.0.0.1:7890", 2,
                     path="media", cancel=None),
                call("jack", "fake-cookie.txt", "http://127.0.0.1:7890",
                     path="", cancel=None),
            ])
            get_images.assert_called_once_with(
                [image], out, "http://127.0.0.1:7890", cancel=None)
            self.assertEqual([c.args[0] for c in get_video.call_args_list], [
                "https://x.com/jack/status/1900000000000000001",
                "https://x.com/jack/status/1900000000000000002",
            ])
            for c in get_video.call_args_list:
                self.assertEqual(c.args[1], out)
                self.assertEqual(c.kwargs, {
                    "cookie_path": "fake-cookie.txt",
                    "proxy": "http://127.0.0.1:7890",
                    "cancel_event": None,
                })
            pause.assert_called_once_with(2, None)

    def test_process_partial_failure_is_false(self):
        with tempfile.TemporaryDirectory(prefix="x-profile-test-") as d, \
             patch.object(xp, "collect", side_effect=[
                 (["1900000000000000001"], []), ([], [])]), \
             patch.object(xp, "_pause"), \
             patch("twitter.process", return_value=False), \
             redirect_stdout(io.StringIO()):
            ok = xp.process("jack", Path(d), "fake-cookie.txt")
        self.assertFalse(ok)

    def test_ids_only_does_not_download(self):
        with tempfile.TemporaryDirectory(prefix="x-profile-test-") as d, \
             patch.object(xp, "collect", side_effect=[
                 (["1900000000000000001"], []), ([], [])]) as collect, \
             patch.object(xp, "download_images") as get_images, \
             redirect_stdout(io.StringIO()) as buf:
            ok = xp.process("jack", Path(d), "fake-cookie.txt", ids_only=True)
        self.assertTrue(ok)
        self.assertEqual(collect.call_count, 2)
        get_images.assert_not_called()
        self.assertIn("1900000000000000001", buf.getvalue())

    def test_process_validates_modes(self):
        with tempfile.TemporaryDirectory(prefix="x-profile-test-") as d, \
             patch.object(xp, "collect") as collect:
            with self.assertRaises(ValueError):
                xp.process("jack", Path(d), "fake-cookie.txt",
                           videos_only=True, images_only=True)
            with self.assertRaises(ValueError):
                xp.process("jack", Path(d), "fake-cookie.txt", max_items=-1)
        collect.assert_not_called()

    def test_download_images_honours_preset_cancel(self):
        cancel = threading.Event()
        cancel.set()
        with tempfile.TemporaryDirectory(prefix="x-profile-test-") as d, \
             patch("requests.Session") as session:
            with self.assertRaises(InterruptedError):
                xp.download_images(
                    ["https://pbs.twimg.com/media/Aa?format=jpg&name=orig"],
                    Path(d), cancel=cancel)
        session.assert_not_called()


class Var:
    def __init__(self, value):
        self.value = value

    def get(self):
        return self.value


@unittest.skipIf(gui is None, "tkinter 不可用，跳过 GUI 路由测试")
class XProfileGuiRouting(unittest.TestCase):
    def _app(self, tmp: str, max_items: str = "3"):
        app = SimpleNamespace(
            out_dir=Path(tmp),
            proxy_var=Var("http://127.0.0.1:7890"),
            x_max_var=Var(max_items),
            x_videos_var=Var(True),
            x_images_var=Var(False),
        )
        app.posts = []
        app._post = app.posts.append
        app._cancel_event = threading.Event()
        return app

    def test_profile_url_routes_to_x_profile(self):
        with tempfile.TemporaryDirectory(prefix="x-profile-gui-test-") as d:
            app = self._app(d)
            fake_cookie = Path(d) / "fake_cookie.txt"
            fake_cookie.write_text("", encoding="utf-8")
            with patch.object(gui, "TW_COOKIE_PATH", fake_cookie), \
                 patch.object(xp, "process", return_value=True) as process:
                ok = gui.App._run_twitter(app, "https://x.com/jack")
            self.assertTrue(ok)
            process.assert_called_once_with(
                "jack", Path(d) / "jack", str(fake_cookie),
                proxy="http://127.0.0.1:7890", max_items=3,
                videos_only=True, images_only=False, cancel=app._cancel_event,
            )

    def test_single_tweet_still_routes_to_twitter(self):
        with tempfile.TemporaryDirectory(prefix="x-profile-gui-test-") as d:
            app = self._app(d)
            fake_cookie = Path(d) / "fake_cookie.txt"
            fake_cookie.write_text("", encoding="utf-8")
            url = "https://x.com/jack/status/1900000000000000001"
            with patch.object(gui, "TW_COOKIE_PATH", fake_cookie), \
                 patch("twitter.process", return_value=True) as single, \
                 patch.object(xp, "process") as profile:
                ok = gui.App._run_twitter(app, url)
            self.assertTrue(ok)
            single.assert_called_once_with(
                url, Path(d), cookie_path=str(fake_cookie),
                proxy="http://127.0.0.1:7890", cancel_event=app._cancel_event)
            profile.assert_not_called()

    def test_profile_without_cookie_or_with_bad_limit_is_rejected(self):
        with tempfile.TemporaryDirectory(prefix="x-profile-gui-test-") as d, \
             patch.object(xp, "process") as profile:
            app = self._app(d)
            with patch.object(gui, "TW_COOKIE_PATH", Path(d) / "missing.txt"):
                self.assertFalse(gui.App._run_twitter(app, "https://x.com/jack"))
            self.assertTrue(any("twitter_cookies.txt" in s for s in app.posts))
            fake_cookie = Path(d) / "fake_cookie.txt"
            fake_cookie.write_text("", encoding="utf-8")
            bad_app = self._app(d, max_items="-1")
            with patch.object(gui, "TW_COOKIE_PATH", fake_cookie):
                self.assertFalse(gui.App._run_twitter(bad_app, "https://x.com/jack"))
            self.assertTrue(any("视频上限" in s for s in bad_app.posts))
            profile.assert_not_called()


if __name__ == "__main__":
    unittest.main(verbosity=2)
