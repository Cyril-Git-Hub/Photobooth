package com.cyril.photobooth.cameraprobe

import android.content.Context
import android.content.res.ColorStateList
import android.graphics.Color
import android.graphics.Typeface
import android.graphics.drawable.GradientDrawable
import android.graphics.drawable.RippleDrawable
import android.view.View
import android.view.ViewGroup
import android.widget.*

/** Native visual vocabulary. No bitmap assets, fixed screen dimensions or remote fonts. */
object CameraUi {
    val ink = Color.rgb(22, 34, 56)
    val muted = Color.rgb(96, 112, 137)
    val blue = Color.rgb(37, 99, 235)
    val background = Color.rgb(243, 246, 251)
    private val border = Color.rgb(215, 225, 238)
    private fun dp(view: View, value: Int) = (value * view.resources.displayMetrics.density).toInt()

    fun hideKeyboard(activity: android.app.Activity) {
        val focus = activity.currentFocus ?: return
        (activity.getSystemService(Context.INPUT_METHOD_SERVICE) as android.view.inputmethod.InputMethodManager)
            .hideSoftInputFromWindow(focus.windowToken, 0)
        focus.clearFocus()
    }

    fun shape(view: View, color: Int = Color.WHITE, stroke: Boolean = true, radius: Int = 16) =
        GradientDrawable().apply {
            setColor(color)
            cornerRadius = dp(view, radius).toFloat()
            if (stroke) setStroke(dp(view, 1).coerceAtLeast(1), border)
        }

    fun button(view: Button, primary: Boolean = false, danger: Boolean = false) {
        val color = when { danger -> Color.rgb(185, 48, 66); primary -> blue; else -> ink }
        view.isAllCaps = false
        view.textSize = 15f
        view.typeface = Typeface.create("sans-serif-medium", Typeface.NORMAL)
        view.minHeight = dp(view, 52)
        view.minimumHeight = dp(view, 52)
        view.setPadding(dp(view, 16), dp(view, 12), dp(view, 16), dp(view, 12))
        view.setTextColor(ColorStateList(arrayOf(intArrayOf(-android.R.attr.state_enabled), intArrayOf()),
            intArrayOf(Color.rgb(148, 163, 184), if (primary) Color.WHITE else color)))
        val base = shape(view, if (primary) blue else Color.WHITE, !primary, 14)
        view.background = RippleDrawable(ColorStateList.valueOf(Color.argb(35, 37, 99, 235)), base, null)
        view.elevation = if (primary) dp(view, 1).toFloat() else 0f
        view.setTag(R.id.camera_ui_styled, true)
    }

    fun navigation(view: Button, selected: Boolean, icon: Int) {
        button(view)
        view.setTextColor(if (selected) blue else muted)
        view.background = RippleDrawable(ColorStateList.valueOf(Color.argb(30, 37, 99, 235)),
            shape(view, if (selected) Color.rgb(229, 238, 255) else Color.WHITE, false, 12), null)
        view.setPadding(dp(view, 4), dp(view, 8), dp(view, 4), dp(view, 8))
        view.textSize = 12f
        view.isSelected = selected
        view.setCompoundDrawablesWithIntrinsicBounds(0, icon, 0, 0)
        view.compoundDrawableTintList = ColorStateList.valueOf(if (selected) blue else muted)
        view.compoundDrawablePadding = dp(view, 4)
    }

    fun hero(context: Context, title: String, subtitle: String): View {
        val row = LinearLayout(context).apply {
            gravity = android.view.Gravity.CENTER_VERTICAL
            setPadding(0, dp(this, 8), 0, dp(this, 16))
        }
        row.addView(ImageView(context).apply {
            setImageResource(R.drawable.ic_camera)
            setPadding(dp(this, 12), dp(this, 12), dp(this, 12), dp(this, 12))
            background = shape(this, Color.rgb(229, 238, 255), false, 18)
            importantForAccessibility = View.IMPORTANT_FOR_ACCESSIBILITY_NO
        }, LinearLayout.LayoutParams(dp(row, 52), dp(row, 52)).apply { marginEnd = dp(row, 12) })
        val labels = LinearLayout(context).apply { orientation = LinearLayout.VERTICAL }
        labels.addView(TextView(context).apply { text = title; textSize = 25f })
        labels.addView(TextView(context).apply {
            text = subtitle; textSize = 13f; setTextColor(muted); setTag(R.id.camera_ui_styled, true)
        })
        row.addView(labels, LinearLayout.LayoutParams(0, -2, 1f))
        return row
    }

    fun status(view: TextView, dark: Boolean = false) {
        view.textSize = if (dark) 21f else 15f
        view.typeface = Typeface.create("sans-serif-medium", Typeface.NORMAL)
        view.setTextColor(if (dark) Color.WHITE else ink)
        view.background = shape(view, if (dark) Color.rgb(22, 34, 56) else Color.WHITE, !dark, 20)
        view.setPadding(dp(view, 20), dp(view, 20), dp(view, 20), dp(view, 20))
        view.setTag(R.id.camera_ui_styled, true)
    }

    fun polish(view: View) {
        if (view.getTag(R.id.camera_ui_styled) != true) {
            when (view) {
                is Switch -> {
                    view.textSize = 15f
                    view.setTextColor(ink)
                    view.minimumHeight = dp(view, 52)
                    view.setPadding(0, dp(view, 8), 0, dp(view, 8))
                }
                is Button -> button(view)
                is EditText -> {
                    view.textSize = 14f
                    view.setTextColor(ink)
                    view.setHintTextColor(muted)
                    view.background = shape(view, Color.WHITE)
                    view.setPadding(dp(view, 14), dp(view, 12), dp(view, 14), dp(view, 12))
                    view.minimumHeight = dp(view, 52)
                }
                is TextView -> {
                    val heading = view.textSize >= android.util.TypedValue.applyDimension(
                        android.util.TypedValue.COMPLEX_UNIT_SP, 20f, view.resources.displayMetrics)
                    view.setTextColor(if (heading) ink else muted)
                    view.setLineSpacing(0f, 1.15f)
                    if (heading) {
                        view.typeface = Typeface.create("sans-serif-medium", Typeface.NORMAL)
                    }
                    view.setPadding(view.paddingLeft, maxOf(view.paddingTop, dp(view, 4)),
                        view.paddingRight, maxOf(view.paddingBottom, dp(view, 8)))
                }
                is Spinner -> {
                    view.minimumHeight = dp(view, 52)
                    view.backgroundTintList = ColorStateList.valueOf(blue)
                    view.setPadding(dp(view, 12), 0, dp(view, 12), 0)
                }
            }
        }
        if (view is ViewGroup && view !is Spinner) {
            for (index in 0 until view.childCount) polish(view.getChildAt(index))
        }
    }
}
