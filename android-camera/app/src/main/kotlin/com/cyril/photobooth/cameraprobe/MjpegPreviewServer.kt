package com.cyril.photobooth.cameraprobe

import android.net.Uri
import java.io.BufferedReader
import java.io.ByteArrayOutputStream
import java.io.InputStreamReader
import java.io.File
import java.net.Inet4Address
import java.net.InetAddress
import java.net.InetSocketAddress
import java.net.NetworkInterface
import java.net.ServerSocket
import java.net.Socket
import java.nio.charset.StandardCharsets
import java.util.Collections
import java.util.UUID
import java.util.concurrent.ConcurrentHashMap
import java.util.concurrent.ThreadPoolExecutor
import java.util.concurrent.SynchronousQueue
import java.util.concurrent.RejectedExecutionException
import java.util.concurrent.CountDownLatch
import java.util.concurrent.TimeUnit
import java.util.concurrent.atomic.AtomicReference
import java.util.concurrent.atomic.AtomicLong

data class MjpegFrame(val jpeg: ByteArray, val capturedAtEpochMs: Long)

class PreviewFrameStore {
    private val latest = AtomicReference<MjpegFrame?>(null)

    fun publish(frame: MjpegFrame) {
        latest.set(frame)
    }

    fun latest(): MjpegFrame? = latest.get()

    fun clear() { latest.set(null) }
}

