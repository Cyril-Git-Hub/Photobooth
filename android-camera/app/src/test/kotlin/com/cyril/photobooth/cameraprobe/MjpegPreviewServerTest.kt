package com.cyril.photobooth.cameraprobe

import java.net.ServerSocket
import java.util.concurrent.CountDownLatch
import java.util.concurrent.TimeUnit
import org.junit.Assert.*
import org.junit.Test

class MjpegPreviewServerTest {
    private fun server(port: Int) = MjpegPreviewServer(
        PreviewFrameStore(), {}, { _, _ -> }, {}, { _, _, _ -> }, port = port,
    )

    private fun start(server: MjpegPreviewServer) {
        val ready = CountDownLatch(1)
        var failure: String? = null
        server.start({ ready.countDown() }, { failure = it; ready.countDown() })
        assertTrue("Server did not start", ready.await(3, TimeUnit.SECONDS))
        assertNull(failure)
        assertTrue(server.isRunning)
    }

    @Test fun repeatedStartReusesTheListener() {
        val port = ServerSocket(0).use { it.localPort }
        val server = server(port)
        try {
            start(server)
            start(server)
            assertTrue(server.isRunning)
        } finally { server.close() }
        ServerSocket(port).use { assertTrue(it.isBound) }
    }

    @Test fun immediateStopAndRestartDoesNotLeakOrCloseTheNewListener() {
        val port = ServerSocket(0).use { it.localPort }
        val server = server(port)
        try {
            repeat(20) {
                server.start({}, { fail(it) })
                server.stop()
                assertFalse(server.isRunning)
            }
            start(server)
            start(server)
        } finally { server.close() }
        ServerSocket(port).use { assertTrue(it.isBound) }
    }

    @Test fun destroyedInstanceReleasesPortForReplacement() {
        val port = ServerSocket(0).use { it.localPort }
        val first = server(port)
        val replacement = server(port)
        try {
            start(first)
            first.close()
            start(replacement)
        } finally { first.close(); replacement.close() }
    }

    @Test fun occupiedPortFailsWithoutClaimingToBeRunningAndCanBeRetried() {
        val occupied = ServerSocket(0)
        val server = server(occupied.localPort)
        try {
            var failure: String? = null
            server.start({ fail("Occupied port accepted") }, { failure = it })
            assertNotNull(failure)
            assertFalse(server.isRunning)
            assertFalse(occupied.isClosed)
            occupied.close()
            start(server)
        } finally { occupied.close(); server.close() }
    }
}
