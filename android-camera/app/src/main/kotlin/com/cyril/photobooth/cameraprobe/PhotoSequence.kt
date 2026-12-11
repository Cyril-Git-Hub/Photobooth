package com.cyril.photobooth.cameraprobe

/** Main-thread coordinator. Only a sequence owns a temporary AE/AWB lock. */
internal class PhotoSequence(
    private val now: () -> Long,
    private val later: (Long, () -> Unit) -> Unit,
    private val converged: () -> Boolean,
    private val setLocked: (Boolean, (Boolean) -> Unit) -> Unit,
    private val report: (String) -> Unit,
) {
    var activeId: String? = null
        private set
    var phase = "automatic"
        private set
    val locked: Boolean get() = phase == "locked"
    private var revision = 0L
    private var heartbeat = 0L
    private var ready: ((Boolean) -> Unit)? = null
    private val ended = LinkedHashMap<String, Boolean>()

    fun prepare(id: String?, enabled: Boolean, supported: Boolean, complete: (Boolean) -> Unit) {
        if (id == null) {
            activeId?.let(::end)
            complete(true)
            return
        }
        if (id in ended) {
            // After a long interruption keep taking ordinary photos; a canceled
            // request, or an old request during another series, must stay canceled.
            complete(ended[id] == true && activeId == null)
            return
        }
        if (id == activeId) {
            touch(id)
            complete(true)
            return
        }
        activeId?.let(::end)
        activeId = id
        val run = ++revision
        touch(id)
        if (!enabled || !supported) { complete(true); return }
        phase = "settling"
        ready = complete
        val deadline = now() + 800L
        fun settled() {
            if (run != revision) return
            if (converged()) {
                phase = "locking"
                fun finish(success: Boolean) {
                    if (run != revision || phase != "locking") return
                    phase = if (success) "locked" else "automatic"
                    if (!success) {
                        setLocked(false) {}
                        report("Stabilité séquence non confirmée ; poursuite en automatique.")
                    }
                    val callback = ready
                    ready = null
                    callback?.invoke(true)
                }
                setLocked(true, ::finish)
                later(800L) { finish(false) }
            } else if (now() >= deadline) {
                phase = "automatic"
                report("Mesure non stabilisée ; séquence conservée en automatique.")
                val callback = ready
                ready = null
                callback?.invoke(true)
            } else later(50L, ::settled)
        }
        settled()
    }

    private fun touch(id: String) {
        val beat = ++heartbeat
        later(90_000L) {
            if (activeId == id && beat == heartbeat) {
                close(id, automaticAfterExpiry = true)
                report("Réglages de séquence libérés après interruption.")
            }
        }
    }

    fun end(id: String) = close(id, automaticAfterExpiry = false)

    private fun close(id: String, automaticAfterExpiry: Boolean) {
        ended[id] = automaticAfterExpiry // Cancellation may arrive before the first photo.
        while (ended.size > 32) ended.remove(ended.keys.first())
        if (activeId != id) return // An old release cannot unlock a newer sequence.
        activeId = null
        revision++
        heartbeat++
        val callback = ready
        ready = null
        val needsRelease = phase != "automatic"
        phase = "automatic"
        if (needsRelease) setLocked(false) {}
        callback?.invoke(false)
    }

    fun finished(id: String?, last: Boolean, success: Boolean) {
        if (id != null && (last || !success)) end(id)
    }

    fun reset() { activeId?.let(::end) }
}
