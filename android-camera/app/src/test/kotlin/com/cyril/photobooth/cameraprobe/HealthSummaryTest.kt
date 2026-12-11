package com.cyril.photobooth.cameraprobe

import org.junit.Assert.*
import org.junit.Test

class HealthSummaryTest {
    @Test fun tracksExtremesAndElapsedTimeWithoutKeepingSamples() {
        val stats = HealthSummary()
        stats.record(1000, 80, 31.0, 0, 2_000, true, true)
        stats.record(61_000, 75, 38.5, 3, 1_000, false, false)
        stats.record(91_000, 78, 35.0, 1, 3_000, true)
        assertEquals(3, stats.samples)
        assertEquals(90_000L, stats.durationMs())
        assertEquals(75, stats.minBattery)
        assertEquals(38.5, stats.maxBatteryTemperature!!, 0.001)
        assertEquals(3, stats.maxThermalStatus)
        assertEquals(1_000L, stats.minStorageBytes)
        assertEquals(1, stats.unpluggedSamples)
        assertEquals(2, stats.previewSamples)
        assertEquals(1, stats.previewUnavailableSamples)
    }

    @Test fun restoresAcrossActivityRecreationAndNewBoot() {
        val first = HealthSummary()
        first.record(1_000, 70, 30.0, 0, 3_000, true)
        first.record(11_000, 65, 34.0, 1, 2_000, false)
        val restored = HealthSummary()
        restored.restore(first.snapshot())
        restored.record(21_000, 68, 32.0, 0, 4_000, true)
        assertEquals(20_000L, restored.durationMs())
        assertEquals(65, restored.minBattery)
        assertEquals(3, restored.samples)
        val afterReboot = HealthSummary()
        afterReboot.restore(restored.snapshot(), sameBoot = false)
        afterReboot.record(2_000, 64, 36.0, 2, 1_000, true)
        afterReboot.record(12_000, 63, 35.0, 1, 1_500, true)
        assertEquals(30_000L, afterReboot.durationMs())
        assertEquals(5, afterReboot.samples)
        assertEquals(63, afterReboot.minBattery)
    }

    @Test fun missingOrInvalidValuesDoNotOverwriteKnownExtremes() {
        val stats = HealthSummary()
        stats.record(1000, 50, 30.0, 2, 1_000, true)
        stats.record(2000, -1, Double.NaN, 99, -1, null)
        assertEquals(50, stats.minBattery)
        assertEquals(30.0, stats.maxBatteryTemperature!!, 0.001)
        assertEquals(2, stats.maxThermalStatus)
        assertEquals(1_000L, stats.minStorageBytes)
        assertEquals(0, stats.unpluggedSamples)
    }
}
