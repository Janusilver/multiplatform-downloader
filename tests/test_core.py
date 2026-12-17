#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""关键解析/下载选项的离线回归：不联网、不启动浏览器、不使用真实 Cookie。"""
from __future__ import annotations

import hashlib
import io
import json
import queue
import shutil
import sys
import tempfile
import threading
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from types import MethodType, SimpleNamespace
from unittest.mock import patch

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

import douyin
import instagram
import twitter
import xhs
import youtube

try:
    import gui
except ImportError:
    gui = None


class DouyinTests(unittest.TestCase):
    def test_live_photo_candidates_normalize_watermark_and_prefer_play_url(self):
        urls = [
            "https://v11-weba.douyinvod.com/abc?ratio=720p",
            "https://v26-web.douyinvod.com/abc?ratio=720p",
            "https://www.douyin.com/aweme/v1/play/?video_id=abc&watermark=1",
        ]
        got = douyin.live_photo_candidates(urls)
        self.assertEqual(got[0], "https://www.douyin.com/aweme/v1/play/?video_id=abc&watermark=0")
        self.assertEqual(len(got), 3)
        self.assertEqual(douyin.live_photo_candidates([urls[0], urls[0]]), [urls[0]])

    def test_best_video_picks_highest_area_then_fps_then_bitrate(self):
        video = {
            "play_addr": {"url_list": ["https://example.invalid/default.mp4"]},
            "bit_rate": [
                {"gear_name": "low", "bit_rate": 800, "play_addr": {
                    "height": 720, "url_list": ["https://example.invalid/low.mp4"]}},
                {"gear_name": "high", "bit_rate": 2000, "play_addr": {
                    "width": 1920, "height": 1080, "url_list": ["https://example.invalid/high.mp4"]}},
                {"gear_name": "same-res-lower", "bit_rate": 1500, "play_addr": {
                    "width": 1920, "height": 1080, "url_list": ["https://example.invalid/same.mp4"]}},
                {"gear_name": "high-fps", "bit_rate": 1900, "fps": 60, "play_addr": {
                    "width": 1920, "height": 1080, "url_list": ["https://example.invalid/high-fps.mp4"]}},
                {"gear_name": "high-fps-lower-br", "bit_rate": 1700, "fps": 60, "play_addr": {
                    "width": 1920, "height": 1080, "url_list": ["https://example.invalid/high-fps-low-br.mp4"]}},
            ],
        }
        url, gear = douyin.best_video_url(video)
        self.assertEqual(url, "https://example.invalid/high-fps.mp4")
        self.assertEqual(gear, "high-fps")
        self.assertEqual(
            douyin.best_video_url({"play_addr": {"url_list": ["https://example.invalid/default.mp4"]}}),
            ("https://example.invalid/default.mp4", "default"),
        )

    def test_best_image_prefers_jpeg_original_source(self):
        image = {"url_list": [
            "https://example.invalid/preview.webp",
            "https://example.invalid/original.jpeg?x=1",
            "https://example.invalid/other.jpeg",
        ]}
        self.assertEqual(douyin.best_image_url(image), "https://example.invalid/original.jpeg?x=1")
        self.assertIsNone(douyin.best_image_url({"url_list": []}))

    def test_load_cookie_str_honours_host_filter(self):
        with tempfile.TemporaryDirectory(prefix="dsh-offline-test-") as d:
            p = Path(d) / "fake_cookies.txt"
            p.write_text(
                "# Netscape HTTP Cookie File\n"
                "#HttpOnly_.douyin.com\tTRUE\t/\tTRUE\t0\tauth_token\tfake-douyin\n"
                ".xiaohongshu.com\tTRUE\t/\tTRUE\t0\tweb_session\tfake-other\n",
                encoding="utf-8",
            )
            cookie = douyin.load_cookie_str(str(p), host="www.douyin.com")
        self.assertEqual(cookie, "auth_token=fake-douyin")

    def test_temp_cookie_copy_isolated_and_unchanged_source(self):
        with tempfile.TemporaryDirectory(prefix="dsh-offline-test-") as d:
            src = Path(d) / "fake_cookies.txt"
            src.write_text("# fake cookie fixture\nauth_token\tfake\n", encoding="utf-8")
            before = hashlib.sha256(src.read_bytes()).hexdigest()
            tmp_dir, copy = douyin.temp_cookie_copy(str(src))
            self.assertIsNotNone(tmp_dir)
            self.assertIsNotNone(copy)
            try:
                self.assertNotEqual(copy.parent, src.parent)
                self.assertEqual(copy.read_bytes(), src.read_bytes())
                copy.write_text("yt-dlp wrote to the copy", encoding="utf-8")
                self.assertEqual(hashlib.sha256(src.read_bytes()).hexdigest(), before)
            finally:
                shutil.rmtree(tmp_dir, ignore_errors=True)
        self.assertEqual(douyin.temp_cookie_copy(str(src)), (None, None))


class TwitterTests(unittest.TestCase):
    def test_process_sets_options_and_uses_temporary_cookie_copy(self):
        with tempfile.TemporaryDirectory(prefix="dsh-offline-test-") as d:
            out = Path(d) / "out"
            cookie = Path(d) / "fake_cookies.txt"
            cookie.write_text("# fake\n", encoding="utf-8")
            before = hashlib.sha256(cookie.read_bytes()).hexdigest()
            holder: dict = {}

            class FakeYDL:
                def __init__(self, opts):
                    holder.update(opts=opts, cookie_existed=Path(opts["cookiefile"]).exists())

                def __enter__(self):
                    return self

                def __exit__(self, *exc):
                    return False

                def download(self, urls):
                    holder["urls"] = urls
                    Path(holder["opts"]["cookiefile"]).write_text("mutated", encoding="utf-8")

            url = "https://x.com/jack/status/1900000000000000001"
            with patch.object(twitter.yt_dlp, "YoutubeDL", FakeYDL), \
                 redirect_stdout(io.StringIO()):
                ok = twitter.process(url, out, cookie_path=str(cookie),
                                     proxy="http://127.0.0.1:7890")
            self.assertTrue(ok)
            opts = holder["opts"]
            self.assertEqual(holder["urls"], [url])
            self.assertTrue(holder["cookie_existed"])
            self.assertEqual(opts["format_sort"], ["res", "fps", "tbr"])
            self.assertTrue(opts["nooverwrites"])
            self.assertEqual(opts["proxy"], "http://127.0.0.1:7890")
            self.assertNotEqual(Path(opts["cookiefile"]), cookie)
            self.assertFalse(Path(opts["cookiefile"]).exists())
            self.assertEqual(hashlib.sha256(cookie.read_bytes()).hexdigest(), before)

    def test_profile_url_returns_false_without_download(self):
        with tempfile.TemporaryDirectory(prefix="dsh-offline-test-") as d, \
             patch.object(twitter.yt_dlp, "YoutubeDL") as ydl, \
             redirect_stdout(io.StringIO()) as buf:
            ok = twitter.process("https://x.com/jack", Path(d))
        self.assertFalse(ok)
        ydl.assert_not_called()
        self.assertIn("X 主页批量", buf.getvalue())

    def test_cancel_event_stops_before_ytdlp(self):
        with tempfile.TemporaryDirectory(prefix="dsh-offline-test-") as d, \
             patch.object(twitter.yt_dlp, "YoutubeDL") as ydl:
            cancel = threading.Event()
            cancel.set()
            with self.assertRaises(InterruptedError):
                twitter.process("https://x.com/jack/status/1900000000000000001",
                                Path(d), cancel_event=cancel)
        ydl.assert_not_called()


