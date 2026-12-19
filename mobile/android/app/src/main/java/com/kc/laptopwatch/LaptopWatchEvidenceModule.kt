package com.kc.laptopwatch

import com.facebook.react.ReactPackage
import com.facebook.react.bridge.Arguments
import com.facebook.react.bridge.NativeModule
import com.facebook.react.bridge.Promise
import com.facebook.react.bridge.ReadableMap
import com.facebook.react.bridge.ReactApplicationContext
import com.facebook.react.bridge.ReactContextBaseJavaModule
import com.facebook.react.bridge.ReactMethod
import com.facebook.react.uimanager.ViewManager
import okhttp3.OkHttpClient
import okhttp3.Request
import java.io.File
import java.security.MessageDigest
import java.security.SecureRandom
import java.security.cert.CertificateException
import java.security.cert.X509Certificate
import java.util.concurrent.Executors
import java.util.concurrent.TimeUnit
import javax.net.ssl.SSLContext
import javax.net.ssl.TrustManager
import javax.net.ssl.X509TrustManager

/** Signed, pinned LAN evidence transfer into a single AndroidKeyStore vault. */
class LaptopWatchEvidenceModule(private val app: ReactApplicationContext)
    : ReactContextBaseJavaModule(app) {
    private val executor = Executors.newSingleThreadExecutor()

    override fun getName() = "LaptopWatchEvidence"

    private fun directory(): File {
        val root = File(app.noBackupFilesDir, "evidence")
        require(root.isDirectory || root.mkdirs()) { "Private storage not available" }
        require(!root.isSymbolicLink()) { "Unsafe evidence directory" }
        LaptopWatchEvidenceVault.reapPendingDownloads(root)
        val old = File(app.filesDir, "evidence")
        if (old.exists() && old.canonicalPath != root.canonicalPath) {
            LaptopWatchEvidenceVault.migrateLegacy(old, root)
        }
        return root
    }

    @ReactMethod
    fun downloadPinned(input: ReadableMap, promise: Promise) {
        executor.execute {
            try {
                val host = input.getString("host") ?: error("Missing host")
                val a = host.split(".").map {
                    require(it.matches(Regex("0|[1-9][0-9]{0,2}")))
                    it.toInt().also { n -> require(n in 0..255) }
                }
                require(a.size == 4 && (a[0] == 10 ||
                    (a[0] == 172 && a[1] in 16..31) ||
                    (a[0] == 192 && a[1] == 168))) { "Private LAN only" }
                val port = input.getInt("port")
                require(port in 1024..65535)
                val pin = input.getString("tlsFingerprint") ?: error("Missing pin")
                require(pin.matches(Regex("[a-f0-9]{64}")))
                val path = input.getString("path") ?: error("Missing evidence")
                val match = Regex("^/api/evidence/(photo|video)/([a-f0-9]{32})$").matchEntire(path)
                    ?: error("Invalid signed evidence path")
                require(input.getString("method") == "GET")
                require(input.getString("bodyBase64") == "")
                val headers = input.getMap("headers") ?: error("Missing signed headers")
                val fields = listOf(
                    "X-LaptopWatch-Device", "X-LaptopWatch-Nonce",
                    "X-LaptopWatch-Timestamp", "X-LaptopWatch-Signature",
                )
                require(fields.all {
                    !headers.isNull(it) && (headers.getString(it)?.length ?: 0) in 1..256
                })
                val expected = ByteArray(32) { i ->
                    pin.substring(i * 2, i * 2 + 2).toInt(16).toByte()
                }
                val trust = object : X509TrustManager {
                    override fun getAcceptedIssuers(): Array<X509Certificate> = emptyArray()
                    override fun checkClientTrusted(chain: Array<X509Certificate>, authType: String) {
                        throw CertificateException("Not supported")
                    }
                    override fun checkServerTrusted(chain: Array<X509Certificate>, authType: String) {
                        if (chain.isEmpty()) throw CertificateException("No desktop certificate")
                        chain[0].checkValidity()
                        if (!MessageDigest.isEqual(
                            MessageDigest.getInstance("SHA-256").digest(chain[0].encoded), expected,
                        )) throw CertificateException("Owner certificate mismatch")
                    }
                }
                val tls = SSLContext.getInstance("TLS")
                tls.init(null, arrayOf<TrustManager>(trust), SecureRandom())
                val client = OkHttpClient.Builder()
                    .sslSocketFactory(tls.socketFactory, trust)
                    .hostnameVerifier { candidate, _ -> candidate == host }
                    .connectTimeout(4, TimeUnit.SECONDS)
                    .callTimeout(60, TimeUnit.SECONDS)
                    .followRedirects(false)
                    .followSslRedirects(false)
                    .build()
                val builder = Request.Builder().url("https://$host:$port$path")
                for (field in fields) {
                    val value = headers.getString(field) ?: error("Unsigned request")
                    require(value.all { it.code in 32..126 })
                    builder.header(field, value)
                }

                val root = directory()
                val kind = match.groupValues[1]
                val id = match.groupValues[2]
                val extension = if (kind == "photo") "jpg" else "mp4"
                val file = LaptopWatchEvidenceVault.vaultFile(root, kind, id)
                val decrypted = File(root, ".decrypted")
                LaptopWatchEvidenceVault.prepare(decrypted)
                val maximum = if (kind == "photo") 16L * 1024 * 1024 else 128L * 1024 * 1024

                // Reopen an existing encrypted copy without requiring the laptop.
                if (!file.exists()) {
                    client.newCall(builder.get().build()).execute().use { response ->
                        require(response.code == 200) { "Desktop evidence unavailable" }
                        val contentType = response.header("Content-Type") ?: ""
                        require(contentType.startsWith(
                            if (kind == "photo") "image/jpeg" else "video/mp4",
                        ))
                        val body = response.body ?: error("Empty evidence")
                        // Encrypt the response stream directly; no plaintext download staging file.
                        body.byteStream().use { input ->
                            LaptopWatchEvidenceVault.encryptStream(input, file, kind, id, maximum)
                        }
                    }
                } else {
                    require(file.isFile && !file.isSymbolicLink()) { "Unsafe vault entry" }
                }

                val preview = LaptopWatchEvidenceVault.openLocal(root, kind, id)
                val result = Arguments.createMap()
                result.putString("uri", "file://${preview.absolutePath}")
                result.putString("vaultUri", "file://${file.absolutePath}")
                result.putDouble("sizeBytes", preview.length().toDouble())
                result.putString("kind", kind)
                result.putString("id", id)
                result.putString("extension", extension)
                promise.resolve(result)
            } catch (_: Exception) {
                promise.reject("EVIDENCE_UNAVAILABLE", "Signed private evidence download failed")
            }
        }
    }

    @ReactMethod
    fun openLocal(kind: String, id: String, promise: Promise) {
        executor.execute {
            try {
                val preview = LaptopWatchEvidenceVault.openLocal(directory(), kind, id)
                promise.resolve("file://${preview.absolutePath}")
            } catch (_: Exception) {
                promise.reject("EVIDENCE_OPEN_FAILED", "Private encrypted evidence could not be opened")
            }
        }
    }

    @ReactMethod
    fun closePreview(kind: String, id: String, promise: Promise) {
        executor.execute {
            try {
                LaptopWatchEvidenceVault.closePreview(directory(), kind, id)
                promise.resolve(true)
            } catch (_: Exception) {
                promise.reject("EVIDENCE_PREVIEW_CLOSE_FAILED", "Private preview could not be closed")
            }
        }
    }

    private fun File.isSymbolicLink(): Boolean = java.nio.file.Files.isSymbolicLink(toPath())
}

class LaptopWatchEvidencePackage : ReactPackage {
    override fun createNativeModules(context: ReactApplicationContext): List<NativeModule> =
        listOf(LaptopWatchEvidenceModule(context))

    override fun createViewManagers(context: ReactApplicationContext): List<ViewManager<*, *>> =
        emptyList()
}
