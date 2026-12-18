"""Host regression: monotonic start slots of the automatic cycle.

Compiles the real CycleSchedule.h with a native C++17 compiler and checks the slot
arithmetic. This does not replace on-device timing; it pins the decisions the flow
task makes from the values.
"""
import os
from pathlib import Path
import shlex
import subprocess
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[3]
INCLUDE_DIR = ROOT / "code" / "components" / "mainprocess_ctrl"

DRIVER = r'''
#include <cstdint>
#include <cstdio>
#include "CycleSchedule.h"

static int failures = 0;
static int checks = 0;

static void check(bool ok, const char *message)
{
    ++checks;
    if (!ok) {
        ++failures;
        printf("FAIL: %s\n", message);
    }
}

int main()
{
    const int64_t interval = 30000000; // 30 s

    { // first call anchors on the cycle that just finished
        CycleSchedule schedule;
        CycleSchedulePlan plan = schedule.plan(1000000, interval, 1000000);
        check(plan.valid, "plan must be valid with an interval");
        check(plan.skipped == 0, "first call must not skip a slot");
        check(plan.waitUs == interval, "first call must wait one interval");
    }

    { // cycle shorter than the interval: wait the remainder
        CycleSchedule schedule;
        CycleSchedulePlan plan = schedule.plan(20000000, interval, 0);
        check(plan.skipped == 0, "short cycle must not skip a slot");
        check(plan.waitUs == 10000000, "short cycle must wait the remainder");
    }

    { // exactly on the slot: run immediately
        CycleSchedule schedule;
        CycleSchedulePlan plan = schedule.plan(30000000, interval, 0);
        check(plan.skipped == 0, "exact slot must not count as missed");
        check(plan.waitUs == 0, "exact slot must start without delay");
    }

    { // 35 s cycle: the slot at 30 s is skipped, next start at 60 s
        CycleSchedule schedule;
        CycleSchedulePlan plan = schedule.plan(35000000, interval, 0);
        check(plan.skipped == 1, "35 s cycle must skip one slot");
        check(plan.waitUs == 25000000, "35 s cycle must wait until the 60 s slot");
    }

    { // 65 s cycle: two slots skipped, next start at 90 s
        CycleSchedule schedule;
        CycleSchedulePlan plan = schedule.plan(65000000, interval, 0);
        check(plan.skipped == 2, "65 s cycle must skip two slots");
        check(plan.waitUs == 25000000, "65 s cycle must wait until the 90 s slot");
    }

    { // a day without a cycle must not loop or overflow, it runs immediately
        CycleSchedule schedule;
        CycleSchedulePlan plan = schedule.plan(86400000000LL, interval, 0);
        check(plan.valid, "long gap must stay valid");
        check(plan.skipped == 2879, "long gap must count every elapsed slot");
        check(plan.waitUs == 0, "long gap must start immediately");
    }

    { // no automatic cadence configured
        CycleSchedule schedule;
        CycleSchedulePlan plan = schedule.plan(1000000, 0, 0);
        check(!plan.valid, "zero interval must be reported as invalid");
        check(plan.waitUs == 0 && plan.skipped == 0, "invalid plan must not wait or skip");
    }

    { // reset re-anchors on the next cycle start (manual run, config reload)
        CycleSchedule schedule;
        schedule.plan(0, interval, 0);
        schedule.reset();
        CycleSchedulePlan plan = schedule.plan(500000000, interval, 500000000);
        check(plan.skipped == 0, "reset must re-anchor without skipping");
        check(plan.waitUs == interval, "reset must wait one interval again");
    }

    { // consecutive calls keep their cadence
        CycleSchedule schedule;
        CycleSchedulePlan first = schedule.plan(0, interval, 0);
        CycleSchedulePlan second = schedule.plan(30000000, interval, 0);
        check(first.waitUs == interval, "first cadence step must be one interval");
        check(second.waitUs == interval, "second cadence step must stay on the slot grid");
        check(second.skipped == 0, "on-time cycle must not skip");
    }

    printf("%d checks, %d failures\n", checks, failures);
    return failures == 0 ? 0 : 1;
}
'''


class CycleScheduleTest(unittest.TestCase):
    def test_slot_arithmetic(self):
        compiler = os.environ.get("CXX", "c++")
        flags = shlex.split(os.environ.get("CXXFLAGS", "-std=c++17"))
        with tempfile.TemporaryDirectory() as tmp:
            source = Path(tmp) / "test_cycle_schedule.cpp"
            binary = Path(tmp) / "test_cycle_schedule"
            source.write_text(DRIVER)
            build = subprocess.run(
                [*shlex.split(compiler), *flags, f"-I{INCLUDE_DIR}", str(source), "-o", str(binary)],
                capture_output=True,
                text=True,
            )
            self.assertEqual(build.returncode, 0, f"compile failed:\n{build.stdout}\n{build.stderr}")
            run = subprocess.run([str(binary)], capture_output=True, text=True)
            self.assertEqual(run.returncode, 0, f"checks failed:\n{run.stdout}\n{run.stderr}")


if __name__ == "__main__":
    unittest.main()