class InstagramTests(unittest.TestCase):
    def test_extract_media_recursive_and_largest_candidate(self):
        item = {
            "media_type": 8,
            "carousel_media": [
                {"media_type": 1, "image_versions2": {"candidates": [
                    {"width": 100, "height": 100, "url": "https://example.invalid/small.jpg"},
                    {"width": 1080, "height": 1440, "bandwidth": 1000,
                     "url": "https://example.invalid/large-low.jpg"},
                    {"width": 1080, "height": 1440, "bandwidth": 9000,
                     "url": "https://example.invalid/large.jpg"},
                ]}},
                {"media_type": 2, "video_versions": [
                    {"width": 320, "height": 320, "url": "https://example.invalid/small.mp4"},
                    {"width": 1280, "height": 720, "url": "https://example.invalid/large.mp4"},
                    {"width": 1280, "height": 720, "fps": 60, "bitrate": 1000000,
                     "url": "https://example.invalid/large-60.mp4"},
                    {"width": 1280, "height": 720, "fps": 60, "bitrate": 1500000,
                     "url": "https://example.invalid/large-60-hi.mp4"},
                ]},
            ],
        }
        self.assertEqual(instagram.extract_media(item), [
            ("image", "https://example.invalid/large.jpg"),
            ("video", "https://example.invalid/large-60-hi.mp4"),
        ])
        self.assertEqual(instagram.extract_media({"media_type": 1}), [])

    def test_get_json_reports_deleted_session_instead_of_redirect_loop(self):
        class Headers:
            def get(self, key, default=None):
                return "https://www.instagram.com/#" if key == "location" else default

            def multi_items(self):
                return [("set-cookie", "sessionid=deleted; Max-Age=0; path=/")]

        class Resp:
            status_code = 302
            headers = Headers()

        with patch.object(instagram.cr, "get", return_value=Resp()) as get:
            with self.assertRaisesRegex(RuntimeError, "登录态已失效"):
                instagram._get_json("https://www.instagram.com/api/v1/media/1/info/", "sessionid=old")
        self.assertEqual(get.call_count, 1)
        self.assertFalse(get.call_args.kwargs.get("allow_redirects", True))

    def test_get_json_merges_cold_cookie_redirect_once(self):
        class Headers302:
            def get(self, key, default=None):
                return "https://www.instagram.com/api/v1/media/1/info/" if key == "location" else default

            def multi_items(self):
                return [("set-cookie", "mid=newmid; path=/; domain=.instagram.com")]

        class Resp302:
            status_code = 302
            headers = Headers302()

        class Resp200:
            status_code = 200
            headers = {}

            def raise_for_status(self):
                pass

            def json(self):
                return {"items": [{"id": "1"}]}

        with patch.object(instagram.cr, "get", side_effect=[Resp302(), Resp200()]) as get:
            out = instagram._get_json("https://www.instagram.com/api/v1/media/1/info/", "sessionid=old")
        self.assertEqual(out["items"][0]["id"], "1")
        self.assertEqual(get.call_count, 2)
        self.assertIn("sessionid=old", get.call_args_list[1].kwargs["headers"]["Cookie"])
        self.assertIn("mid=newmid", get.call_args_list[1].kwargs["headers"]["Cookie"])


