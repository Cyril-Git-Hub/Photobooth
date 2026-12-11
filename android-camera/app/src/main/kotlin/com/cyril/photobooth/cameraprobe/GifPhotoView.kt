package com.cyril.photobooth.cameraprobe

import android.content.Context
import android.graphics.BitmapFactory
import android.graphics.Canvas
import android.graphics.Movie
import android.os.SystemClock
import android.view.View

/** Platform GIF decoder also available on Android 8; no WebView or external player. */
@Suppress("DEPRECATION")
internal class GifPhotoView(context: Context, private val movie: Movie) : View(context) {
    private var playing = true
    private var elapsed = 0L
    private var started = SystemClock.uptimeMillis()

    init {
        // Movie's GIF drawing requires a software canvas on older Android versions.
        setLayerType(LAYER_TYPE_SOFTWARE, null)
        contentDescription = "GIF animé"
    }

    fun togglePlayback(): Boolean {
        val now = SystemClock.uptimeMillis()
        if (playing) elapsed += now - started else started = now
        playing = !playing
        invalidate()
        return playing
    }

    override fun onDraw(canvas: Canvas) {
        super.onDraw(canvas)
        val duration = movie.duration().coerceAtLeast(1)
        val time = elapsed + if (playing) SystemClock.uptimeMillis() - started else 0L
        movie.setTime((time % duration).toInt())
        val scale = minOf(width.toFloat() / movie.width(), height.toFloat() / movie.height())
        canvas.save()
        canvas.translate((width - movie.width() * scale) / 2f, (height - movie.height() * scale) / 2f)
        canvas.scale(scale, scale)
        movie.draw(canvas, 0f, 0f)
        canvas.restore()
        if (playing && isShown && windowVisibility == VISIBLE) postInvalidateOnAnimation()
    }

    companion object {
        /** Decode off the UI thread, bounding dimensions before allocating animation frames. */
        fun decode(bytes: ByteArray): Movie {
            val bounds = BitmapFactory.Options().apply { inJustDecodeBounds = true }
            BitmapFactory.decodeByteArray(bytes, 0, bytes.size, bounds)
            require(bounds.outWidth > 0 && bounds.outHeight > 0 &&
                bounds.outWidth.toLong() * bounds.outHeight <= 4_000_000) {
                "GIF trop grand pour la lecture animée sur ce téléphone."
            }
            return Movie.decodeByteArray(bytes, 0, bytes.size) ?: error("GIF illisible.")
        }
    }
}
