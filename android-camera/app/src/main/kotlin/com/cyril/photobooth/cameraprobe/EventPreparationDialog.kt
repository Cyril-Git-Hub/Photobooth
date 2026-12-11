package com.cyril.photobooth.cameraprobe

import android.app.Activity
import android.app.AlertDialog
import android.text.InputFilter
import android.view.View
import android.widget.*
import org.json.JSONObject
import java.text.SimpleDateFormat
import java.util.Date
import java.util.Locale

/** Freeze the reviewed PC snapshot: silent polling must not change an open preparation. */
internal fun showEventPreparation(activity: Activity, snapshot: JSONObject, submit: (JSONObject) -> Unit) {
    val frozen = JSONObject(snapshot.toString())
    val preparation = frozen.getJSONObject("eventPreparation")
    val themes = preparation.getJSONArray("themes")
    if (themes.length() == 0) {
        AlertDialog.Builder(activity).setTitle("Préparation d’événement")
            .setMessage("Aucun thème installé disponible sur le PC.").setPositiveButton("Fermer", null).show()
        return
    }
    val profiles = frozen.optJSONObject("profiles")?.optJSONArray("items")
    val column = LinearLayout(activity).apply {
        orientation = LinearLayout.VERTICAL
        val padding = (20 * resources.displayMetrics.density).toInt()
        setPadding(padding, padding, padding, padding)
    }
    fun label(text: String) { column.addView(TextView(activity).apply { this.text = text }) }
    label("Nom de l’événement")
    val name = EditText(activity).apply {
        setSingleLine(true)
        filters = arrayOf(InputFilter.LengthFilter(80))
        setText("Événement du " + SimpleDateFormat("dd/MM/yyyy 'à' HH:mm", Locale.FRANCE).format(Date()))
    }
    column.addView(name)
    label("Thème existant sur le PC")
    val theme = Spinner(activity).apply {
        adapter = ArrayAdapter(activity, android.R.layout.simple_spinner_dropdown_item,
            (0 until themes.length()).map { themes.getJSONObject(it).getString("name") })
        setSelection((0 until themes.length()).firstOrNull {
            themes.getJSONObject(it).getString("id") == preparation.optString("currentTheme")
        } ?: 0)
    }
    column.addView(theme)
    label("Profil facultatif")
    val profile = Spinner(activity).apply {
        adapter = ArrayAdapter(activity, android.R.layout.simple_spinner_dropdown_item,
            listOf("Conserver les réglages enregistrés sur le PC") + (0 until (profiles?.length() ?: 0)).map {
                profiles!!.getJSONObject(it).getString("name")
            })
    }
    column.addView(profile)
    val directory = frozen.optJSONObject("guestDirectory")
    val guestGroups = directory?.optJSONArray("groups")
    val allGuests = CheckBox(activity).apply { text = "Tous les invités de la base"; isChecked = true }
    val selectedGroups = (0 until (guestGroups?.length() ?: 0)).map { index ->
        CheckBox(activity).apply { text = guestGroups!!.getJSONObject(index).getString("name"); isEnabled = false }
    }
    if (directory?.optBoolean("enabled") == true) {
        column.addView(allGuests)
        selectedGroups.forEach { column.addView(it) }
        allGuests.setOnCheckedChangeListener { _, checked -> selectedGroups.forEach { it.isEnabled = !checked } }
    } else label("Invités : liste historique utilisée tant que la base n'a pas été alimentée dans Invités et groupes.")
    val summary = TextView(activity)
    column.addView(summary)
    fun selectedProfile(): JSONObject? = if (profile.selectedItemPosition > 0)
        profiles?.getJSONObject(profile.selectedItemPosition - 1) else null
    fun refreshSummary() {
        val selected = selectedProfile()
        val values = selected?.getJSONObject("values") ?: preparation.getJSONObject("expected").getJSONObject("values")
        val labels = linkedMapOf("countdownSeconds" to "Décompte (s)", "poses" to "Nombre de poses",
            "betweenPoses" to "Délai entre poses (s)", "mirror" to "Miroir", "liveBackground" to "Décor dans l'aperçu",
            "soundActive" to "Sons", "soundVolume" to "Volume (%)", "mail" to "Envoi par mail", "backup" to "Sauvegarde",
            "gif" to "GIF", "challenges" to "Casting / Audition", "guestbook" to "Livre d'or vidéo", "slideshow" to "Diaporama")
        summary.text = "\nDéroulement au démarrage :\n" + labels.entries.joinToString("\n") { (key, label) ->
            val value = values.get(key)
            "$label : ${if (value is Boolean) if (value) "activé" else "désactivé" else value}"
        } + if (selected?.has("camera") == true) "\nRéglages caméra associés : à rappeler séparément depuis les profils." else ""
    }
    profile.onItemSelectedListener = object : AdapterView.OnItemSelectedListener {
        override fun onNothingSelected(parent: AdapterView<*>?) = Unit
        override fun onItemSelected(parent: AdapterView<*>?, view: View?, position: Int, id: Long) = refreshSummary()
    }
    refreshSummary()
    val dialog = AlertDialog.Builder(activity).setTitle("Préparer un nouvel événement")
        .setView(ScrollView(activity).apply { addView(column) })
        .setNegativeButton("Annuler", null).setPositiveButton("Vérifier", null).create()
    dialog.setOnShowListener {
        dialog.getButton(AlertDialog.BUTTON_POSITIVE).setOnClickListener {
            val chosenName = name.text.toString().trim()
            if (chosenName.isEmpty()) { name.error = "Donne un nom à l’événement"; return@setOnClickListener }
            val chosenTheme = themes.getJSONObject(theme.selectedItemPosition)
            val chosenProfile = selectedProfile()
            val event = frozen.optJSONObject("event")
            val body = JSONObject().put("operation", "eventPrepareStart").put("name", chosenName)
                .put("theme", chosenTheme.getString("id")).put("profileId", chosenProfile?.getString("id") ?: "")
                .put("profileRevision", chosenProfile?.getString("revision") ?: "")
                .put("expected", preparation.getJSONObject("expected"))
            if (directory?.optBoolean("enabled") == true) {
                val ids = org.json.JSONArray()
                selectedGroups.forEachIndexed { index, box -> if (box.isChecked) ids.put(guestGroups!!.getJSONObject(index).getString("id")) }
                body.put("guests", JSONObject().put("mode", if (allGuests.isChecked) "all" else "groups")
                    .put("groupIds", ids).put("revision", directory.getString("revision")))
            }
            val message = "Événement : $chosenName\nThème : ${chosenTheme.getString("name")}\nProfil : " +
                (chosenProfile?.getString("name") ?: "réglages actuels conservés") +
                (if (!event?.optString("id").isNullOrEmpty()) "\n\nL’événement « ${event?.optString("name")} » sera clôturé. Ses médias seront conservés." else "") +
                (if (directory?.optBoolean("enabled") == true) "\nInvités : " + if (allGuests.isChecked) "toute la base au démarrage" else
                    selectedGroups.filter { it.isChecked }.joinToString(", ") { it.text }.ifEmpty { "liste vide" } else "") +
                "\n\nLe thème et le déroulement s'appliqueront aux prochaines prises. La caméra ne sera pas rappelée automatiquement."
            AlertDialog.Builder(activity).setTitle("Démarrer cet événement ?").setMessage(message)
                .setNegativeButton("Retour", null).setPositiveButton("Démarrer") { _, _ ->
                    dialog.dismiss()
                    submit(body)
                }.show()
        }
    }
    dialog.show()
}
