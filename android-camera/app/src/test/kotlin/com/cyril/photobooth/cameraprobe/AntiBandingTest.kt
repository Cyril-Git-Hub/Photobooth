package com.cyril.photobooth.cameraprobe

import org.junit.Assert.*
import org.junit.Test

class AntiBandingTest {
    @Test fun onlyAdvertisedManualFrequenciesAreOffered() {
        assertEquals(listOf("auto", "50hz"), AntiBanding.choices(setOf(0, 1, 3, 99)))
        assertEquals(listOf("auto", "60hz"), AntiBanding.choices(setOf(2)))
        assertEquals(listOf("auto"), AntiBanding.choices(emptySet()))
    }

    @Test fun unsupportedSavedChoiceFallsBackOnAnotherCamera() {
        assertEquals("auto", AntiBanding.restore("50hz", setOf(2, 3)))
        assertEquals(3, AntiBanding.requestMode("50hz", setOf(2, 3)))
        assertEquals("auto", AntiBanding.restore("unknown", setOf(1, 2, 3)))
    }

    @Test fun unavailableAutomaticModeLeavesDeviceDefaultsUntouched() {
        assertNull(AntiBanding.requestMode("auto", setOf(0, 1)))
        assertNull(AntiBanding.requestMode("60hz", emptySet()))
        assertEquals("Réglage du téléphone", AntiBanding.label("auto", setOf(1)))
    }

    @Test fun supportedSavedFrequencyIsRetainedAcrossSessions() {
        for ((choice, mode) in listOf("50hz" to 1, "60hz" to 2, "auto" to 3)) {
            assertEquals(choice, AntiBanding.restore(choice, setOf(0, 1, 2, 3)))
            assertEquals(mode, AntiBanding.requestMode(choice, setOf(0, 1, 2, 3)))
        }
    }
}