class XiaohongshuTests(unittest.TestCase):
    def test_clean_js_and_parse_state(self):
        raw = '{"a":undefined,"b":new Map([["k",1]]),"c":NaN,"d":Infinity}'
        cleaned = xhs.clean_js(raw)
        self.assertNotIn("undefined", cleaned)
        self.assertNotIn("NaN", cleaned)
        html = (
            '<script>window.__INITIAL_STATE__ = '
            '{"note":{"liked":undefined,"map":new Map([["k",1]])},"n":NaN};</script>'
        )
        parsed = xhs.parse_state(html)
        self.assertIn("note", parsed)
        self.assertIsNone(parsed["note"]["liked"])
        self.assertEqual(parsed["note"]["map"], {})
        self.assertIsNone(parsed["n"])
        self.assertEqual(xhs.parse_state("no state here"), {})

    def test_image_source_uses_raw_cdn_object_not_processed_preview(self):
        token = "fake-original-image-token-0001"
        raw = "https://sns-img-bd.xhscdn.com/" + token
        im = {
            "fileId": token,
            "traceId": token,
            "width": 1080, "height": 1440,
            "urlDefault": ("https://sns-webpic-qc.xhscdn.com/20261217123456/"
                           + token + "!nd_dft_wlteh_webp_3"),
            "original": ("https://sns-i11.rednotecdn.com/" + token
                         + "?imageView2/2/w/5000/h/5000/format/webp/q/90&sc=ORIGINAL"),
        }
        self.assertEqual(xhs.image_source_url(im), raw)

        # App API 用 snake_case；fileid 优先，trace_id 也可作为原始对象标识。
        app = {"fileid": "fake-fileid-token", "trace_id": "fake-trace-token",
               "original": "https://sns-i11.rednotecdn.com/fake-trace-token?sc=ORIGINAL"}
        self.assertEqual(xhs.image_source_url(app),
                         "https://sns-img-bd.xhscdn.com/fake-fileid-token")
        self.assertEqual(xhs.image_source_url({"traceId": "fake-trace-token"}),
                         "https://sns-img-bd.xhscdn.com/fake-trace-token")

        # 只有预览 URL 时去掉域名、日期前缀、查询参数与 ! 变换后缀，仍走原始对象。
        preview_only = {"urlDefault":
                        "https://sns-webpic-qc.xhscdn.com/20261217123456/"
                        "fake-token!nd_dft_wlteh_webp_3?x=1"}
        self.assertEqual(xhs.image_source_url(preview_only),
                         "https://sns-img-bd.xhscdn.com/fake-token")
        self.assertEqual(xhs.image_token(token), token)
        self.assertEqual(xhs.image_source_url({"width": 1080, "height": 1440}), "")

    def test_image_urls_returns_raw_images_and_keeps_live_photo_stream(self):
        token = "fake-live-cover-token"
        note = {"imageList": [{
            "fileId": token,
            "urlDefault": "https://sns-webpic-qc.xhscdn.com/20261217123456/"
                          + token + "!nd_dft_wlteh_webp_3",
            "stream": {"h264": [{"masterUrl": "https://example.invalid/live.mp4"}]},
        }]}
        self.assertEqual(xhs.image_urls(note), [
            ("https://sns-img-bd.xhscdn.com/" + token,
             "https://example.invalid/live.mp4"),
        ])

    def test_load_cookie_file_prefers_domain_group_with_login_fingerprint(self):
        rows = [
            "# Netscape HTTP Cookie File",
            ".rednote.com\tTRUE\t/\tTRUE\t0\tweb_session\tnew-session",
            ".xiaohongshu.com\tTRUE\t/\tTRUE\t0\tweb_session\told-session",
            ".xiaohongshu.com\tTRUE\t/\tTRUE\t0\tid_token\tlogin-proof",
        ]
        with tempfile.TemporaryDirectory(prefix="dsh-offline-test-") as d:
            p = Path(d) / "xhs_cookies.txt"
            p.write_text("\n".join(rows), encoding="utf-8")
            ck = xhs.load_cookie_file(str(p))
        self.assertEqual(ck, "web_session=old-session; id_token=login-proof")

        # 新域只有游客 Cookie、登录态仍在旧域时，应回退到含 web_session 的旧域组。
        rows = [
            "# Netscape HTTP Cookie File",
            ".rednote.com\tTRUE\t/\tTRUE\t0\ta1\tguest",
            ".xiaohongshu.com\tTRUE\t/\tTRUE\t0\tweb_session\told-session",
        ]
        with tempfile.TemporaryDirectory(prefix="dsh-offline-test-") as d:
            p = Path(d) / "xhs_cookies.txt"
            p.write_text("\n".join(rows), encoding="utf-8")
            ck = xhs.load_cookie_file(str(p))
        self.assertEqual(ck, "web_session=old-session")

        rows = [
            "# Netscape HTTP Cookie File",
            ".rednote.com\tTRUE\t/\tTRUE\t0\tweb_session\trednote-session",
            ".rednote.com\tTRUE\t/\tTRUE\t0\tid_token\trednote-login-proof",
        ]
        with tempfile.TemporaryDirectory(prefix="dsh-offline-test-") as d:
            p = Path(d) / "xhs_cookies.txt"
            p.write_text("\n".join(rows), encoding="utf-8")
            ck = xhs.load_cookie_file(str(p))
        self.assertEqual(ck, "web_session=rednote-session; id_token=rednote-login-proof")

    def test_image_extension_sniffs_original_format_instead_of_assuming_jpg(self):
        samples = {
            ".jpg": b"\xff\xd8\xff\xe0" + b"\x00" * 28,
            ".png": b"\x89PNG\r\n\x1a\n" + b"\x00" * 24,
            ".webp": b"RIFF\x10\x00\x00\x00WEBP" + b"\x00" * 20,
            ".heic": b"\x00\x00\x00\x20ftypheic\x00\x00\x00\x00mif1miafheic" + b"\x00" * 8,
            ".heix": b"\x00\x00\x00\x20ftypheix\x00\x00\x00\x00mif1MiHAheix" + b"\x00" * 8,
            ".avif": b"\x00\x00\x00\x1cftypavif\x00\x00\x00\x00avifmif1" + b"\x00" * 8,
        }
        with tempfile.TemporaryDirectory(prefix="dsh-offline-test-") as d:
            for expected, magic in samples.items():
                p = Path(d) / "raw.bin"
                p.write_bytes(magic)
                ext = xhs.image_extension(p)
                self.assertEqual(".heic" if expected == ".heix" else expected, ext)

    def test_video_candidates_rank_by_resolution_then_bitrate(self):
        """旧版按 EF4[0] 取会下成 720p；必须按真实分辨率/码率排序，且不偏袒某个 codec。"""
        note = {"video": {"media": {"stream": {
            "EF4": [
                {"width": 720, "height": 1280, "fps": 60, "videoBitrate": 2375545, "audioCodec": "aac",
                 "masterUrl": "https://example.invalid/720.mp4"},
                {"width": 1080, "height": 1920, "fps": 30, "videoBitrate": 2646387, "audioCodec": "aac",
                 "masterUrl": "https://example.invalid/1080-ef4.mp4"},
            ],
            "EF5": [
                {"width": 2160, "height": 3840, "fps": 60, "videoBitrate": 6562990,
                 "masterUrl": "https://example.invalid/4k.mp4"},
                {"width": 1080, "height": 1920, "fps": 60, "videoBitrate": 539654,
                 "masterUrl": "https://example.invalid/1080-ef5.mp4"},
            ],
            "EF6": [],
        }}}}
        got = xhs.video_candidates(note)
        self.assertEqual([c["url"].rsplit("/", 1)[-1] for c in got],
                         ["4k.mp4", "1080-ef4.mp4", "1080-ef5.mp4", "720.mp4"])
        self.assertEqual(got[0]["width"], 2160)
        self.assertEqual(got[0]["height"], 3840)
        self.assertFalse(got[0]["has_audio"])
        self.assertTrue(next(c for c in got if c["url"].endswith("1080-ef4.mp4"))["has_audio"])

        with_origin = {"video": {
            "consumer": {"originVideoKey": "origin-key"},
            "media": {"stream": {"EF5": [
                {"width": 2160, "height": 3840, "videoBitrate": 6562990,
                 "masterUrl": "https://example.invalid/4k.mp4"},
            ]}},
        }}
        got2 = xhs.video_candidates(with_origin)
        self.assertEqual(got2[0]["codec"], "origin")
        self.assertTrue(got2[0]["has_audio"])
        self.assertEqual(got2[1]["height"], 3840)

    def test_audio_candidates_rank_and_pick_highest_independent_track(self):
        media_v2 = {"audio_stream": {"AAC": [
            {"master_url": "http://example.invalid/low.m4a", "stream_type": 101,
             "avg_bitrate": 90000, "size": 100000, "audio_duration": 10238},
            {"master_url": "http://example.invalid/high.m4a", "stream_type": 103,
             "avg_bitrate": 194000, "size": 248000, "audio_profile": "LC"},
            {"master_url": "http://example.invalid/mid.m4a", "stream_type": 102,
             "size": 160000, "audio_duration": 10238},
        ]}}
        got = xhs.audio_candidates({"video": {"mediaV2": json.dumps(media_v2)}})
        self.assertEqual([a["url"].rsplit("/", 1)[-1] for a in got],
                         ["high.m4a", "mid.m4a", "low.m4a"])
        self.assertEqual(got[0]["url"], "https://example.invalid/high.m4a")
        self.assertEqual(got[0]["type"], 103)
        self.assertEqual(got[0]["bitrate"], 194000)
        self.assertGreater(got[1]["bitrate"], 100000)
        self.assertEqual(xhs.audio_candidates({"video": {"mediaV2": "not json"}}), [])

    def test_merge_responses_keeps_origin_and_highest_video_audio_without_dupes(self):
        ef4 = {"width": 720, "height": 1280, "fps": 60, "videoBitrate": 600000,
               "audioBitrate": 64000, "audioCodec": "aac", "size": 881028,
               "streamDesc": "WEB_259", "masterUrl": "https://example.invalid/720.mp4"}
        ef5_4k = {"width": 3840, "height": 2160, "fps": 60, "videoBitrate": 2868000,
                  "size": 3657284, "streamDesc": "FMP4_2K4K_web",
                  "masterUrl": "https://example.invalid/4k.mp4"}
        sparse = {"video": {"media": {"stream": {"EF4": [ef4]}}}}
        full = {"video": {"media": {"stream": {"EF4": [dict(ef4)], "EF5": [ef5_4k]}},
                          "mediaV2": "{}"}}
        origin = {"video": {"consumer": {"originVideoKey": "pre_post/key"},
                            "media": {"stream": {}}}}
        got = xhs.merge_video_candidates([sparse, full, origin])
        self.assertEqual([c["codec"] for c in got], ["origin", "EF5", "EF4"])
        self.assertEqual(got[1]["height"], 2160)
        self.assertTrue(got[2]["has_audio"])
        self.assertFalse(got[1]["has_audio"])

        low = {"video": {"mediaV2": json.dumps({"audio_stream": {"AAC": [
            {"master_url": "https://example.invalid/low.m4a", "stream_type": 101,
             "avg_bitrate": 90000, "size": 100000}]}})}}
        high = {"video": {"mediaV2": json.dumps({"audio_stream": {"AAC": [
            {"master_url": "https://example.invalid/high.m4a", "stream_type": 103,
             "avg_bitrate": 194000, "size": 248000}]}})}}
        self.assertEqual([a["url"].rsplit("/", 1)[-1]
                          for a in xhs.merge_audio_candidates([low, high, high])],
                         ["high.m4a", "low.m4a"])

    def test_collect_video_notes_retries_sparse_response_then_tries_origin_entry(self):
        sparse = {"video": {"media": {"stream": {"EF4": [
            {"width": 720, "height": 1280, "videoBitrate": 600000,
             "audioCodec": "aac", "masterUrl": "https://example.invalid/720.mp4"}]}}}}
        full = {"video": {"media": {"stream": {"EF5": [
            {"width": 3840, "height": 2160, "fps": 60, "videoBitrate": 2868000,
             "masterUrl": "https://example.invalid/4k.mp4"}]}}}}
        origin = {"video": {"consumer": {"originVideoKey": "pre_post/key"},
                            "media": {"stream": {}}}}
        with patch.object(xhs, "fetch_note", return_value=full) as fetch, \
             patch.object(xhs, "fetch_public_note", return_value=origin) as public, \
             patch.object(xhs.time, "sleep"), redirect_stdout(io.StringIO()):
            notes = xhs.collect_video_notes(sparse, "a" * 24, "fake", "tok", "app_share")
        self.assertEqual(len(notes), 3)
        fetch.assert_called_once()
        public.assert_called_once()
        self.assertEqual(xhs.merge_video_candidates(notes)[0]["codec"], "origin")

    def test_download_muxed_downloads_both_streams_and_cleans_temporary_files(self):
        with tempfile.TemporaryDirectory(prefix="dsh-offline-test-") as d:
            out_dir = Path(d)
            dest = out_dir / "final.mp4"
            calls = []

            def fake_download(url, target, **kwargs):
                calls.append((url, Path(target).name))
                Path(target).write_bytes(url.encode("utf-8"))
                return True, ""

            def fake_mux(video, audio, output):
                Path(output).write_bytes(Path(video).read_bytes() + b"|" + Path(audio).read_bytes())
                return True

            video = {"url": "https://example.invalid/video.mp4"}
            audios = [{"url": "https://example.invalid/audio.m4a"}]
            with patch.object(xhs.douyin, "download", side_effect=fake_download), \
                 patch.object(xhs, "_mux_video_audio", side_effect=fake_mux):
                ok = xhs._download_muxed(video, audios, dest, out_dir)
            self.assertTrue(ok)
            self.assertEqual(dest.read_bytes(),
                             b"https://example.invalid/video.mp4|https://example.invalid/audio.m4a")
            self.assertEqual([name for _, name in calls], ["video.mp4", "audio_0.m4a"])
            self.assertEqual(list(out_dir.glob(".xhs-mux-*")), [])
            self.assertEqual(list(out_dir.glob("*.part*")), [])

    def test_video_process_uses_mux_for_ef5_instead_of_saving_silent(self):
        note = {
            "noteId": "a" * 24, "type": "video", "title": "test", "desc": "test",
            "user": {"nickname": "tester"},
            "video": {
                "media": {"stream": {
                    "EF4": [{"width": 720, "height": 1280, "fps": 60, "videoBitrate": 600000,
                             "audioCodec": "aac", "masterUrl": "https://example.invalid/720.mp4"}],
                    "EF5": [{"width": 3840, "height": 2160, "fps": 60, "videoBitrate": 2868000,
                             "streamDesc": "FMP4_2K4K_web",
                             "masterUrl": "https://example.invalid/4k.mp4"}],
                }},
                "mediaV2": json.dumps({"audio_stream": {"AAC": [
                    {"master_url": "https://example.invalid/audio.m4a", "stream_type": 103,
                     "avg_bitrate": 194000, "size": 248000, "audio_duration": 10238}]}}),
            },
        }
        with tempfile.TemporaryDirectory(prefix="dsh-offline-test-") as d, \
             patch.object(xhs, "fetch_note", return_value=note), \
             patch.object(xhs, "fetch_public_note", return_value={}), \
             patch.object(xhs, "_download_muxed", return_value=True) as mux, \
             patch.object(xhs.douyin, "download") as direct, \
             redirect_stdout(io.StringIO()) as buf:
            ok = xhs.process("https://www.xiaohongshu.com/explore/" + "a" * 24, Path(d), "")
        self.assertTrue(ok)
        mux.assert_called_once()
        cand, audios, dest, _out_dir = mux.call_args.args
        self.assertEqual(cand["height"], 2160)
        self.assertFalse(cand["has_audio"])
        self.assertEqual(audios[0]["url"], "https://example.invalid/audio.m4a")
        self.assertTrue(dest.name.endswith(".mp4"))
        direct.assert_not_called()
        self.assertIn("纯视频轨", buf.getvalue())

    def test_video_process_prefers_exposed_origin_without_fallback_request(self):
        note = {
            "noteId": "a" * 24, "type": "video", "title": "test", "desc": "test",
            "user": {"nickname": "tester"},
            "video": {
                "consumer": {"originVideoKey": "pre_post/key"},
                "media": {"stream": {"EF5": [
                    {"width": 3840, "height": 2160, "fps": 60, "videoBitrate": 2868000,
                     "masterUrl": "https://example.invalid/4k.mp4"}]}},
            },
        }
        with tempfile.TemporaryDirectory(prefix="dsh-offline-test-") as d, \
             patch.object(xhs, "fetch_note", return_value=note), \
             patch.object(xhs, "fetch_public_note") as public, \
             patch.object(xhs, "_download_muxed") as mux, \
             patch.object(xhs.douyin, "download", return_value=(True, "")) as direct, \
             redirect_stdout(io.StringIO()) as buf:
            ok = xhs.process("https://www.xiaohongshu.com/explore/" + "a" * 24, Path(d), "")
        self.assertTrue(ok)
        public.assert_not_called()
        mux.assert_not_called()
        direct.assert_called_once()
        self.assertEqual(direct.call_args.args[0], "https://sns-video-bd.xhscdn.com/pre_post/key")
        self.assertIn("原始文件源", buf.getvalue())

    def test_video_process_falls_back_to_embedded_audio_when_mux_fails(self):
        note = {
            "noteId": "a" * 24, "type": "video", "title": "test", "desc": "test",
            "user": {"nickname": "tester"},
            "video": {
                "media": {"stream": {
                    "EF4": [{"width": 1920, "height": 1080, "fps": 30, "videoBitrate": 1910000,
                             "audioCodec": "aac", "masterUrl": "https://example.invalid/1080.mp4"}],
                    "EF5": [{"width": 3840, "height": 2160, "fps": 60, "videoBitrate": 2868000,
                             "masterUrl": "https://example.invalid/4k.mp4"}],
                }},
                "mediaV2": json.dumps({"audio_stream": {"AAC": [
                    {"master_url": "https://example.invalid/audio.m4a", "stream_type": 103,
                     "avg_bitrate": 194000, "size": 248000}]}}),
            },
        }
        with tempfile.TemporaryDirectory(prefix="dsh-offline-test-") as d, \
             patch.object(xhs, "fetch_note", return_value=note), \
             patch.object(xhs, "fetch_public_note", return_value={}), \
             patch.object(xhs, "_download_muxed", return_value=False) as mux, \
             patch.object(xhs.douyin, "download", return_value=(True, "")) as direct, \
             redirect_stdout(io.StringIO()):
            ok = xhs.process("https://www.xiaohongshu.com/explore/" + "a" * 24, Path(d), "")
        self.assertTrue(ok)
        mux.assert_called_once()
        direct.assert_called_once()
        self.assertEqual(direct.call_args.args[0], "https://example.invalid/1080.mp4")

    def test_video_process_skips_existing_file_without_replacing_it(self):
        note = {
            "noteId": "a" * 24, "type": "video", "title": "test", "desc": "test",
            "user": {"nickname": "tester"},
            "video": {
                "media": {"stream": {
                    "EF4": [{"width": 1920, "height": 1080, "fps": 30, "videoBitrate": 1910000,
                             "audioCodec": "aac", "masterUrl": "https://example.invalid/1080.mp4"}],
                    "EF5": [{"width": 3840, "height": 2160, "fps": 60, "videoBitrate": 2868000,
                             "masterUrl": "https://example.invalid/4k.mp4"}],
                }},
                "mediaV2": json.dumps({"audio_stream": {"AAC": [
                    {"master_url": "https://example.invalid/audio.m4a", "stream_type": 103,
                     "avg_bitrate": 194000, "size": 248000}]}}),
            },
        }
        with tempfile.TemporaryDirectory(prefix="dsh-offline-test-") as d, \
             patch.object(xhs, "fetch_note", return_value=note), \
             patch.object(xhs, "fetch_public_note", return_value={}), \
             patch.object(xhs, "_download_muxed") as mux, \
             patch.object(xhs.douyin, "download") as direct, \
             redirect_stdout(io.StringIO()) as buf:
            out = Path(d)
            dest = out / (douyin.sanitize("tester_test") + ".mp4")
            dest.write_bytes(b"old-low-quality")
            ok = xhs.process("https://www.xiaohongshu.com/explore/" + "a" * 24, out, "")
            self.assertEqual(dest.read_bytes(), b"old-low-quality")
        self.assertTrue(ok)
        mux.assert_not_called()
        direct.assert_not_called()
        self.assertIn("已存在，跳过", buf.getvalue())
        self.assertIn("不会自动覆盖", buf.getvalue())

    def test_video_process_saves_silent_video_only_when_no_independent_audio(self):
        note = {
            "noteId": "a" * 24, "type": "video", "title": "test", "desc": "test",
            "user": {"nickname": "tester"},
            "video": {"media": {"stream": {"EF5": [
                {"width": 3840, "height": 2160, "fps": 60, "videoBitrate": 2868000,
                 "streamDesc": "FMP4_2K4K_web", "masterUrl": "https://example.invalid/4k.mp4"}]}}},
        }
        called = []

        def fake_download(url, target, **kwargs):
            called.append(url)
            Path(target).write_bytes(b"silent-video")
            return True, "video/mp4"

        with tempfile.TemporaryDirectory(prefix="dsh-offline-test-") as d, \
             patch.object(xhs, "fetch_note", return_value=note), \
             patch.object(xhs, "fetch_public_note", return_value={}), \
             patch.object(xhs, "_download_muxed") as mux, \
             patch.object(xhs.douyin, "download", side_effect=fake_download), \
             redirect_stdout(io.StringIO()) as buf:
            out = Path(d)
            ok = xhs.process("https://www.xiaohongshu.com/explore/" + "a" * 24, out, "")
            entries = list(out.iterdir())
            self.assertEqual([p.name for p in entries], ["tester_test.mp4"])
            self.assertEqual(entries[0].read_bytes(), b"silent-video")
        self.assertTrue(ok)
        mux.assert_not_called()
        self.assertEqual(called, ["https://example.invalid/4k.mp4"])
        text = buf.getvalue()
        self.assertIn("响应中无独立音轨", text)
        self.assertIn("未找到任何独立音轨数据", text)
        self.assertIn("无声", text)

    def test_video_process_falls_back_across_silent_video_candidates(self):
        note = {
            "noteId": "a" * 24, "type": "video", "title": "test", "desc": "test",
            "user": {"nickname": "tester"},
            "video": {"media": {"stream": {"EF5": [
                {"width": 3840, "height": 2160, "fps": 60, "videoBitrate": 2868000,
                 "masterUrl": "https://example.invalid/4k.mp4"},
                {"width": 1920, "height": 1080, "fps": 60, "videoBitrate": 763000,
                 "masterUrl": "https://example.invalid/1080.mp4"}]}}},
        }
        called = []

        def fake_download(url, target, **kwargs):
            called.append(url)
            if url.endswith("/4k.mp4"):
                return False, ""
            Path(target).write_bytes(b"1080-silent")
            return True, "video/mp4"

        with tempfile.TemporaryDirectory(prefix="dsh-offline-test-") as d, \
             patch.object(xhs, "fetch_note", return_value=note), \
             patch.object(xhs, "fetch_public_note", return_value={}), \
             patch.object(xhs, "_download_muxed") as mux, \
             patch.object(xhs.douyin, "download", side_effect=fake_download), \
             redirect_stdout(io.StringIO()) as buf:
            out = Path(d)
            ok = xhs.process("https://www.xiaohongshu.com/explore/" + "a" * 24, out, "")
            self.assertEqual((out / "tester_test.mp4").read_bytes(), b"1080-silent")
        self.assertTrue(ok)
        mux.assert_not_called()
        self.assertEqual(called, ["https://example.invalid/4k.mp4",
                                  "https://example.invalid/1080.mp4"])
        self.assertIn("无声", buf.getvalue())

    def test_video_candidates_also_reads_snake_case_media_v2_stream(self):
        media_v2 = {"stream": {"EF5": [{
            "master_url": "https://example.invalid/v2-4k.mp4", "stream_desc": "v2",
            "width": 3840, "height": 2160, "fps": 60,
            "video_bitrate": 2868000, "size": 3657284,
        }]}}
        got = xhs.video_candidates({"video": {"mediaV2": json.dumps(media_v2)}})
        self.assertEqual(len(got), 1)
        self.assertEqual(got[0]["url"], "https://example.invalid/v2-4k.mp4")
        self.assertFalse(got[0]["has_audio"])

    def test_note_reference_decodes_rednote_login_redirect_path(self):
        from urllib.parse import quote
        nid = "0123456789abcdef01234567"
        target = (f"https://www.rednote.com/discovery/item/{nid}"
                  "?xsec_token=tok123&xsec_source=app_share")
        login = "https://www.rednote.com/login?redirectPath=" + quote(target)
        self.assertEqual(xhs.note_reference(login), (nid, "tok123", "app_share"))

    def test_resolve_short_link_reads_redirect_history_before_rednote_login(self):
        nid = "0123456789abcdef01234567"
        hist = [
            SimpleNamespace(url="https://xhslink.com/o/abc123"),
            SimpleNamespace(url=(f"https://www.xiaohongshu.com/discovery/item/{nid}"
                                 "?xsec_token=tok123&xsec_source=app_share")),
            SimpleNamespace(url=(f"https://www.rednote.com/discovery/item/{nid}"
                                 "?xsec_token=tok123&xsec_source=app_share")),
            SimpleNamespace(url="https://www.rednote.com/login?redirectPath=%2Flogin"),
        ]
        final = "https://www.rednote.com/login?redirectPath=%2Flogin"
        resp = SimpleNamespace(url=final, history=hist)
        with patch.object(xhs, "get", return_value=resp) as get:
            got = xhs.resolve_short_link("https://xhslink.com/o/abc123")
        self.assertEqual(got, (final, nid, "tok123", "app_share"))
        self.assertEqual(get.call_count, 1)


