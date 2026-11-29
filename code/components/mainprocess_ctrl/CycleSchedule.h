#ifndef CYCLESCHEDULE_H
#define CYCLESCHEDULE_H

// Monotonic start slots for the automatic processing cycle.
//
// A cycle that overruns its interval skips the start slots it missed instead of
// running back-to-back catch-up cycles. Pure integer arithmetic on purpose, so the
// behaviour is testable on the host (code/test/host/test_cycle_schedule.py).

#include <stdint.h>

struct CycleSchedulePlan {
    int64_t waitUs;   // time to wait before the next start (0 = start now)
    uint32_t skipped; // start slots that elapsed without a run
    bool valid;       // false when no automatic cadence is configured
};

class CycleSchedule {
  public:
    // plan() consumes one slot per call. lastCycleStartUs anchors the cadence on
    // boot, after a reinit and after a manual run (pass 0 after reset()).
    CycleSchedulePlan plan(int64_t nowUs, int64_t intervalUs, int64_t lastCycleStartUs)
    {
        CycleSchedulePlan result = {0, 0, false};
        if (intervalUs <= 0) {
            return result;
        }

        if (nextSlotUs == 0) {
            nextSlotUs = lastCycleStartUs + intervalUs;
        }

        if (nowUs > nextSlotUs) {
            const int64_t elapsedUs = nowUs - nextSlotUs;
            // Ceiling division: a partially elapsed slot counts as missed.
            const int64_t skipped = (elapsedUs + intervalUs - 1) / intervalUs;
            nextSlotUs += skipped * intervalUs;
            result.skipped = skipped > (int64_t)UINT32_MAX ? UINT32_MAX : (uint32_t)skipped;
        }

        result.waitUs = nextSlotUs > nowUs ? nextSlotUs - nowUs : 0;
        nextSlotUs += intervalUs; // this slot is consumed now
        result.valid = true;
        return result;
    }

    void reset()
    {
        nextSlotUs = 0;
    }

    int64_t getNextSlotUs() const
    {
        return nextSlotUs;
    }

  private:
    int64_t nextSlotUs = 0;
};

#endif // CYCLESCHEDULE_H
