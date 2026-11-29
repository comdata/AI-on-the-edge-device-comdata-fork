#!/usr/bin/env python3
"""Compare the raw reading with the value that is actually published.

    AIOE_USER=aiote AIOE_PASSWORD=... python3 tools/fallback_check.py
    ... python3 tools/fallback_check.py --clear

A rate guard (E92) keeps the fallback value and discards the fresh reading. That is
correct when a frame is misread, but it also freezes the meter when the stored
fallback is the wrong one. This tool shows the difference per sequence and only
clears the fallback with an explicit --clear. Clearing changes the published value
and therefore Home Assistant: it is a decision, not a cleanup task.
"""
import argparse
import http.cookiejar
import json
import os
import sys
import urllib.error
import urllib.parse
import urllib.request


def login(origin, user, password):
    opener = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar()))
    body = urllib.parse.urlencode({"username": user, "password": password, "next": "/"}).encode()
    with opener.open(f"{origin}/login", body, timeout=15) as response:
        response.read()
    return opener


def get(opener, url):
    with opener.open(url, timeout=20) as response:
        return json.loads(response.read().decode())


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--origin", default="http://10.0.1.20")
    parser.add_argument("--user", default=os.environ.get("AIOE_USER"))
    parser.add_argument("--password", default=os.environ.get("AIOE_PASSWORD"))
    parser.add_argument("--clear", action="store_true", help="clear the fallback of every mismatching sequence")
    args = parser.parse_args()

    if not args.user or not args.password:
        parser.error("credentials required: --user/--password or AIOE_USER/AIOE_PASSWORD")

    try:
        opener = login(args.origin, args.user, args.password)
        data = get(opener, f"{args.origin}/process_data")
    except (urllib.error.URLError, OSError, json.JSONDecodeError) as error:
        print(f"request failed: {error}", file=sys.stderr)
        return 3

    sequences = list(data.get("raw_value", {}).keys())
    if not sequences:
        print("no number sequence reported", file=sys.stderr)
        return 3

    mismatched = []
    for sequence in sequences:
        raw = data.get("raw_value", {}).get(sequence, "")
        actual = data.get("actual_value", {}).get(sequence, "")
        fallback = data.get("fallback_value", {}).get(sequence, "")
        status = data.get("value_status", {}).get(sequence, "")

        print(f"sequence {sequence}")
        print(f"  raw          {raw}")
        print(f"  published    {actual}")
        print(f"  fallback     {fallback}")
        print(f"  status       {status}")
        print(f"  processed    {data.get('timestamp_processed', {}).get(sequence, '?')}")

        try:
            deviation = float(raw) - float(actual)
        except (TypeError, ValueError):
            deviation = None

        if status.startswith("E92") and deviation is not None and abs(deviation) > 0.001:
            mismatched.append(sequence)
            print(f"  deviation    {deviation:+.5f} (raw differs from the published value)")
            print("  reading      the rate guard keeps the fallback; the fresh reading is discarded")
        elif status.startswith("000"):
            print("  reading      consistent")
        else:
            print("  reading      not consistent, but not the rate guard")

    if not mismatched:
        return 0

    if not args.clear:
        print(
            "\nFallback mismatch found. To accept the fresh reading:\n"
            f"  python3 tools/fallback_check.py --clear\n"
            "That changes the value published to Home Assistant.",
        )
        return 2

    for sequence in mismatched:
        url = f"{args.origin}/set_fallbackvalue?sequence={urllib.parse.quote(sequence)}&value=-1"
        try:
            reply = urllib.request.urlopen(opener.open(url, timeout=20)).read().decode()
        except (urllib.error.URLError, OSError) as error:
            print(f"clearing {sequence} failed: {error}", file=sys.stderr)
            return 3
        print(f"cleared fallback of {sequence}: {reply.strip()}")

    print("The next cycle publishes the fresh reading; /process_data shows it.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
