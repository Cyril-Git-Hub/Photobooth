package com.cyril.photobooth.cameraprobe

import android.util.Base64
import org.json.JSONObject
import java.io.ByteArrayInputStream
import java.net.URL
import java.security.KeyStore
import java.security.MessageDigest
import java.security.cert.CertificateException
import java.security.cert.CertificateFactory
import java.security.cert.X509Certificate
import java.util.concurrent.CancellationException
import java.util.concurrent.atomic.AtomicReference
import javax.net.ssl.HttpsURLConnection
import javax.net.ssl.SSLContext
import javax.net.ssl.TrustManagerFactory
import javax.net.ssl.X509TrustManager

/** Blocking owner-only HTTPS client. Credentials live in memory, never in the UI or preferences. */
class OwnerAdminClient {
    class AccessExpired(message: String) : IllegalStateException(message)
    private data class Session(val endpoint: URL, val tls: SSLContext, val token: String)
    private val guard = Any()
    @Volatile private var session: Session? = null
    @Volatile private var closed = false
    private var generation = 0L
    private val active = AtomicReference<HttpsURLConnection?>(null)
    val connected: Boolean get() = session != null

    fun close() {
        closed = true
        disconnect()
    }

    fun disconnect() {
        synchronized(guard) {
            generation++
            session = null
        }
        active.getAndSet(null)?.disconnect()
    }

    fun pair(value: String): JSONObject {
        disconnect()
        val runId = synchronized(guard) { generation }
        check(!closed) { "Client d'administration fermé." }
        require(value.startsWith("photobooth-admin:") && value.length < 8192) { "Lien d'appairage invalide." }
        val payload = JSONObject(String(Base64.decode(value.substringAfter(":"), Base64.URL_SAFE or Base64.NO_WRAP), Charsets.UTF_8))
        val url = URL(payload.getString("url"))
        require(url.protocol == "https" && url.userInfo == null && url.path.isEmpty() && url.query == null && url.ref == null
            && (url.port == -1 || url.port in 1..65535)) { "Adresse PC invalide." }
        val context = SSLContext.getInstance("TLS")
        if (payload.has("fingerprint")) {
            val fingerprint = payload.getString("fingerprint")
            require(fingerprint.matches(Regex("[a-f0-9]{64}"))) { "Empreinte PC invalide." }
            val expected = fingerprint.chunked(2).map { it.toInt(16).toByte() }.toByteArray()
            val pairedTrust = object : X509TrustManager {
                override fun getAcceptedIssuers(): Array<X509Certificate> = emptyArray()
                override fun checkClientTrusted(chain: Array<out X509Certificate>?, authType: String?) {
                    throw CertificateException("Client certificates are not accepted")
                }
                override fun checkServerTrusted(chain: Array<out X509Certificate>?, authType: String?) {
                    val leaf = chain?.firstOrNull() ?: throw CertificateException("PC certificate missing")
                    leaf.checkValidity()
                    if (!MessageDigest.isEqual(MessageDigest.getInstance("SHA-256").digest(leaf.encoded), expected)) {
                        throw CertificateException("Le certificat ne correspond pas au QR du PC")
                    }
                }
            }
            context.init(null, arrayOf(pairedTrust), null)
        } else {
            // Previous dense QR format remains readable during migration.
            val certificate = CertificateFactory.getInstance("X.509").generateCertificate(
                ByteArrayInputStream(Base64.decode(payload.getString("certificate"), Base64.DEFAULT))) as X509Certificate
            certificate.checkValidity()
            val store = KeyStore.getInstance(KeyStore.getDefaultType()).apply {
                load(null)
                setCertificateEntry("paired-pc", certificate)
            }
            val trust = TrustManagerFactory.getInstance(TrustManagerFactory.getDefaultAlgorithm()).apply { init(store) }
            context.init(null, trust.trustManagers, null)
        }
        val paired = request(url, context, null, "/pair", JSONObject().put("code", payload.getString("code")), runId)
        synchronized(guard) {
            if (closed || generation != runId) throw CancellationException("Appairage annulé.")
            session = Session(url, context, paired.getString("token"))
        }
        return settings()
    }

    fun settings(body: JSONObject? = null): JSONObject {
        val (current, runId) = synchronized(guard) {
            Pair(session ?: error("PC non appairé."), generation)
        }
        return request(current.endpoint, current.tls, current.token, "/settings", body, runId)
    }

    fun library(path: String): JSONObject {
        require(path.startsWith("/events"))
        val (current, runId) = synchronized(guard) {
            Pair(session ?: error("PC non appairé."), generation)
        }
        return request(current.endpoint, current.tls, current.token, path, null, runId)
    }

    fun preview(path: String, cancelled: () -> Boolean = { false }): ByteArray = java.io.ByteArrayOutputStream().let { output ->
        download(path, output, 4L * 1024 * 1024, cancelled)
        output.toByteArray()
    }

