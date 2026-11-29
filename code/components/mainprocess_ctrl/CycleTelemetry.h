#ifndef CYCLETELEMETRY_H
#define CYCLETELEMETRY_H

// Monotonic diagnostics for the automatic flow, served as /cycle_timing.
//
// All times are esp_timer microseconds since boot: they mark the cycle and the
// capture request, not the camera DMA buffer and not wall clock. Counters reset on
// reboot; bootId exists so a collector never mixes samples of different boots.
// Values describe software acceptance and cadence, not reading accuracy.

#include <stdint.h>
#include <stdio.h>
#include <string.h>

#include <esp_timer.h>
#include <esp_random.h>
#include <freertos/FreeRTOS.h>
#include <freertos/semphr.h>

#define CYCLE_TELEMETRY_STAGES 3
#define CYCLE_TELEMETRY_STAGE_NAME_LEN 24
#define CYCLE_TELEMETRY_HISTORY 8

// One finished cycle, kept in a ring so a client can see more than the last value
// without polling. Oldest entry is overwritten first.
struct CycleTelemetryHistoryEntry {
    int64_t endUs;
    int64_t durationMs;
    int64_t captureIntervalMs;
    bool accepted;
};

struct CycleTelemetryLastCycle {
    int64_t startUs;
    int64_t endUs;
    int64_t durationMs;
    bool accepted;
    int64_t captureUs;       // capture request of this cycle, 0 = no evidence
    int64_t captureIntervalMs; // to the previous capture, 0 = no evidence
    char stageName[CYCLE_TELEMETRY_STAGES][CYCLE_TELEMETRY_STAGE_NAME_LEN];
    int64_t stageMs[CYCLE_TELEMETRY_STAGES];
    bool stageOk[CYCLE_TELEMETRY_STAGES];
};

struct CycleTelemetrySnapshot {
    char bootId[33];
    uint32_t attempts;
    uint32_t completed;
    uint32_t failed;
    uint32_t overThreshold;    // cycles above CYCLE_TELEMETRY_THRESHOLD_MS
    uint32_t missedSlots;      // automatic start slots that elapsed without a run
    uint32_t visibilityWarnings; // analog crops reported without contrast since boot
    uint32_t dialMismatches;     // analog dial groups reported without the decades carry since boot
    int64_t thresholdMs;
    int64_t nextStartAtUs;     // absolute planned start (esp_timer), 0 = none pending
    CycleTelemetryLastCycle last;
    uint8_t historyCount;                                  // 0..CYCLE_TELEMETRY_HISTORY
    CycleTelemetryHistoryEntry history[CYCLE_TELEMETRY_HISTORY]; // oldest first
};

#define CYCLE_TELEMETRY_THRESHOLD_MS 30000

class CycleTelemetry {
  public:
    static CycleTelemetry &getInstance()
    {
        static CycleTelemetry instance;
        return instance;
    }

    void beginCycle(int64_t startUs)
    {
        lock();
        data.attempts++;
        for (int i = 0; i < CYCLE_TELEMETRY_STAGES; i++) {
            currentStageMs[i] = 0;
            currentStageOk[i] = false;
        }
        unlock();
    }

    void stageDone(int index, const char *name, int64_t startUs, bool ok)
    {
        if (index < 0 || index >= CYCLE_TELEMETRY_STAGES) {
            return;
        }
        lock();
        int64_t durationMs = (esp_timer_get_time() - startUs) / 1000;
        currentStageMs[index] = durationMs;
        currentStageOk[index] = ok;
        if (name != NULL) {
            strncpy(currentStageName[index], name, CYCLE_TELEMETRY_STAGE_NAME_LEN - 1);
            currentStageName[index][CYCLE_TELEMETRY_STAGE_NAME_LEN - 1] = '\0';
        }
        unlock();
    }

