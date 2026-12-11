package com.cyril.photobooth.cameraprobe

internal data class TorchStatus(
    val supported: Boolean = false,
    val active: Boolean = false,
    val requested: Boolean = false,
    val observed: Boolean? = null,
    val pending: Boolean = false,
    val error: Boolean = false,
)

/** Session-only intent: survive CameraX rebinds, never persist an illuminated torch. */
internal class TorchSession(
    private val setTorch: (Boolean, (Boolean) -> Unit) -> Unit,
    private val changed: (TorchStatus) -> Unit,
) {
    var status = TorchStatus()
        private set
    private var revision = 0L

    private fun update(value: TorchStatus) { status = value; changed(value) }

    fun detach() {
        revision++
        update(TorchStatus(requested = status.requested))
    }

    fun attach(supported: Boolean) {
        revision++
        update(TorchStatus(supported = supported, requested = supported && status.requested))
    }

    fun observed(value: Boolean?) { update(status.copy(observed = value)) }

    fun opened() {
        if (status.active) return
        update(status.copy(active = true))
        if (status.supported && status.observed != status.requested) apply()
    }

    fun closed() {
        if (!status.active && !status.pending) return
        revision++
        update(status.copy(active = false, observed = null, pending = false, error = false))
    }

    fun change(enabled: Boolean, allowed: Boolean): Boolean {
        if (!allowed || !status.supported || !status.active || status.pending) return false
        update(status.copy(requested = enabled, error = false))
        if (status.observed != enabled) apply()
        return true
    }

    private fun apply() {
        val run = ++revision
        val enabled = status.requested
        update(status.copy(pending = true, error = false))
        setTorch(enabled) { success ->
            if (revision != run) return@setTorch
            update(status.copy(pending = false, error = !success,
                requested = if (success) enabled else status.observed == true))
        }
    }

    fun dispose() {
        revision++
        if (status.supported && status.active) setTorch(false) {}
        update(TorchStatus())
    }
}
