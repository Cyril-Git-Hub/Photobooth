package com.cyril.photobooth.cameraprobe

import android.content.Context
import android.content.Intent
import android.content.IntentFilter
import android.os.BatteryManager
import android.os.Build
import android.os.PowerManager
import org.json.JSONObject

/** Observations only. Battery temperature is not the camera/sensor temperature. */
object DeviceHealth {
    fun sample(context: Context): JSONObject {
        val battery = context.registerReceiver(null, IntentFilter(Intent.ACTION_BATTERY_CHANGED))
        val level = battery?.getIntExtra(BatteryManager.EXTRA_LEVEL, -1) ?: -1
        val scale = battery?.getIntExtra(BatteryManager.EXTRA_SCALE, -1) ?: -1
        val temperature = battery?.getIntExtra(BatteryManager.EXTRA_TEMPERATURE, Int.MIN_VALUE) ?: Int.MIN_VALUE
        val power = context.getSystemService(Context.POWER_SERVICE) as PowerManager
        return JSONObject().apply {
            put("sampledAtUnixMs", System.currentTimeMillis())
            put("manufacturer", Build.MANUFACTURER)
            put("model", Build.MODEL)
            put("androidRelease", Build.VERSION.RELEASE)
            put("sdkInt", Build.VERSION.SDK_INT)
            put("appVersion", context.packageManager.getPackageInfo(context.packageName, 0).versionName ?: "inconnue")
            put("batteryPercent", if (scale > 0 && level >= 0) (100 * level / scale).coerceIn(0, 100) else JSONObject.NULL)
            put("plugged", battery?.let { it.getIntExtra(BatteryManager.EXTRA_PLUGGED, 0) != 0 } ?: JSONObject.NULL)
            put("batteryTemperatureC", if (temperature != Int.MIN_VALUE) temperature / 10.0 else JSONObject.NULL)
            put("thermalStatus", if (Build.VERSION.SDK_INT >= 29) power.currentThermalStatus else JSONObject.NULL)
            put("storageAvailableBytes", context.filesDir.usableSpace)
        }
    }

    fun warnings(value: JSONObject): List<String> = buildList {
        if (!value.isNull("batteryPercent") && value.optInt("batteryPercent") <= 15 && !value.optBoolean("plugged")) {
            add("Batterie faible : branchez le t\u00e9l\u00e9phone.")
        }
        if (!value.isNull("thermalStatus") && value.optInt("thermalStatus", -1) >= 3) {
            add("Temp\u00e9rature de l'appareil \u00e9lev\u00e9e : v\u00e9rifiez son refroidissement.")
        }
        if (!value.isNull("storageAvailableBytes") && value.optLong("storageAvailableBytes", Long.MAX_VALUE) < 512L * 1024 * 1024) {
            add("Stockage faible : lib\u00e9rez de l'espace sur le t\u00e9l\u00e9phone.")
        }
    }

    fun describe(value: JSONObject): String {
        val battery = if (value.isNull("batteryPercent")) "inconnue" else "${value.optInt("batteryPercent")} %"
        val temperature = if (value.isNull("batteryTemperatureC")) "inconnue" else "${value.optDouble("batteryTemperatureC")} °C"
        val thermal = when (value.optInt("thermalStatus", -1)) {
            0 -> "normal"; 1 -> "léger"; 2 -> "modéré"; 3 -> "élevé"
            4 -> "critique"; 5 -> "urgence"; 6 -> "arrêt imminent"; else -> "non exposé"
        }
        return "${value.optString("manufacturer")} ${value.optString("model")} · Android ${value.optString("androidRelease")}\n" +
            "Caméra Photobooth ${value.optString("appVersion")}\n" +
            "Batterie : $battery · ${if (value.isNull("plugged")) "alimentation inconnue" else if (value.optBoolean("plugged")) "branché" else "sur batterie"}\n" +
            "Température batterie : $temperature · état thermique Android : $thermal\n" +
            "Stockage disponible : ${value.optLong("storageAvailableBytes") / (1024 * 1024)} Mo"
    }
}
