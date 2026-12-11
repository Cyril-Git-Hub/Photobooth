package com.cyril.photobooth.cameraprobe

import org.json.JSONObject

internal object CameraProfileJson {
    private val keys = setOf("zoom", "exposureEv", "antiBanding", "flash", "sequenceConsistency")
    fun parse(value: JSONObject): CameraProfileValues {
        require(value.keys().asSequence().toSet() == keys) { "Contenu caméra invalide." }
        require(value.get("zoom") is Number && value.get("exposureEv") is Number &&
            value.get("sequenceConsistency") is Boolean && value.get("antiBanding") is String && value.get("flash") is String)
        return CameraProfileValues(value.getDouble("zoom"), value.getDouble("exposureEv"),
            value.getString("antiBanding"), value.getString("flash"), value.getBoolean("sequenceConsistency"))
    }
    fun snapshot(settings: JSONObject): JSONObject {
        check(settings.optBoolean("antiBandingApplied") && !settings.optBoolean("antiBandingPending") &&
            settings.getJSONObject("flash").optBoolean("applied") && !settings.optBoolean("cameraProfileApplying")) {
            "Attends la confirmation des réglages caméra avant de les associer au profil."
        }
        return JSONObject().put("zoom", if (settings.has("profileDraftZoom")) settings.getDouble("profileDraftZoom") else settings.getDouble("zoom"))
            .put("exposureEv", if (settings.has("profileDraftExposureEv")) settings.getDouble("profileDraftExposureEv")
                else settings.getDouble("exposure") * settings.getDouble("exposureStep"))
            .put("antiBanding", settings.getString("antiBanding"))
            .put("flash", settings.getJSONObject("flash").getString("mode"))
            .put("sequenceConsistency", settings.getBoolean("sequenceConsistencyEnabled"))
            .also { parse(it) }
    }
    fun plan(value: JSONObject, settings: JSONObject): CameraProfilePlan {
        fun strings(key: String) = settings.getJSONArray(key).let { array -> (0 until array.length()).map { array.getString(it) }.toSet() }
        val flash = settings.getJSONObject("flash").getJSONArray("choices")
        val torch = settings.getJSONObject("torch")
        return CameraProfilePlan.build(parse(value), CameraProfileLimits(
            settings.getDouble("zoomMin"), settings.getDouble("zoomMax"), settings.getBoolean("exposureSupported"),
            settings.getInt("exposureMin"), settings.getInt("exposureMax"), settings.getDouble("exposureStep"),
            strings("antiBandingChoices"), (0 until flash.length()).map { flash.getString(it) }.toSet(),
            settings.getBoolean("sequenceConsistencySupported"),
            torch.optBoolean("requested") || torch.optBoolean("pending") || torch.optString("state") == "on"))
    }
    fun summary(value: JSONObject): String {
        val values = parse(value)
        return "Zoom : ${values.zoom}× · Exposition : ${values.exposureEv} EV\n" +
            "Anti-scintillement : ${values.antiBanding} · Flash : ${PhotoFlash.label(values.flash)}\n" +
            "Stabilité des séries : ${if (values.sequenceConsistency) "activée" else "désactivée"}"
    }
}
