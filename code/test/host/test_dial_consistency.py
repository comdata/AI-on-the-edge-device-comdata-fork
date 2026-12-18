"""Host regression: the analog dial carry check.

Compiles the real DialConsistency.h and checks the decades rule on synthetic dial
positions, including the wrap at the zero mark. The check only reports; it never
changes a reading.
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
#include <cmath>
#include <cstdio>
#include "DialConsistency.h"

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
    { // coarse 4.5 -> finer near 5.0
        const float dials[] = {4.5f, 5.0f};
        DialConsistency c = evaluateDialConsistency(dials, 2);
        check(c.pairCount == 1, "two dials give one pair");
        check(c.consistent, "4.5/5.0 is consistent");
        check(std::fabs(c.pair[0].expected - 5.0f) < 0.001f, "expected position is 5.0");
        check(std::fabs(c.pair[0].residual) < 0.001f, "residual is zero");
    }

    { // coarse 4.9 -> finer must be near 9, 1.0 is two units off after wrapping
        const float dials[] = {4.9f, 1.0f};
        DialConsistency c = evaluateDialConsistency(dials, 2);
        check(!c.consistent, "4.9/1.0 must be reported");
        check(std::fabs(c.pair[0].residual - 2.0f) < 0.001f, "residual wraps to +2.0");
    }

    { // just below the tolerance
        const float dials[] = {9.9f, 9.9f};
        DialConsistency c = evaluateDialConsistency(dials, 2);
        check(c.consistent, "9.9/9.9 is within the tolerance");
        check(std::fabs(c.pair[0].residual - 0.9f) < 0.001f, "residual is +0.9");
    }

    { // crossing the zero mark is not a mismatch
        const float dials[] = {9.95f, 0.05f};
        DialConsistency c = evaluateDialConsistency(dials, 2);
        check(c.consistent, "crossing the mark must stay consistent");
        check(std::fabs(c.pair[0].residual) < 1.1f, "wrapped residual stays small");
    }

    { // three dials, every adjacent pair is checked
        const float dials[] = {4.5f, 5.0f, 0.3f};
        DialConsistency c = evaluateDialConsistency(dials, 3);
        check(c.pairCount == 2, "three dials give two pairs");
        check(c.consistent, "4.5/5.0/0.3 is consistent");
    }

    { // a wrong dial in the middle is caught and the worst residual reported
        const float dials[] = {4.5f, 5.0f, 7.5f};
        DialConsistency c = evaluateDialConsistency(dials, 3);
        check(!c.consistent, "a wrong middle dial must be reported");
        check(c.worstResidual > 1.1f, "worst residual is reported");
        check(std::fabs(c.worstResidual - 2.5f) < 0.001f, "worst residual is +2.5 after wrapping");
    }

    { // a single dial has nothing to compare
        const float dials[] = {4.5f};
        DialConsistency c = evaluateDialConsistency(dials, 1);
        check(c.pairCount == 0 && c.consistent, "one dial is trivially consistent");
    }

    { // null input is reported, not dereferenced
        DialConsistency c = evaluateDialConsistency(nullptr, 3);
        check(c.pairCount == 0 && c.consistent, "null input is trivially consistent");
    }

    printf("%d checks, %d failures\n", checks, failures);
    return failures == 0 ? 0 : 1;
}
'''


class DialConsistencyTest(unittest.TestCase):
    def test_decades_rule(self):
        compiler = os.environ.get("CXX", "c++")
        flags = shlex.split(os.environ.get("CXXFLAGS", "-std=c++17"))
        with tempfile.TemporaryDirectory() as tmp:
            source = Path(tmp) / "test_dial_consistency.cpp"
            binary = Path(tmp) / "test_dial_consistency"
            source.write_text(DRIVER)
            build = subprocess.run(
                [*shlex.split(compiler), *flags, f"-I{INCLUDE_DIR}", str(source), "-o", str(binary), "-lm"],
                capture_output=True,
                text=True,
            )
            self.assertEqual(build.returncode, 0, f"compile failed:\n{build.stdout}\n{build.stderr}")
            run = subprocess.run([str(binary)], capture_output=True, text=True)
            self.assertEqual(run.returncode, 0, f"checks failed:\n{run.stdout}\n{run.stderr}")


if __name__ == "__main__":
    unittest.main()
