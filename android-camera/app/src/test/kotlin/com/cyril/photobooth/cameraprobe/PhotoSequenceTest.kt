package com.cyril.photobooth.cameraprobe

import org.junit.Assert.*
import org.junit.Test

class PhotoSequenceTest {
    private class Fixture {
        var clock = 0L
        var stable = true
        var accepted = true
        var deferLock = false
        var lockCompletion: ((Boolean) -> Unit)? = null
        val writes = mutableListOf<Boolean>()
        val tasks = mutableListOf<Pair<Long, () -> Unit>>()
        val coordinator = PhotoSequence({ clock }, { delay, task -> tasks.add(clock + delay to task) },
            { stable }, { locked, done ->
                writes.add(locked)
                if (locked && deferLock) lockCompletion = done else done(accepted)
            }, {})
        fun advance(ms: Long) {
            val until = clock + ms
            while (true) {
                val next = tasks.filter { it.first <= until }.minByOrNull { it.first } ?: break
                tasks.remove(next)
                clock = next.first
                next.second()
            }
            clock = until
        }
    }

    @Test fun holdsAcrossPosesAndReleasesAfterTheLastOne() {
        val f = Fixture()
        f.coordinator.prepare("a", true, true) { assertTrue(it) }
        f.coordinator.finished("a", false, true)
        f.coordinator.prepare("a", true, true) { assertTrue(it) }
        assertEquals(listOf(true), f.writes)
        assertTrue(f.coordinator.locked)
        f.coordinator.finished("a", true, true)
        assertEquals(listOf(true, false), f.writes)
        assertNull(f.coordinator.activeId)
    }

    @Test fun cancellationBeforeFirstRequestCannotAcquireALateLock() {
        val f = Fixture()
        f.coordinator.end("a")
        f.coordinator.prepare("a", true, true) { assertFalse(it) }
        assertTrue(f.writes.isEmpty())
    }

    @Test fun cancellationWhileSettlingDoesNotCaptureOrLockLater() {
        val f = Fixture().apply { stable = false }
        val completions = mutableListOf<Boolean>()
        f.coordinator.prepare("a", true, true) { completions.add(it) }
        f.coordinator.end("a")
        f.stable = true
        f.advance(1000)
        assertEquals(listOf(false), completions)
        assertFalse(f.coordinator.locked)
        assertFalse(true in f.writes)
    }

    @Test fun oldReleaseAndOldTimersCannotUnlockANewerSequence() {
        val f = Fixture()
        f.coordinator.prepare("a", true, true) {}
        f.advance(50_000)
        f.coordinator.prepare("b", true, true) {}
        f.coordinator.end("a")
        f.advance(40_001)
        assertEquals("b", f.coordinator.activeId)
        assertTrue(f.coordinator.locked)
    }

    @Test fun lostConnectionErrorAndSinglePhotoReleaseLocks() {
        for (finish in listOf<(PhotoSequence) -> Unit>(
            { it.finished("a", false, false) }, { it.prepare(null, true, true) {} },
            { it.reset() },
        )) {
            val f = Fixture()
            f.coordinator.prepare("a", true, true) {}
            finish(f.coordinator)
            assertFalse(f.coordinator.locked)
            assertEquals(listOf(true, false), f.writes)
        }
        val f = Fixture()
        f.coordinator.prepare("a", true, true) {}
        f.advance(90_000)
        assertNull(f.coordinator.activeId)
        assertEquals(listOf(true, false), f.writes)
    }

    @Test fun unsupportedDisabledUnstableOrRejectedLocksKeepAutomaticCapture() {
        for ((enabled, supported) in listOf(false to true, true to false)) {
            val f = Fixture()
            f.coordinator.prepare("a", enabled, supported) { assertTrue(it) }
            assertTrue(f.writes.isEmpty())
        }
        val unstable = Fixture().apply { stable = false }
        var taken = false
        unstable.coordinator.prepare("a", true, true) { taken = it }
        unstable.advance(800)
        assertTrue(taken)
        assertTrue(unstable.writes.isEmpty())
        val rejected = Fixture().apply { accepted = false }
        rejected.coordinator.prepare("a", true, true) { assertTrue(it) }
        assertEquals(listOf(true, false), rejected.writes)
        assertFalse(rejected.coordinator.locked)
    }

    @Test fun expiredSeriesContinuesInAutomaticWithoutAcquiringAnotherLock() {
        val f = Fixture()
        f.coordinator.prepare("a", true, true) {}
        f.advance(90_000)
        f.coordinator.prepare("a", true, true) { assertTrue(it) }
        assertEquals(listOf(true, false), f.writes)
        assertFalse(f.coordinator.locked)
    }

    @Test fun delayedLockConfirmationCannotReenableAnExpiredAttempt() {
        val f = Fixture().apply { deferLock = true }
        val completed = mutableListOf<Boolean>()
        f.coordinator.prepare("a", true, true) { completed.add(it) }
        f.advance(800)
        f.lockCompletion?.invoke(true)
        assertEquals(listOf(true, false), f.writes)
        assertEquals(listOf(true), completed)
        assertFalse(f.coordinator.locked)
    }
}