    fun video(path: String, destination: java.io.File, cancelled: () -> Boolean = { false }) {
        try {
            destination.outputStream().use { download(path, it, 256L * 1024 * 1024, cancelled) }
        } catch (error: Exception) {
            destination.delete()
            throw error
        }
    }

    fun animation(path: String, cancelled: () -> Boolean): ByteArray = java.io.ByteArrayOutputStream().let { output ->
        download(path, output, 16L * 1024 * 1024, cancelled)
        output.toByteArray()
    }

    private fun download(path: String, output: java.io.OutputStream, limit: Long, cancelled: () -> Boolean) {
        require(path.startsWith("/events/"))
        val (current, runId) = synchronized(guard) {
            Pair(session ?: error("PC non appairé."), generation)
        }
        val connection = URL(current.endpoint, path).openConnection() as HttpsURLConnection
        try {
            if (cancelled()) throw CancellationException("Lecture annulée.")
            synchronized(guard) {
                if (closed || generation != runId) throw CancellationException("Lecture annulée.")
                active.set(connection)
            }
            connection.sslSocketFactory = current.tls.socketFactory
            connection.instanceFollowRedirects = false
            connection.connectTimeout = 5000
            connection.readTimeout = 15000
            connection.setRequestProperty("Authorization", "Bearer ${current.token}")
            val code = connection.responseCode
            if (code != 200) {
                val data = connection.errorStream?.use { it.readBytesLimited(32768) }
                val message = data?.let { JSONObject(String(it, Charsets.UTF_8)).optString("error") }
                    ?: "Média indisponible sur le PC."
                if (code == 403) throw AccessExpired(message)
                error(message)
            }
            require(connection.contentLengthLong <= limit) { "Média trop volumineux pour la consultation mobile." }
            var total = 0L
            connection.inputStream.use { input ->
                val buffer = ByteArray(65536)
                while (true) {
                    if (cancelled()) throw CancellationException("Lecture annulée.")
                    synchronized(guard) {
                        if (closed || generation != runId) throw CancellationException("Lecture annulée.")
                    }
                    val count = input.read(buffer)
                    if (count < 0) break
                    total += count
                    require(total <= limit) { "Média trop volumineux pour la consultation mobile." }
                    output.write(buffer, 0, count)
                }
            }
            check(connection.contentLengthLong < 0 || total == connection.contentLengthLong) { "Transfert interrompu. Réessaie la lecture." }
            if (cancelled()) throw CancellationException("Lecture annulée.")
        } finally {
            active.compareAndSet(connection, null)
            connection.disconnect()
        }
    }

    private fun request(endpoint: URL, tls: SSLContext, token: String?, path: String, body: JSONObject?, runId: Long): JSONObject {
        val connection = URL(endpoint, path).openConnection() as HttpsURLConnection
        try {
            synchronized(guard) {
                if (closed || generation != runId) throw CancellationException("Requête annulée.")
                active.set(connection)
            }
            connection.sslSocketFactory = tls.socketFactory
            // Default hostname verification remains enabled (certificate SAN contains PC IP).
            connection.instanceFollowRedirects = false
            connection.connectTimeout = 5000
            connection.readTimeout = 12000
            connection.setRequestProperty("Accept", "application/json")
            token?.let { connection.setRequestProperty("Authorization", "Bearer $it") }
            if (body != null) {
                val data = body.toString().toByteArray(Charsets.UTF_8)
                connection.requestMethod = "POST"
                connection.doOutput = true
                connection.setRequestProperty("Content-Type", "application/json")
                connection.setFixedLengthStreamingMode(data.size)
                connection.outputStream.use { it.write(data) }
            }
            val code = connection.responseCode
            val stream = if (code == 200) connection.inputStream else connection.errorStream
            val bytes = stream?.use { it.readBytesLimited(256 * 1024) } ?: error("Réponse PC vide.")
            val response = JSONObject(String(bytes, Charsets.UTF_8))
            if (code == 403) throw AccessExpired(response.optString("error", "Accès expiré. Appaire à nouveau depuis le PC."))
            if (code != 200) error(response.optString("error", "Requête refusée par le PC."))
            synchronized(guard) {
                if (closed || generation != runId) throw CancellationException("Réponse annulée.")
            }
            return response
        } finally {
            active.compareAndSet(connection, null)
            connection.disconnect()
        }
    }

    private fun java.io.InputStream.readBytesLimited(limit: Int): ByteArray {
        val output = java.io.ByteArrayOutputStream()
        val buffer = ByteArray(4096)
        while (true) {
            val count = read(buffer)
            if (count < 0) break
            require(output.size() + count <= limit) { "Réponse PC trop volumineuse." }
            output.write(buffer, 0, count)
        }
        return output.toByteArray()
    }
}
