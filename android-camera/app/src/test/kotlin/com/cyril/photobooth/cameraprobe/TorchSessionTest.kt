package com.cyril.photobooth.cameraprobe

import org.junit.Assert.*
import org.junit.Test

class TorchSessionTest {
    private class Fixture {
        val commands = mutableListOf<Boolean>()
        val completions = mutableListOf<(Boolean) -> Unit>()
        val session = TorchSession({ enabled, done -> commands.add(enabled); completions.add(done) }, {})
        fun open(supported: Boolean = true) {
            session.attach(supported)
            session.observed(false)
            session.opened()
        }
    }

    @Test fun unsupportedCameraNeverReceivesTorchCommands() {
        val f = Fixture()
        f.open(false)
        assertFalse(f.session.change(true, true))
        f.session.dispose()
        assertTrue(f.commands.isEmpty())
        assertFalse(f.session.status.requested)
    }

    @Test fun observedStateAndConfirmationAreSeparate() {
        val f = Fixture()
        f.open()
        assertTrue(f.commands.isEmpty()) // Initially off, no saved intent to illuminate.
        assertTrue(f.session.change(true, true))
        assertTrue(f.session.status.pending)
        assertEquals(false, f.session.status.observed)
        f.completions.last()(true)
        assertEquals(false, f.session.status.observed)
        f.session.observed(true)
        assertEquals(true, f.session.status.observed)
        assertFalse(f.session.status.pending)
    }

    @Test fun busyOrPausedCameraCannotBeChanged() {
        val f = Fixture()
        f.open()
        assertFalse(f.session.change(true, false))
        f.session.closed()
        assertFalse(f.session.change(true, true))
        assertTrue(f.commands.isEmpty())
    }

    @Test fun rebindRestoresIntentAndRejectsLateCompletionFromOldCamera() {
        val f = Fixture()
        f.open()
        f.session.change(true, true)
        val old = f.completions.last()
        f.session.detach()
        f.open()
        assertEquals(listOf(true, true), f.commands)
        old(false)
        assertTrue(f.session.status.pending)
        assertTrue(f.session.status.requested)
        f.completions.last()(true)
        f.session.observed(true)
        assertFalse(f.session.status.error)
    }

    @Test fun failedChangeDoesNotPretendTheLampChanged() {
        val f = Fixture()
        f.open()
        f.session.change(true, true)
        f.completions.last()(false)
        assertEquals(false, f.session.status.observed)
        assertFalse(f.session.status.requested)
        assertTrue(f.session.status.error)
        f.session.observed(true)
        f.session.change(false, true)
        f.completions.last()(false)
        assertEquals(true, f.session.status.observed)
        assertTrue(f.session.status.requested)
    }

    @Test fun disposeTurnsOffAndNextApplicationStartsOff() {
        val f = Fixture()
        f.open()
        f.session.change(true, true)
        val old = f.completions.last()
        f.session.dispose()
        old(true)
        assertEquals(listOf(true, false), f.commands)
        assertFalse(f.session.status.requested)
        assertFalse(f.session.status.pending)
        val next = Fixture()
        next.open()
        assertFalse(next.session.status.requested)
        assertTrue(next.commands.isEmpty())
    }
}
