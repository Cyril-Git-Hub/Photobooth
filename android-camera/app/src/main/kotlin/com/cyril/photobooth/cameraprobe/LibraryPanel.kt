package com.cyril.photobooth.cameraprobe

import android.app.Activity
import android.graphics.BitmapFactory
import android.view.View
import android.widget.*
import org.json.JSONObject
import org.json.JSONArray
import java.text.DateFormat
import java.util.Date
import java.util.concurrent.ExecutorService

/** Paged owner-only viewer. All network and image decoding runs off the UI thread. */
class LibraryPanel(
    private val activity: Activity,
    private val client: OwnerAdminClient,
    private val executor: ExecutorService,
    private val onError: (Throwable) -> Unit,
) {
    val view = LinearLayout(activity).apply { orientation = LinearLayout.VERTICAL }
    private val heading = TextView(activity).apply { textSize = 17f }
    private val rows = LinearLayout(activity).apply { orientation = LinearLayout.VERTICAL }
    private val previous = Button(activity).apply { text = "Page précédente" }
    private val next = Button(activity).apply { text = "Page suivante" }
    private val filter = Spinner(activity)
    private val search = EditText(activity).apply {
        hint = "Nom ou date d’événement (11/12/2026)"
        isSingleLine = true
        filters = arrayOf(android.text.InputFilter.LengthFilter(120))
        imeOptions = android.view.inputmethod.EditorInfo.IME_ACTION_SEARCH
    }
    private var eventQuery = ""
    private var mediaQuery = ""
    private var eventsOffset = 0
    private var selectedFilter = 0
    private var pageItems = JSONArray()
    private var pageTotal = 0
    private var pageKind = "all"
    private var pageQuery = ""
    private var eventId: String? = null
    private var eventName = ""
    private var offset = 0
    private var nextOffset: Int? = null
    @Volatile private var epoch = 0
    @Volatile private var closed = false
    private var loading = false
    private var viewer: MediaViewer? = null
    @Volatile private var thumbnailFailureRun = -1
    private val dp: Float get() = activity.resources.displayMetrics.density

    init {
        // Discard only this viewer's cache left by an interrupted process.
        activity.cacheDir.listFiles()?.filter { it.name.startsWith("owner-video-") && it.extension == "mp4" }
            ?.forEach { it.delete() }
        view.addView(TextView(activity).apply {
            text = "Lecture seule · fichiers conservés sur le PC. Les GIF sont présentés en image fixe."
        })
        view.addView(Button(activity).apply {
            text = "Voir / actualiser les événements"
            setOnClickListener {
                eventId = null; offset = eventsOffset
                search.setText(eventQuery)
                search.hint = "Nom ou date d’événement (11/12/2026)"
                load()
            }
            CameraUi.button(this, primary = true)
        })
        view.addView(search)
        val searchActions = LinearLayout(activity)
        for ((label, clear) in listOf("Rechercher" to false, "Effacer" to true)) {
            searchActions.addView(Button(activity).apply {
                text = label
                CameraUi.button(this)
                setOnClickListener { if (clear) search.text.clear(); applySearch() }
            }, LinearLayout.LayoutParams(0, -2, 1f))
        }
        view.addView(searchActions)
        search.setOnEditorActionListener { _, action, _ ->
            if (action == android.view.inputmethod.EditorInfo.IME_ACTION_SEARCH) { applySearch(); true } else false
        }
        view.addView(heading)
        filter.adapter = ArrayAdapter(activity, android.R.layout.simple_spinner_dropdown_item,
            listOf("Tous les médias", "Photos et GIF", "Vidéos"))
        filter.visibility = View.GONE
        filter.onItemSelectedListener = object : AdapterView.OnItemSelectedListener {
            override fun onNothingSelected(parent: AdapterView<*>?) {}
            override fun onItemSelected(parent: AdapterView<*>?, selected: View?, position: Int, id: Long) {
                if (selectedFilter != position) {
                    selectedFilter = position
                    if (eventId != null) { offset = 0; load() }
                }
            }
        }
        view.addView(filter)
        view.addView(rows)
        val navigation = LinearLayout(activity)
        navigation.addView(previous, LinearLayout.LayoutParams(0, -2, 1f))
        navigation.addView(next, LinearLayout.LayoutParams(0, -2, 1f))
        view.addView(navigation)
        previous.setOnClickListener { if (!loading) { offset = (offset - 12).coerceAtLeast(0); load() } }
        next.setOnClickListener { if (!loading) nextOffset?.let { offset = it; load() } }
        CameraUi.button(previous)
        CameraUi.button(next)
        previous.visibility = View.GONE
        next.visibility = View.GONE
    }

    private fun kind() = listOf("all", "photo", "video")[filter.selectedItemPosition.coerceAtLeast(0)]

    private fun applySearch() {
        if (eventId == null) eventQuery = search.text.toString().trim() else mediaQuery = search.text.toString().trim()
        offset = 0
        CameraUi.hideKeyboard(activity)
        load()
    }

    private fun mediaPath(event: String, pageOffset: Int, type: String, query: String) =
        "/events/$event/media?offset=$pageOffset&kind=$type&q=${android.net.Uri.encode(query)}"

    private fun load() {
        if (closed) return
        if (!client.connected) { onError(IllegalStateException("Appaire d'abord le PC.")); return }
        val run = ++epoch
        loading = true
        rows.removeAllViews()
        heading.text = "Chargement…"
        previous.isEnabled = false
        next.isEnabled = false
        val selected = eventId
        val requestedKind = kind()
        val requestedQuery = if (selected == null) eventQuery else mediaQuery
        val path = if (selected == null) "/events?offset=$offset&q=${android.net.Uri.encode(requestedQuery)}"
            else mediaPath(selected, offset, requestedKind, requestedQuery)
        executor.execute {
            if (closed || epoch != run) return@execute
            val result = runCatching { client.library(path) }
            activity.runOnUiThread {
                if (closed || epoch != run) return@runOnUiThread
                loading = false
                result.onSuccess { page ->
                    filter.visibility = if (selected == null) View.GONE else View.VISIBLE
                    val items = page.getJSONArray("items")
                    pageItems = items
                    pageTotal = page.optInt("total", items.length())
                    pageKind = requestedKind
                    pageQuery = requestedQuery
                    if (selected == null) eventsOffset = offset
                    heading.text = if (selected == null) "${pageTotal} événement(s) · page ${offset / 12 + 1}"
                        else "$eventName\n${page.optInt("total")} média(s) · page ${offset / 12 + 1}"
                    if (requestedQuery.isNotEmpty()) heading.append("\nRecherche : $requestedQuery")
                    if (items.length() == 0) rows.addView(TextView(activity).apply {
                        text = if (requestedQuery.isNotEmpty()) "Aucun résultat pour cette recherche." else if (selected == null) "Aucun événement enregistré." else
                            "Aucun média pour ce filtre. Les anciens résultats sans adresse mail ne sont pas indexés ; les nouvelles prises le sont."
                    })
                    for (index in 0 until items.length()) {
                        val item = items.getJSONObject(index)
                        if (selected == null) {
                            rows.addView(Button(activity).apply {
                                val preparation = item.optJSONObject("preparation")
                                val themeName = preparation?.optJSONObject("theme")?.optString("name")
                                val profileName = preparation?.optString("profileName")?.takeUnless { it == "null" }
                                text = item.getString("name") + (if (item.optBoolean("active")) " · en cours" else "") +
                                    (if (!themeName.isNullOrEmpty()) "\n$themeName · ${profileName ?: "réglages courants conservés"}" else "")
                                CameraUi.button(this)
                                setOnClickListener {
                                    eventId = item.getString("id"); eventName = item.getString("name")
                                    mediaQuery = ""
                                    search.text.clear()
                                    search.hint = "Nom dans le fichier (ex. Léa Martin)"
                                    offset = 0; load()
                                }
                            })
                        } else addMedia(selected, item, index, run)
                    }
                    nextOffset = if (page.isNull("nextOffset")) null else page.getInt("nextOffset")
                    previous.visibility = View.VISIBLE
                    next.visibility = View.VISIBLE
                    previous.isEnabled = offset > 0
                    next.isEnabled = nextOffset != null
                }.onFailure { heading.text = "Lecture indisponible · actualise pour réessayer"; onError(it) }
            }
        }
    }

    private fun addMedia(event: String, item: JSONObject, index: Int, run: Int) {
        val base = "/events/$event/media/${item.getString("id")}"
        val card = LinearLayout(activity).apply {
            orientation = LinearLayout.HORIZONTAL
            gravity = android.view.Gravity.CENTER_VERTICAL
            setPadding(0, (6 * dp).toInt(), 0, (6 * dp).toInt())
        }
        val image = ImageView(activity).apply {
            scaleType = ImageView.ScaleType.FIT_CENTER
            contentDescription = "Aperçu de ${item.getString("name")}"
        }
        card.addView(image, LinearLayout.LayoutParams((92 * dp).toInt(), (92 * dp).toInt()))
        card.addView(Button(activity).apply {
            val video = item.getString("kind") == "video"
            val date = DateFormat.getDateTimeInstance(DateFormat.SHORT, DateFormat.SHORT)
                .format(Date((item.optDouble("createdAt", 0.0) * 1000).toLong()))
            text = (if (video) "▶ Lire la vidéo" else "Ouvrir la photo") + "\n" + item.getString("name") + "\n" + date
            CameraUi.button(this)
            setOnClickListener { open(index) }
        }, LinearLayout.LayoutParams(0, -2, 1f))
        rows.addView(card)
        executor.execute {
            if (closed || epoch != run || thumbnailFailureRun == run) return@execute
            val result = runCatching { client.preview("$base/preview").let { BitmapFactory.decodeByteArray(it, 0, it.size) } }
            if (result.isFailure) thumbnailFailureRun = run
            activity.runOnUiThread {
                if (!closed && epoch == run) {
                    result.onSuccess { image.setImageBitmap(it) }.onFailure {
                        image.contentDescription = "Aperçu indisponible. Utilise Ouvrir pour réessayer."
                        if (it is OwnerAdminClient.AccessExpired) onError(it)
                    }
                }
            }
        }
    }

    private fun open(index: Int) {
        val selected = eventId ?: return
        CameraUi.hideKeyboard(activity)
        val type = pageKind
        val query = pageQuery
        viewer?.dismiss()
        viewer = MediaViewer(activity, client, executor, selected,
            { pageOffset -> mediaPath(selected, pageOffset, type, query) },
            pageItems, offset, pageTotal, onError).also { it.show(index) }
    }

    fun reset() {
        epoch++
        loading = false
        viewer?.dismiss()
        rows.removeAllViews()
        heading.text = ""
        eventId = null
        offset = 0
        eventsOffset = 0
        eventQuery = ""
        mediaQuery = ""
        search.text.clear()
        search.hint = "Nom ou date d’événement (11/12/2026)"
        pageItems = JSONArray()
        pageTotal = 0
        nextOffset = null
        filter.visibility = View.GONE
        previous.visibility = View.GONE
        next.visibility = View.GONE
    }

    fun dismissViewer() { viewer?.dismiss() }

    fun close() { closed = true; reset() }
}