    // captureUs: capture request time of this cycle (0 = no capture evidence).
    void finishCycle(int64_t startUs, int64_t endUs, bool accepted, int64_t captureUs)
    {
        lock();
        data.last.startUs = startUs;
        data.last.endUs = endUs;
        data.last.durationMs = (endUs - startUs) / 1000;
        data.last.accepted = accepted;
        data.last.captureIntervalMs = 0;
        if (captureUs > 0) {
            data.last.captureUs = captureUs;
            if (lastCaptureUs > 0 && captureUs > lastCaptureUs) {
                data.last.captureIntervalMs = (captureUs - lastCaptureUs) / 1000;
            }
            lastCaptureUs = captureUs;
        }
        else {
            data.last.captureUs = 0;
        }
        for (int i = 0; i < CYCLE_TELEMETRY_STAGES; i++) {
            data.last.stageMs[i] = currentStageMs[i];
            data.last.stageOk[i] = currentStageOk[i];
            strncpy(data.last.stageName[i], currentStageName[i], CYCLE_TELEMETRY_STAGE_NAME_LEN - 1);
            data.last.stageName[i][CYCLE_TELEMETRY_STAGE_NAME_LEN - 1] = '\0';
        }
        if (accepted) {
            data.completed++;
        }
        else {
            data.failed++;
        }
        if (data.last.durationMs > data.thresholdMs) {
            data.overThreshold++;
        }

        // Ring: append at the end, keep the newest CYCLE_TELEMETRY_HISTORY entries.
        if (data.historyCount < CYCLE_TELEMETRY_HISTORY) {
            data.history[data.historyCount++] = {data.last.endUs, data.last.durationMs, data.last.captureIntervalMs, accepted};
        }
        else {
            for (int i = 1; i < CYCLE_TELEMETRY_HISTORY; i++) {
                data.history[i - 1] = data.history[i];
            }
            data.history[CYCLE_TELEMETRY_HISTORY - 1] = {data.last.endUs, data.last.durationMs,
                                                         data.last.captureIntervalMs, accepted};
        }
        unlock();
    }

    void countVisibilityWarning()
    {
        lock();
        data.visibilityWarnings++;
        unlock();
    }

    // Absolute planned start of the next automatic cycle; 0 when none is pending.
    void setNextStartAtUs(int64_t startAtUs)
    {
        lock();
        data.nextStartAtUs = startAtUs;
        unlock();
    }

    void countDialMismatch()
    {
        lock();
        data.dialMismatches++;
        unlock();
    }

    void countMissedSlots(uint32_t count)
    {
        if (count == 0) {
            return;
        }
        lock();
        data.missedSlots += count;
        unlock();
    }

    CycleTelemetrySnapshot snapshot()
    {
        lock();
        CycleTelemetrySnapshot copy = data;
        unlock();
        return copy;
    }

  private:
    CycleTelemetry()
    {
        memset(&data, 0, sizeof(data));
        data.thresholdMs = CYCLE_TELEMETRY_THRESHOLD_MS;
        data.nextStartAtUs = 0;
        uint8_t id[16];
        esp_fill_random(id, sizeof(id));
        for (int i = 0; i < 16; i++) {
            snprintf(&data.bootId[i * 2], 3, "%02x", id[i]);
        }
        data.bootId[32] = '\0';
        lastCaptureUs = 0;
        mutex = xSemaphoreCreateMutex();
    }

    void lock()
    {
        if (mutex != NULL) {
            xSemaphoreTake(mutex, portMAX_DELAY);
        }
    }

    void unlock()
    {
        if (mutex != NULL) {
            xSemaphoreGive(mutex);
        }
    }

    SemaphoreHandle_t mutex = NULL;
    CycleTelemetrySnapshot data;
    int64_t lastCaptureUs;
    int64_t currentStageMs[CYCLE_TELEMETRY_STAGES];
    bool currentStageOk[CYCLE_TELEMETRY_STAGES];
    char currentStageName[CYCLE_TELEMETRY_STAGES][CYCLE_TELEMETRY_STAGE_NAME_LEN] = {"image_evaluation", "publish_data",
                                                                                   "additional_tasks"};
};

#endif // CYCLETELEMETRY_H
