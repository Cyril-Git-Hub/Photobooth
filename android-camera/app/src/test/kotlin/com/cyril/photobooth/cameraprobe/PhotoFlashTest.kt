package com.cyril.photobooth.cameraprobe

import androidx.camera.core.ImageCapture
import org.junit.Assert.*
import org.junit.Test

class PhotoFlashTest {
    @Test fun unsupportedCameraOnlyOffersOffAndDiscardsSavedFlash() {
        assertEquals(listOf("off"), PhotoFlash.choices(false, true))
        assertEquals("off", PhotoFlash.restore("on", false, true))
        assertEquals("off", PhotoFlash.restore("auto", false, false))
    }

    @Test fun automaticIsOnlyOfferedWhenAdvertised() {
        assertEquals(listOf("off", "on"), PhotoFlash.choices(true, false))
        assertEquals(listOf("off", "auto", "on"), PhotoFlash.choices(true, true))
        assertEquals("off", PhotoFlash.restore("auto", true, false))
    }

    @Test fun supportedSelectionSurvivesRebindAndUnknownValuesStayOff() {
        assertEquals("on", PhotoFlash.restore("on", true, false))
        assertEquals("auto", PhotoFlash.restore("auto", true, true))
        assertEquals("off", PhotoFlash.restore(null, true, true))
        assertEquals("off", PhotoFlash.restore("unknown", true, true))
    }

    @Test fun modesMatchTheCameraXVersionUsedByTheApp() {
        assertEquals(ImageCapture.FLASH_MODE_OFF, PhotoFlash.cameraMode("off"))
        assertEquals(ImageCapture.FLASH_MODE_AUTO, PhotoFlash.cameraMode("auto"))
        assertEquals(ImageCapture.FLASH_MODE_ON, PhotoFlash.cameraMode("on"))
    }

    @Test fun flashSeriesKeepAutomaticExposureAndOffRestoresLocking() {
        assertTrue(PhotoFlash.sequenceLocksAllowed("off"))
        assertFalse(PhotoFlash.sequenceLocksAllowed("auto"))
        assertFalse(PhotoFlash.sequenceLocksAllowed("on"))
    }

    @Test fun torchCanAlwaysBeTurnedOffButCannotBeEnabledAlongsideFlash() {
        for (flash in listOf("off", "auto", "on")) assertTrue(PhotoFlash.torchChangeAllowed(flash, false))
        assertTrue(PhotoFlash.torchChangeAllowed("off", true))
        assertFalse(PhotoFlash.torchChangeAllowed("auto", true))
        assertFalse(PhotoFlash.torchChangeAllowed("on", true))
    }
}
