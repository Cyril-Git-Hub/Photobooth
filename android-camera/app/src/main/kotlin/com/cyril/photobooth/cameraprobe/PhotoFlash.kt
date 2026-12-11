package com.cyril.photobooth.cameraprobe

/** CameraX flash mode values; no manufacturer/model assumptions. */
internal object PhotoFlash {
    const val OFF = "off"
    const val AUTO = "auto"
    const val ON = "on"

    fun choices(supported: Boolean, automatic: Boolean): List<String> =
        if (!supported) listOf(OFF) else listOf(OFF) + (if (automatic) listOf(AUTO) else emptyList()) + ON

    fun restore(saved: String?, supported: Boolean, automatic: Boolean): String =
        saved?.takeIf { it in choices(supported, automatic) } ?: OFF

    fun cameraMode(choice: String): Int = when (choice) {
        AUTO -> 0
        ON -> 1
        OFF -> 2
        else -> error("Unknown photo flash mode")
    }

    fun label(choice: String): String = when (choice) {
        AUTO -> "Automatique"
        ON -> "À chaque photo"
        else -> "Désactivé"
    }

    fun sequenceLocksAllowed(choice: String): Boolean = choice == OFF
    fun torchChangeAllowed(choice: String, turningOn: Boolean): Boolean = !turningOn || choice == OFF
}
