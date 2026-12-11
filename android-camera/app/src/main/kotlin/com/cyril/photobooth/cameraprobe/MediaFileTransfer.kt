package com.cyril.photobooth.cameraprobe

import java.io.EOFException
import java.io.File
import java.io.OutputStream
import java.nio.charset.StandardCharsets

/** Deliver original media with bounded memory, outside the Android UI thread. */
internal fun writeVideoFile(output: OutputStream, file: File, recoveryId: String? = null) = writeMediaFile(output, file, "video/mp4", recoveryId)

internal fun writePhotoFile(output: OutputStream, file: File, recoveryId: String? = null) = writeMediaFile(output, file, "image/jpeg", recoveryId)

private fun writeMediaFile(output: OutputStream, file: File, contentType: String, recoveryId: String?) {
    require(recoveryId == null || recoveryId.matches(Regex("[a-f0-9]{32}")))
    file.inputStream().use { input ->
        val length = input.channel.size()
        require(length > 0) { "Empty media file" }
        val headers = "HTTP/1.1 200 OK\r\n" +
            "Content-Type: $contentType\r\n" +
            "Content-Length: $length\r\n" +
            (recoveryId?.let { "X-Recovery-Id: $it\r\n" } ?: "") +
            "Cache-Control: no-store\r\n" +
            "Connection: close\r\n\r\n"
        output.write(headers.toByteArray(StandardCharsets.US_ASCII))
        val buffer = ByteArray(64 * 1024)
        var remaining = length
        while (remaining > 0) {
            val count = input.read(buffer, 0, minOf(buffer.size.toLong(), remaining).toInt())
            if (count < 0) throw EOFException("Media file truncated during transfer")
            output.write(buffer, 0, count)
            remaining -= count
        }
        output.flush()
    }
}