class YoutubeTests(unittest.TestCase):
    def test_format_options_are_quality_first_and_h264_is_only_compat_fallback(self):
        opts = youtube._fmt_opts(None)
        self.assertEqual(opts["format"], "bv*+ba/b")
        self.assertEqual(opts["format_sort"], ["res", "fps", "tbr"])
        self.assertNotIn("avc1", opts["format"])
        self.assertTrue(opts["ignoreerrors"])
        self.assertNotIn("ffmpeg_location", opts)
        compat = youtube._fmt_opts(None, compatibility=True)
        self.assertIn("bv*[vcodec^=avc1]", compat["format"])
        with_ffmpeg = youtube._fmt_opts(Path("ffmpeg/ffmpeg.exe"))
        self.assertEqual(with_ffmpeg["ffmpeg_location"], str(Path("ffmpeg/ffmpeg.exe")))

    def test_cancel_event_stops_before_ytdlp(self):
        with tempfile.TemporaryDirectory(prefix="dsh-offline-test-") as d, \
             patch.object(youtube, "_fmt_opts") as fmt:
            cancel = threading.Event()
            cancel.set()
            with self.assertRaises(InterruptedError):
                youtube.process("https://youtu.be/abcDEF12345", Path(d),
                                cancel_event=cancel)
        fmt.assert_not_called()

    def test_playlist_with_cookie_falls_back_when_no_files_despite_ignoreerrors(self):
        """播放列表 ignoreerrors=True 吞掉错误、err=None 时，也必须按 0 文件触发去 Cookie 重试。"""
        with tempfile.TemporaryDirectory(prefix="dsh-offline-test-") as d:
            out = Path(d) / "out"
            cookie = Path(d) / "fake_cookies.txt"
            cookie.write_text("", encoding="utf-8")
            calls = []

            def fake_download(opts, _url):
                calls.append("cookiefile" in opts)
                if "cookiefile" not in opts:
                    out.mkdir(exist_ok=True)
                    (out / "video.mp4").write_bytes(b"x")
                return None                  # ignoreerrors=True 吞掉失败时 err 就是 None

            with patch.object(youtube, "_run_ytdlp", side_effect=fake_download), \
                 patch.object(youtube, "_find_ffmpeg", return_value=None):
                ok = youtube.process("https://www.youtube.com/playlist?list=PLabcdefghijklmnop",
                                     out, cookie_path=str(cookie),
                                     proxy="http://127.0.0.1:7890", playlist=True,
                                     max_items=2)
            self.assertTrue(ok)
            self.assertEqual(calls, [True, False])

    def test_quality_format_falls_back_to_h264_after_cookie_and_quality_attempts_fail(self):
        with tempfile.TemporaryDirectory(prefix="dsh-offline-test-") as d:
            out = Path(d) / "out"
            cookie = Path(d) / "fake_cookies.txt"
            cookie.write_text("", encoding="utf-8")
            calls = []

            def fake_download(opts, _url):
                calls.append((("cookiefile" in opts), opts["format"]))
                if len(calls) < 3:
                    return Exception("format not available")
                out.mkdir(exist_ok=True)
                (out / "video.mp4").write_bytes(b"x")
                return None

            with patch.object(youtube, "_run_ytdlp", side_effect=fake_download), \
                 patch.object(youtube, "_find_ffmpeg", return_value=None), \
                 redirect_stdout(io.StringIO()):
                ok = youtube.process("https://youtu.be/abcDEF12345", out,
                                     cookie_path=str(cookie),
                                     proxy="http://127.0.0.1:7890")
            self.assertTrue(ok)
            self.assertEqual(calls, [
                (True, youtube.QUALITY_FORMAT),
                (False, youtube.QUALITY_FORMAT),
                (False, youtube.COMPAT_FORMAT),
            ])

    def test_cancel_during_ytdlp_removes_new_partial_files(self):
        with tempfile.TemporaryDirectory(prefix="dsh-offline-test-") as d:
            out = Path(d) / "out"
            out.mkdir()
            cookie = Path(d) / "fake_cookies.txt"
            cookie.write_text("", encoding="utf-8")

            def fake_download(opts, _url):
                (out / "partial.mp4.part").write_bytes(b"partial")
                raise InterruptedError("已取消")

            with patch.object(youtube, "_run_ytdlp", side_effect=fake_download), \
                 patch.object(youtube, "_find_ffmpeg", return_value=None):
                with self.assertRaises(InterruptedError):
                    youtube.process("https://youtu.be/abcDEF12345", out,
                                    cookie_path=str(cookie),
                                    proxy="http://127.0.0.1:7890")
            self.assertEqual(list(out.glob("*.part")), [])


