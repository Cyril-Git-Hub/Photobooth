package com.cyril.photobooth.cameraprobe

import org.junit.Assert.*
import org.junit.Test

class VideoSessionRebinderTest {
    @Test fun appliesAndRestoresWholeSessionOnce() {
        val calls = mutableListOf<String?>()
        val controller = VideoSessionRebinder({ calls.add(it) }, { throw it })
        controller.activate("portrait")
        controller.restore()
        controller.restore()
        assertEquals(listOf("portrait", null), calls)
    }

    @Test fun failedFormatRestoresDefaultAndReportsOriginalFailure() {
        val calls = mutableListOf<String?>()
        val controller = VideoSessionRebinder({
            calls.add(it)
            if (it != null) throw IllegalStateException("unsupported")
        }, { throw it })
        try {
            controller.activate("landscape")
            fail("Expected failure")
        } catch (error: IllegalStateException) {
            assertEquals("unsupported", error.message)
        }
        controller.restore()
        assertEquals(listOf("landscape", null), calls)
    }

    @Test fun restoreFailureIsReportedWithoutLosingOriginalFailure() {
        val failures = mutableListOf<String>()
        val controller = VideoSessionRebinder({
            throw IllegalStateException(if (it == null) "restore" else "format")
        }, { failures.add(it.message ?: "") })
        try { controller.activate("portrait"); fail("Expected failure") }
        catch (error: IllegalStateException) { assertEquals("format", error.message) }
        assertEquals(listOf("restore"), failures)
    }
}
