#!/usr/bin/env python3
"""Check a deployed device: versions, update state, cycle cadence and the diagnostics page.

    AIOE_USER=aiote AIOE_PASSWORD=... python3 tools/device_check.py

Read-only. Each check prints PASS or FAIL; the exit code is 1 when a check fails.
Firmware and HTML version must match, no update may be staged and the diagnostics
page has to be served. A failed or missed cycle is reported but does not fail the
run on its own, because a single bad frame is normal.
"""
import argparse
import http.cookiejar
import json
import os
import sys
import urllib.error
import urllib.parse
import urllib.request

results = []


def check(name, ok, detail=""):
    results.append(ok)
    print(f"{'PASS' if ok else 'FAIL'}  {name}{': ' + detail if detail else ''}")


def login(origin, user, password):
    opener = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar()))
    body = urllib.parse.urlencode({"username": user, "password": password, "next": "/"}).encode()
    with opener.open(f"{origin}/login", body, timeout=15) as response:
        response.read()
    return opener


def get(opener, url, expect_json=True):
    with opener.open(url, timeout=20) as response:
        payload = response.read().decode("utf-8", "replace")
    return json.loads(payload) if expect_json else payload


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--origin", default="http://10.0.1.20")
    parser.add_argument("--user", default=os.environ.get("AIOE_USER"))
    parser.add_argument("--password", default=os.environ.get("AIOE_PASSWORD"))
    parser.add_argument("--expect-version", default=None, help="fail when the device runs another build")
    parser.add_argument("--min-cycles", type=int, default=1)
    args = parser.parse_args()

    if not args.user or not args.password:
        parser.error("credentials required: --user/--password or AIOE_USER/AIOE_PASSWORD")

    try:
        opener = login(args.origin, args.user, args.password)
        check("login", True)
    except (urllib.error.URLError, OSError) as error:
        check("login", False, str(error))
        return 1

    try:
        info = get(opener, f"{args.origin}/info")
    except (urllib.error.URLError, OSError, json.JSONDecodeError) as error:
        check("/info", False, str(error))
        return 1

    firmware = info.get("firmware_version", "")
    html = info.get("html_version", "")
    check("firmware version", bool(firmware), firmware)
    check("firmware and webui match", firmware == html, f"firmware {firmware} / html {html}")
    if args.expect_version:
        check("expected version", firmware == args.expect_version, f"expected {args.expect_version}")

    try:
        health = get(opener, f"{args.origin}/ota_health")
        check("update state", True, f"{health.get('image_state')} after {health.get('reset_reason')}")
        check("no staged package", not health.get("staged_package"), str(health.get("staged_html_version", "")))
        check("heap available", health.get("free_heap", 0) > 100000, f"{health.get('free_heap')} byte")
        check(
            "update health gate",
            health.get("update_healthy") is True,
            f"{health.get('cycles_completed')} cycles, reset {health.get('reset_reason')}",
        )
    except (urllib.error.URLError, OSError, json.JSONDecodeError) as error:
        check("/ota_health", False, str(error))

    try:
        timing = get(opener, f"{args.origin}/cycle_timing")
        counters = timing["counters"]
        check("boot id present", len(timing.get("boot_id", "")) == 32)
        check("cycles since boot", counters["attempts"] >= args.min_cycles, str(counters["attempts"]))
        if counters["failed"]:
            print(f"NOTE  {counters['failed']} failed cycles since boot")
        if counters["missed_schedule_slots"]:
            print(f"NOTE  {counters['missed_schedule_slots']} missed start slots since boot")
    except (urllib.error.URLError, OSError, json.JSONDecodeError, KeyError) as error:
        check("/cycle_timing", False, str(error))

    try:
        page = get(opener, f"{args.origin}/sys_cycle_timing.html", expect_json=False)
        check("diagnostics page", "cycle_timing" in page and "firework.js" in page)
        menu = get(opener, f"{args.origin}/index.html", expect_json=False)
        check("menu entry", "sys_cycle_timing.html" in menu)
        recovery = get(opener, f"{args.origin}/recovery", expect_json=False)
        check("recovery page", "Device recovery" in recovery and "mounted" in recovery)
    except (urllib.error.URLError, OSError) as error:
        check("webui pages", False, str(error))

    failed = results.count(False)
    print(f"\n{len(results) - failed} passed, {failed} failed")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
