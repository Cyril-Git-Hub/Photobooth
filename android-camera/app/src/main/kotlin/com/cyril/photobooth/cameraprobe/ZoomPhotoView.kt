package com.cyril.photobooth.cameraprobe

import android.content.Context
import android.graphics.Bitmap
import android.graphics.Matrix
import android.view.GestureDetector
import android.view.MotionEvent
import android.view.ScaleGestureDetector
import android.widget.ImageView
import kotlin.math.min

/** Fit, pinch, drag and double tap, without modifying or exporting the photo. */
internal class ZoomPhotoView(context: Context) : ImageView(context) {
    private val transform = Matrix()
    private var fittedScale = 1f
    private var zoom = 1f
    private var lastX = 0f
    private var lastY = 0f
    private val values = FloatArray(9)
    private val pinch = ScaleGestureDetector(context, object : ScaleGestureDetector.SimpleOnScaleGestureListener() {
        override fun onScale(detector: ScaleGestureDetector): Boolean {
            scaleTo((zoom * detector.scaleFactor).coerceIn(1f, 5f), detector.focusX, detector.focusY)
            return true
        }
    })
    private val taps = GestureDetector(context, object : GestureDetector.SimpleOnGestureListener() {
        override fun onDown(event: MotionEvent) = true
        override fun onDoubleTap(event: MotionEvent): Boolean {
            if (zoom > 1.05f) fitPhoto() else scaleTo(2.5f, event.x, event.y)
            return true
        }
        override fun onSingleTapConfirmed(event: MotionEvent): Boolean { performClick(); return true }
    })

    init {
        scaleType = ScaleType.MATRIX
        contentDescription = "Photo. Pincez pour zoomer, glissez pour déplacer, double-touchez pour agrandir ou ajuster."
    }

    fun showPhoto(bitmap: Bitmap) {
        setImageBitmap(bitmap)
        fitPhoto()
    }

    fun fitPhoto() {
        val image = drawable ?: return
        if (width <= 0 || height <= 0 || image.intrinsicWidth <= 0 || image.intrinsicHeight <= 0) return
        fittedScale = min(width.toFloat() / image.intrinsicWidth, height.toFloat() / image.intrinsicHeight)
        zoom = 1f
        transform.setScale(fittedScale, fittedScale)
        transform.postTranslate((width - image.intrinsicWidth * fittedScale) / 2,
            (height - image.intrinsicHeight * fittedScale) / 2)
        imageMatrix = transform
    }

    private fun scaleTo(target: Float, focusX: Float, focusY: Float) {
        transform.postScale(target / zoom, target / zoom, focusX, focusY)
        zoom = target
        clampPosition()
    }

    private fun clampPosition() {
        val image = drawable ?: return
        transform.getValues(values)
        val imageWidth = image.intrinsicWidth * fittedScale * zoom
        val imageHeight = image.intrinsicHeight * fittedScale * zoom
        val left = values[Matrix.MTRANS_X]
        val top = values[Matrix.MTRANS_Y]
        val correctedLeft = if (imageWidth <= width) (width - imageWidth) / 2 else left.coerceIn(width - imageWidth, 0f)
        val correctedTop = if (imageHeight <= height) (height - imageHeight) / 2 else top.coerceIn(height - imageHeight, 0f)
        transform.postTranslate(correctedLeft - left, correctedTop - top)
        imageMatrix = transform
    }

    override fun onSizeChanged(width: Int, height: Int, oldWidth: Int, oldHeight: Int) {
        super.onSizeChanged(width, height, oldWidth, oldHeight)
        fitPhoto()
    }

    override fun onTouchEvent(event: MotionEvent): Boolean {
        pinch.onTouchEvent(event)
        taps.onTouchEvent(event)
        when (event.actionMasked) {
            MotionEvent.ACTION_DOWN -> { lastX = event.x; lastY = event.y; parent?.requestDisallowInterceptTouchEvent(true) }
            MotionEvent.ACTION_MOVE -> {
                if (!pinch.isInProgress && event.pointerCount == 1) {
                    transform.postTranslate(event.x - lastX, event.y - lastY)
                    clampPosition()
                }
                lastX = event.x; lastY = event.y
            }
            MotionEvent.ACTION_POINTER_UP -> {
                val remaining = if (event.actionIndex == 0) 1 else 0
                lastX = event.getX(remaining); lastY = event.getY(remaining)
            }
            MotionEvent.ACTION_UP, MotionEvent.ACTION_CANCEL -> parent?.requestDisallowInterceptTouchEvent(false)
        }
        return true
    }

    override fun performClick(): Boolean { super.performClick(); return true }
}
