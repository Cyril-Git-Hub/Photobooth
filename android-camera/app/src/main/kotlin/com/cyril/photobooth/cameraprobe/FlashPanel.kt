package com.cyril.photobooth.cameraprobe

import android.app.AlertDialog
import android.content.SharedPreferences
import android.hardware.camera2.CameraCharacteristics
import android.hardware.camera2.CaptureRequest
import android.widget.Button
import android.widget.LinearLayout
import android.widget.TextView
import android.widget.Toast
import androidx.activity.ComponentActivity
import androidx.camera.camera2.interop.Camera2CameraInfo
import androidx.camera.core.Camera
import androidx.camera.core.ImageCapture
import org.json.JSONArray
import org.json.JSONObject

internal class FlashPanel(
    private val activity: ComponentActivity,
    private val preferences: SharedPreferences,
    private val blockedReason: (String) -> String?,
    private val changed: () -> Unit,
) {
    private var capture: ImageCapture? = null
    private var supported = false
    private var automatic = false
    private var preference: String? = null
    var mode: String = PhotoFlash.OFF
        private set
    val enabled: Boolean get() = mode != PhotoFlash.OFF
    private val button = Button(activity).apply { text = "Flash photo : caméra indisponible" }
    private val detail = TextView(activity).apply {
        text = "Éclair au moment des photos, photomatons et GIF. Avec le flash, la luminosité et les couleurs restent automatiques. La cadence des GIF peut ralentir."
    }
    val view = LinearLayout(activity).apply {
        orientation = LinearLayout.VERTICAL
        addView(button)
        addView(detail)
    }

    init { button.setOnClickListener { choose() }; refresh() }

    private fun choose() {
        val choices = PhotoFlash.choices(supported, automatic)
        AlertDialog.Builder(activity).setTitle("Flash photo")
            .setSingleChoiceItems(choices.map(PhotoFlash::label).toTypedArray(), choices.indexOf(mode)) { dialog, index ->
                dialog.dismiss()
                val value = choices[index]
                val reason = blockedReason(value)
                if (reason != null) {
                    Toast.makeText(activity, reason, Toast.LENGTH_LONG).show()
                } else if (apply(value)) {
                    preference?.let { preferences.edit().putString(it, mode).apply() }
                    Toast.makeText(activity, "Flash photo : ${PhotoFlash.label(mode)}.", Toast.LENGTH_SHORT).show()
                } else {
                    Toast.makeText(activity, "Réglage du flash non appliqué. Réessaie hors prise.", Toast.LENGTH_LONG).show()
                }
            }.setNegativeButton("Annuler", null).show()
    }

    private fun apply(value: String): Boolean {
        val current = capture ?: return false
        if (value !in PhotoFlash.choices(supported, automatic)) return false
        val applied = runCatching {
            current.flashMode = PhotoFlash.cameraMode(value)
            current.flashMode == PhotoFlash.cameraMode(value)
        }.getOrDefault(false)
        if (applied) mode = value
        refresh()
        changed()
        return applied
    }

    fun applySaved(value: String): Boolean {
        if (!apply(value)) return false
        preference?.let { preferences.edit().putString(it, mode).apply() }
        return true
    }

    fun detach() {
        capture = null
        supported = false
        automatic = false
        preference = null
        mode = PhotoFlash.OFF
        refresh()
        changed()
    }

    fun attach(camera: Camera?, imageCapture: ImageCapture?) {
        detach()
        capture = imageCapture
        supported = imageCapture != null && runCatching { camera?.cameraInfo?.hasFlashUnit() == true }.getOrDefault(false)
        val info = runCatching { camera?.cameraInfo?.let(Camera2CameraInfo::from) }.getOrNull()
        automatic = supported && runCatching {
            info?.getCameraCharacteristic(CameraCharacteristics.CONTROL_AE_AVAILABLE_MODES)
                ?.contains(CaptureRequest.CONTROL_AE_MODE_ON_AUTO_FLASH) == true
        }.getOrDefault(false)
        preference = info?.let { "photo_flash_${it.cameraId}" }
        val saved = preference?.let { preferences.getString(it, PhotoFlash.OFF) }
        val selected = PhotoFlash.restore(saved, supported, automatic)
        if (!apply(selected)) apply(PhotoFlash.OFF)
        refresh()
    }

    private fun refresh() {
        button.isEnabled = supported && capture != null
        button.text = if (!supported) "Flash photo : non disponible sur cette caméra" else
            "Flash photo : ${PhotoFlash.label(mode)}"
    }

    fun snapshot(): JSONObject = JSONObject().put("supported", supported).put("automaticSupported", automatic)
        .put("choices", JSONArray(PhotoFlash.choices(supported, automatic))).put("mode", mode)
        .put("applied", capture?.flashMode == PhotoFlash.cameraMode(mode))
}
