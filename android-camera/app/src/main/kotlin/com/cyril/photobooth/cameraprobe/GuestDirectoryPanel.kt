package com.cyril.photobooth.cameraprobe

import android.app.Activity
import android.app.AlertDialog
import android.text.InputFilter
import android.view.View
import android.widget.*
import org.json.JSONArray
import org.json.JSONObject

/** Paged owner-only directory; credentials and PC paths never enter the editor. */
internal class GuestDirectoryPanel(private val activity: Activity,
    private val send: (JSONObject, (JSONObject) -> Unit, () -> Unit) -> Unit) {
    val view = LinearLayout(activity).apply { orientation = LinearLayout.VERTICAL }
    private val status = TextView(activity)
    private val search = EditText(activity).apply {
        hint = "Nom, prénom, pseudo ou mail"; setSingleLine(true); filters = arrayOf(InputFilter.LengthFilter(120))
    }
    private val filter = Spinner(activity)
    private val onlyEvent = CheckBox(activity).apply { text = "Participants de l'événement uniquement" }
    private val rows = LinearLayout(activity).apply { orientation = LinearLayout.VERTICAL }
    private var page: JSONObject? = null
    private var groups = JSONArray()
    private var revision = ""
    private var eventId = ""
    private var offset = 0
    private var busy = false
    private var closed = false
    private val dialogs = mutableListOf<AlertDialog>()

    init {
        view.addView(TextView(activity).apply { text = "Fiches réutilisables et groupes partagés. Une liste d'événement reste indépendante des changements de groupes." })
        view.addView(status); view.addView(search); view.addView(filter); view.addView(onlyEvent)
        button(view, "Rechercher / actualiser") { offset = 0; load() }
        button(view, "Nouvelle personne") { person(null) }
        button(view, "Gérer les groupes") { manageGroups() }
        button(view, "Composer la liste de l'événement actif") { compose() }
        button(view, "Importer la liste configurée sur le PC") {
            confirm("Importer les contacts ?", "Ajouter le fichier d'invités configuré sur le PC à la base ? Le fichier sera conservé. Seules les lignes strictement identiques seront ignorées.") {
                perform(JSONObject().put("operation", "directoryImport").put("expectedRevision", revision)) { result ->
                    val counts = result.optJSONObject("directoryPage")
                    AlertDialog.Builder(activity).setMessage("${counts?.optInt("imported")} fiche(s) ajoutée(s), ${counts?.optInt("skipped")} ligne(s) identique(s) ignorée(s).")
                        .setPositiveButton("Fermer", null).show()
                    load()
                }
            }
        }
        view.addView(rows)
        val navigation = LinearLayout(activity)
        button(navigation, "Précédent") { if (offset > 0) { offset = (offset - 20).coerceAtLeast(0); load() } }
        button(navigation, "Suivant") { if (offset + 20 < (page?.optInt("total") ?: 0)) { offset += 20; load() } }
        view.addView(navigation)
    }

    fun update(snapshot: JSONObject) {
        val summary = snapshot.optJSONObject("guestDirectory") ?: return
        val selected = filter.selectedItemPosition - 1
        val selectedId = if (selected in 0 until groups.length()) groups.getJSONObject(selected).getString("id") else ""
        revision = summary.getString("revision")
        groups = summary.getJSONArray("groups")
        filter.adapter = ArrayAdapter(activity, android.R.layout.simple_spinner_dropdown_item,
            listOf("Tous les groupes") + (0 until groups.length()).map { groups.getJSONObject(it).getString("name") })
        filter.setSelection((0 until groups.length()).firstOrNull { groups.getJSONObject(it).getString("id") == selectedId }?.plus(1) ?: 0)
        val current = snapshot.optJSONObject("event")
        val currentId = current?.optString("id", "") ?: ""
        if (eventId != currentId) { page = null; rows.removeAllViews(); offset = 0 }
        eventId = currentId
        onlyEvent.isEnabled = eventId.isNotEmpty()
        status.text = "${summary.optInt("personCount")} personne(s) en base\n" + (current?.optString("name") ?: "Aucun événement actif") +
            (if (!summary.optBoolean("enabled")) "\nImporte la liste actuelle ou crée une fiche pour utiliser la base." else "")
    }

    private fun button(parent: LinearLayout, title: String, action: () -> Unit) {
        parent.addView(Button(activity).apply { text = title; CameraUi.button(this); setOnClickListener { if (!busy && !closed) action() } })
    }

    private fun perform(body: JSONObject, success: (JSONObject) -> Unit) {
        if (busy || closed) return
        busy = true
        send(body, { value -> if (!closed) { busy = false; success(value) } }, { busy = false })
    }

    private fun load() {
        val selected = filter.selectedItemPosition - 1
        val group = if (selected in 0 until groups.length()) groups.getJSONObject(selected).getString("id") else ""
        perform(JSONObject().put("operation", "directoryRead").put("query", search.text.toString())
            .put("offset", offset).put("groupId", group).put("eventId", eventId).put("onlyEvent", onlyEvent.isChecked)) { value ->
            val result = value.getJSONObject("directoryPage")
            page = result; rows.removeAllViews()
            val items = result.getJSONArray("items")
            status.append("\n${result.optInt("total")} résultat(s) · page ${offset / 20 + 1}" +
                if (eventId.isNotEmpty()) " · ${result.optInt("eventCount")} participant(s)" else "")
            for (i in 0 until items.length()) {
                val item = items.getJSONObject(i)
                val fields = item.getJSONObject("values")
                rows.addView(TextView(activity).apply {
                    text = "\n" + (fields.optString("pseudo").ifEmpty { "${fields.optString("first_name")} ${fields.optString("last_name")}" }) +
                        "\n${fields.optString("email")}" + if (item.optBoolean("inEvent")) " · dans l'événement" else ""
                })
                button(rows, "Modifier cette fiche") { person(item, result.getString("revision")) }
                button(rows, "Supprimer cette fiche") {
                    confirm("Supprimer la fiche ?", "Retirer cette personne de la base, de ses groupes et de l'événement actif ? Les anciens événements, photos, vidéos et envois seront conservés.") {
                        perform(JSONObject().put("operation", "personDelete").put("personId", item.getString("id"))
                            .put("expectedRevision", result.getString("revision"))) { offset = 0; load() }
                    }
                }
                if (eventId.isNotEmpty()) button(rows, if (item.optBoolean("inEvent")) "Retirer de l'événement" else "Ajouter à l'événement") {
                    perform(JSONObject().put("operation", "eventGuest").put("eventId", eventId).put("personId", item.getString("id"))
                        .put("present", !item.optBoolean("inEvent")).put("expectedRevision", result.getString("revision"))) { load() }
                }
            }
        }
    }

    private fun confirm(title: String, message: String, action: () -> Unit) {
        AlertDialog.Builder(activity).setTitle(title).setMessage(message).setNegativeButton("Annuler", null)
            .setPositiveButton("Confirmer") { _, _ -> action() }.show().also { dialogs.add(it) }
    }

    private fun person(item: JSONObject?, expected: String = revision) {
        val capturedGroups = JSONArray(groups.toString())
        val column = LinearLayout(activity).apply { orientation = LinearLayout.VERTICAL; setPadding(20, 12, 20, 12) }
        val fields = linkedMapOf<String, EditText>()
        for ((key, label) in linkedMapOf("first_name" to "Prénom", "last_name" to "Nom", "pseudo" to "Pseudo", "email" to "Mail")) {
            column.addView(TextView(activity).apply { text = label })
            fields[key] = EditText(activity).apply {
                setSingleLine(true); filters = arrayOf(InputFilter.LengthFilter(if (key == "email") 254 else 80))
                if (key == "email") inputType = android.text.InputType.TYPE_CLASS_TEXT or android.text.InputType.TYPE_TEXT_VARIATION_EMAIL_ADDRESS
                setText(item?.getJSONObject("values")?.optString(key) ?: "")
                column.addView(this)
            }
        }
        column.addView(TextView(activity).apply { text = "Couleur de fiche / sexe" })
        val sex = Spinner(activity).apply {
            adapter = ArrayAdapter(activity, android.R.layout.simple_spinner_dropdown_item, listOf("Non renseigné", "Masculin", "Féminin"))
            setSelection(listOf("", "M", "F").indexOf(item?.getJSONObject("values")?.optString("sex") ?: "").coerceAtLeast(0))
        }
        column.addView(sex)
        val existing = item?.optJSONArray("groupIds")
        val membership = (0 until capturedGroups.length()).map { index ->
            val group = capturedGroups.getJSONObject(index)
            CheckBox(activity).apply {
                text = group.getString("name")
                isChecked = (0 until (existing?.length() ?: 0)).any { existing!!.getString(it) == group.getString("id") }
                column.addView(this)
            }
        }
        val dialog = AlertDialog.Builder(activity).setTitle(if (item == null) "Nouvelle personne" else "Modifier la fiche")
            .setView(ScrollView(activity).apply { addView(column) }).setNegativeButton("Annuler", null).setPositiveButton("Enregistrer", null).create()
        dialog.setOnShowListener {
            dialog.getButton(AlertDialog.BUTTON_POSITIVE).setOnClickListener {
                val values = JSONObject().put("sex", listOf("", "M", "F")[sex.selectedItemPosition])
                fields.forEach { (key, edit) -> values.put(key, edit.text.toString()) }
                val ids = JSONArray()
                membership.forEachIndexed { index, box -> if (box.isChecked) ids.put(capturedGroups.getJSONObject(index).getString("id")) }
                perform(JSONObject().put("operation", "personSave").put("personId", item?.getString("id") ?: "")
                    .put("values", values).put("groupIds", ids).put("expectedRevision", expected)) { dialog.dismiss(); load() }
            }
        }
        dialogs.add(dialog); dialog.show()
    }

    private fun groupEditor(item: JSONObject?) {
        val expected = revision
        val name = EditText(activity).apply { setSingleLine(true); filters = arrayOf(InputFilter.LengthFilter(80)); setText(item?.getString("name") ?: "") }
        val dialog = AlertDialog.Builder(activity).setTitle(if (item == null) "Nouveau groupe" else "Renommer le groupe")
            .setView(name).setNegativeButton("Annuler", null).setPositiveButton("Enregistrer", null).create()
        dialog.setOnShowListener { dialog.getButton(AlertDialog.BUTTON_POSITIVE).setOnClickListener {
            perform(JSONObject().put("operation", "groupSave").put("groupId", item?.getString("id") ?: "")
                .put("name", name.text.toString()).put("expectedRevision", expected)) { dialog.dismiss(); load() }
        } }
        dialogs.add(dialog); dialog.show()
    }

    private fun manageGroups() {
        val captured = JSONArray(groups.toString())
        AlertDialog.Builder(activity).setTitle("Groupes")
            .setItems((0 until captured.length()).map { captured.getJSONObject(it).getString("name") }.toTypedArray()) { _, index ->
                val group = captured.getJSONObject(index)
                AlertDialog.Builder(activity).setTitle(group.getString("name"))
                    .setItems(arrayOf("Renommer", "Supprimer le groupe")) { _, action ->
                        if (action == 0) groupEditor(group) else {
                            val expected = revision
                            confirm("Supprimer ce groupe ?", "Les personnes et listes d'événements seront conservées.") {
                                perform(JSONObject().put("operation", "groupDelete").put("groupId", group.getString("id"))
                                    .put("expectedRevision", expected)) { load() }
                            }
                        }
                    }.show().also { dialogs.add(it) }
            }.setNegativeButton("Fermer", null).setPositiveButton("Nouveau groupe") { _, _ -> groupEditor(null) }
            .show().also { dialogs.add(it) }
    }

    private fun compose() {
        if (eventId.isEmpty()) return
        val selectedEvent = eventId
        val expected = revision
        val captured = JSONArray(groups.toString())
        val checked = BooleanArray(captured.length() + 1)
        AlertDialog.Builder(activity).setTitle("Groupes de l'événement")
            .setMultiChoiceItems((listOf("Toute la base") + (0 until captured.length()).map { captured.getJSONObject(it).getString("name") }).toTypedArray(), checked) { _, i, on -> checked[i] = on }
            .setNegativeButton("Annuler", null).setPositiveButton("Vérifier") { _, _ ->
                val ids = JSONArray()
                for (i in 0 until captured.length()) if (checked[i + 1]) ids.put(captured.getJSONObject(i).getString("id"))
                confirm("Remplacer la liste ?", "La liste de l'événement actif sera remplacée par cette sélection, sans doublons. Sans groupe coché, elle sera vide. Les autres événements restent inchangés.") {
                    perform(JSONObject().put("operation", "eventGuestsCompose").put("eventId", selectedEvent)
                        .put("mode", if (checked[0]) "all" else "groups").put("groupIds", ids).put("merge", false)
                        .put("expectedRevision", expected)) { load() }
                }
            }.show().also { dialogs.add(it) }
    }

    fun dismiss() { dialogs.forEach { it.dismiss() }; dialogs.clear(); rows.removeAllViews(); page = null }
    fun close() { closed = true; dismiss() }
}
