[Overview](_OVERVIEW.md) 

## REST API Endpoint: `cycle_timing`

`http://IP-ADDRESS/cycle_timing`

Monotonic diagnostics of the automatic processing loop: how many cycles ran, how long they took, which stage
failed and how far apart the actual camera captures were.

---

### General Information

* **HTTP Method**: `GET`
* **Content-Type**: `application/json`
* **Authentication**: like every endpoint (session cookie or Basic auth while enabled)
* **Restart**: all counters, the boot identity and the last cycle reset on reboot; nothing is persisted

---

### What the timestamps mean

* All times are `esp_timer` microseconds since boot, **not** wall clock. Never compare them across a reboot.
* `boot_id` identifies the firmware process; a collector must reject samples with a different or missing
  `boot_id` instead of mixing them.
* `capture.last_us` is when the recognition capture was **requested**, not the camera DMA buffer time and not
  the exposure. It is sufficient for cadence, not for exposure measurements.
* `accepted` means the image evaluation stage returned success. That is software acceptance, not reading
  accuracy, and `valid_readings` is always `null`.

---

### Response

```json
{
  "boot_id": "9f2c...d41a",
  "threshold_ms": 30000,
  "next_start_in_ms": 21535,
  "valid_readings": null,
  "counters": {
    "attempts": 42,
    "completed": 41,
    "failed": 1,
    "over_threshold": 3,
    "missed_schedule_slots": 2,
    "visibility_warnings": 0,
    "dial_mismatches": 0
  },
  "last": {
    "start_us": 12345678,
    "end_us": 41234567,
    "duration_ms": 28888,
    "accepted": true,
    "stages": [
      { "name": "image_evaluation", "duration_ms": 21000, "result": "ok" },
      { "name": "publish_data",     "duration_ms": 1200,  "result": "ok" },
      { "name": "additional_tasks", "duration_ms": 6688,  "result": "ok" }
    ],
    "capture": { "last_us": 12456789, "interval_ms": 60000 }
  },
  "history": [
    { "end_us": 33869793, "duration_ms": 17044, "capture_interval_ms": 59977, "accepted": true }
  ]
}
```

* `over_threshold` counts cycles longer than `threshold_ms` (30 s), including failed ones.
* `visibility_warnings` counts analog dial crops whose contrast was too low to trust (covered lens, fog, glare).
  It is a report only: the reading is still computed and published, so check the device log for the ROI name and
  the measured mean and spread.
* `dial_mismatches` counts analog dial groups whose adjacent dials do not carry in decades (see
  `DialConsistency.h`). Also a report only, logged once per boot at warning level with the dial positions; the
  counter keeps every occurrence.
* `missed_schedule_slots` counts automatic start slots that elapsed during an overrunning cycle. The scheduler
  keeps a monotonic slot cadence: a 35 s cycle on a 30 s interval skips the slot at second 30 and runs at
  second 60 instead of starting back-to-back catch-up runs. A manual `/cycle_start` re-anchors the cadence.
* `capture.interval_ms` is `0` when there is no evidence (first capture after boot, or no capture at all).
* `next_start_in_ms` is the remaining time to the planned start of the next automatic cycle, computed when the
  request is answered; `-1` means no slot is pending (cycle running, manual mode or autostart off).
* `history` holds the last eight finished cycles, oldest first, so a client does not have to poll for a trend:
  `end_us`, `duration_ms`, `capture_interval_ms` and `accepted` per entry. `history` is empty until the first
  cycle finishes.
* Stage durations are per stage call of the last finished cycle; the order follows the configured flow.

---

> **Tip**: This endpoint is meant for cadence and failure analysis. For the reading itself use
> [/process_data](process_data.md); for history use [/data](data.md). The WebUI shows the same data under
> *System → Cycle Timing* (`sys_cycle_timing.html`). For a quick cadence check from a workstation use
> `AIOE_USER=… AIOE_PASSWORD=… python3 tools/cycle_trial.py --samples 8 --interval 10`.
