package com.cyril.photobooth.cameraprobe

import android.app.Activity
import android.app.AlertDialog
import android.view.View
import android.widget.*
import org.json.JSONObject

/** PC-owned profiles with explicit form edits; saving never applies them to the booth. */
internal class RoutineProfilesPanel(
    private val activity: Activity,
    private val submit: (JSONObject) -> Unit,
    private val draftValues: (JSONObject) -> JSONObject,
    private val cameraSettings: () -> JSONObject,
    private val recallCamera: (JSONObject, JSONObject) -> Unit,
) {
    val view = LinearLayout(activity).apply { orientation = LinearLayout.VERTICAL }
    private val note = TextView(activity).apply { textSize = 15f }
    private val choice = Spinner(activity)
    private val details = TextView(activity).apply { textSize = 15f }
    private val create = Button(activity).apply { text = "Créer depuis les réglages affichés" }
    private val update = Button(activity).apply { text = "Mettre à jour le profil sélectionné" }
    private val apply = Button(activity).apply { text = "Appliquer le déroulement du profil" }
    private val cameraDetails = TextView(activity).apply { textSize = 15f }
    private val saveCamera = Button(activity).apply { text = "Associer les réglages caméra actuels" }
    private val applyCamera = Button(activity).apply { text = "Rappeler les réglages caméra du profil" }
    private var cameraSupported = false
    private var profiles = emptyList<JSONObject>()
    private var current: JSONObject? = null
    private var selectedId = ""
    private var available = false
    private var allowed = false
    private var busy = false
    private var rendering = false
    private var confirmation: AlertDialog? = null
    private val labels = linkedMapOf(
        "countdownSeconds" to "Décompte (s)", "poses" to "Nombre de poses",
        "betweenPoses" to "Délai entre poses (s)", "mirror" to "Miroir",
        "liveBackground" to "Décor dans l'aperçu", "soundActive" to "Sons",
        "soundVolume" to "Volume (%)", "mail" to "Envoi par mail", "backup" to "Sauvegarde",
        "gif" to "GIF", "challenges" to "Casting / Audition", "guestbook" to "Livre d'or vidéo",
        "slideshow" to "Diaporama",
    )

    init {
        view.addView(TextView(activity).apply {
            text = "Profils conservés sur le PC. Ils comprennent le déroulement, le son et les fonctions invitées. " +
                "Les réglages caméra peuvent être associés et rappelés séparément. La torche reste manuelle. " +
                "Créer ou mettre à jour inclut tes modifications dans les rubriques, sans devoir les enregistrer séparément. " +
                "Appliquer le profil reste une action distincte."
        })
        view.addView(note)
        view.addView(choice)
        view.addView(details)
        listOf(create, update, apply).forEach { CameraUi.button(it); view.addView(it) }
        view.addView(cameraDetails)
        listOf(saveCamera, applyCamera).forEach { CameraUi.button(it); view.addView(it) }
        saveCamera.setOnClickListener { cameraAction(false) }
        applyCamera.setOnClickListener { cameraAction(true) }
        choice.onItemSelectedListener = object : AdapterView.OnItemSelectedListener {
            override fun onItemSelected(parent: AdapterView<*>?, child: View?, position: Int, id: Long) {
                if (!rendering) {
                    selectedId = profiles.getOrNull(position)?.optString("id") ?: ""
                    render()
                }
            }
            override fun onNothingSelected(parent: AdapterView<*>?) = Unit
        }
        create.setOnClickListener { save(false) }
        update.setOnClickListener { save(true) }
        apply.setOnClickListener {
            val item = selected() ?: return@setOnClickListener
            val baseline = current ?: return@setOnClickListener
            val body = JSONObject().put("operation", "profileApply").put("id", item.getString("id"))
                .put("revision", item.getString("revision")).put("expected", JSONObject(baseline.toString()))
            confirm("Appliquer « ${item.getString("name")} » ?", summary(item.getJSONObject("values"), baseline) +
                "\n\nAppliqué aux prochaines prises. Aucun démarrage d’événement ni de mode photobooth.") { submit(body) }
        }
    }

    fun show(state: JSONObject?, blockedReason: String) {
        available = state?.optBoolean("available", false) == true
        cameraSupported = state?.optBoolean("cameraSupported", false) == true
        allowed = available && state?.optBoolean("changesAllowed", false) == true && blockedReason.isEmpty()
        current = state?.optJSONObject("current")
        val items = state?.optJSONArray("items")
        val previousItems = profiles.map { it.toString() }
        profiles = if (items == null) emptyList() else (0 until items.length()).map { items.getJSONObject(it) }
        val index = profiles.indexOfFirst { it.optString("id") == selectedId }.coerceAtLeast(0)
        selectedId = profiles.getOrNull(index)?.optString("id") ?: ""
        if (choice.adapter == null || previousItems != profiles.map { it.toString() }) {
            rendering = true
            choice.adapter = ArrayAdapter(activity, android.R.layout.simple_spinner_dropdown_item,
                profiles.map { it.optString("name") }.ifEmpty { listOf("Aucun profil enregistré") })
            choice.setSelection(index)
            rendering = false
        }
        note.text = when {
            !available -> state?.optString("error", "Mets à jour puis relance le photobooth sur le PC pour utiliser les profils.")
                ?: "Mets à jour puis relance le photobooth sur le PC pour utiliser les profils."
            blockedReason.isNotEmpty() -> blockedReason
            !allowed -> "Reviens à l'accueil et termine les prises en cours pour gérer les profils."
            else -> "Compare les valeurs avant d'appliquer. Les différences sont indiquées ci-dessous."
        }
        render()
    }

    private fun selected() = profiles.firstOrNull { it.optString("id") == selectedId }

    private fun render() {
        val baseline = current
        val item = selected()
        details.text = if (baseline == null) "" else if (item == null) "Réglages actuels du PC :\n${summary(baseline)}"
            else summary(item.getJSONObject("values"), baseline)
        create.isEnabled = allowed && !busy
        update.isEnabled = allowed && !busy && item != null
        apply.isEnabled = allowed && !busy && item != null && baseline != null &&
            labels.keys.any { item.getJSONObject("values").opt(it) != baseline.opt(it) }
        choice.isEnabled = !busy && profiles.isNotEmpty()
        val camera = item?.optJSONObject("camera")
        cameraDetails.text = if (camera == null) "Aucun réglage caméra associé à ce profil." else "Caméra associée :\n${CameraProfileJson.summary(camera)}"
        saveCamera.isEnabled = allowed && !busy && cameraSupported && item != null
        applyCamera.isEnabled = allowed && !busy && cameraSupported && camera != null
    }

    private fun summary(target: JSONObject, baseline: JSONObject? = null): String = labels.entries.joinToString("\n") { (key, label) ->
        val value = target.opt(key)
        if (baseline != null && baseline.opt(key) != value) "$label : ${format(baseline.opt(key))} → ${format(value)}"
        else "$label : ${format(value)}"
    }

    private fun format(value: Any?): String = when (value) {
        true -> "Activé"
        false -> "Désactivé"
        null, JSONObject.NULL -> "—"
        else -> value.toString()
    }

    private fun save(replace: Boolean) {
        val baseline = current ?: return
        val values = JSONObject(draftValues(baseline).toString())
        val item = if (replace) selected() ?: return else null
        val body = JSONObject().put("operation", if (replace) "profileUpdate" else "profileCreate")
            .put("expected", JSONObject(baseline.toString())).put("values", values)
        if (item != null) body.put("id", item.getString("id")).put("revision", item.getString("revision"))
        val name = EditText(activity).apply {
            hint = "Nom du profil"
            setSingleLine(true)
            filters = arrayOf(android.text.InputFilter.LengthFilter(60))
            setText(item?.optString("name") ?: "")
        }
        val content = LinearLayout(activity).apply {
            orientation = LinearLayout.VERTICAL
            addView(name)
            addView(TextView(activity).apply {
                text = "Valeurs à enregistrer dans le profil :\n${summary(values, baseline)}\n\n" +
                    "Les modifications seront conservées dans le profil. Pour les utiliser sur la borne, touche ensuite Appliquer le profil."
            })
        }
        val scroll = ScrollView(activity).apply { addView(content) }
        confirmation?.dismiss()
        confirmation = AlertDialog.Builder(activity)
            .setTitle(if (replace) "Remplacer ce profil ?" else "Créer un profil")
            .setView(scroll).setNegativeButton("Annuler", null)
            .setPositiveButton("Enregistrer") { _, _ -> submit(body.put("name", name.text.toString())) }.show()
    }

    private fun confirm(title: String, message: String, action: () -> Unit) {
        confirmation?.dismiss()
        confirmation = AlertDialog.Builder(activity).setTitle(title).setMessage(message)
            .setNegativeButton("Annuler", null).setPositiveButton("Appliquer") { _, _ -> action() }.show()
    }

    private fun cameraAction(recall: Boolean) {
        val item = selected() ?: return
        val baseline = current ?: return
        try {
            val settings = cameraSettings()
            val values = if (recall) JSONObject(item.getJSONObject("camera").toString()) else CameraProfileJson.snapshot(settings)
            val body = JSONObject().put("operation", if (recall) "profileCameraCheck" else "profileCameraSave")
                .put("id", item.getString("id")).put("revision", item.getString("revision"))
                .put("expected", JSONObject(baseline.toString()))
            val notices = if (recall) CameraProfileJson.plan(values, settings).notices else emptyList()
            val message = CameraProfileJson.summary(values) + "\n\n" +
                (if (recall) "Rappel sur la caméra actuelle uniquement ; déroulement inchangé. La torche reste manuelle."
                 else "Conserver ces valeurs dans le profil sur le PC, sans changer le déroulement. Les sélections des curseurs zoom/exposition sont incluses, même sans les appliquer à la caméra.") +
                if (notices.isEmpty()) "" else "\n\n" + notices.joinToString("\n")
            confirmation?.dismiss()
            confirmation = AlertDialog.Builder(activity).setTitle(if (recall) "Rappeler la caméra ?" else "Associer la caméra au profil ?")
                .setMessage(message).setNegativeButton("Annuler", null)
                .setPositiveButton(if (recall) "Rappeler" else "Associer") { _, _ ->
                    if (recall) recallCamera(body, values) else submit(body.put("camera", values))
                }.show()
        } catch (error: Exception) {
            AlertDialog.Builder(activity).setTitle("Profils caméra").setMessage(error.message ?: "Caméra indisponible.")
                .setPositiveButton("Compris", null).show()
        }
    }

    fun setBusy(value: Boolean) { busy = value; render() }
    fun dismiss() { confirmation?.dismiss(); confirmation = null }
}
