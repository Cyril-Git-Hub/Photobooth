package com.cyril.photobooth.cameraprobe

import java.io.File

/** One store per process: activity recreation must not purge in-flight responses. */
internal object RemoteMediaDirectory {
    private var current: RecoveryStore? = null

    @Synchronized
    fun get(filesDirectory: File): RecoveryStore {
        current?.let { return it }
        return RecoveryStore(File(filesDirectory, "recoverable-media")).also { current = it }
    }
}
