package com.cyril.photobooth.cameraprobe

import android.app.Activity
import android.widget.Button
import android.widget.LinearLayout
import android.widget.SeekBar
import android.widget.TextView
import android.widget.Toast
import java.util.Locale

internal data class LensZoom(val minimum: Double, val maximum: Double, val current: Double)

/** Local owner control. Sliding prepares a value; apply changes the camera. */
internal class ZoomPanel(private val activity: Activity, private val state: () -> LensZoom?,
    private val busy: () -> Boolean, private val applyZoom: (Double, (Boolean) -> Unit) -> Unit) {
    val view = LinearLayout(activity).apply { orientation = LinearLayout.VERTICAL }
    private val label = TextView(activity)
    private val slider = SeekBar(activity).apply { max = ZoomScale.STEPS; contentDescription = "Zoom de la caméra" }
    private val apply = Button(activity).apply { text = "Appliquer le zoom" }
    private val reset = Button(activity).apply { text = "Revenir à 1×" }
    var draft: Double? = null
        private set
    private var pending = false
    private var generation = 0

    init {
        view.addView(label)
        view.addView(slider)
        listOf(apply, reset).forEach { CameraUi.button(it); view.addView(it) }
        slider.setOnSeekBarChangeListener(object : SeekBar.OnSeekBarChangeListener {
            override fun onProgressChanged(bar: SeekBar?, value: Int, fromUser: Boolean) {
                val current = state() ?: return
                if (fromUser) {
                    draft = ZoomScale.ratio(value, current.minimum, current.maximum)
                    showLabel(current)
                }
            }
            override fun onStartTrackingTouch(bar: SeekBar?) = Unit
            override fun onStopTrackingTouch(bar: SeekBar?) = Unit
        })
        apply.setOnClickListener { commit() }
        reset.setOnClickListener {
            val current = state() ?: return@setOnClickListener
            draft = 1.0.coerceIn(current.minimum, current.maximum)
            refresh()
            commit()
        }
        refresh()
    }

    fun refresh() {
        val current = state()
        val available = current != null && !pending
        slider.isEnabled = available && current!!.maximum > current.minimum
        apply.isEnabled = available
        reset.isEnabled = available
        if (current == null) { label.text = "Zoom : caméra indisponible"; return }
        draft = draft?.coerceIn(current.minimum, current.maximum)
        slider.progress = ZoomScale.progress(draft ?: current.current, current.minimum, current.maximum)
        showLabel(current)
    }

    private fun showLabel(current: LensZoom) {
        label.text = "Zoom appliqué : ${format(current.current)}×" +
            (draft?.let { " · sélection : ${format(it)}× (à appliquer)" } ?: "")
    }

    private fun commit() {
        if (pending) return
        if (busy()) {
            Toast.makeText(activity, "Attends la fin de la prise ou du réglage caméra.", Toast.LENGTH_LONG).show()
            return
        }
        val value = draft ?: state()?.current ?: return
        val run = generation
        pending = true
        refresh()
        applyZoom(value) { success ->
            if (run == generation) {
                pending = false
                if (success && draft == value) draft = null
                refresh()
                Toast.makeText(activity, if (success) "Zoom enregistré." else "Zoom non confirmé. Réessaie hors prise.", Toast.LENGTH_LONG).show()
            }
        }
    }

    fun clearDraft() { draft = null; refresh() }
    fun detach() { generation++; pending = false; draft = null }
    private fun format(value: Double) = String.format(Locale.FRANCE, "%.2f", value)
}
