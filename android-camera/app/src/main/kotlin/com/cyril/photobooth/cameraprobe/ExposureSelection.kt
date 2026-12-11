package com.cyril.photobooth.cameraprobe

/** A selected value belongs to the profile even before it is applied to the camera. */
internal class ExposureSelection {
    var selected: Int? = null
        private set
    fun select(index: Int) { selected = index }
    fun value(actual: Int, minimum: Int, maximum: Int) = (selected ?: actual).coerceIn(minimum, maximum)
    fun confirmed(index: Int) { if (selected == index) selected = null }
    fun clear() { selected = null }
}
