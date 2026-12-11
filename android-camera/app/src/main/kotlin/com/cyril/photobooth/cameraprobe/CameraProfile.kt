package com.cyril.photobooth.cameraprobe

import kotlin.math.abs
import kotlin.math.roundToInt

internal data class CameraProfileValues(val zoom: Double, val exposureEv: Double, val antiBanding: String,
                                      val flash: String, val sequenceConsistency: Boolean) {
    init {
        require(zoom.isFinite() && zoom in 0.1..100.0 && exposureEv.isFinite() && exposureEv in -100.0..100.0)
        require(antiBanding in setOf("auto", "50hz", "60hz") && flash in setOf("off", "auto", "on"))
    }
}

internal data class CameraProfileLimits(val zoomMin: Double, val zoomMax: Double, val exposureSupported: Boolean,
    val exposureMin: Int, val exposureMax: Int, val exposureStep: Double, val antiBanding: Set<String>,
    val flash: Set<String>, val sequenceSupported: Boolean, val torchOnOrPending: Boolean)

internal data class CameraProfilePlan(val steps: List<Pair<String, String>>, val notices: List<String>) {
    companion object {
        fun build(values: CameraProfileValues, limits: CameraProfileLimits): CameraProfilePlan {
            val steps = mutableListOf<Pair<String, String>>()
            val notices = mutableListOf<String>()
            val zoom = values.zoom.coerceIn(limits.zoomMin, limits.zoomMax)
            steps += "zoom" to zoom.toString()
            if (abs(zoom - values.zoom) > .001) notices += "Zoom adapté aux limites de cette caméra : ${zoom}×."
            if (limits.exposureSupported && limits.exposureStep > 0) {
                val index = (values.exposureEv / limits.exposureStep).roundToInt().coerceIn(limits.exposureMin, limits.exposureMax)
                steps += "exposure" to index.toString()
                if (abs(index * limits.exposureStep - values.exposureEv) > .01)
                    notices += "Exposition adaptée au pas et aux limites de cette caméra."
            } else if (abs(values.exposureEv) > .01) notices += "Correction d'exposition indisponible : automatique conservé."
            val banding = values.antiBanding.takeIf { it in limits.antiBanding } ?: "auto"
            if (banding != values.antiBanding) notices += "Anti-scintillement demandé indisponible : retour automatique."
            steps += "antiBanding" to banding
            val flash = values.flash.takeIf { it in limits.flash } ?: "off"
            if (flash != values.flash) notices += "Flash demandé indisponible : désactivé."
            if (flash != "off" && limits.torchOnOrPending) {
                notices += "Flash non rappelé : éteins d'abord la torche manuellement."
            } else steps += "flash" to flash
            val sequence = values.sequenceConsistency && limits.sequenceSupported
            if (values.sequenceConsistency && !sequence) notices += "Stabilité des séries indisponible : automatique conservé."
            steps += "sequenceConsistency" to sequence.toString()
            if (sequence && flash != "off") notices += "Avec le flash, la stabilité des séries reste temporairement automatique."
            return CameraProfilePlan(steps, notices)
        }
    }
}

/** Execute once, preserve confirmed partial results, and stop if the camera binding changes. */
internal class CameraProfileRunner(private val plan: CameraProfilePlan, private val valid: () -> Boolean,
    private val execute: (String, String, (Boolean) -> Unit) -> Unit,
    private val done: (List<String>, List<String>) -> Unit) {
    private val applied = mutableListOf<String>()
    private val notices = plan.notices.toMutableList()
    private var index = 0
    private var finished = false
    fun start() { advance() }
    private fun advance() {
        if (finished) return
        if (!valid()) {
            notices += "Caméra interrompue : les réglages restants n'ont pas été rappelés."
            finish()
        } else if (index >= plan.steps.size) finish()
        else {
            val (key, value) = plan.steps[index++]
            var completed = false
            val completion: (Boolean) -> Unit = { success ->
                if (!completed && !finished) {
                    completed = true
                    val label = mapOf("zoom" to "zoom", "exposure" to "exposition", "antiBanding" to "anti-scintillement",
                        "flash" to "flash", "sequenceConsistency" to "stabilité des séries")[key] ?: "caméra"
                    if (success) applied += key else notices += "Réglage non confirmé : $label."
                    advance()
                }
            }
            try { execute(key, value, completion) } catch (_: Exception) { completion(false) }
        }
    }
    private fun finish() { finished = true; done(applied.toList(), notices.toList()) }
}
