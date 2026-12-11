package com.cyril.photobooth.cameraprobe

/** Constant-space summary; monotonic spans are preserved across restarts. */
internal class HealthSummary {
    data class Snapshot(val samples: Int, val startedAtMs: Long?, val lastAtMs: Long?,
        val previousDurationMs: Long, val minBattery: Int?, val maxBatteryTemperature: Double?,
        val maxThermalStatus: Int?, val minStorageBytes: Long?, val unpluggedSamples: Int,
        val previewSamples: Int, val previewUnavailableSamples: Int)

    private var previousDurationMs = 0L
    var samples = 0
        private set
    var startedAtMs: Long? = null
        private set
    var lastAtMs: Long? = null
        private set
    var minBattery: Int? = null
        private set
    var maxBatteryTemperature: Double? = null
        private set
    var maxThermalStatus: Int? = null
        private set
    var minStorageBytes: Long? = null
        private set
    var unpluggedSamples = 0
        private set
    var previewSamples = 0
        private set
    var previewUnavailableSamples = 0
        private set

    fun record(atMs: Long, battery: Int?, temperature: Double?, thermal: Int?, storage: Long?, plugged: Boolean?, previewReady: Boolean? = null) {
        if (startedAtMs == null) startedAtMs = atMs
        if (lastAtMs != null && atMs < lastAtMs!!) {
            previousDurationMs = durationMs()
            startedAtMs = atMs
        }
        lastAtMs = atMs
        samples++
        if (battery != null && battery in 0..100) minBattery = minOf(minBattery ?: battery, battery)
        if (temperature != null && temperature.isFinite()) maxBatteryTemperature = maxOf(maxBatteryTemperature ?: temperature, temperature)
        if (thermal != null && thermal in 0..6) maxThermalStatus = maxOf(maxThermalStatus ?: thermal, thermal)
        if (storage != null && storage >= 0) minStorageBytes = minOf(minStorageBytes ?: storage, storage)
        if (plugged == false) unpluggedSamples++
        if (previewReady != null) {
            previewSamples++
            if (!previewReady) previewUnavailableSamples++
        }
    }

    fun durationMs(): Long = previousDurationMs + ((lastAtMs ?: 0L) - (startedAtMs ?: 0L)).coerceAtLeast(0L)

    fun snapshot() = Snapshot(samples, startedAtMs, lastAtMs, previousDurationMs, minBattery,
        maxBatteryTemperature, maxThermalStatus, minStorageBytes, unpluggedSamples,
        previewSamples, previewUnavailableSamples)

    fun restore(state: Snapshot, sameBoot: Boolean = true) {
        samples = state.samples.coerceAtLeast(0)
        startedAtMs = state.startedAtMs
        lastAtMs = state.lastAtMs
        previousDurationMs = state.previousDurationMs.coerceAtLeast(0)
        minBattery = state.minBattery
        maxBatteryTemperature = state.maxBatteryTemperature
        maxThermalStatus = state.maxThermalStatus
        minStorageBytes = state.minStorageBytes
        unpluggedSamples = state.unpluggedSamples.coerceAtLeast(0)
        previewSamples = state.previewSamples.coerceAtLeast(0)
        previewUnavailableSamples = state.previewUnavailableSamples.coerceAtLeast(0)
        if (!sameBoot) {
            previousDurationMs = durationMs()
            startedAtMs = null
            lastAtMs = null
        }
    }
}
