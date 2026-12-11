package com.cyril.photobooth.cameraprobe

/** Camera2 values, independent of manufacturer and of the Android runtime for testing. */
internal object AntiBanding {
    const val AUTO = "auto"
    fun choices(modes: Set<Int>): List<String> = listOf(AUTO) +
        listOf("50hz", "60hz").filter { captureMode(it) in modes }

    fun restore(saved: String?, modes: Set<Int>): String =
        saved?.takeIf { it in choices(modes) } ?: AUTO

    fun captureMode(choice: String): Int = when (choice) {
        "50hz" -> 1
        "60hz" -> 2
        AUTO -> 3
        else -> error("Unknown anti-banding choice")
    }

    fun requestMode(choice: String, modes: Set<Int>): Int? =
        captureMode(restore(choice, modes)).takeIf { it in modes }

    fun label(choice: String, modes: Set<Int>): String = when (choice) {
        "50hz" -> "50 Hz"
        "60hz" -> "60 Hz"
        else -> if (3 in modes) "Automatique" else "Réglage du téléphone"
    }
}
