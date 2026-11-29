#!/usr/bin/env python3
"""Collect /cycle_timing samples from a running device and summarise the cadence.

    AIOE_USER=aiote AIOE_PASSWORD=... python3 tools/cycle_trial.py --samples 6 --interval 10

Reads only; it does not trigger a cycle or change settings. Samples of different
boot ids are rejected instead of mixed. Durations are measured by the device
(esp_timer), so they do not include the network latency of the request.
"""
import argparse
import http.cookiejar
import json
import os
import sys
import time
import urllib.error
import urllib.parse
import urllib.request


def login(origin, user, password):
    opener = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar()))
    body = urllib.parse.urlencode({"username": user, "password": password, "next": "/"}).encode()
    opener.open(f"{origin}/login", body, timeout=10).read()
    return opener


def fetch(opener, origin):
    with opener.open(f"{origin}/cycle_timing", timeout=20) as response:
        return json.loads(response.read().decode())


def percentile(values, fraction):
    if not values:
        return 0
    ordered = sorted(values)
    index = min(len(ordered) - 1, max(0, int(round(fraction * (len(ordered) - 1)))))
    return ordered[index]


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--origin", default="http://10.0.1.20")
    parser.add_argument("--samples", type=int, default=6)
    parser.add_argument("--interval", type=float, default=10.0, help="seconds between samples")
    parser.add_argument("--user", default=os.environ.get("AIOE_USER"))
    parser.add_argument("--password", default=os.environ.get("AIOE_PASSWORD"))
    args = parser.parse_args()

    if not args.user or not args.password:
        parser.error("credentials required: --user/--password or AIOE_USER/AIOE_PASSWORD")
    if args.samples < 1 or args.interval < 1:
        parser.error("need at least one sample and an interval of at least one second")

    opener = login(args.origin, args.user, args.password)
    samples = []
    failures = 0
    for index in range(args.samples):
        try:
            samples.append(fetch(opener, args.origin))
        except (urllib.error.URLError, json.JSONDecodeError, OSError) as error:
            failures += 1
            print(f"sample {index + 1}: request failed: {error}", file=sys.stderr)
        if index + 1 < args.samples:
            time.sleep(args.interval)

    if len(samples) < 2:
        print("need at least two usable samples", file=sys.stderr)
        return 2

    boot_ids = {sample.get("boot_id") for sample in samples}
    if len(boot_ids) != 1 or None in boot_ids:
        print(f"samples span several boots or lack a boot id: {sorted(map(str, boot_ids))}", file=sys.stderr)
        return 3

    first, last = samples[0]["counters"], samples[-1]["counters"]
    attempts = last["attempts"] - first["attempts"]
    failures = last["failed"] - first["failed"]
    missed = last["missed_schedule_slots"] - first["missed_schedule_slots"]
    durations = [sample["last"]["duration_ms"] for sample in samples if sample["last"]["duration_ms"] > 0]
    intervals = [
        sample["last"]["capture"]["interval_ms"]
        for sample in samples
        if sample["last"]["capture"]["interval_ms"] > 0
    ]

    print(f"boot      {samples[0]['boot_id']}")
    print(f"samples   {len(samples)} over {args.samples * args.interval:.0f} s, {failures} failed requests")
    print(f"cycles    {attempts} attempts, {failures} failed, {missed} missed start slots")
    if durations:
        print(
            f"duration  min {min(durations)} ms, median {percentile(durations, 0.5)} ms, "
            f"max {max(durations)} ms"
        )
    else:
        print("duration  no finished cycle in the samples")
    if intervals:
        print(f"capture   median {percentile(intervals, 0.5)} ms, min {min(intervals)} ms, max {max(intervals)} ms")
    else:
        print("capture   no capture interval in the samples")

    if attempts == 0:
        print("window    no cycle inside the samples; raise --samples/--interval for cadence evidence")
    if failures or missed or last["failed"] > first["failed"]:
        print("cadence   not clean: check the device log and /cycle_timing")
        return 1
    print("cadence   clean")
    return 0


if __name__ == "__main__":
    sys.exit(main())
