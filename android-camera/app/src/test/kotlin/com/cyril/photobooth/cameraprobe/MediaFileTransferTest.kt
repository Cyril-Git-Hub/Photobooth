package com.cyril.photobooth.cameraprobe

import java.io.ByteArrayOutputStream
import java.io.File
import java.io.IOException
import java.io.OutputStream
import org.junit.Assert.*
import org.junit.Test

class MediaFileTransferTest {
    @Test fun originalBytesAndLengthArePreservedAcrossChunks() {
        val file = File.createTempFile("camera-video", ".mp4")
        try {
            val original = ByteArray(200_123) { (it % 251).toByte() }
            file.writeBytes(original)
            var largestWrite = 0
            val output = object : ByteArrayOutputStream() {
                override fun write(bytes: ByteArray, offset: Int, length: Int) {
                    largestWrite = maxOf(largestWrite, length)
                    super.write(bytes, offset, length)
                }
            }
            writeVideoFile(output, file)
            val response = output.toByteArray()
            val marker = "\r\n\r\n".toByteArray()
            val end = response.indices.first { index ->
                index + marker.size <= response.size && marker.indices.all { response[index + it] == marker[it] }
            } + marker.size
            val headers = String(response, 0, end, Charsets.US_ASCII)
            assertTrue(headers.contains("Content-Length: ${original.size}\r\n"))
            assertArrayEquals(original, response.copyOfRange(end, response.size))
            assertArrayEquals(original, file.readBytes())
            assertTrue(largestWrite <= 64 * 1024)
        } finally { file.delete() }
    }

    @Test fun failedDeliveryLeavesOriginalAvailableForRetry() {
        val file = File.createTempFile("camera-video", ".mp4")
        try {
            file.writeBytes(ByteArray(200_000) { 42 })
            val broken = object : OutputStream() {
                override fun write(value: Int) { throw IOException("connection lost") }
            }
            try {
                writeVideoFile(broken, file)
                fail("Delivery should fail")
            } catch (_: IOException) { }
            assertEquals(200_000L, file.length())
            writeVideoFile(ByteArrayOutputStream(), file)
        } finally { file.delete() }
    }

    @Test fun emptyFileIsRejectedBeforeSendingHeaders() {
        val file = File.createTempFile("camera-video", ".mp4")
        val output = ByteArrayOutputStream()
        try {
            try {
                writeVideoFile(output, file)
                fail("Empty file should be rejected")
            } catch (_: IllegalArgumentException) { }
            assertEquals(0, output.size())
        } finally { file.delete() }
    }
}
