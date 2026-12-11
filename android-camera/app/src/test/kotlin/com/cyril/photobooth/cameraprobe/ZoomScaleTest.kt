package com.cyril.photobooth.cameraprobe

import org.junit.Assert.*
import org.junit.Test

class ZoomScaleTest {
    @Test fun sliderRespectsCameraLimitsIncludingZoomBelowOne() {
        assertEquals(0.5, ZoomScale.ratio(0, 0.5, 20.0), 0.00001)
        assertEquals(20.0, ZoomScale.ratio(1000, 0.5, 20.0), 0.00001)
        assertEquals(0, ZoomScale.progress(0.1, 0.5, 20.0))
        assertEquals(1000, ZoomScale.progress(100.0, 0.5, 20.0))
    }
    @Test fun oneTimesResetAndSavedZoomMapBackToTheSameSliderPosition() {
        for (value in listOf(0.5, 1.0, 1.5, 2.0, 8.0, 20.0)) {
            val roundTrip = ZoomScale.ratio(ZoomScale.progress(value, 0.5, 20.0), 0.5, 20.0)
            assertEquals(value, roundTrip, value * 0.002)
        }
    }
    @Test fun cameraWithoutVariableZoomHasOneStablePosition() {
        assertEquals(0, ZoomScale.progress(1.0, 1.0, 1.0))
        assertEquals(1.0, ZoomScale.ratio(500, 1.0, 1.0), 0.0)
    }
}
