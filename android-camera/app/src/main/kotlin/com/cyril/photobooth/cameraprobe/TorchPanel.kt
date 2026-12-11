package com.cyril.photobooth.cameraprobe

import android.widget.LinearLayout
import android.widget.Switch
import android.widget.TextView
import android.widget.Toast
import androidx.activity.ComponentActivity
import androidx.camera.core.Camera
import androidx.camera.core.CameraState
import androidx.camera.core.TorchState
import androidx.core.content.ContextCompat
import androidx.lifecycle.Observer
import org.json.JSONObject

internal class TorchPanel(
    private val activity: ComponentActivity,
    private val blockedReason: (Boolean) -> String?,
    private val report: (String) -> Unit,
) {
    private var camera: Camera? = null
    private var torchObserver: Observer<Int>? = null
    private var cameraObserver: Observer<CameraState>? = null
    private var rendering = false
    private val toggle = Switch(activity).apply { text = "Torche d'appoint" }
    private val label = TextView(activity)
    val view = LinearLayout(activity).apply {
        orientation = LinearLayout.VERTICAL
        addView(toggle)
        addView(label)
        addView(TextView(activity).apply {
            text = "Lumière continue pour l'aperçu, les photos et les vidéos. Éteinte à chaque nouvelle ouverture de l'application."
        })
    }
    private val session = TorchSession(
        setTorch = { enabled, done ->
            val current = camera
            val future = runCatching { current?.cameraControl?.enableTorch(enabled) }.getOrNull()
            if (future == null) done(false) else future.addListener({
                done(runCatching { future.get() }.isSuccess)
            }, ContextCompat.getMainExecutor(activity))
        },
        changed = { render(it) },
    )
    val illuminatingOrPending: Boolean get() = session.status.let { it.requested || it.observed == true || it.pending }

    init {
        toggle.setOnCheckedChangeListener { _, checked ->
            if (rendering) return@setOnCheckedChangeListener
            val reason = blockedReason(checked)
            if (!session.change(checked, reason == null)) {
                render(session.status)
                Toast.makeText(activity, reason ?: "Torche indisponible pour le moment.",
                    Toast.LENGTH_LONG).show()
            }
        }
        render(session.status)
    }

    private fun render(state: TorchStatus) {
        rendering = true
        toggle.isChecked = state.requested
        toggle.isEnabled = state.supported && state.active && !state.pending
        rendering = false
        val observed = when (state.observed) { true -> "allumée"; false -> "éteinte"; null -> "état non confirmé" }
        label.text = when {
            !state.supported -> "Torche non disponible sur cette caméra."
            !state.active -> "Torche : caméra en pause."
            state.pending -> if (state.requested) "Torche : allumage…" else "Torche : extinction…"
            state.error -> "Torche $observed · modification refusée."
            state.observed != state.requested -> "Torche $observed · demande non confirmée."
            else -> "Torche $observed."
        }
        if (state.error) report("Torche : modification non appliquée ; état $observed.")
    }

    fun detach() {
        val info = camera?.cameraInfo
        torchObserver?.let { info?.torchState?.removeObserver(it) }
        cameraObserver?.let { info?.cameraState?.removeObserver(it) }
        torchObserver = null
        cameraObserver = null
        camera = null
        session.detach()
    }

    fun attach(current: Camera?) {
        detach()
        if (current == null) return
        camera = current
        session.attach(runCatching { current.cameraInfo.hasFlashUnit() }.getOrDefault(false))
        torchObserver = Observer { value ->
            session.observed(when (value) { TorchState.ON -> true; TorchState.OFF -> false; else -> null })
        }
        cameraObserver = Observer { value ->
            if (value.type == CameraState.Type.OPEN) session.opened() else session.closed()
        }
        current.cameraInfo.torchState.observe(activity, torchObserver!!)
        current.cameraInfo.cameraState.observe(activity, cameraObserver!!)
    }

    fun snapshot(): JSONObject {
        val state = session.status
        return JSONObject().put("supported", state.supported).put("active", state.active)
            .put("requested", state.requested).put("pending", state.pending).put("error", state.error)
            .put("state", if (!state.supported) "unavailable" else when (state.observed) {
                true -> "on"; false -> "off"; null -> "unknown"
            })
    }

    fun close() {
        session.dispose()
        detach()
    }
}
