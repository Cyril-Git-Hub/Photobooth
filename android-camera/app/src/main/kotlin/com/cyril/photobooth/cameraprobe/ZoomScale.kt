package com.cyril.photobooth.cameraprobe

import kotlin.math.exp
import kotlin.math.ln
import kotlin.math.roundToInt

internal object ZoomScale {
    const val STEPS = 1000
    fun ratio(progress: Int, minimum: Double, maximum: Double): Double {
        require(minimum > 0 && maximum >= minimum && minimum.isFinite() && maximum.isFinite())
        return exp(ln(minimum) + progress.coerceIn(0, STEPS).toDouble() / STEPS * (ln(maximum) - ln(minimum)))
            .coerceIn(minimum, maximum)
    }
    fun progress(ratio: Double, minimum: Double, maximum: Double): Int {
        require(minimum > 0 && maximum >= minimum && minimum.isFinite() && maximum.isFinite())
        if (maximum == minimum) return 0
        return ((ln(ratio.coerceIn(minimum, maximum)) - ln(minimum)) / (ln(maximum) - ln(minimum)) * STEPS)
            .roundToInt().coerceIn(0, STEPS)
    }
}
