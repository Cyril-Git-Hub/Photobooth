package com.cyril.photobooth.cameraprobe

import java.io.ByteArrayOutputStream
import java.nio.file.Files
import org.junit.Assert.*
import org.junit.Test

class RecoveryStoreTest {
    private fun directory() = Files.createTempDirectory("recovery-test").toFile()

    @Test fun onlyFinalizedOriginalSurvivesProcessRestart() {
        val root = directory()
        try {
            val store = RecoveryStore(root)
            val partial = store.begin(".mp4").also { it.writeText("unfinished") }
            val file = store.publish(store.begin(".jpg").also { it.writeText("finalized") })
            assertEquals(1, store.list().size)
            store.release(file) // Lost response or evicted cache must preserve the original.
            val restarted = RecoveryStore(root)
            assertFalse(partial.exists())
            assertEquals("finalized", restarted.list().single().file.readText())
        } finally { root.deleteRecursively() }
    }

    @Test fun receiptDoesNotBreakActiveResponsesAndRetries() {
        val root = directory()
        try {
            val store = RecoveryStore(root)
            val file = store.publish(store.begin(".mp4").also { it.writeText("recording") })
            val id = store.id(file)!!
            val reader = store.acquire(id)!!
            assertTrue(store.acknowledge(id))
            assertTrue(store.list().isEmpty())
            store.release(file) // Release the normal-video slot, recovery transfer remains active.
            assertTrue(reader.file.exists())
            store.release(reader.file)
            assertFalse(file.exists())
            assertTrue(root.listFiles()!!.isEmpty())
        } finally { root.deleteRecursively() }
    }

    @Test fun acknowledgementAfterRestartDeletesOnlyReceivedOriginal() {
        val root = directory()
        try {
            val original = RecoveryStore(root)
            val first = original.publish(original.begin(".jpg").also { it.writeText("one") })
            original.publish(original.begin(".mp4").also { it.writeText("two") })
            val restarted = RecoveryStore(root)
            assertTrue(restarted.acknowledge(restarted.id(first)!!))
            assertFalse(first.exists())
            assertEquals("video", restarted.list().single().kind)
        } finally { root.deleteRecursively() }
    }

    @Test fun acknowledgedCacheIsCleanedOnRestart() {
        val root = directory()
        try {
            val store = RecoveryStore(root)
            val file = store.publish(store.begin(".jpg").also { it.writeText("received") })
            store.acknowledge(store.id(file)!!)
            assertTrue(file.exists())
            assertTrue(RecoveryStore(root).list().isEmpty())
            assertFalse(file.exists())
        } finally { root.deleteRecursively() }
    }

    @Test fun fullStoreRefusesCaptureWithoutEvictingUnreceivedOriginals() {
        val root = directory()
        try {
            val store = RecoveryStore(root, maxItems = 1)
            val file = store.publish(store.begin(".jpg").also { it.writeText("unreceived") })
            assertTrue(runCatching { store.begin(".mp4") }.isFailure)
            assertEquals("unreceived", file.readText())
            store.release(file)
            store.acknowledge(store.id(file)!!)
            assertTrue(store.begin(".mp4").exists())
        } finally { root.deleteRecursively() }
    }

    @Test fun cacheShutdownAndEvictionPreserveUnreceivedFiles() {
        val root = directory()
        try {
            val store = RecoveryStore(root)
            val cache = PhotoCache(1, store::release)
            val (entry, _) = cache.acquire("first")!!
            val file = store.publish(store.begin(".jpg").also { it.writeText("photo") })
            cache.complete(entry, Result.success(file))
            cache.release(entry)
            val (next, _) = cache.acquire("second")!!
            cache.release(next)
            cache.close()
            assertTrue(file.exists())
            assertEquals(1, store.list().size)
        } finally { root.deleteRecursively() }
    }

    @Test fun opaqueIdsCannotEscapeTheStoreAndTransferIncludesReceiptId() {
        val root = directory()
        try {
            val store = RecoveryStore(root)
            assertNull(store.acquire("../secret"))
            assertTrue(runCatching { store.acknowledge("../secret") }.isFailure)
            val file = store.publish(store.begin(".jpg").also { it.writeText("photo") })
            val output = ByteArrayOutputStream()
            writePhotoFile(output, file, store.id(file))
            assertTrue(output.toString("US-ASCII").contains("X-Recovery-Id: ${store.id(file)}\r\n"))
        } finally { root.deleteRecursively() }
    }
}