class Var:
    def __init__(self, value):
        self.value = value

    def get(self):
        return self.value

    def set(self, value):
        self.value = value


@unittest.skipIf(gui is None, "tkinter 不可用，跳过 GUI 纯函数测试")
class GuiPureFunctionTests(unittest.TestCase):
    def test_version_compare(self):
        self.assertTrue(gui.version_gt("1.10.0", "1.9.2"))
        self.assertFalse(gui.version_gt("1.9.2", "1.10.0"))
        self.assertFalse(gui.version_gt("1.7.0", "1.7.0"))

    def test_bili_gui_and_bat_use_quality_first_format(self):
        import yt_dlp
        captured = {}

        class FakeYDL:
            def __init__(self, opts):
                captured.update(opts)

            def __enter__(self):
                return self

            def __exit__(self, *exc):
                return False

            def download(self, urls):
                captured["urls"] = urls

        with tempfile.TemporaryDirectory(prefix="dsh-offline-test-") as d, \
             patch.object(gui, "BILI_COOKIE_PATH", Path(d) / "missing-cookies.txt"), \
             patch.object(gui, "_ffmpeg_location", return_value=None), \
             patch.object(yt_dlp, "YoutubeDL", FakeYDL):
            app = SimpleNamespace(out_dir=Path(d), _post=lambda _msg: None,
                                  _bili_hook=lambda _d: None)
            ok = gui.App._run_bili(app, "https://www.bilibili.com/video/BV1aa411c7aa")
        self.assertTrue(ok)
        self.assertEqual(captured["format"], youtube.QUALITY_FORMAT)
        self.assertEqual(captured["format_sort"], youtube.FORMAT_SORT)
        self.assertEqual(captured["urls"], ["https://www.bilibili.com/video/BV1aa411c7aa"])
        bat = (ROOT / "bilibili.bat").read_text(encoding="utf-8")
        self.assertIn('-f "bv*+ba/b" --format-sort "res,fps,tbr"', bat)
        self.assertNotIn("vcodec^=avc1", bat)

    def test_classify_urls_and_mixed_share_text(self):
        cases = [
            ("https://www.douyin.com/video/7123456789012345678", "douyin"),
            ("https://xhslink.com/a/abc123", "xhs"),
            ("BV1aa411c7aa", "bili"),
            ("https://youtu.be/abcDEF12345", "youtube"),
            ("https://x.com/jack", "twitter"),
            ("https://www.instagram.com/p/CAbCDefGhIj/", "instagram"),
            ("https://evil.example/x.com/abc", None),
        ]
        for text, expected in cases:
            with self.subTest(text=text):
                self.assertEqual(gui.classify(text)[0], expected)
        mixed = "先看 https://x.com/jack 再看 https://youtu.be/abcDEF12345"
        self.assertEqual(gui.classify_all(mixed), [
            ("twitter", "https://x.com/jack"),
            ("youtube", "https://youtu.be/abcDEF12345"),
        ])

    def test_x_only_checkboxes_are_mutually_exclusive(self):
        app = SimpleNamespace(
            x_videos_var=Var(True), x_images_var=Var(False),
        )
        gui.App._x_only_videos(app)
        self.assertFalse(app.x_images_var.get())
        app.x_images_var.value = True
        app.x_videos_var.value = True
        gui.App._x_only_images(app)
        self.assertFalse(app.x_videos_var.get())
        self.assertTrue(app.x_images_var.get())

    def test_build_tasks_and_retry_only_unfinished(self):
        text = "\n".join([
            "https://www.instagram.com/p/CAbCDefGhIj/",
            "this is not a link",
            "https://youtu.be/abcDEF12345",
        ])
        tasks = gui.build_tasks(text)
        self.assertEqual([t["platform"] for t in tasks], ["instagram", None, "youtube"])
        self.assertEqual([t["status"] for t in tasks], [gui.TASK_WAIT, gui.TASK_WAIT, gui.TASK_WAIT])
        tasks[0]["status"] = gui.TASK_OK
        tasks[1]["status"] = gui.TASK_FAIL
        tasks[2]["status"] = gui.TASK_CANCEL
        self.assertEqual(gui.tasks_to_retry(tasks),
                         ["this is not a link", "https://youtu.be/abcDEF12345"])

    def test_build_tasks_matches_hint_count_for_multiple_links_per_line(self):
        """一条输入里塞多条链接时，提示栏和任务列表必须拆出同样多条（回归）。"""
        text = "\n".join([
            "https://youtu.be/abcDEF12345 https://www.instagram.com/p/CAbCDefGhIj/",
            "https://youtu.be/abcDEF12345",
            "这行不是链接",
        ])
        found = gui.classify_all(text)
        tasks = gui.build_tasks(text)
        self.assertEqual(len(found), 2)
        self.assertEqual([(t["platform"], t["url"]) for t in tasks if t["platform"]], found)
        self.assertEqual(len(tasks), 3)
        self.assertEqual([t["text"] for t in tasks[:2]],
                         ["https://youtu.be/abcDEF12345",
                          "https://www.instagram.com/p/CAbCDefGhIj"])
        self.assertEqual([t["status"] for t in tasks], [gui.TASK_WAIT] * 3)


