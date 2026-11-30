#!/usr/bin/env python3
"""Post-deployment smoke test for the Phish360 stack (standard library only).

Usage
-----
    python deploy/smoke_test.py http://127.0.0.1:8080
    SMOKE_EXPECT_MOCK=1 python deploy/smoke_test.py http://127.0.0.1:8080

The CI has no model bundle, so the second form accepts the mock model. Without
it, a mock model prints a WARNING (it does not fail the run).

What it checks, with one PASS/FAIL line each and a final exit code (0 = all
mandatory checks passed, 1 = at least one failed):
  * GET /api/health/        -> 200
  * GET /                 -> 200 and an HTML page (the SPA)
  * GET /api/docs/          -> 200
  * register a random user, then log in
  * POST /api/scans/ with https://example.com and poll until a final status
    (timeout 90 s), then print the model_version

It never prints the generated password or any token.
"""
from __future__ import annotations

import argparse
import json
import os
import secrets
import string
import sys
import time
import urllib.error
import urllib.request

FINAL_STATUSES = {"detected", "under_review", "blocked", "false_positive", "failed"}
POLL_TIMEOUT_SECONDS = 90
POLL_INTERVAL_SECONDS = 2


def _request(method, url, payload=None, token=None, accept="application/json"):
    """Return (status, headers, body_bytes); never raise on an HTTP error."""
    data = None
    headers = {"Accept": accept}
    if payload is not None:
        data = json.dumps(payload).encode("utf-8")
        headers["Content-Type"] = "application/json"
    if token:
        headers["Authorization"] = f"Bearer {token}"
    request = urllib.request.Request(url, data=data, headers=headers, method=method)
    try:
        with urllib.request.urlopen(request, timeout=30) as response:
            return response.status, dict(response.headers), response.read()
    except urllib.error.HTTPError as error:
        return error.code, dict(error.headers), error.read()


def _json(body):
    try:
        return json.loads(body.decode("utf-8") or "{}")
    except (ValueError, UnicodeDecodeError):
        return {}


class Reporter:
    def __init__(self):
        self.failures = 0

    def ok(self, message):
        print(f"PASS  {message}")

    def fail(self, message):
        self.failures += 1
        print(f"FAIL  {message}")

    def warn(self, message):
        print(f"WARNING  {message}")

    def check(self, condition, message):
        if condition:
            self.ok(message)
        else:
            self.fail(message)
        return condition


def _random_password():
    alphabet = string.ascii_letters + string.digits + "!@#$%"
    return "Aa1!" + "".join(secrets.choice(alphabet) for _ in range(16))


def main():
    parser = argparse.ArgumentParser(description="Phish360 deployment smoke test")
    parser.add_argument("base_url", help="e.g. http://127.0.0.1:8080")
    args = parser.parse_args()
    base = args.base_url.rstrip("/")
    expect_mock = os.environ.get("SMOKE_EXPECT_MOCK", "") == "1"
    report = Reporter()

    try:
        status, _headers, body = _request("GET", f"{base}/api/health/")
        report.check(status == 200, f"GET /api/health/ -> {status} (expected 200)")

        status, headers, body = _request(
            "GET", f"{base}/", accept="text/html,application/xhtml+xml"
        )
        content_type = headers.get("Content-Type", "")
        looks_html = b"<html" in body.lower() or b"<!doctype" in body.lower()
        report.check(
            status == 200 and "text/html" in content_type.lower() and looks_html,
            f"GET / -> {status}, content-type={content_type!r}, HTML page={looks_html}",
        )

        status, _headers, _body = _request(
            "GET", f"{base}/api/docs/", accept="text/html,application/xhtml+xml"
        )
        report.check(status == 200, f"GET /api/docs/ -> {status} (expected 200)")

        email = f"smoke.{secrets.token_hex(6)}@example.com"
        password = _random_password()
        status, _headers, _body = _request(
            "POST",
            f"{base}/api/auth/register/",
            {
                "email": email,
                "password": password,
                "first_name": "Smoke",
                "last_name": "Test",
            },
        )
        report.check(status == 201, f"POST /api/auth/register/ -> {status} (expected 201)")

        status, _headers, body = _request(
            "POST", f"{base}/api/auth/login/", {"email": email, "password": password}
        )
        login = _json(body)
        token = login.get("access", "")
        report.check(
            status == 200 and bool(token),
            f"POST /api/auth/login/ -> {status}, access token received={bool(token)}",
        )
        if not token:
            print("SMOKE FAILED: cannot continue without a token.")
            return 1

        status, _headers, body = _request(
            "POST", f"{base}/api/scans/", {"url": "https://example.com"}, token=token
        )
        scan = _json(body)
        scan_id = scan.get("id", "")
        report.check(
            status == 202 and bool(scan_id),
            f"POST /api/scans/ -> {status}, public id received={bool(scan_id)}",
        )
        if not scan_id:
            print("SMOKE FAILED: cannot poll without a scan id.")
            return 1

        deadline = time.monotonic() + POLL_TIMEOUT_SECONDS
        detail = {}
        final_status = ""
        while time.monotonic() < deadline:
            status, _headers, body = _request(
                "GET", f"{base}/api/scans/{scan_id}/", token=token
            )
            detail = _json(body)
            final_status = detail.get("status", "")
            if status == 200 and final_status in FINAL_STATUSES:
                break
            time.sleep(POLL_INTERVAL_SECONDS)

        report.check(
            final_status in FINAL_STATUSES,
            f"scan reached a final status: {final_status or 'timeout after 90 s'}",
        )
        if final_status in FINAL_STATUSES:
            model_version = detail.get("model_version", "")
            verdict = detail.get("verdict", "")
            print(f"INFO  scan status={final_status} verdict={verdict or '-'}")
            is_mock = (not model_version) or "mock" in model_version.lower()
            if is_mock:
                if expect_mock:
                    report.ok("model is the mock (accepted by SMOKE_EXPECT_MOCK=1)")
                else:
                    report.warn(
                        "model is the mock/empty (no bundle loaded); "
                        "rerun with SMOKE_EXPECT_MOCK=1 to accept it"
                    )
            else:
                report.ok(f"model_version={model_version}")

    except (urllib.error.URLError, OSError) as error:
        report.fail(f"cannot reach {base}: {error}")

    if report.failures:
        print(f"SMOKE FAILED: {report.failures} check(s) failed.")
        return 1
    print("SMOKE PASSED.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
