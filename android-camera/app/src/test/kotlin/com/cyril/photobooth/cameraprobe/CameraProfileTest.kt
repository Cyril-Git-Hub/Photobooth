package com.cyril.photobooth.cameraprobe

import org.junit.Assert.*
import org.junit.Test

class CameraProfileTest {
    private val values = CameraProfileValues(1.5, 1.0, "50hz", "auto", true)
    private val limits = CameraProfileLimits(1.0, 4.0, true, -6, 6, 0.5,
        setOf("auto", "50hz", "60hz"), setOf("off", "auto", "on"), true, false)

    @Test fun compatibleCameraReceivesAllFiveSettingsAndEvIsConvertedToNativeIndex() {
        val plan = CameraProfilePlan.build(values, limits)
        assertEquals(listOf("zoom" to "1.5", "exposure" to "2", "antiBanding" to "50hz",
            "flash" to "auto", "sequenceConsistency" to "true"), plan.steps)
        assertTrue(plan.notices.single().contains("flash"))
    }
    @Test fun replacementPhoneUsesItsOwnExposureStepAndBounds() {
        val plan = CameraProfilePlan.build(values.copy(zoom = 8.0, exposureEv = 2.0), limits.copy(zoomMax = 2.0,
            exposureStep = 0.25, exposureMax = 4))
        assertEquals("2.0", plan.steps.toMap()["zoom"])
        assertEquals("4", plan.steps.toMap()["exposure"])
        assertTrue(plan.notices.any { it.contains("Zoom adapté") })
        assertTrue(plan.notices.any { it.contains("Exposition adaptée") })
    }
    @Test fun unavailableOptionsReturnToAutomaticWithoutBlockingOtherSettings() {
        val plan = CameraProfilePlan.build(values, limits.copy(exposureSupported = false, antiBanding = setOf("auto"),
            flash = setOf("off"), sequenceSupported = false))
        assertFalse(plan.steps.toMap().containsKey("exposure"))
        assertEquals("auto", plan.steps.toMap()["antiBanding"])
        assertEquals("off", plan.steps.toMap()["flash"])
        assertEquals("false", plan.steps.toMap()["sequenceConsistency"])
        assertEquals(4, plan.notices.size)
    }
    @Test fun torchIsNeverChangedAndBlocksEnablingPhotoFlash() {
        val plan = CameraProfilePlan.build(values, limits.copy(torchOnOrPending = true))
        assertFalse(plan.steps.any { it.first == "torch" || it.first == "flash" })
        assertTrue(plan.notices.any { it.contains("torche") })
        val off = CameraProfilePlan.build(values.copy(flash = "off"), limits.copy(torchOnOrPending = true))
        assertEquals("off", off.steps.toMap()["flash"])
    }
    @Test fun invalidPresetsAreRejectedBeforeAnyCameraOperation() {
        for (make in listOf({ values.copy(zoom = Double.NaN) }, { values.copy(exposureEv = Double.POSITIVE_INFINITY) },
                { values.copy(flash = "torch") }, { values.copy(antiBanding = "manual") })) {
            try { make(); fail("Invalid profile accepted") } catch (_: IllegalArgumentException) {}
        }
    }
    @Test fun runnerContinuesAfterRefusalAndReportsOnlyConfirmedSteps() {
        val requested = mutableListOf<String>()
        var result: List<String>? = null
        var notices: List<String>? = null
        val plan = CameraProfilePlan.build(values.copy(flash = "off"), limits)
        CameraProfileRunner(plan, { true }, { key, _, done -> requested += key; done(key != "exposure") },
            { applied, messages -> result = applied; notices = messages }).start()
        assertEquals(5, requested.size)
        assertEquals(4, result!!.size)
        assertFalse(result!!.contains("exposure"))
        assertTrue(notices!!.single().contains("exposition"))
    }
    @Test fun rebindingStopsTheRemainingStepsAndDuplicateRepliesAreIgnored() {
        var valid = true
        var calls = 0
        var completed = 0
        var reply: ((Boolean) -> Unit)? = null
        CameraProfileRunner(CameraProfilePlan.build(values, limits), { valid }, { _, _, done -> calls++; reply = done },
            { _, _ -> completed++ }).start()
        valid = false
        reply!!(true)
        reply!!(true)
        assertEquals(1, calls)
        assertEquals(1, completed)
    }
    @Test fun synchronousDriverExceptionIsReportedWithoutLosingCompletion() {
        var completed = false
        CameraProfileRunner(CameraProfilePlan(listOf("zoom" to "1.0"), emptyList()), { true },
            { _, _, _ -> error("driver failure") }, { applied, notices ->
                assertTrue(applied.isEmpty()); assertEquals(1, notices.size); completed = true
            }).start()
        assertTrue(completed)
    }
}