/** Small local-network MJPEG server for the CameraX preview prototype. */
class MjpegPreviewServer(
    private val frameStore: PreviewFrameStore,
    private val requestPhoto: ((Result<File>) -> Unit) -> Unit,
    private val requestVideoStart: (String?, (Result<Unit>) -> Unit) -> Unit,
    private val requestVideoStop: ((Result<File>) -> Unit) -> Unit,
    private val requestCameraSettings: (String, String?, (Result<String>) -> Unit) -> Unit,
    initialToken: String = UUID.randomUUID().toString().replace("-", ""),
    private val port: Int = 8765,
    private val requestDeviceHealth: () -> String = { "{}" },
    private val showCue: (String) -> Unit = {},
    private val requestSequencePhoto: ((String, Boolean, (Result<File>) -> Unit) -> Unit)? = null,
    private val endPhotoSequence: (String) -> Unit = {},
    private val recoveryStore: RecoveryStore? = null,
) {
    @Volatile private var token = initialToken
    private val sessionId = UUID.randomUUID().toString().replace("-", "")

    fun renewAccessToken(): String {
        stop()
        token = UUID.randomUUID().toString().replace("-", "")
        return token
    }
    private val clients = ConcurrentHashMap.newKeySet<Socket>()
    private val previewClients = ConcurrentHashMap.newKeySet<Socket>()
    val previewClientCount: Int get() = previewClients.size
    private val clientExecutor = ThreadPoolExecutor(
        0, 8, 30L, TimeUnit.SECONDS, SynchronousQueue<Runnable>(),
        { task -> Thread(task, "camera-http-client").apply { isDaemon = true } },
    )
    private val photos = PhotoCache(dispose = { file ->
        if (recoveryStore != null) recoveryStore.release(file) else file.delete()
    })

    @Volatile private var serverSocket: ServerSocket? = null
    @Volatile private var acceptThread: Thread? = null
    @Volatile private var stopping = false
    private val generation = AtomicLong(0L)

    val isRunning: Boolean
        get() = serverSocket?.isBound == true && serverSocket?.isClosed == false

    @Synchronized fun start(onStarted: (List<String>) -> Unit, onError: (String) -> Unit) {
        if (isRunning) {
            onStarted(viewerUrls())
            return
        }

        // Bind and publish under the same lock as stop/start. An asynchronous bind
        // can otherwise leave a listener alive before stop() can see its socket.
        val socket = ServerSocket()
        try {
            socket.reuseAddress = true
            socket.bind(InetSocketAddress(InetAddress.getByName("0.0.0.0"), port), 4)
        } catch (error: Exception) {
            socket.close()
            onError(error.message ?: error.javaClass.simpleName)
            return
        }
        stopping = false
        val runId = generation.incrementAndGet()
        serverSocket = socket
        Thread({
            try {
                synchronized(this) {
                    if (generation.get() != runId) {
                        socket.close()
                        return@Thread
                    }
                }
                onStarted(viewerUrls())
                while (!socket.isClosed) {
                    val client = socket.accept()
                    synchronized(this) {
                        if (generation.get() != runId) {
                            client.close()
                        } else {
                            clients.add(client)
                            try {
                                clientExecutor.execute { handleClient(client) }
                            } catch (_: RejectedExecutionException) {
                                clients.remove(client)
                                client.close()
                            }
                        }
                    }
                }
            } catch (error: Exception) {
                if (!stopping && generation.get() == runId) {
                    onError(error.message ?: error.javaClass.simpleName)
                }
            } finally {
                socket.close()
                synchronized(this) {
                    if (serverSocket === socket) serverSocket = null
                }
            }
        }, "mjpeg-preview-server").also {
            it.isDaemon = true
            acceptThread = it
            it.start()
        }
    }

    @Synchronized fun stop() {
        generation.incrementAndGet()
        stopping = true
        try {
            serverSocket?.close()
        } catch (_: Exception) {
            // Closing the listener is best-effort during Activity teardown.
        }
        serverSocket = null
        clients.forEach { client ->
            try {
                client.close()
            } catch (_: Exception) {
                // Ignore sockets already closed by their handlers.
            }
        }
        clients.clear()
        previewClients.clear()
        frameStore.clear()
    }

    private fun viewerUrls(): List<String> = localIpv4Addresses().map { address ->
        "http://$address:$port/?token=$token"
    }

    fun close() {
        stop()
        clientExecutor.shutdownNow()
        photos.close()
    }

    private fun localIpv4Addresses(): List<String> = try {
        Collections.list(NetworkInterface.getNetworkInterfaces())
            .filter { it.isUp && !it.isLoopback }
            .flatMap { network -> Collections.list(network.inetAddresses) }
            .filterIsInstance<Inet4Address>()
            .filter { !it.isLoopbackAddress && !it.isLinkLocalAddress }
            .sortedBy { if (it.isSiteLocalAddress) 0 else 1 }
            .map { it.hostAddress }
    } catch (_: Exception) {
        emptyList()
    }

    private fun handleClient(socket: Socket) {
        socket.use { client ->
            try {
                client.soTimeout = 5000
                val reader = BufferedReader(InputStreamReader(client.getInputStream(), StandardCharsets.US_ASCII))
                val requestLine = reader.readLine() ?: return
                var requestedSession: String? = null
                while (true) {
                    val header = reader.readLine() ?: return
                    if (header.isEmpty()) break
                    val separator = header.indexOf(':')
                    if (separator > 0 && header.substring(0, separator).equals("X-Camera-Session", ignoreCase = true)) {
                        requestedSession = header.substring(separator + 1).trim()
                    }
                }

                val path = requestLine.split(' ').getOrNull(1) ?: "/"
                val method = requestLine.split(' ').firstOrNull() ?: "GET"
                val uri = Uri.parse("http://localhost$path")
                val output = client.getOutputStream()
                if (uri.getQueryParameter("token") != token) {
                    writeResponse(output, "403 Forbidden", "text/plain", "Invalid or missing session token".toByteArray())
                    return
                }
                if (uri.path in listOf("/capture", "/photo-sequence/end", "/video/start", "/video/stop", "/camera/settings", "/camera/focus", "/recovery", "/recovery/file", "/recovery/ack") && requestedSession != sessionId) {
                    writeResponse(output, "409 Conflict", "text/plain",
                        "Camera session changed; start a new capture".toByteArray())
                    return
                }

                when (uri.path) {
                    "/cue" -> {
                        val cue = uri.getQueryParameter("value") ?: ""
                        if (method != "POST" || !cue.matches(Regex("idle|look|capture|processing|[1-9]"))) {
                            writeResponse(output, "400 Bad Request", "text/plain", "Invalid cue".toByteArray())
                            return
                        }
                        showCue(cue)
                        writeResponse(output, "200 OK", "text/plain", "OK".toByteArray())
                    }
                    "/camera/settings", "/camera/focus" -> {
                        val operation = if (uri.path == "/camera/focus") "focus"
                            else if (method == "GET") "info" else uri.getQueryParameter("setting") ?: ""
                        if ((method != "GET" && method != "POST") || (operation == "focus" && method != "POST")) {
                            writeResponse(output, "405 Method Not Allowed", "text/plain", "Invalid method".toByteArray())
                            return
                        }
                        val latch = CountDownLatch(1)
                        val result = AtomicReference<Result<String>?>(null)
                        requestCameraSettings(operation, uri.getQueryParameter("value")) {
                            result.set(it)
                            latch.countDown()
                        }
                        if (!latch.await(12, TimeUnit.SECONDS)) {
                            writeResponse(output, "504 Gateway Timeout", "text/plain", "Camera setting timed out".toByteArray())
                            return
                        }
                        val settings = result.get()?.getOrElse { error ->
                            writeResponse(output, "503 Service Unavailable", "text/plain",
                                (error.message ?: "Camera setting failed").toByteArray())
                            return
                        } ?: return
                        writeResponse(output, "200 OK", "application/json", settings.toByteArray(StandardCharsets.UTF_8))
                    }
                    "/" -> writeViewerPage(output)
                    "/preview.mjpg" -> writeMjpegStream(client)
                    "/capture" -> {
                        if (method != "POST") {
                            writeResponse(output, "405 Method Not Allowed", "text/plain", "Use POST".toByteArray())
                            return
                        }
                        val requestId = uri.getQueryParameter("request_id") ?: UUID.randomUUID().toString()
                        val sequenceId = uri.getQueryParameter("sequence_id")
                        val sequenceLast = uri.getQueryParameter("sequence_last")
                        if ((sequenceId != null && !sequenceId.matches(Regex("[a-f0-9]{32}"))) ||
                            (sequenceLast != null && (sequenceLast !in listOf("0", "1") || sequenceId == null))) {
                            writeResponse(output, "400 Bad Request", "text/plain", "Invalid photo sequence".toByteArray())
                            return
                        }
                        if (requestId.length > 64) {
                            writeResponse(output, "400 Bad Request", "text/plain", "Invalid request ID".toByteArray())
                            return
                        }
                        val acquired = photos.acquire(requestId)
                        if (acquired == null) {
                            writeResponse(output, "503 Service Unavailable", "text/plain", "Photo queue full".toByteArray())
                            return
                        }
                        val (photo, created) = acquired
                        try {
                            if (created) {
                                try {
                                    val sequenceCapture = requestSequencePhoto
                                    if (sequenceId != null && sequenceCapture != null) {
                                        sequenceCapture(sequenceId, sequenceLast == "1") { photos.complete(photo, it) }
                                    } else requestPhoto { captureResult -> photos.complete(photo, captureResult) }
                                } catch (error: Exception) {
                                    photos.complete(photo, Result.failure(error))
                                }
                            }
                            if (!photo.ready.await(35, TimeUnit.SECONDS)) {
                                writeResponse(output, "504 Gateway Timeout", "text/plain", "Photo capture timed out".toByteArray())
                                return
                            }
                            val jpeg = photo.result?.getOrElse { error ->
                                writeResponse(output, "503 Service Unavailable", "text/plain",
                                    (error.message ?: "Camera capture failed").toByteArray())
                                return
                            } ?: run {
                                writeResponse(output, "503 Service Unavailable", "text/plain", "Camera returned no image".toByteArray())
                                return
                            }
                            writePhotoFile(output, jpeg, recoveryStore?.id(jpeg))
                        } finally {
                            photos.release(photo)
                        }
                    }
                    "/photo-sequence/end" -> {
                        val id = uri.getQueryParameter("sequence_id")
                        if (method != "POST" || id == null || !id.matches(Regex("[a-f0-9]{32}"))) {
                            writeResponse(output, "400 Bad Request", "text/plain", "Invalid photo sequence".toByteArray())
                            return
                        }
                        endPhotoSequence(id)
                        writeResponse(output, "202 Accepted", "text/plain", "Sequence release queued".toByteArray())
                    }
                    "/video/start" -> {
                        if (method != "POST") {
                            writeResponse(output, "405 Method Not Allowed", "text/plain", "Use POST".toByteArray())
                            return
                        }
                        val orientation = uri.getQueryParameter("orientation")
                        if (orientation != null && orientation !in listOf("portrait", "landscape")) {
                            writeResponse(output, "400 Bad Request", "text/plain", "Invalid video orientation".toByteArray())
                            return
                        }
                        val latch = CountDownLatch(1)
                        val result = AtomicReference<Result<Unit>?>(null)
                        requestVideoStart(orientation) { startResult ->
                            result.set(startResult)
                            latch.countDown()
                        }
                        if (!latch.await(35, TimeUnit.SECONDS)) {
                            writeResponse(output, "504 Gateway Timeout", "text/plain", "Video start timed out".toByteArray())
                            return
                        }
                        val error = result.get()?.exceptionOrNull()
                        if (error != null) {
                            writeResponse(output, "503 Service Unavailable", "text/plain",
                                (error.message ?: "Video start failed").toByteArray())
                            return
                        }
                        writeResponse(output, "200 OK", "application/json", "{\"recording\":true}".toByteArray())
                    }
                    "/video/stop" -> {
                        if (method != "POST") {
                            writeResponse(output, "405 Method Not Allowed", "text/plain", "Use POST".toByteArray())
                            return
                        }
                        val latch = CountDownLatch(1)
                        val result = AtomicReference<Result<File>?>(null)
                        requestVideoStop { stopResult ->
                            result.set(stopResult)
                            latch.countDown()
                        }
                        if (!latch.await(45, TimeUnit.SECONDS)) {
                            writeResponse(output, "504 Gateway Timeout", "text/plain", "Video finalization timed out".toByteArray())
                            return
                        }
                        val mp4 = result.get()?.getOrElse { error ->
                            writeResponse(output, "503 Service Unavailable", "text/plain",
                                (error.message ?: "Video finalization failed").toByteArray())
                            return
                        } ?: run {
                            writeResponse(output, "503 Service Unavailable", "text/plain", "Camera returned no video".toByteArray())
                            return
                        }
                        writeVideoFile(output, mp4, recoveryStore?.id(mp4))
                    }
                    "/recovery" -> {
                        val store = recoveryStore ?: run {
                            writeResponse(output, "404 Not Found", "text/plain", "Recovery unavailable".toByteArray())
                            return
                        }
                        val body = store.list().joinToString(prefix = "{\"items\":[", postfix = "]}") {
                            "{\"id\":\"${it.id}\",\"kind\":\"${it.kind}\",\"bytes\":${it.bytes},\"createdAt\":${it.createdAt}}"
                        }
                        writeResponse(output, "200 OK", "application/json", body.toByteArray(StandardCharsets.UTF_8))
                    }
                    "/recovery/file" -> {
                        val media = recoveryStore?.acquire(uri.getQueryParameter("id") ?: "")
                        if (media == null) {
                            writeResponse(output, "404 Not Found", "text/plain", "Media unavailable".toByteArray())
                        } else try {
                            if (media.kind == "photo") writePhotoFile(output, media.file, media.id)
                            else writeVideoFile(output, media.file, media.id)
                        } finally { recoveryStore?.release(media.file) }
                    }
                    "/recovery/ack" -> {
                        val id = uri.getQueryParameter("id") ?: ""
                        if (method != "POST" || !id.matches(Regex("[a-f0-9]{32}"))) {
                            writeResponse(output, "400 Bad Request", "text/plain", "Invalid receipt".toByteArray())
                        } else {
                            val received = recoveryStore?.acknowledge(id) == true
                            writeResponse(output, "200 OK", "application/json", "{\"received\":$received}".toByteArray())
                        }
                    }
                    "/status" -> {
                        val now = System.currentTimeMillis()
                        val age = frameStore.latest()?.let { now - it.capturedAtEpochMs }
                        val ready = age != null && age in 0L..3000L
                        val runtime = Runtime.getRuntime()
                        val body = ("{\"ready\":$ready,\"port\":$port," +
                            "\"sessionId\":\"$sessionId\"," +
                            "\"videoOrientations\":[\"portrait\",\"landscape\"]," +
                            "\"photoSequenceControl\":${requestSequencePhoto != null}," +
                            "\"recoverySupported\":${recoveryStore != null}," +
                            "\"previewAgeMs\":${age ?: "null"}," +
                            "\"activeClients\":${clients.size}," +
                            "\"previewClients\":$previewClientCount," +
                            "\"device\":${requestDeviceHealth()}," +
                            "\"memoryUsedBytes\":${runtime.totalMemory() - runtime.freeMemory()}," +
                            "\"serverTimeUnixMs\":$now}")
                            .toByteArray(StandardCharsets.UTF_8)
                        writeResponse(output, "200 OK", "application/json; charset=utf-8", body)
                    }
                    else -> writeResponse(output, "404 Not Found", "text/plain", "Not found".toByteArray())
                }
            } catch (_: Exception) {
                // Browser disconnects are normal when a preview tab is closed.
            } finally {
                previewClients.remove(socket)
                clients.remove(socket)
            }
        }
    }

    private fun writeViewerPage(output: java.io.OutputStream) {
        val body = """<!doctype html>
            <html><head><meta name="viewport" content="width=device-width, initial-scale=1">
            <title>Photobooth camera preview</title>
            <style>body{margin:0;background:#111;display:grid;place-items:center;height:100vh}img{max-width:100vw;max-height:100vh;object-fit:contain}</style>
            </head><body><img src="/preview.mjpg?token=$token" alt="Camera preview"></body></html>
        """.trimIndent().toByteArray(StandardCharsets.UTF_8)
        writeResponse(output, "200 OK", "text/html; charset=utf-8", body)
    }

    private fun writeMjpegStream(client: Socket) {
        val output = client.getOutputStream()
        val headers = "HTTP/1.1 200 OK\r\n" +
            "Content-Type: multipart/x-mixed-replace; boundary=frame\r\n" +
            "X-Camera-Session: $sessionId\r\n" +
            "Cache-Control: no-store, no-cache, must-revalidate\r\n" +
            "Pragma: no-cache\r\n" +
            "Connection: close\r\n" +
            "Access-Control-Allow-Origin: *\r\n\r\n"
        output.write(headers.toByteArray(StandardCharsets.US_ASCII))
        output.flush()

        previewClients.add(client)
        var lastSentFrame: MjpegFrame? = null
        while (!client.isClosed && isRunning) {
            val frame = frameStore.latest()
            // Do not resend a stale JPEG at a fixed network cadence. Repeated
            // copies look like frames to the browser and inflate FPS metrics.
            if (frame == null || frame === lastSentFrame) {
                Thread.sleep(5L)
                continue
            }

            val partHeader = "--frame\r\n" +
                "Content-Type: image/jpeg\r\n" +
                "Content-Length: ${frame.jpeg.size}\r\n" +
                "X-Capture-Time-Unix-Ms: ${frame.capturedAtEpochMs}\r\n\r\n"
            output.write(partHeader.toByteArray(StandardCharsets.US_ASCII))
            output.write(frame.jpeg)
            output.write("\r\n".toByteArray(StandardCharsets.US_ASCII))
            output.flush()
            lastSentFrame = frame
        }
    }

    private fun writeResponse(
        output: java.io.OutputStream,
        status: String,
        contentType: String,
        body: ByteArray,
    ) {
        val headers = "HTTP/1.1 $status\r\n" +
            "Content-Type: $contentType\r\n" +
            "Content-Length: ${body.size}\r\n" +
            "Connection: close\r\n\r\n"
        output.write(headers.toByteArray(StandardCharsets.US_ASCII))
        output.write(body)
        output.flush()
    }
}