class FakeEvent:
    def __init__(self):
        self.flag = False
        self.waits = 0

    def is_set(self):
        return self.flag

    def set(self):
        self.flag = True

    def wait(self, _seconds):
        self.waits += 1
        return self.flag


class BatchFakeApp:
    def __init__(self, runner, cancel):
        self.q = queue.Queue()
        self.history = []
        self.runner = runner
        self.calls = []
        self._cancel_event = cancel

    def _post(self, msg=""):
        self.q.put(("log", msg))

    def _add_history(self, platform, url, ok):
        self.history.append((platform, url, ok))

    def _dispatch(self, platform, url):
        self.calls.append((platform, url))
        return self.runner(platform, url)

    def _run_douyin(self, url):
        return self._dispatch("douyin", url)

    def _run_xhs(self, url):
        return self._dispatch("xhs", url)

    def _run_twitter(self, url):
        return self._dispatch("twitter", url)

    def _run_instagram(self, url):
        return self._dispatch("instagram", url)

    def _run_youtube(self, url):
        return self._dispatch("youtube", url)

    def _run_bili(self, url):
        return self._dispatch("bili", url)


@unittest.skipIf(gui is None, "tkinter 不可用，跳过批量队列测试")
class BatchTaskTests(unittest.TestCase):
    def _run(self, text, runner, cancel=None):
        tasks = gui.build_tasks(text)
        cancel = cancel or FakeEvent()
        app = BatchFakeApp(runner, cancel)
        app._cancel_pending = MethodType(gui.App._cancel_pending, app)
        gui.App._run(app, tasks, cancel)
        events, logs = [], []
        while not app.q.empty():
            kind, msg = app.q.get_nowait()
            if kind == "task":
                events.append(msg)
            elif kind == "log":
                logs.append(msg)
        return tasks, events, logs, app

    def test_progress_events_success_failure_and_unknown(self):
        text = "\n".join([
            "https://x.com/jack/status/1900000000000000001",
            "https://youtu.be/abcDEF12345",
            "https://www.instagram.com/p/CAbCDefGhIj/",
            "this is not a link",
        ])

        def runner(platform, _url):
            if platform == "twitter":
                return True
            if platform == "youtube":
                raise RuntimeError("测试异常")
            return False

        tasks, events, logs, app = self._run(text, runner)
        self.assertEqual(events, [
            (0, gui.TASK_RUN, None), (0, gui.TASK_OK, None),
            (1, gui.TASK_RUN, None), (1, gui.TASK_FAIL, "测试异常"),
            (2, gui.TASK_RUN, None), (2, gui.TASK_FAIL, "下载失败，详见日志"),
            (3, gui.TASK_FAIL, "无法识别链接"),
        ])
        self.assertEqual(app.history, [
            ("twitter", tasks[0]["url"], True),
            ("youtube", tasks[1]["url"], False),
            ("instagram", tasks[2]["url"], False),
        ])
        self.assertEqual(len(app.calls), 3)
        self.assertTrue(any("3/4 条失败" in line for line in logs))
        for idx, status, _error in events:
            tasks[idx]["status"] = status
        self.assertEqual(tasks[3]["status"], gui.TASK_FAIL)

    def test_cancel_after_current_marks_remaining_cancelled(self):
        cancel = FakeEvent()
        text = "\n".join([
            "https://www.douyin.com/video/7123456789012345678",
            "https://www.instagram.com/p/CAbCDefGhIj/",
            "https://youtu.be/abcDEF12345",
        ])

        def runner(platform, _url):
            self.assertEqual(platform, "douyin")
            cancel.set()
            return True

        tasks, events, logs, app = self._run(text, runner, cancel)
        self.assertEqual(events, [
            (0, gui.TASK_RUN, None), (0, gui.TASK_OK, None),
            (1, gui.TASK_CANCEL, "用户取消"), (2, gui.TASK_CANCEL, "用户取消"),
        ])
        self.assertEqual(len(app.calls), 1)
        self.assertEqual(len(app.history), 1)
        self.assertTrue(any("批量任务已取消" in line for line in logs))
        self.assertFalse(any("全部完成" in line for line in logs))

    def test_preset_cancel_does_not_start_any_task(self):
        cancel = FakeEvent()
        cancel.set()
        text = "https://www.instagram.com/p/CAbCDefGhIj/\nhttps://youtu.be/abcDEF12345"
        tasks, events, logs, app = self._run(text, lambda *_: self.fail("不应执行"), cancel)
        self.assertEqual(app.calls, [])
        self.assertEqual(events, [
            (0, gui.TASK_CANCEL, "用户取消"), (1, gui.TASK_CANCEL, "用户取消"),
        ])
        self.assertEqual(app.history, [])


if __name__ == "__main__":
    unittest.main(verbosity=2)
