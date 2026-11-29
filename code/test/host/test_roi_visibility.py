"""Host regression: the analog dial visibility check.

Compiles the real RoiVisibility.h and feeds synthetic crops: a uniform round-free
image has to be reported as flat, a shaded dial as ok, black and white crops as too
dark or too bright. The check only reports; it never changes a reading.
"""
import os
from pathlib import Path
import shlex
import subprocess
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[3]
INCLUDE_DIR = ROOT / "code" / "components" / "image_handling"

DRIVER = r'''
#include <cstdio>
#include <cstdlib>
#include <vector>
#include "RoiVisibility.h"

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

static std::vector<uint8_t> uniform(uint8_t value, int pixels, int channels)
{
    return std::vector<uint8_t>((size_t)pixels * channels, value);
}

int main()
{
    { // a perfectly uniform crop has no contrast
        auto rgb = uniform(128, 86 * 86, 3);
        RoiVisibility v = evaluateRoiVisibility(rgb.data(), 86 * 86, 3);
        check(v.status == ROI_VISIBLE_FLAT, "uniform grey must be flat");
        check(v.stdDev < 0.01f, "uniform grey must have no spread");
    }

    { // a normal dial: alternating light and dark pixels around a mid grey
        auto rgb = uniform(128, 86 * 86, 3);
        for (size_t i = 0; i < 86 * 86; i += 3) {
            rgb[i * 3 + 0] = 40;
            rgb[i * 3 + 1] = 40;
            rgb[i * 3 + 2] = 40;
        }
        RoiVisibility v = evaluateRoiVisibility(rgb.data(), 86 * 86, 3);
        check(v.status == ROI_VISIBLE_OK, "a dial with dark markings must be ok");
        check(v.stdDev > 20.0f, "a dial with markings must have spread");
    }

    { // black crop: lens covered
        auto rgb = uniform(2, 64 * 64, 3);
        RoiVisibility v = evaluateRoiVisibility(rgb.data(), 64 * 64, 3);
        check(v.status == ROI_VISIBLE_TOO_DARK, "an almost black crop must be too dark");
        check(v.darkShare > 0.9f, "dark share must be reported");
    }

    { // white crop: overexposed
        auto rgb = uniform(252, 64 * 64, 3);
        RoiVisibility v = evaluateRoiVisibility(rgb.data(), 64 * 64, 3);
        check(v.status == ROI_VISIBLE_TOO_BRIGHT, "an almost white crop must be too bright");
        check(v.brightShare > 0.9f, "bright share must be reported");
    }

    { // grayscale input is accepted as well
        auto gray = uniform(100, 32 * 32, 1);
        RoiVisibility v = evaluateRoiVisibility(gray.data(), 32 * 32, 1);
        check(v.status == ROI_VISIBLE_FLAT, "uniform grayscale must be flat");
        check(v.mean > 99.0f && v.mean < 101.0f, "mean must follow the input");
    }

    { // a dark but structured crop is not the same as a covered one
        auto rgb = uniform(20, 64 * 64, 3);
        for (size_t i = 0; i < 64 * 64; i += 4) {
            rgb[i * 3 + 0] = 200;
            rgb[i * 3 + 1] = 200;
            rgb[i * 3 + 2] = 200;
        }
        RoiVisibility v = evaluateRoiVisibility(rgb.data(), 64 * 64, 3);
        check(v.status == ROI_VISIBLE_OK, "a structured dark crop must stay ok");
    }

    { // defensive: empty input is reported, not dereferenced
        RoiVisibility v = evaluateRoiVisibility(nullptr, 0, 3);
        check(v.status == ROI_VISIBLE_FLAT, "null input must be flat");
    }

    printf("%d checks, %d failures\n", checks, failures);
    return failures == 0 ? 0 : 1;
}
'''


class RoiVisibilityTest(unittest.TestCase):
    def test_statuses(self):
        compiler = os.environ.get("CXX", "c++")
        flags = shlex.split(os.environ.get("CXXFLAGS", "-std=c++17"))
        with tempfile.TemporaryDirectory() as tmp:
            source = Path(tmp) / "test_roi_visibility.cpp"
            binary = Path(tmp) / "test_roi_visibility"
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
