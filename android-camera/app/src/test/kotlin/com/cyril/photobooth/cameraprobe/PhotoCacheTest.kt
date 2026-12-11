package com.cyril.photobooth.cameraprobe

import java.io.ByteArrayOutputStream
import java.io.File
import org.junit.Assert.*
import org.junit.Test

class PhotoCacheTest {
    @Test fun retryKeepsOriginalAndEvictionWaitsForReaders() {
        val cache = PhotoCache(1)
        val file = File.createTempFile("photo-cache", ".jpg")
        file.writeBytes(ByteArray(200_123) { (it % 251).toByte() })
        val (first, created) = cache.acquire("one")!!
        assertTrue(created)
        cache.complete(first, Result.success(file))
        val (retry, retryCreated) = cache.acquire("one")!!
        assertFalse(retryCreated)
        assertSame(first, retry)
        cache.release(first)
        assertNull(cache.acquire("two"))
        val output = ByteArrayOutputStream()
        writePhotoFile(output, retry.result!!.getOrThrow())
        val bytes = output.toByteArray()
        val headerEnd = bytes.indices.first { i -> i + 4 <= bytes.size && bytes[i] == 13.toByte() && bytes[i+1] == 10.toByte() && bytes[i+2] == 13.toByte() && bytes[i+3] == 10.toByte() } + 4
        assertTrue(String(bytes, 0, headerEnd, Charsets.US_ASCII).contains("Content-Type: image/jpeg"))
        assertArrayEquals(file.readBytes(), bytes.copyOfRange(headerEnd, bytes.size))
        cache.release(retry)
        val (next, _) = cache.acquire("two")!!
        assertFalse(file.exists())
        cache.release(next)
        cache.close()
    }

    @Test fun failedTransferKeepsOriginalForRetry() {
        val cache = PhotoCache(1)
        val file = File.createTempFile("photo-retry", ".jpg")
        file.writeBytes(ByteArray(200_000) { 42 })
        val (entry, _) = cache.acquire("one")!!
        cache.complete(entry, Result.success(file))
        val broken = object : java.io.OutputStream() {
            override fun write(value: Int) { throw java.io.IOException("connection lost") }
        }
        try {
            writePhotoFile(broken, file)
            fail("Transfer must fail")
        } catch (_: java.io.IOException) { }
        cache.release(entry)
        val (retry, created) = cache.acquire("one")!!
        assertFalse(created)
        assertEquals(200_000L, retry.result!!.getOrThrow().length())
        writePhotoFile(ByteArrayOutputStream(), retry.result!!.getOrThrow())
        cache.release(retry)
        cache.close()
        assertFalse(file.exists())
    }

    @Test fun closeDeletesLateCompletedFileAfterLastReader() {
        val cache = PhotoCache(1)
        val (entry, _) = cache.acquire("pending")!!
        cache.close()
        val file = File.createTempFile("photo-cache", ".jpg")
        cache.complete(entry, Result.success(file))
        assertTrue(file.exists())
        cache.release(entry)
        assertFalse(file.exists())
        assertNull(cache.acquire("other"))
    }
}
