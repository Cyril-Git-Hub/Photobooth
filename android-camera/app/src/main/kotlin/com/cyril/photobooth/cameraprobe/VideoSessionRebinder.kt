package com.cyril.photobooth.cameraprobe

/** Rebuild all use cases together; always attempt the original session after a failure. */
internal class VideoSessionRebinder(
    private val bind: (String?) -> Unit,
    private val onRestoreFailure: (Exception) -> Unit,
) {
    private var active = false

    fun activate(orientation: String) {
        check(!active) { "Video session already active" }
        try {
            bind(orientation)
            active = true
        } catch (error: Exception) {
            try { bind(null) } catch (restore: Exception) { onRestoreFailure(restore) }
            throw error
        }
    }

    fun restore() {
        if (!active) return
        active = false
        try { bind(null) } catch (error: Exception) { onRestoreFailure(error) }
    }
}
