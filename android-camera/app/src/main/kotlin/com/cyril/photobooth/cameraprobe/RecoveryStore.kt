package com.cyril.photobooth.cameraprobe

import java.io.File
import java.util.UUID

/** A rename publishes only CameraX-finalized originals. Unreceived media never expire. */
class RecoveryStore(private val root: File, private val maxItems: Int = 128,
                             private val maxBytes: Long = 1024L * 1024 * 1024) {
    data class Media(val id: String, val kind: String, val bytes: Long, val createdAt: Long, val file: File)
    private val finalName = Regex("([a-f0-9]{32})\\.(jpg|mp4)")
    private val readers = mutableMapOf<String, Int>()

    init {
        check(root.exists() || root.mkdirs()) { "Dossier de récupération indisponible" }
        // Partial recordings cannot be offered as completed media after a process death.
        root.listFiles()?.filter { it.name.contains(".pending.") }?.forEach { it.delete() }
        root.listFiles()?.filter { it.name.endsWith(".acked") }?.forEach {
            File(root, it.name.removeSuffix(".acked")).delete()
            it.delete()
        }
    }

    @Synchronized fun begin(extension: String): File {
        require(extension in listOf(".jpg", ".mp4"))
        val files = root.listFiles()?.filter { finalName.matches(it.name) || it.name.contains(".pending.") }.orEmpty()
        check(files.size < maxItems && files.sumOf { it.length() } < maxBytes) {
            "Médias en attente : récupère-les sur le PC (Administration → Caméra) avant une nouvelle prise."
        }
        return File(root, UUID.randomUUID().toString().replace("-", "") + ".pending" + extension).also {
            check(it.createNewFile()) { "Impossible de réserver le fichier média" }
        }
    }

    @Synchronized fun publish(pending: File): File {
        require(pending.parentFile == root && pending.name.matches(Regex("[a-f0-9]{32}\\.pending\\.(jpg|mp4)")))
        check(pending.length() > 0) { "Média vide" }
        val ready = File(root, pending.name.replace(".pending", ""))
        check(pending.renameTo(ready)) { "Impossible de conserver le média terminé" }
        readers[ready.name] = 1 // Held by the photo retry cache or the latest-video slot.
        return ready
    }

    @Synchronized fun list(): List<Media> = root.listFiles().orEmpty().mapNotNull { file ->
        val match = finalName.matchEntire(file.name) ?: return@mapNotNull null
        if (File(root, file.name + ".acked").exists() || file.length() <= 0) return@mapNotNull null
        Media(match.groupValues[1], if (match.groupValues[2] == "jpg") "photo" else "video",
            file.length(), file.lastModified(), file)
    }.sortedBy { it.createdAt }

    @Synchronized fun find(id: String): Media? = list().firstOrNull { it.id == id }

    @Synchronized fun acquire(id: String): Media? = find(id)?.also {
        readers[it.file.name] = (readers[it.file.name] ?: 0) + 1
    }

    fun id(file: File): String? = if (file.parentFile == root) finalName.matchEntire(file.name)?.groupValues?.get(1) else null

    @Synchronized fun acknowledge(id: String): Boolean {
        require(id.matches(Regex("[a-f0-9]{32}")))
        val file = listOf("jpg", "mp4").map { File(root, "$id.$it") }.firstOrNull { it.isFile } ?: return false
        // Keep the file available to in-flight responses and ordinary same-session retries.
        File(root, file.name + ".acked").outputStream().use { it.fd.sync() }
        deleteIfUnused(file)
        return true
    }

    @Synchronized fun release(file: File) {
        if (id(file) == null) return
        val remaining = (readers[file.name] ?: 1) - 1
        if (remaining > 0) readers[file.name] = remaining else readers.remove(file.name)
        deleteIfUnused(file)
    }

    private fun deleteIfUnused(file: File) {
        val marker = File(root, file.name + ".acked")
        if (readers[file.name] == null && marker.exists() && file.delete()) marker.delete()
    }
}
