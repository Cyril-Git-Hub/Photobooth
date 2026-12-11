package com.cyril.photobooth.cameraprobe

/** Preserve explicit form edits while retaining fresh PC values for untouched fields. */
internal class RoutineProfileDraft {
    private val baseline = mutableMapOf<String, Any>()

    fun remember(fields: Set<String>, displayed: Map<String, Any>) {
        fields.forEach { key -> displayed[key]?.let { baseline[key] = it } }
    }

    fun values(current: Map<String, Any>, displayed: Map<String, Any>): Map<String, Any> =
        current.mapValues { (key, value) ->
            val edited = displayed[key]
            if (baseline.containsKey(key) && edited != null && edited != baseline[key]) edited else value
        }
}
