#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Cookie 健康检查的离线测试：仅使用临时文件中的假值，不读取真实 Cookie。"""
from __future__ import annotations

import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

import cookie_health as ch


def netscape(name: str, expiry: int = 0, *, httponly: bool = False, value: str = "fake-value") -> str:
    prefix = "#HttpOnly_" if httponly else ""
    return f"{prefix}.x.com\tTRUE\t/\tTRUE\t{expiry}\t{name}\t{value}"


class CookieHealthTests(unittest.TestCase):
    def test_missing_required_and_optional_cookies(self):
        with tempfile.TemporaryDirectory(prefix="dsh-offline-test-") as d:
            missing = Path(d) / "missing.txt"
            self.assertEqual(ch.check_cookie(missing, "douyin").level, "bad")
            self.assertEqual(ch.check_cookie(missing, "twitter").level, "optional")
            self.assertEqual(ch.check_cookie(missing, "xhs").level, "optional")

    def test_empty_or_garbage_is_bad(self):
        with tempfile.TemporaryDirectory(prefix="dsh-offline-test-") as d:
            p = Path(d) / "fake.txt"
            p.write_text("# Netscape HTTP Cookie File\n\n", encoding="utf-8")
            self.assertEqual(ch.check_cookie(p, "twitter").level, "bad")
            p.write_text("not a cookie file", encoding="utf-8")
            self.assertEqual(ch.check_cookie(p, "twitter").level, "bad")

    def test_valid_httponly_rows_ok_and_value_never_in_detail(self):
        with tempfile.TemporaryDirectory(prefix="dsh-offline-test-") as d:
            p = Path(d) / "fake.txt"
            secret_fake = "fake-secret-must-not-be-reported"
            p.write_text("\n".join([
                "# Netscape HTTP Cookie File",
                netscape("auth_token", expiry=0, httponly=True, value=secret_fake),
                netscape("ct0", expiry=4102444800, value="fake-csrf"),
            ]), encoding="utf-8")
            report = ch.check_cookie(p, "twitter", now=2_000_000_000)
            self.assertEqual(report.level, "ok")
            self.assertNotIn(secret_fake, report.detail)
            self.assertNotIn("fake-csrf", report.detail)

    def test_expired_and_expiring(self):
        with tempfile.TemporaryDirectory(prefix="dsh-offline-test-") as d:
            p = Path(d) / "fake.txt"
            p.write_text("\n".join([
                netscape("auth_token", expiry=1000), netscape("ct0", expiry=1000),
            ]), encoding="utf-8")
            self.assertEqual(ch.check_cookie(p, "twitter", now=2000).level, "bad")
            p.write_text("\n".join([
                netscape("auth_token", expiry=2000 + 3600),
                netscape("ct0", expiry=2000 + 7200),
            ]), encoding="utf-8")
            report = ch.check_cookie(p, "twitter", now=2000)
            self.assertEqual(report.level, "warn")
            self.assertIn("即将过期", report.detail)

    def test_missing_expected_login_name_warns(self):
        with tempfile.TemporaryDirectory(prefix="dsh-offline-test-") as d:
            p = Path(d) / "fake.txt"
            p.write_text(netscape("auth_token", expiry=4102444800), encoding="utf-8")
            report = ch.check_cookie(p, "twitter", now=2_000_000_000)
            self.assertEqual(report.level, "warn")
            self.assertIn("ct0", report.detail)
            p.write_text(netscape("unrelated_cookie", expiry=4102444800), encoding="utf-8")
            self.assertEqual(ch.check_cookie(p, "twitter", now=2_000_000_000).level, "warn")


if __name__ == "__main__":
    unittest.main(verbosity=2)
