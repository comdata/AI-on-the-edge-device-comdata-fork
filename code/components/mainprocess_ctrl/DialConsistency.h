#ifndef DIALCONSISTENCY_H
#define DIALCONSISTENCY_H

// Mechanical carry check for analog dial groups.
//
// A meter with decade weighting carries: while the coarse dial stands at a.xy, the
// next finer dial stands near y. The check compares each adjacent pair on the 0..10
// dial scale and reports the residual. It only reports; it never changes a reading.
// Pure arithmetic, covered by code/test/host/test_dial_consistency.py.

#include <math.h>
#include <stddef.h>
#include <stdint.h>

#define DIAL_CONSISTENCY_MAX_PAIRS 6
#define DIAL_CONSISTENCY_TOLERANCE 1.1f // dial units on the 0..10 scale

struct DialConsistencyPair {
    float coarser;
    float finer;
    float expected; // position the finer dial should stand at
    float residual; // finer - expected, wrapped to [-5, +5)
    bool consistent;
};

struct DialConsistency {
    uint8_t pairCount;
    bool consistent;
    float worstResidual; // largest absolute residual of the group
    DialConsistencyPair pair[DIAL_CONSISTENCY_MAX_PAIRS];
};

// Wraps a residual into [-5, +5): a dial that crosses the 0 mark is not a mismatch.
inline float dialWrapResidual(float residual)
{
    while (residual >= 5.0f) {
        residual -= 10.0f;
    }
    while (residual < -5.0f) {
        residual += 10.0f;
    }
    return residual;
}

// dials: most significant first, values 0..10 per dial.
inline DialConsistency evaluateDialConsistency(const float *dials, size_t count, float tolerance = DIAL_CONSISTENCY_TOLERANCE)
{
    DialConsistency result = {0, true, 0.0f, {}};
    if (dials == nullptr || count < 2) {
        return result;
    }

    for (size_t i = 0; i + 1 < count && i < DIAL_CONSISTENCY_MAX_PAIRS; i++) {
        const float coarser = dials[i];
        const float finer = dials[i + 1];

        // Only the fraction of the coarse dial carries into the next one.
        float fraction = coarser - floorf(coarser);
        if (fraction >= 1.0f) { // value on the mark (9.999 -> 10.0)
            fraction = 0.0f;
        }

        DialConsistencyPair &pair = result.pair[result.pairCount++];
        pair.coarser = coarser;
        pair.finer = finer;
        pair.expected = fraction * 10.0f;
        pair.residual = dialWrapResidual(finer - pair.expected);
        pair.consistent = fabsf(pair.residual) <= tolerance;

        if (!pair.consistent) {
            result.consistent = false;
        }
        if (fabsf(pair.residual) > result.worstResidual) {
            result.worstResidual = fabsf(pair.residual);
        }
    }

    return result;
}

#endif // DIALCONSISTENCY_H
