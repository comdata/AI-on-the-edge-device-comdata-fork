#ifndef ROIVISIBILITY_H
#define ROIVISIBILITY_H

// Cheap plausibility check for an analog dial crop: is there anything to see?
//
// A covered lens, a fogged window or a lamp reflection makes a dial crop almost
// uniform, and the CNN then reports a meaningless position. This check only reports
// such a crop; it never changes a reading. Pure integer/floating arithmetic without
// ESP dependencies, so it is covered by code/test/host/test_roi_visibility.py.

#include <math.h>
#include <stddef.h>
#include <stdint.h>

enum RoiVisibilityStatus {
    ROI_VISIBLE_OK = 0,
    ROI_VISIBLE_FLAT,       // almost no contrast: covered, fogged or overexposed
    ROI_VISIBLE_TOO_DARK,   // nearly every pixel black
    ROI_VISIBLE_TOO_BRIGHT, // nearly every pixel white
};

struct RoiVisibility {
    float mean;       // luma 0..255
    float stdDev;     // luma spread, the contrast measure
    float darkShare;  // share of pixels below 16
    float brightShare; // share of pixels above 240
    uint8_t status;
};

// Count and limits are explicit so the caller (and the test) sees the assumptions.
#define ROI_VISIBILITY_FLAT_STDDEV 6.0f
#define ROI_VISIBILITY_DARK_SHARE 0.85f
#define ROI_VISIBILITY_BRIGHT_SHARE 0.85f

inline const char *roiVisibilityName(uint8_t status)
{
    switch (status) {
        case ROI_VISIBLE_FLAT:
            return "flat (no contrast)";
        case ROI_VISIBLE_TOO_DARK:
            return "too dark";
        case ROI_VISIBLE_TOO_BRIGHT:
            return "too bright";
        default:
            return "ok";
    }
}

// rgb: non-null, channels bytes per pixel (1 = grayscale, 3 = RGB, 4 = RGBA).
inline RoiVisibility evaluateRoiVisibility(const uint8_t *rgb, size_t pixelCount, int channels,
                                           float flatStdDev = ROI_VISIBILITY_FLAT_STDDEV,
                                           float darkShareLimit = ROI_VISIBILITY_DARK_SHARE,
                                           float brightShareLimit = ROI_VISIBILITY_BRIGHT_SHARE)
{
    RoiVisibility result = {0.0f, 0.0f, 0.0f, 0.0f, ROI_VISIBLE_OK};
    if (rgb == nullptr || pixelCount == 0 || channels < 1) {
        result.status = ROI_VISIBLE_FLAT;
        return result;
    }

    uint64_t sum = 0;
    uint64_t sumSquares = 0;
    size_t dark = 0;
    size_t bright = 0;

    for (size_t i = 0; i < pixelCount; i++) {
        const uint8_t *pixel = rgb + i * (size_t)channels;
        uint32_t luma = pixel[0];
        if (channels >= 3) {
            // Integer luma (ITU-R BT.601), no floating point in the loop
            luma = ((uint32_t)pixel[0] * 77u + (uint32_t)pixel[1] * 150u + (uint32_t)pixel[2] * 29u) >> 8;
        }
        sum += luma;
        sumSquares += luma * luma;
        if (luma < 16) {
            dark++;
        }
        else if (luma > 240) {
            bright++;
        }
    }

    const float count = (float)pixelCount;
    result.mean = (float)sum / count;
    const float variance = ((float)sumSquares / count) - (result.mean * result.mean);
    result.stdDev = variance > 0.0f ? sqrtf(variance) : 0.0f;
    result.darkShare = (float)dark / count;
    result.brightShare = (float)bright / count;

    if (result.darkShare >= darkShareLimit && result.stdDev < flatStdDev) {
        result.status = ROI_VISIBLE_TOO_DARK;
    }
    else if (result.brightShare >= brightShareLimit && result.stdDev < flatStdDev) {
        result.status = ROI_VISIBLE_TOO_BRIGHT;
    }
    else if (result.stdDev < flatStdDev) {
        result.status = ROI_VISIBLE_FLAT;
    }

    return result;
}

#endif // ROIVISIBILITY_H
