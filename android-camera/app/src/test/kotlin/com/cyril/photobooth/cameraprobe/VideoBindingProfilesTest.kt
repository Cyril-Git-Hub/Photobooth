package com.cyril.photobooth.cameraprobe

import org.junit.Assert.*
import org.junit.Test

class VideoBindingProfilesTest {
    @Test fun prefersTheProfileMeasuredOnRazr() {
        val calls = mutableListOf<Boolean>()
        VideoBindingProfiles.bind({ ratio -> calls.add(ratio) }, { _, _ -> fail() })
        assertEquals(listOf(true), calls)
    }

    @Test fun fallsBackToPreviouslyWorkingProfiles() {
        val calls = mutableListOf<Boolean>()
        val failures = mutableListOf<String>()
        VideoBindingProfiles.bind({ ratio ->
            calls.add(ratio)
            if (ratio) throw IllegalStateException("unsupported")
        }, { label, _ -> failures.add(label) })
        assertEquals(listOf(true, false), calls)
        assertEquals(listOf("4:3"), failures)
    }
}
