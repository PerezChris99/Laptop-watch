package com.kc.laptopwatch

import android.app.Activity
import android.content.Intent
import com.facebook.react.ReactPackage
import com.facebook.react.bridge.ActivityEventListener
import com.facebook.react.bridge.BaseActivityEventListener
import com.facebook.react.bridge.NativeModule
import com.facebook.react.bridge.Promise
import com.facebook.react.bridge.ReactApplicationContext
import com.facebook.react.bridge.ReactContextBaseJavaModule
import com.facebook.react.bridge.ReactMethod
import com.facebook.react.uimanager.ViewManager
import java.io.File
import java.nio.file.Files
import java.util.concurrent.Executors

/** Explicit export from the encrypted vault through Android's document picker. */
class LaptopWatchEvidenceManagement(private val app: ReactApplicationContext)
    : ReactContextBaseJavaModule(app) {
    private val worker = Executors.newSingleThreadExecutor()
    private var pending: Promise? = null
    private var source: File? = null
    private var reportContent: String? = null
    private val requestCode = 0x5A21

    override fun getName() = "LaptopWatchEvidenceManagement"

    private fun directory(): File {
        val root = File(app.noBackupFilesDir, "evidence")
        require(root.isDirectory || root.mkdirs()) { "Private evidence directory unavailable" }
        require(!Files.isSymbolicLink(root.toPath())) { "Unsafe evidence directory" }
        LaptopWatchEvidenceVault.reapPendingDownloads(root)
        val old = File(app.filesDir, "evidence")
        if (old.exists() && old.canonicalPath != root.canonicalPath) {
            LaptopWatchEvidenceVault.migrateLegacy(old, root)
        }
        return root
    }

    private fun verified(kind: String, id: String): File =
        LaptopWatchEvidenceVault.openLocal(directory(), kind, id)

    @ReactMethod
    fun deleteLocal(kind: String, id: String, promise: Promise) {
        worker.execute {
            try {
                LaptopWatchEvidenceVault.deleteLocal(directory(), kind, id)
                promise.resolve(true)
            } catch (_: Exception) {
                promise.reject("EVIDENCE_DELETE_FAILED", "Private encrypted evidence could not be removed")
            }
        }
    }

    /** Explicit unpair purge; removes only allowlisted vault and decrypted-preview files. */
    @ReactMethod
    fun deleteAllLocal(promise: Promise) {
        worker.execute {
            try {
                LaptopWatchEvidenceVault.deleteAllLocal(directory())
                promise.resolve(true)
            } catch (_: Exception) {
                promise.reject("EVIDENCE_PURGE_FAILED", "Private evidence was not fully purged")
            }
        }
    }

    @ReactMethod
    fun exportLocal(kind: String, id: String, promise: Promise) {
        app.runOnUiQueueThread {
            try {
                check(pending == null) { "A file export is already in progress" }
                val activity = app.currentActivity ?: error("Open the app to export evidence")
                val file = verified(kind, id)
                pending = promise
                source = file
                val intent = Intent(Intent.ACTION_CREATE_DOCUMENT)
                    .addCategory(Intent.CATEGORY_OPENABLE)
                    .setType(if (kind == "photo") "image/jpeg" else "video/mp4")
                    .putExtra(Intent.EXTRA_TITLE, "$kind-$id.${if (kind == "photo") "jpg" else "mp4"}")
                    .addFlags(Intent.FLAG_GRANT_WRITE_URI_PERMISSION)
                activity.startActivityForResult(intent, requestCode)
            } catch (_: Exception) {
                pending = null
                source?.delete()
                source = null
                promise.reject("EVIDENCE_EXPORT_FAILED", "Could not open a safe file-export picker")
            }
        }
    }

    @ReactMethod
    fun exportReport(format: String, content: String, promise: Promise) {
        app.runOnUiQueueThread {
            try {
                require(format in setOf("csv", "text") && content.length <= 131_072 &&
                    content.none { it == '\u0000' })
                check(pending == null) { "An export is already in progress" }
                val activity = app.currentActivity ?: error("Open the app to export a report")
                pending = promise
                source = null
                reportContent = content
                val intent = Intent(Intent.ACTION_CREATE_DOCUMENT)
                    .addCategory(Intent.CATEGORY_OPENABLE)
                    .setType(if (format == "csv") "text/csv" else "text/plain")
                    .putExtra(Intent.EXTRA_TITLE,
                        if (format == "csv") "LaptopWatch-incidents.csv"
                        else "LaptopWatch-incidents.txt")
                    .addFlags(Intent.FLAG_GRANT_WRITE_URI_PERMISSION)
                activity.startActivityForResult(intent, requestCode)
            } catch (_: Exception) {
                pending = null
                source = null
                reportContent = null
                promise.reject("REPORT_EXPORT_FAILED", "Could not open a safe report picker")
            }
        }
    }

    private val listener = object : BaseActivityEventListener() {
        override fun onActivityResult(activity: Activity, code: Int, resultCode: Int, data: Intent?) {
            if (code != requestCode) return
            val callback = pending ?: return
            val file = source
            val report = reportContent
            pending = null
            source = null
            reportContent = null
            if (resultCode != Activity.RESULT_OK || data?.data == null ||
                (file == null && report == null)) {
                file?.delete()
                callback.reject("EVIDENCE_EXPORT_CANCELLED", "Evidence export was not completed")
                return
            }
            val destination = data.data!!
            worker.execute {
                try {
                    val sink = app.contentResolver.openOutputStream(destination, "w")
                        ?: error("No writable destination")
                    sink.use { output ->
                        if (file != null) file.inputStream().use { input ->
                            input.copyTo(output, 16_384)
                        } else output.write((report ?: "").toByteArray(Charsets.UTF_8))
                    }
                    file?.delete()
                    callback.resolve(true)
                } catch (_: Exception) {
                    file?.delete()
                    callback.reject("EVIDENCE_EXPORT_FAILED", "Evidence export could not be completed")
                }
            }
        }
    }

    init { app.addActivityEventListener(listener) }
}

class LaptopWatchEvidenceManagementPackage : ReactPackage {
    override fun createNativeModules(context: ReactApplicationContext): List<NativeModule> =
        listOf(LaptopWatchEvidenceManagement(context))
    override fun createViewManagers(context: ReactApplicationContext): List<ViewManager<*, *>> =
        emptyList()
}
