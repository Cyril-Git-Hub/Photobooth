package com.cyril.photobooth.cameraprobe

import android.app.Activity
import android.widget.*
import androidx.camera.core.ImageProxy
import androidx.camera.view.PreviewView
import com.google.zxing.BinaryBitmap
import com.google.zxing.MultiFormatReader
import com.google.zxing.BarcodeFormat
import com.google.zxing.DecodeHintType
import com.google.zxing.PlanarYUVLuminanceSource
import com.google.zxing.common.HybridBinarizer
import org.json.JSONObject
import java.util.concurrent.Executors
import java.util.concurrent.atomic.AtomicBoolean

/** Local owner tools. Credentials stay in memory and never share the camera token. */
class AdminPanel(
    private val activity: Activity,
    private val onScanFocus: (androidx.camera.core.MeteringPoint) -> Unit,
    private val canScan: () -> Boolean = { true },
    private val readCameraProfile: () -> JSONObject,
    private val applyCameraProfile: (JSONObject, (Result<String>) -> Unit) -> Unit,
    private val onScanChanged: (Boolean) -> Unit,
) {
    val view = ScrollView(activity)
    val scanPreview = PreviewView(activity).apply {
        implementationMode = PreviewView.ImplementationMode.COMPATIBLE
        scaleType = PreviewView.ScaleType.FIT_CENTER
        alpha = 0f
        background = CameraUi.shape(this, android.graphics.Color.rgb(22, 34, 56), false)
        clipToOutline = true
    }
    private val column = LinearLayout(activity).apply {
        orientation = LinearLayout.VERTICAL
        val padding = (16 * resources.displayMetrics.density).toInt()
        setPadding(padding, padding, padding, padding)
    }
    private val status = TextView(activity).apply {
        textSize = 17f
        accessibilityLiveRegion = android.view.View.ACCESSIBILITY_LIVE_REGION_POLITE
    }
    private val accessStatus = TextView(activity).apply { textSize = 14f }
    private var writesBlockedReason = ""
    private var preparationSnapshot: JSONObject? = null
    private val guestDirectory = GuestDirectoryPanel(activity) { body, success, failure ->
        if (pending || !ownerClient.connected) failure()
        else background(formGroups = emptySet(), afterSuccess = success, afterFailure = failure) { ownerClient.settings(body) }
    }
    private val refreshHandler = android.os.Handler(android.os.Looper.getMainLooper())
    private val refreshLoop = object : Runnable {
        override fun run() {
            if (closed) return
            if (view.isShown && activity.hasWindowFocus() && ownerClient.connected && !pending && !scanning) {
                background(formGroups = emptySet(), quiet = true) { ownerClient.settings() }
            }
            refreshHandler.postDelayed(this, 15000)
        }
    }
    private val link = EditText(activity).apply {
        hint = "Lien d'appairage (alternative au QR)"
        inputType = android.text.InputType.TYPE_CLASS_TEXT or android.text.InputType.TYPE_TEXT_VARIATION_PASSWORD
    }
    private val countdown = Spinner(activity)
    private val screensaver = Spinner(activity)
    private val segmentation = Spinner(activity)
    private val segmentationGroup = LinearLayout(activity).apply { orientation = LinearLayout.VERTICAL }
    private var segmentationBaseline: String? = null
    private val sound = Switch(activity).apply { text = "Sons activés" }
    private val volume = SeekBar(activity).apply { max = 100 }
    private val volumeLabel = TextView(activity)
    private val cameraSourceLabel = TextView(activity).apply { textSize = 15f }
    private val cameraSourceGroup = LinearLayout(activity).apply { orientation = LinearLayout.VERTICAL }
    private val cameraSource = Spinner(activity)
    private var cameraSourceBaseline: String? = null
    private val captureOptionsGroup = LinearLayout(activity).apply { orientation = LinearLayout.VERTICAL }
    private val poseCount = Spinner(activity)
    private val poseCountdown = Spinner(activity)
    private val mirror = Switch(activity).apply { text = "Image en miroir" }
    private val liveBackground = Switch(activity).apply { text = "Décor dans l'aperçu" }
    private var captureOptionsBaseline: JSONObject? = null
    private val eventLabel = TextView(activity).apply { textSize = 18f }
    private val serviceLabel = TextView(activity).apply { textSize = 16f }
    private val featureControls = linkedMapOf<String, Switch>()
    private val featureGroup = LinearLayout(activity).apply { orientation = LinearLayout.VERTICAL }
    private var featureBaseline: JSONObject? = null
    private var eventId = ""
    private var eventName = ""
    private var eventChangesAllowed = false
    private val settings = LinearLayout(activity).apply { orientation = LinearLayout.VERTICAL }
    private val executor = Executors.newSingleThreadExecutor()
    private val decoding = AtomicBoolean(false)
    @Volatile var scanning = false
        private set
    @Volatile private var closed = false
    private var lastScanAt = 0L
    private val ownerClient = OwnerAdminClient()
    var onBoothRequested: (() -> Unit)? = null
    private val savedSummary = TextView(activity).apply { textSize = 14f }
    private val preparation = TextView(activity).apply { textSize = 16f }
    private val pcScreen = Spinner(activity)
    private var screenNames = emptyList<String>()
    private var screenBaseline: String? = null
    private val profileDraft = RoutineProfileDraft()
    private val profiles = RoutineProfilesPanel(activity, { body -> request(body) }, { current ->
        val pcValues = current.keys().asSequence().associateWith { current.get(it) }
        JSONObject(profileDraft.values(pcValues, routineFormValues()))
    }, readCameraProfile, { body, camera -> recallCameraProfile(body, camera) })
    private val library = LibraryPanel(activity, ownerClient, executor) { error ->
        if (error is OwnerAdminClient.AccessExpired) {
            ownerClient.disconnect()
            libraryReset()
            settings.visibility = android.view.View.GONE
            setExpanded(connectionSection, true)
        }
        showNotice(connectionError(error))
    }
    private var pending = false
    private val buttons = mutableListOf<Button>()
    private val sectionHeaders = mutableMapOf<LinearLayout, Button>()
    private lateinit var connectionSection: LinearLayout

    init {
        view.addView(column)
        column.addView(CameraUi.hero(activity, "Administration", "Le photobooth à portée de main"))
        column.addView(status)
        column.addView(accessStatus)
        connectionSection = section(column, "Connexion au PC", true)
        connectionSection.addView(TextView(activity).apply {
            text = "Sur le PC, ouvre Administration → Caméra → Administration sur le téléphone. " +
                "Génère un QR puis scanne-le ici avec l'objectif arrière."
        })
        connectionSection.addView(scanPreview, LinearLayout.LayoutParams(-1, 1))
        scanPreview.setOnTouchListener { view, event ->
            if (scanning && event.action == android.view.MotionEvent.ACTION_UP) {
                view.performClick()
                onScanFocus(scanPreview.meteringPointFactory.createPoint(event.x, event.y))
            }
            scanning
        }
        button(connectionSection, "Scanner le QR du PC") {
            if (!scanning && !canScan()) {
                showNotice("Le scan sera disponible après l'initialisation de la caméra ou la fin de la vidéo.")
                return@button
            }
            setScanning(!scanning)
            status.text = if (scanning) "Cadre le QR entier avec sa bordure blanche. Touche l'image pour faire la mise au point. Retouche Scanner pour annuler."
                else "Scan annulé."
        }
        val manualConnection = section(connectionSection, "Saisir un lien manuellement")
        manualConnection.addView(link)
        button(manualConnection, "Appairer avec le lien") { pair(link.text.toString().trim()) }
        button(column, "Actualiser les réglages") { request(null) }
        column.addView(settings)
        settings.visibility = android.view.View.GONE
        val eventSection = section(settings, "Événement et suivi", true)
        eventSection.addView(eventLabel)
        eventSection.addView(preparation)
        button(eventSection, "Passer au mode photobooth") { onBoothRequested?.invoke() }
        eventSection.addView(serviceLabel)
        button(eventSection, "Réessayer les mails et sauvegardes") {
            android.app.AlertDialog.Builder(activity)
                .setTitle("Relancer les files ?")
                .setMessage("Le PC réessaiera les mails en échec et les copies en attente. Les services désactivés restent suspendus. Aucun fichier n'est supprimé.")
                .setNegativeButton("Annuler", null)
                .setPositiveButton("Réessayer") { _, _ -> request(JSONObject().put("operation", "retryServices")) }
                .show()
        }
        button(eventSection, "Démarrer un nouvel événement") { confirmEvent("eventStart") }
        button(eventSection, "Terminer l’événement actif") { confirmEvent("eventEnd") }
        section(settings, "Événements, photos et vidéos").addView(library.view)
        section(settings, "Invités, groupes et liste").addView(guestDirectory.view)
        section(settings, "Valeurs enregistrées sur le PC").addView(savedSummary)
        section(settings, "Profils de préparation").addView(profiles.view)
        val screenSection = section(settings, "Écran de la borne")
        screenSection.addView(TextView(activity).apply { text = "Choisis l'écran du PC qui accueille les invités. Ce choix s'applique au prochain lancement du photobooth." })
        screenSection.addView(pcScreen)
        button(screenSection, "Enregistrer l'écran de la borne") {
            val name = screenNames.getOrNull(pcScreen.selectedItemPosition)
            val expected = screenBaseline
            if (name != null && expected != null) {
                request(JSONObject().put("operation", "mainScreen").put("name", name).put("expected", expected))
            } else showNotice("Actualise d'abord les écrans disponibles sur le PC.")
        }
        section(settings, "Fonctions proposées aux invités").addView(featureGroup)
        for ((key, title) in listOf("gif" to "GIF animés", "challenges" to "Casting / Audition",
                "guestbook" to "Livre d'or vidéo", "mail" to "Envoi des photos par mail",
                "backup" to "Copie de sauvegarde", "slideshow" to "Diaporama sur le second écran")) {
            val control = Switch(activity).apply {
                text = title
                minimumHeight = (48 * resources.displayMetrics.density).toInt()
            }
            featureControls[key] = control
            featureGroup.addView(control)
        }
        featureGroup.addView(TextView(activity).apply {
            text = "Appliqué à l'accueil du photobooth. Désactiver les mails suspend les envois en attente sans les supprimer."
        })
        button(featureGroup, "Enregistrer les fonctions") {
            val baseline = featureBaseline
            if (baseline == null) {
                showNotice("Actualise d'abord les réglages du PC.")
            } else {
                val values = JSONObject()
                featureControls.forEach { (key, control) -> values.put(key, control.isChecked) }
                request(JSONObject().put("operation", "features").put("values", values)
                    .put("expected", JSONObject(baseline.toString())))
            }
        }
        val photoSection = section(settings, "Prise de vue et détourage")
        photoSection.addView(cameraSourceLabel)
        photoSection.addView(cameraSourceGroup)
        cameraSourceGroup.addView(TextView(activity).apply { text = "Caméra au prochain démarrage" })
        cameraSource.adapter = ArrayAdapter(activity, android.R.layout.simple_spinner_dropdown_item,
            listOf("Webcam", "Smartphone"))
        cameraSourceGroup.addView(cameraSource)
        cameraSourceGroup.addView(TextView(activity).apply {
            text = "Le changement s'applique après redémarrage du photobooth. L'adresse du smartphone se configure sur le PC."
        })
        button(cameraSourceGroup, "Enregistrer la caméra") {
            val expected = cameraSourceBaseline
            if (expected == null) {
                showNotice("Actualise d'abord les réglages du PC.")
            } else {
                request(JSONObject().put("operation", "cameraSource")
                    .put("source", if (cameraSource.selectedItemPosition == 0) "webcam" else "smartphone")
                    .put("expectedSource", expected))
            }
        }
        spinner(photoSection, "Décompte (secondes)", countdown, (1..10).toList())
        button(photoSection, "Enregistrer le décompte") {
            request(JSONObject().put("operation", "countdown").put("value", countdown.selectedItemPosition + 1))
        }
        photoSection.addView(captureOptionsGroup)
        spinner(captureOptionsGroup, "Nombre de poses photomaton", poseCount, (1..6).toList())
        spinner(captureOptionsGroup, "Décompte entre les poses (secondes)", poseCountdown, (1..10).toList())
        captureOptionsGroup.addView(mirror)
        captureOptionsGroup.addView(liveBackground)
        captureOptionsGroup.addView(TextView(activity).apply {
            text = "Ces options s'appliquent aux prochaines prises, à partir de l'accueil."
        })
        button(captureOptionsGroup, "Enregistrer les options photo") {
            val baseline = captureOptionsBaseline
            if (baseline == null) {
                showNotice("Actualise d'abord les réglages du PC.")
            } else {
                val values = JSONObject().put("poses", poseCount.selectedItemPosition + 1)
                    .put("betweenPoses", poseCountdown.selectedItemPosition + 1)
                    .put("mirror", mirror.isChecked).put("liveBackground", liveBackground.isChecked)
                request(JSONObject().put("operation", "captureOptions").put("values", values)
                    .put("expected", JSONObject(baseline.toString())))
            }
        }
        photoSection.addView(segmentationGroup)
        segmentationGroup.addView(TextView(activity).apply { text = "Détourage des photos"; textSize = 20f })
        segmentation.adapter = ArrayAdapter(activity, android.R.layout.simple_spinner_dropdown_item,
            listOf("Intelligence artificielle", "Fond vert"))
        segmentationGroup.addView(segmentation)
        segmentationGroup.addView(TextView(activity).apply {
            text = "Changement à l'accueil, caméra libérée. Pour le fond vert, la calibration reste sur le PC. Le traitement des photos est toujours réalisé par le PC."
        })
        button(segmentationGroup, "Enregistrer le détourage") {
            val expected = segmentationBaseline
            if (expected == null) {
                showNotice("Actualise d'abord les réglages du PC.")
            } else {
                request(JSONObject().put("operation", "segmentation")
                    .put("mode", if (segmentation.selectedItemPosition == 0) "ia" else "fond_vert")
                    .put("expectedMode", expected))
            }
        }
        val sleepSection = section(settings, "Écran de veille")
        spinner(sleepSection, "Nombre de photos de veille", screensaver, (1..20).toList())
        button(sleepSection, "Enregistrer la veille") {
            request(JSONObject().put("operation", "screensaver").put("value", screensaver.selectedItemPosition + 1))
        }
        val soundSection = section(settings, "Son")
        soundSection.addView(sound)
        soundSection.addView(volumeLabel)
        soundSection.addView(volume)
        volume.setOnSeekBarChangeListener(object : SeekBar.OnSeekBarChangeListener {
            override fun onProgressChanged(bar: SeekBar?, value: Int, user: Boolean) { volumeLabel.text = "Volume : $value %" }
            override fun onStartTrackingTouch(bar: SeekBar?) {}
            override fun onStopTrackingTouch(bar: SeekBar?) {}
        })
        button(soundSection, "Enregistrer le son") {
            request(JSONObject().put("operation", "sound").put("active", sound.isChecked).put("volume", volume.progress))
        }
        button(column, "Déconnecter cette administration") {
            setScanning(false)
            profiles.dismiss()
            ownerClient.disconnect()
            library.reset()
            guestDirectory.dismiss()
            accessStatus.text = ""
            settings.visibility = android.view.View.GONE
            setExpanded(connectionSection, true)
            status.text = "Déconnecté. Pour révoquer tous les accès, utilise le PC."
        }
        status.text = "Non appairé. Le rôle caméra ne donne pas les droits administrateur."
        CameraUi.polish(column)
        CameraUi.status(status)
        refreshHandler.postDelayed(refreshLoop, 15000)
    }

    private fun button(parent: LinearLayout, title: String, action: () -> Unit) {
        val button = Button(activity).apply { text = title; setOnClickListener { if (!pending) action() } }
        CameraUi.button(button, primary = title.startsWith("Enregistrer") || title.startsWith("Scanner") || title.startsWith("Appairer"),
            danger = title.startsWith("Déconnecter") || title.startsWith("Terminer"))
        buttons.add(button)
        parent.addView(button, LinearLayout.LayoutParams(-1, -2).apply {
            topMargin = (8 * activity.resources.displayMetrics.density).toInt()
        })
    }

    private fun section(parent: LinearLayout, title: String, expanded: Boolean = false): LinearLayout {
        val density = activity.resources.displayMetrics.density
        val card = LinearLayout(activity).apply {
            orientation = LinearLayout.VERTICAL
            background = CameraUi.shape(this)
        }
        parent.addView(card, LinearLayout.LayoutParams(-1, -2).apply { topMargin = (10 * density).toInt() })
        val content = LinearLayout(activity).apply {
            orientation = LinearLayout.VERTICAL
            val padding = (12 * density).toInt()
            setPadding(padding, 0, padding, padding)
        }
        val header = Button(activity).apply {
            tag = title
            isAllCaps = false
            textAlignment = android.view.View.TEXT_ALIGNMENT_VIEW_START
            minimumHeight = (52 * density).toInt()
            setOnClickListener {
                val expand = content.visibility != android.view.View.VISIBLE
                if (!expand && ::connectionSection.isInitialized && content === connectionSection && scanning) {
                    stopScanning()
                }
                setExpanded(content, expand)
            }
        }
        CameraUi.button(header)
        header.background = android.graphics.drawable.RippleDrawable(
            android.content.res.ColorStateList.valueOf(android.graphics.Color.argb(25, 37, 99, 235)),
            CameraUi.shape(header, stroke = false), null)
        card.addView(header)
        card.addView(content)
        sectionHeaders[content] = header
        setExpanded(content, expanded)
        return content
    }

    private fun setExpanded(content: LinearLayout, expanded: Boolean) {
        content.visibility = if (expanded) android.view.View.VISIBLE else android.view.View.GONE
        sectionHeaders[content]?.let { header ->
            header.text = "${if (expanded) "▾" else "▸"}  ${header.tag}"
            header.contentDescription = "${header.tag}, ${if (expanded) "développé" else "réduit"}"
        }
    }

    private fun setScanning(active: Boolean) {
        if (active) setExpanded(connectionSection, true)
        scanning = active
        scanPreview.alpha = if (active) 1f else 0f
        scanPreview.layoutParams = LinearLayout.LayoutParams(-1,
            if (active) (240 * activity.resources.displayMetrics.density).toInt() else 1)
        onScanChanged(active)
    }

    fun stopScanning() { setScanning(false) }
    fun pauseMedia() { library.dismissViewer(); guestDirectory.dismiss() }

    private fun spinner(parent: LinearLayout, title: String, field: Spinner, values: List<Int>) {
        parent.addView(TextView(activity).apply { text = title })
        field.adapter = ArrayAdapter(activity, android.R.layout.simple_spinner_dropdown_item, values)
        parent.addView(field)
    }

    private fun confirmEvent(operation: String) {
        if (!ownerClient.connected) {
            showNotice("Appaire d'abord le téléphone avec le QR du PC.")
            return
        }
        // Read live state before confirmation; the state loaded while the PC
        // pairing dialog was open must not leave the controls blocked forever.
        background(formGroups = emptySet(), afterSuccess = { showEventConfirmation(operation) }) {
            ownerClient.settings()
        }
    }

    private fun showEventConfirmation(operation: String) {
        if (writesBlockedReason.isNotEmpty()) {
            showNotice(writesBlockedReason)
            return
        }
        if (!eventChangesAllowed) {
            showNotice("Reviens à l'accueil du photobooth, ferme son administration sur le PC, puis touche Actualiser les réglages sur le téléphone.")
            return
        }
        if (operation == "eventEnd" && eventId.isEmpty()) {
            showNotice("Aucun événement actif à terminer.")
            return
        }
        if (operation == "eventStart") {
            preparationSnapshot?.takeIf { it.has("eventPreparation") }?.let { snapshot ->
                showEventPreparation(activity, snapshot) { body -> request(body) }
                return
            }
        }
        val expected = eventId
        android.app.AlertDialog.Builder(activity)
            .setTitle(if (operation == "eventStart") "Nouvel événement ?" else "Terminer l’événement ?")
            .setMessage(if (operation == "eventStart")
                (if (eventId.isEmpty()) "Les prochaines prises seront associées au nouvel événement."
                 else "L’événement « $eventName » sera clôturé. Les photos existantes sont conservées.")
                else "Terminer « $eventName » ? Les prochaines prises seront classées hors événement. Les fichiers sont conservés.")
            .setNegativeButton("Annuler", null)
            .setPositiveButton("Confirmer") { _, _ ->
                request(JSONObject().put("operation", operation).put("expectedEventId", expected))
            }.show()
    }

    /** Called on the existing CameraX analysis worker, before network preview encoding. */
    fun scan(image: ImageProxy) {
        if (!scanning || closed || android.os.SystemClock.elapsedRealtime() - lastScanAt < 300 || !decoding.compareAndSet(false, true)) return
        lastScanAt = android.os.SystemClock.elapsedRealtime()
        try {
            val plane = image.planes[0]
            val buffer = plane.buffer.duplicate()
            val offset = buffer.position()
            val width = image.width
            val height = image.height
            val bytes = ByteArray(width * height)
            for (row in 0 until height) {
                for (col in 0 until width) {
                    bytes[row * width + col] = buffer.get(offset + row * plane.rowStride + col * plane.pixelStride)
                }
            }
            val source = PlanarYUVLuminanceSource(bytes, width, height, 0, 0, width, height, false)
            val hints = mapOf<DecodeHintType, Any>(
                DecodeHintType.POSSIBLE_FORMATS to listOf(BarcodeFormat.QR_CODE),
                DecodeHintType.TRY_HARDER to true,
            )
            // TRY_HARDER and a second central crop help with screen reflections
            // and a small QR surrounded by unrelated PC interface elements.
            val reader = MultiFormatReader()
            val result = try {
                reader.decode(BinaryBitmap(HybridBinarizer(source)), hints).text
            } catch (_: com.google.zxing.ReaderException) {
                reader.reset()
                val side = minOf(width, height)
                val center = source.crop((width - side) / 2, (height - side) / 2, side, side)
                reader.decode(BinaryBitmap(HybridBinarizer(center)), hints).text
            }
            if (result.startsWith("photobooth-admin:")) {
                scanning = false
                activity.runOnUiThread {
                    if (!closed) {
                        setScanning(false)
                        if (!pending) pair(result)
                    }
                }
            }
        } catch (_: Exception) {
            // No QR in this frame. CameraX owns and closes the image in MainActivity.
        } finally {
            decoding.set(false)
        }
    }

    private fun showNotice(message: String) {
        status.text = message
        if (!closed && !activity.isFinishing && !activity.isDestroyed) {
            android.app.AlertDialog.Builder(activity)
                .setTitle("Administration du PC")
                .setMessage(message)
                .setPositiveButton("Compris", null)
                .show()
        }
    }

    private fun connectionError(error: Throwable): String = when (error) {
        is javax.net.ssl.SSLException -> "Connexion sécurisée refusée. Vérifie l'heure du PC et du téléphone, puis génère et scanne un nouveau QR."
        is java.net.SocketTimeoutException -> "Le PC ne répond pas dans le délai prévu. Vérifie le réseau puis actualise les réglages."
        is java.net.ConnectException, is java.net.UnknownHostException -> "PC injoignable. Vérifie le réseau et que l'accès mobile est activé dans l'administration PC."
        is org.json.JSONException -> "Réponse du PC incompatible. Vérifie que le photobooth et l'application Android sont à jour."
        else -> error.message ?: "Connexion impossible. Vérifie le réseau et l'accès mobile sur le PC."
    }

    private fun background(
        formGroups: Set<String>? = null,
        quiet: Boolean = false,
        afterSuccess: ((JSONObject) -> Unit)? = null,
        afterFailure: (() -> Unit)? = null,
        action: () -> JSONObject,
    ) {
        if (closed || pending) return
        pending = true
        profiles.setBusy(true)
        buttons.forEach { it.isEnabled = false }
        if (!quiet) status.text = "Communication avec le PC…"
        executor.execute {
            val result = runCatching { action() }
            activity.runOnUiThread {
                if (!closed) {
                    pending = false
                    profiles.setBusy(false)
                    buttons.forEach { it.isEnabled = true }
                    result.onSuccess {
                        showSettings(it, formGroups, quiet)
                        afterSuccess?.invoke(it)
                    }.onFailure {
                        afterFailure?.invoke()
                        val message = connectionError(it)
                        if (it is OwnerAdminClient.AccessExpired) {
                            profiles.dismiss()
                            ownerClient.disconnect()
                            library.reset()
                            guestDirectory.dismiss()
                            settings.visibility = android.view.View.GONE
                            setExpanded(connectionSection, true)
                        }
                        if (quiet) {
                            accessStatus.text = message
                            accessStatus.setTextColor(CameraUi.muted)
                        } else showNotice(message)
                    }
                }
            }
        }
    }

    private fun pair(value: String) {
        if (pending) return
        setScanning(false)
        ownerClient.disconnect()
        library.reset()
        guestDirectory.dismiss()
        accessStatus.text = ""
        settings.visibility = android.view.View.GONE
        link.text.clear()
        background { ownerClient.pair(value) }
    }

    private fun request(body: JSONObject?) {
        if (!ownerClient.connected) { showNotice("Appaire d'abord le téléphone avec le QR du PC."); return }
        setScanning(false)
        val group = body?.optString("operation")
        background(formGroups = if (group in setOf("profileApply", "eventPrepareStart")) null else group?.let { setOf(it) }) { ownerClient.settings(body) }
    }

    private fun recallCameraProfile(body: JSONObject, camera: JSONObject) {
        if (!ownerClient.connected || pending) return
        background(formGroups = emptySet(), afterSuccess = {
            pending = true
            profiles.setBusy(true)
            buttons.forEach { it.isEnabled = false }
            status.text = "Rappel des réglages caméra…"
            applyCameraProfile(camera) { result ->
                if (!closed) {
                    pending = false
                    profiles.setBusy(false)
                    buttons.forEach { it.isEnabled = true }
                    result.onSuccess { text ->
                        val notices = JSONObject(text).optJSONObject("profileResult")?.optJSONArray("notices")
                        showNotice(if (notices == null || notices.length() == 0) "Réglages caméra rappelés. Le déroulement reste inchangé."
                            else "Bilan du rappel caméra :\n" + (0 until notices.length()).joinToString("\n") { notices.getString(it) })
                    }.onFailure { showNotice(connectionError(it)) }
                }
            }
        }) { ownerClient.settings(body) }
    }

    private fun routineFormValues(): Map<String, Any> = linkedMapOf<String, Any>(
        "countdownSeconds" to countdown.selectedItemPosition + 1,
        "poses" to poseCount.selectedItemPosition + 1,
        "betweenPoses" to poseCountdown.selectedItemPosition + 1,
        "mirror" to mirror.isChecked, "liveBackground" to liveBackground.isChecked,
        "soundActive" to sound.isChecked, "soundVolume" to volume.progress,
    ).apply { featureControls.forEach { (key, control) -> put(key, control.isChecked) } }

    private fun showSettings(value: JSONObject, formGroups: Set<String>? = null, quiet: Boolean = false) {
        guestDirectory.update(value)
        preparationSnapshot = JSONObject(value.toString())
        val firstConnection = settings.visibility != android.view.View.VISIBLE
        val access = value.optJSONObject("access")
        writesBlockedReason = access?.optString("blockedReason", "") ?: ""
        val remaining = access?.optInt("sessionRemainingSeconds", 0) ?: 0
        profiles.show(value.optJSONObject("profiles"), writesBlockedReason)
        accessStatus.text = if (writesBlockedReason.isNotEmpty()) writesBlockedReason else
            "PC connecté · accès propriétaire${if (remaining > 0) " · ${((remaining + 59) / 60)} min restantes" else ""}"
        accessStatus.setTextColor(if (writesBlockedReason.isNotEmpty()) android.graphics.Color.rgb(146, 90, 15)
                                 else android.graphics.Color.rgb(15, 118, 110))
        val refreshAll = firstConnection || formGroups == null
        if (refreshAll || "mainScreen" in formGroups.orEmpty()) {
            screenBaseline = value.optString("mainScreen", "auto")
            val screens = value.optJSONArray("availableScreens")
            screenNames = if (screens == null) emptyList() else (0 until screens.length()).map { screens.getJSONObject(it).getString("name") }
            val labels = if (screens == null) emptyList() else (0 until screens.length()).map { screens.getJSONObject(it).getString("label") }
            pcScreen.adapter = ArrayAdapter(activity, android.R.layout.simple_spinner_dropdown_item, labels)
            pcScreen.setSelection(screenNames.indexOf(screenBaseline).coerceAtLeast(0))
        }
        if (refreshAll || "segmentation" in formGroups.orEmpty()) {
            segmentationBaseline = value.optJSONObject("segmentation")?.optString("mode")
            segmentationGroup.visibility = if (segmentationBaseline != null) android.view.View.VISIBLE else android.view.View.GONE
            segmentation.setSelection(if (segmentationBaseline == "fond_vert") 1 else 0)
        }
        if (refreshAll || "captureOptions" in formGroups.orEmpty()) {
            captureOptionsBaseline = value.optJSONObject("captureOptions")
            captureOptionsGroup.visibility = if (captureOptionsBaseline != null) android.view.View.VISIBLE else android.view.View.GONE
            captureOptionsBaseline?.let { options ->
                poseCount.setSelection(options.optInt("poses", 4) - 1)
                poseCountdown.setSelection(options.optInt("betweenPoses", 2) - 1)
                mirror.isChecked = options.optBoolean("mirror", true)
                liveBackground.isChecked = options.optBoolean("liveBackground", true)
            }
        }
        if (refreshAll || "features" in formGroups.orEmpty()) {
            featureBaseline = value.optJSONObject("features")
            featureGroup.visibility = if (featureBaseline != null) android.view.View.VISIBLE else android.view.View.GONE
            featureControls.forEach { (key, control) ->
                control.isChecked = featureBaseline?.optBoolean(key, false) ?: false
                control.isEnabled = key != "backup" || value.optBoolean("backupConfigured", false)
            }
            featureControls["backup"]?.text = if (value.optBoolean("backupConfigured", false)) "Copie de sauvegarde"
                else "Sauvegarde — dossier à configurer sur le PC"
        }
        val cameraSettings = value.optJSONObject("camera")
        if (refreshAll || "cameraSource" in formGroups.orEmpty()) {
            cameraSourceBaseline = cameraSettings?.optString("source")?.takeIf { it == "webcam" || it == "smartphone" }
            cameraSourceGroup.visibility = if (cameraSettings?.optBoolean("mobileSelectionSupported") == true && cameraSourceBaseline != null)
                android.view.View.VISIBLE else android.view.View.GONE
            cameraSource.setSelection(if (cameraSourceBaseline == "smartphone") 1 else 0)
        }
        val source = cameraSettings?.optString("activeSource", "")
        val savedSource = cameraSettings?.optString("source", "")
        cameraSourceLabel.text = when (source) {
            "webcam" -> "Cam\u00e9ra utilis\u00e9e par le PC : webcam."
            "smartphone" -> "Cam\u00e9ra utilis\u00e9e par le PC : smartphone."
            else -> "Source cam\u00e9ra active du PC indisponible."
        }
        val event = value.optJSONObject("event")
        eventId = event?.optString("id", "") ?: ""
        eventName = event?.optString("name", "Aucun événement actif") ?: "Événements indisponibles"
        eventChangesAllowed = event?.optBoolean("changesAllowed", false) ?: false
        val eventPreparation = event?.optJSONObject("preparation")
        val eventTheme = eventPreparation?.optJSONObject("theme")?.optString("name")
        val eventProfile = eventPreparation?.optJSONObject("profile")?.optString("name")
        eventLabel.text = eventName + (if (!eventTheme.isNullOrEmpty())
            "\nChoix au démarrage : $eventTheme · ${eventProfile ?: "réglages courants conservés"}" else "") +
            if (eventChangesAllowed) "" else "\nChangement possible à l'accueil du photobooth uniquement."
        preparation.text = (if (eventId.isEmpty()) "○ Démarre un événement pour classer les prochaines prises." else "✓ Classement dans l’événement actif.") +
            "\nCaméra PC : ${if (source == "smartphone") "smartphone" else if (source == "webcam") "webcam" else "inconnue"}." +
            (if (source != savedSource) "\n○ Changement de caméra enregistré : redémarre le PC pour l'appliquer." else "") +
            "\nVérifie le cadrage sur le PC avant de passer au mode photobooth. L'accès Admin et la connexion caméra sont indépendants."
        val storedAudio = value.getJSONObject("sound")
        val storedOptions = value.optJSONObject("captureOptions")
        savedSummary.text = "Décompte : ${value.getInt("countdownSeconds")} s · Veille : ${value.getInt("screensaverPhotoCount")} photos" +
            "\nSon : ${if (storedAudio.getBoolean("active")) "activé" else "désactivé"} · ${storedAudio.getInt("volume")} %" +
            (storedOptions?.let { "\nPhotomaton : ${it.optInt("poses")} poses · ${it.optInt("betweenPoses")} s entre poses" } ?: "") +
            "\nCaméra au prochain démarrage : $savedSource" +
            "\nÉcran au prochain démarrage : ${value.optString("mainScreen", "auto")}" +
            "\nLes autres réglages enregistrés prennent effet sur les prochaines prises."
        val services = value.optJSONObject("services")
        val mail = services?.optJSONObject("mail")
        val backup = services?.optJSONObject("backup")
        serviceLabel.text = if (mail != null && backup != null) {
            val mailState = when {
                !mail.optBoolean("enabled") -> "désactivé"
                !mail.optBoolean("configured") -> "non configuré"
                mail.isNull("online") -> "connexion non encore vérifiée"
                mail.optBoolean("online") -> "connexion disponible"
                else -> "connexion indisponible"
            }
            "Mails : $mailState\n${mail.optInt("pending")} en attente · ${mail.optInt("sent")} envoyés · ${mail.optInt("failed")} en échec\n" +
                (if (backup.optBoolean("enabled"))
                    "Sauvegarde : ${backup.optInt("pending")} en attente · ${backup.optInt("copied")} copiés" +
                        if (backup.optBoolean("hasError")) " · erreur signalée sur le PC" else ""
                 else "Sauvegarde désactivée")
        } else ""
        if (refreshAll || "countdown" in formGroups.orEmpty()) countdown.setSelection(value.getInt("countdownSeconds") - 1)
        if (refreshAll || "screensaver" in formGroups.orEmpty()) screensaver.setSelection(value.getInt("screensaverPhotoCount") - 1)
        if (refreshAll || "sound" in formGroups.orEmpty()) {
            val audio = value.getJSONObject("sound")
            sound.isChecked = audio.getBoolean("active")
            volume.progress = audio.getInt("volume")
            volumeLabel.text = "Volume : ${volume.progress} %"
        }
        val displayedProfileValues = routineFormValues()
        val profileFields = if (refreshAll) displayedProfileValues.keys else buildSet {
            if ("countdown" in formGroups.orEmpty()) add("countdownSeconds")
            if ("captureOptions" in formGroups.orEmpty()) addAll(listOf("poses", "betweenPoses", "mirror", "liveBackground"))
            if ("sound" in formGroups.orEmpty()) addAll(listOf("soundActive", "soundVolume"))
            if ("features" in formGroups.orEmpty()) addAll(featureControls.keys)
        }
        profileDraft.remember(profileFields, displayedProfileValues)
        settings.visibility = android.view.View.VISIBLE
        if (firstConnection) {
            CameraUi.hideKeyboard(activity)
            setExpanded(connectionSection, false)
            view.post { view.smoothScrollTo(0, 0) }
        }
        if (!quiet) {
            val operation = value.optJSONObject("applied")?.optString("operation")
            val confirmation = when (operation) {
                "eventStart" -> "Nouvel événement démarré sur le PC."
                "eventPrepareStart" -> "Événement démarré : thème et déroulement appliqués. Le rappel caméra reste séparé."
                "eventEnd" -> "Événement terminé. Les prochaines prises seront classées hors événement."
                "features" -> "Fonctions enregistrées et appliquées sur le PC."
                "segmentation" -> "Mode de détourage enregistré sur le PC."
                "countdown" -> "Décompte enregistré sur le PC."
                "screensaver" -> "Écran de veille enregistré sur le PC."
                "sound" -> "Réglages sonores enregistrés et appliqués sur le PC."
                "cameraSource" -> "Caméra enregistrée. Redémarre le photobooth sur le PC pour l'appliquer."
                "captureOptions" -> "Options photo enregistrées sur le PC."
                "retryServices" -> "Nouvel essai demandé au PC. Consulte les compteurs pour suivre le résultat."
                "mainScreen" -> "Écran enregistré. Relance le photobooth sur le PC pour l'appliquer."
                "profileCreate", "profileUpdate" -> "Profil enregistré sur le PC."
                "profileApply" -> "Profil appliqué aux prochaines prises."
                "profileCameraSave" -> "Réglages caméra associés au profil."
                "profileCameraCheck" -> "Rappel caméra autorisé par le PC."
                "personSave" -> "Fiche et groupes enregistrés sur le PC."
                "personDelete" -> "Fiche supprimée. Anciens événements et médias conservés."
                "groupSave" -> "Groupe enregistré. Les listes d'événements restent inchangées."
                "groupDelete" -> "Groupe supprimé. Personnes et listes d'événements conservées."
                "eventGuest", "eventGuestsCompose" -> "Liste de l'événement mise à jour."
                "directoryRead" -> "Invités lus sur le PC."
                "directoryImport" -> "Import des invités terminé."
                else -> "Réglages lus sur le PC. Enregistre chaque rubrique après modification."
            }
            status.text = confirmation
            if (operation != null) Toast.makeText(activity, confirmation, Toast.LENGTH_LONG).show()
        }
    }

    fun close() {
        closed = true
        guestDirectory.close()
        profiles.dismiss()
        library.close()
        refreshHandler.removeCallbacks(refreshLoop)
        scanning = false
        ownerClient.close()
        executor.shutdownNow()
    }

    private fun libraryReset() { library.reset() }
}
