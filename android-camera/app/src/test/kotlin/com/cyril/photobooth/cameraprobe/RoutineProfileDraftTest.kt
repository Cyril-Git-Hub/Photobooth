package com.cyril.photobooth.cameraprobe

import org.junit.Assert.assertEquals
import org.junit.Test

class RoutineProfileDraftTest {
    @Test fun directPoseAndCountdownEditsAreIncludedWithoutSavingEachSection() {
        val draft = RoutineProfileDraft()
        val original = mapOf<String, Any>("poses" to 4, "countdownSeconds" to 3, "mirror" to true)
        draft.remember(original.keys, original)
        val edited = original + mapOf("poses" to 6, "countdownSeconds" to 8)
        assertEquals(edited, draft.values(original, edited))
        assertEquals(4, original["poses"])
    }

    @Test fun silentReadKeepsNewPcValuesForUntouchedFieldsAndPreservesEdits() {
        val draft = RoutineProfileDraft()
        val displayed = mapOf<String, Any>("poses" to 4, "countdownSeconds" to 3)
        draft.remember(displayed.keys, displayed)
        val freshPc = mapOf<String, Any>("poses" to 5, "countdownSeconds" to 7)
        assertEquals(mapOf("poses" to 6, "countdownSeconds" to 7), draft.values(freshPc, displayed + ("poses" to 6)))
    }

    @Test fun savingOneSectionDoesNotForgetEditsInAnotherSection() {
        val draft = RoutineProfileDraft()
        val original = mapOf<String, Any>("poses" to 4, "countdownSeconds" to 3)
        draft.remember(original.keys, original)
        val edited = mapOf<String, Any>("poses" to 6, "countdownSeconds" to 8)
        draft.remember(setOf("countdownSeconds"), edited)
        assertEquals(edited, draft.values(original + ("countdownSeconds" to 8), edited))
    }

    @Test fun refreshOrProfileApplicationReplacesOldDraftBaseline() {
        val draft = RoutineProfileDraft()
        val original = mapOf<String, Any>("poses" to 4)
        draft.remember(original.keys, original)
        val applied = mapOf<String, Any>("poses" to 6)
        draft.remember(applied.keys, applied)
        assertEquals(mapOf("poses" to 5), draft.values(mapOf("poses" to 5), applied))
    }
}
