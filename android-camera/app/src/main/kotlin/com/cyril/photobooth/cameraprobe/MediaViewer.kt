package com.cyril.photobooth.cameraprobe

import android.app.Activity
import android.app.Dialog
import android.graphics.BitmapFactory
import android.graphics.Color
import android.view.Gravity
import android.view.View
import android.widget.*
import androidx.core.view.ViewCompat
import androidx.core.view.WindowCompat
import androidx.core.view.WindowInsetsCompat
import org.json.JSONArray
import org.json.JSONObject
import java.io.File
import java.text.DateFormat
import java.util.Date
import java.util.concurrent.ExecutorService

/** Full-screen, paged owner viewer. The list underneath retains its filters and scroll. */
internal class MediaViewer(
    private val activity: Activity,
    private val client: OwnerAdminClient,
    private val executor: ExecutorService,
    private val eventId: String,
    private val pagePath: (Int) -> String,
    initialItems: JSONArray,
    initialOffset: Int,
    initialTotal: Int,
    private val onError: (Throwable) -> Unit,
) {
    private val dialog = Dialog(activity, android.R.style.Theme_Material_Light_NoActionBar)
    private val root = LinearLayout(activity).apply {
        orientation = LinearLayout.VERTICAL
        setBackgroundColor(Color.rgb(15, 23, 42))
    }
    private val title = TextView(activity).apply {
        textSize = 17f; setTextColor(Color.WHITE)
        maxLines = 2
        ellipsize = android.text.TextUtils.TruncateAt.END
    }
    private val position = TextView(activity).apply { textSize = 14f; setTextColor(Color.LTGRAY) }
    private val surface = FrameLayout(activity)
    private val notice = TextView(activity).apply { textSize = 16f; gravity = Gravity.CENTER; setTextColor(Color.WHITE) }
    private val previous = Button(activity).apply { text = "Précédent" }
    private val next = Button(activity).apply { text = "Suivant" }
    private val fit = Button(activity).apply { text = "Ajuster la photo"; visibility = View.GONE }
    private var items = initialItems
    private var offset = initialOffset
    private var total = initialTotal
    private var selected = initialOffset
    @Volatile private var closed = false
    @Volatile private var requestEpoch = 0
    private var player: VideoView? = null
    private var currentFile: File? = null

    init {
        root.addView(title)
        root.addView(position)
        root.addView(surface, LinearLayout.LayoutParams(-1, 0, 1f))
        root.addView(fit)
        val navigation = LinearLayout(activity)
        navigation.addView(previous, LinearLayout.LayoutParams(0, -2, 1f))
        navigation.addView(next, LinearLayout.LayoutParams(0, -2, 1f))
        root.addView(navigation)
        val close = Button(activity).apply { text = "Retour à la liste"; setOnClickListener { dismiss() } }
        root.addView(close)
        listOf(previous, next, fit, close).forEach { CameraUi.button(it) }
        previous.setOnClickListener { if (selected > 0) select(selected - 1) }
        next.setOnClickListener { if (selected + 1 < total) select(selected + 1) }
        dialog.setContentView(root)
        dialog.setOnDismissListener {
            closed = true
            requestEpoch++
            clearPlayback()
        }
        ViewCompat.setOnApplyWindowInsetsListener(root) { view, insets ->
            val safe = insets.getInsets(WindowInsetsCompat.Type.systemBars() or WindowInsetsCompat.Type.displayCutout())
            val padding = (12 * activity.resources.displayMetrics.density).toInt()
            view.setPadding(padding + safe.left, padding + safe.top, padding + safe.right, padding + safe.bottom)
            insets
        }
    }

    fun show(indexInPage: Int) {
        dialog.show()
        dialog.window?.let {
            it.setLayout(-1, -1)
            WindowCompat.setDecorFitsSystemWindows(it, false)
            WindowCompat.getInsetsController(it, root).isAppearanceLightStatusBars = false
        }
        ViewCompat.requestApplyInsets(root)
        select(offset + indexInPage)
    }

    private fun clearPlayback() {
        player?.stopPlayback()
        player = null
        currentFile?.delete()
        currentFile = null
        surface.removeAllViews()
        fit.visibility = View.GONE
        fit.setOnClickListener(null)
    }

    private fun select(target: Int) {
        if (closed || target !in 0 until total) return
        val run = ++requestEpoch
        clearPlayback()
        selected = target
        previous.isEnabled = false
        next.isEnabled = false
        title.text = "Chargement du média…"
        position.text = "${selected + 1} / $total"
        notice.text = "Lecture depuis le PC…"
        surface.addView(notice, FrameLayout.LayoutParams(-1, -1))
        if (target >= offset && target < offset + items.length()) {
            loadMedia(items.getJSONObject(target - offset), run)
        } else {
            val requestedOffset = target / 12 * 12
            executor.execute {
                if (!active(run)) return@execute
                val result = runCatching { client.library(pagePath(requestedOffset)) }
                activity.runOnUiThread {
                    if (!active(run)) return@runOnUiThread
                    result.onSuccess { page ->
                        val newItems = page.getJSONArray("items")
                        if (target - requestedOffset !in 0 until newItems.length()) {
                            fail(IllegalStateException("La liste a changé sur le PC. Reviens à la liste et actualise."), run)
                        } else {
                            items = newItems
                            offset = requestedOffset
                            total = page.optInt("total", total)
                            loadMedia(items.getJSONObject(target - offset), run)
                        }
                    }.onFailure { fail(it, run) }
                }
            }
        }
    }

    private fun active(run: Int) = !closed && requestEpoch == run

    private fun loadMedia(item: JSONObject, run: Int) {
        val video = item.getString("kind") == "video"
        val gif = item.getString("kind") == "gif"
        val base = "/events/$eventId/media/${item.getString("id")}"
        title.text = item.getString("name")
        val date = DateFormat.getDateTimeInstance(DateFormat.SHORT, DateFormat.SHORT)
            .format(Date((item.optDouble("createdAt", 0.0) * 1000).toLong()))
        position.text = "${selected + 1} / $total · $date" + if (gif) " · GIF animé" else ""
        previous.isEnabled = selected > 0
        next.isEnabled = selected + 1 < total
        executor.execute {
            if (!active(run)) return@execute
            var file: File? = null
            var animation: android.graphics.Movie? = null
            val result = runCatching {
                if (video) {
                    file = File.createTempFile("owner-video-", ".mp4", activity.cacheDir)
                    client.video("$base/file", file!!) { !active(run) }
                    null
                } else if (gif) {
                    try {
                        animation = GifPhotoView.decode(client.animation("$base/file") { !active(run) })
                        null
                    } catch (error: Exception) {
                        if (error is java.util.concurrent.CancellationException || error is OwnerAdminClient.AccessExpired) throw error
                        // Older PC versions and oversized animations retain the existing still preview.
                        client.preview("$base/preview?large=1") { !active(run) }.let {
                            BitmapFactory.decodeByteArray(it, 0, it.size) ?: error("Image illisible.")
                        }
                    }
                } else client.preview("$base/preview?large=1") { !active(run) }.let {
                    BitmapFactory.decodeByteArray(it, 0, it.size) ?: error("Image illisible.")
                }
            }
            activity.runOnUiThread {
                if (!active(run)) { file?.delete(); return@runOnUiThread }
                result.onSuccess { bitmap ->
                    surface.removeAllViews()
                    if (video) {
                        currentFile = file
                        val display = VideoView(activity)
                        player = display
                        surface.addView(display, FrameLayout.LayoutParams(-1, -1, Gravity.CENTER))
                        val controls = MediaController(activity)
                        controls.setAnchorView(display)
                        display.setMediaController(controls)
                        display.setOnPreparedListener { it.isLooping = false; display.start() }
                        display.setOnErrorListener { _, _, _ ->
                            fail(IllegalStateException("Ce format vidéo ne peut pas être lu sur ce téléphone."), run)
                            true
                        }
                        display.setVideoPath(file!!.absolutePath)
                    } else if (animation != null) {
                        val display = GifPhotoView(activity, animation!!)
                        surface.addView(display, FrameLayout.LayoutParams(-1, -1))
                        fit.text = "Mettre le GIF en pause"
                        fit.visibility = View.VISIBLE
                        fit.setOnClickListener {
                            fit.text = if (display.togglePlayback()) "Mettre le GIF en pause" else "Lire le GIF"
                        }
                    } else {
                        if (gif) position.text = "${selected + 1} / $total · $date · GIF, aperçu fixe (animation indisponible)"
                        val photo = ZoomPhotoView(activity)
                        surface.addView(photo, FrameLayout.LayoutParams(-1, -1))
                        photo.showPhoto(bitmap!!)
                        fit.text = "Ajuster la photo"
                        fit.visibility = View.VISIBLE
                        fit.setOnClickListener { photo.fitPhoto() }
                    }
                }.onFailure { file?.delete(); fail(it, run) }
            }
        }
    }

    private fun fail(error: Throwable, run: Int) {
        if (!active(run)) return
        clearPlayback()
        notice.text = "Lecture indisponible. Passe au média suivant ou reviens à la liste."
        surface.addView(notice, FrameLayout.LayoutParams(-1, -1))
        previous.isEnabled = selected > 0
        next.isEnabled = selected + 1 < total
        if (error !is java.util.concurrent.CancellationException) onError(error)
    }

    fun dismiss() { dialog.dismiss() }
}
