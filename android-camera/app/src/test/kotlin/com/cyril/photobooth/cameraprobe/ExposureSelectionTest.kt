package com.cyril.photobooth.cameraprobe

import org.junit.Assert.*
import org.junit.Test

class ExposureSelectionTest {
    @Test fun selectingWithoutApplyingSuppliesTheExposureStoredInTheProfile() {
        val selection = ExposureSelection()
        selection.select(8)
        assertEquals(2.0, selection.value(0, -36, 36) * 0.25, 0.0)
        assertEquals(8, selection.value(0, -36, 36))
    }
    @Test fun refreshKeepsTheDraftUntilItIsConfirmedOrExplicitlyReplaced() {
        val selection = ExposureSelection()
        selection.select(4)
        assertEquals(4, selection.value(0, -36, 36))
        selection.confirmed(0)
        assertEquals(4, selection.value(0, -36, 36))
        selection.confirmed(4)
        assertNull(selection.selected)
        assertEquals(2, selection.value(2, -36, 36))
    }
    @Test fun recallAndCameraRebindingDiscardOldDraftsAndRespectNewBounds() {
        val selection = ExposureSelection()
        selection.select(24)
        assertEquals(6, selection.value(0, -6, 6))
        selection.clear()
        assertEquals(1, selection.value(1, -6, 6))
    }
}
