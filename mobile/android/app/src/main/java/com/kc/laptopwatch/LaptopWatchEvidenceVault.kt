package com.kc.laptopwatch

import android.security.keystore.KeyGenParameterSpec
import android.security.keystore.KeyProperties
import java.io.ByteArrayOutputStream
import java.io.File
import java.io.FileInputStream
import java.io.FileOutputStream
import java.io.InputStream
import java.nio.file.Files
import java.nio.file.StandardCopyOption
import java.security.KeyStore
import java.security.MessageDigest
import java.security.SecureRandom
import javax.crypto.Cipher
import javax.crypto.KeyGenerator
import javax.crypto.SecretKey
import javax.crypto.spec.GCMParameterSpec

/** AndroidKeyStore-backed authenticated evidence vault.
 * The on-disk LWEV1 format is interoperable with the desktop AES-GCM vault:
 * 17-byte header, 12-byte nonce base, counter-derived 96-bit chunk nonces,
 * length-prefixed ciphertext+tag chunks and an authenticated empty terminator.
 */
internal object LaptopWatchEvidenceVault {
    private const val ALIAS = "com.kc.laptopwatch.evidence.aesgcm.v1"
    private const val MAGIC_TEXT = "LWEV1"
    private const val CHUNK_BYTES = 1024 * 1024
    private const val TAG_BYTES = 16
    private const val HEADER_BYTES = 17
    private const val MAX_BYTES = 128L * 1024 * 1024
    private const val MAX_ENCRYPTED_BYTES = MAX_BYTES + 8192L
    private val gate = Any()

    data class StoredEvidence(val plaintextBytes: Long, val encryptedBytes: Long)

    private fun key(): SecretKey {
        val store = KeyStore.getInstance("AndroidKeyStore")
        store.load(null)
        val existing = store.getKey(ALIAS, null) as? SecretKey
        if (existing != null) return existing

        val generator = KeyGenerator.getInstance(KeyProperties.KEY_ALGORITHM_AES, "AndroidKeyStore")
        generator.init(
            KeyGenParameterSpec.Builder(
                ALIAS,
                KeyProperties.PURPOSE_ENCRYPT or KeyProperties.PURPOSE_DECRYPT,
            )
                .setKeySize(256)
                .setBlockModes(KeyProperties.BLOCK_MODE_GCM)
                .setEncryptionPaddings(KeyProperties.ENCRYPTION_PADDING_NONE)
                .setRandomizedEncryptionRequired(false)
                .build(),
        )
        return generator.generateKey()
    }

    private fun decodeId(id: String): ByteArray {
        require(id.matches(Regex("[a-f0-9]{32}")))
        return ByteArray(16) { i -> id.substring(i * 2, i * 2 + 2).toInt(16).toByte() }
    }

    private fun nonce(base: ByteArray, counter: Long): ByteArray {
        require(base.size == 12 && counter in 0..0xffffffffL)
        val value = base.clone()
        var carry = counter
        for (i in 11 downTo 0) {
            val sum = (value[i].toInt() and 0xff) + (carry and 0xff).toInt()
            value[i] = sum.toByte()
            carry = (carry ushr 8) + (sum ushr 8)
        }
        require(carry == 0L) { "Evidence nonce counter overflow" }
        return value
    }

    private fun aad(header: ByteArray, kind: String, id: String,
                    counter: Long, final: Boolean): ByteArray {
        require(kind == "photo" || kind == "video")
        val output = ByteArrayOutputStream()
        output.write(header)
        output.write(0)
        output.write(kind.toByteArray(Charsets.US_ASCII))
        output.write(0)
        output.write(decodeId(id))
        output.write(byteArrayOf(
            (counter ushr 24).toByte(), (counter ushr 16).toByte(),
            (counter ushr 8).toByte(), counter.toByte(),
        ))
        output.write(if (final) 1 else 0)
        return output.toByteArray()
    }

    private fun cipher(mode: Int, base: ByteArray, counter: Long,
                       header: ByteArray, kind: String, id: String,
                       final: Boolean): Cipher {
        val result = Cipher.getInstance("AES/GCM/NoPadding")
        result.init(mode, key(), GCMParameterSpec(128, nonce(base, counter)))
        result.updateAAD(aad(header, kind, id, counter, final))
        return result
    }

    private fun safeDirectory(directory: File) {
        require(!Files.isSymbolicLink(directory.toPath())) { "Unsafe private directory" }
        if (!directory.exists()) require(directory.mkdirs()) { "Private evidence directory unavailable" }
        require(directory.isDirectory && !Files.isSymbolicLink(directory.toPath()))
        directory.setReadable(false, false)
        directory.setWritable(false, false)
        directory.setExecutable(false, false)
        directory.setReadable(true, true)
        directory.setWritable(true, true)
        directory.setExecutable(true, true)
    }

    private fun readExact(input: InputStream, amount: Int): ByteArray {
        require(amount >= 0)
        val result = ByteArray(amount)
        var offset = 0
        while (offset < amount) {
            val read = input.read(result, offset, amount - offset)
            require(read > 0) { "Truncated encrypted evidence" }
            offset += read
        }
        return result
    }

    private fun readChunk(input: InputStream): ByteArray {
        val buffer = ByteArray(CHUNK_BYTES)
        var length = 0
        while (length < buffer.size) {
            val read = input.read(buffer, length, buffer.size - length)
            if (read < 0) break
            if (read == 0) continue
            length += read
        }
        return buffer.copyOf(length)
    }

    /** Encrypts a network/file stream directly; no plaintext staging file is created. */
    fun encryptStream(source: InputStream, target: File, kind: String, id: String,
                      maxPlaintextBytes: Long = MAX_BYTES): StoredEvidence = synchronized(gate) {
        require(kind == "photo" || kind == "video")
        decodeId(id)
        require(maxPlaintextBytes in 1..MAX_BYTES)
        safeDirectory(target.parentFile ?: error("Missing evidence directory"))
        require(!target.exists() && !Files.isSymbolicLink(target.toPath())) {
            "Evidence destination already exists"
        }
        val temporary = File.createTempFile(".laptopwatch-vault-", ".tmp", target.parentFile)
        val base = ByteArray(12).also { SecureRandom().nextBytes(it) }
        val header = MAGIC_TEXT.toByteArray(Charsets.US_ASCII) + base
        var counter = 0L
        var total = 0L
        try {
            FileOutputStream(temporary).use { output ->
                output.write(header)
                while (true) {
                    val chunk = readChunk(source)
                    if (chunk.isEmpty()) break
                    total += chunk.size
                    require(total <= maxPlaintextBytes) { "Evidence size limit exceeded" }
                    require(counter < 0xffffffffL) { "Evidence has too many chunks" }
                    val sealed = cipher(
                        Cipher.ENCRYPT_MODE, base, counter, header, kind, id, false,
                    ).doFinal(chunk)
                    output.write(byteArrayOf(
                        (sealed.size ushr 24).toByte(), (sealed.size ushr 16).toByte(),
                        (sealed.size ushr 8).toByte(), sealed.size.toByte(),
                    ))
                    output.write(sealed)
                    counter++
                }
                require(total > 0) { "Evidence is empty" }
                val terminal = cipher(
                    Cipher.ENCRYPT_MODE, base, counter, header, kind, id, true,
                ).doFinal(ByteArray(0))
                output.write(ByteArray(4))
                output.write(terminal)
                output.fd.sync()
            }
            // Never replace an existing evidence object. Publish atomically.
            Files.move(temporary.toPath(), target.toPath(), StandardCopyOption.ATOMIC_MOVE)
            target.setReadable(false, false)
            target.setWritable(false, false)
            target.setReadable(true, true)
            target.setWritable(true, true)
            StoredEvidence(total, target.length())
        } catch (error: Exception) {
            temporary.delete()
            throw error
        }
    }

    fun encryptFile(source: File, target: File, kind: String, id: String,
                    maxPlaintextBytes: Long = MAX_BYTES): StoredEvidence {
        require(source.isFile && !Files.isSymbolicLink(source.toPath()))
        require(source.length() in 1..maxPlaintextBytes) { "Evidence size limit exceeded" }
        return FileInputStream(source).use { encryptStream(it, target, kind, id, maxPlaintextBytes) }
    }

    /** Decrypts only to a 0600 app-private temp file, returning it after full authentication. */
    fun decryptToTemp(source: File, directory: File, kind: String, id: String,
                      maxPlaintextBytes: Long = MAX_BYTES): File = synchronized(gate) {
        require(kind == "photo" || kind == "video")
        decodeId(id)
        require(maxPlaintextBytes in 1..MAX_BYTES)
        require(source.isFile && !Files.isSymbolicLink(source.toPath()))
        require(source.length() in (HEADER_BYTES + 4L + TAG_BYTES)..(maxPlaintextBytes + 8192L))
        safeDirectory(directory)
        val target = File.createTempFile(
            "laptopwatch-$kind-$id-",
            if (kind == "photo") ".jpg" else ".mp4",
            directory,
        )
        try {
            FileInputStream(source).use { input ->
                FileOutputStream(target).use { output ->
                    val header = readExact(input, HEADER_BYTES)
                    require(header.copyOfRange(0, 5)
                        .contentEquals(MAGIC_TEXT.toByteArray(Charsets.US_ASCII))) {
                        "Invalid encrypted evidence header"
                    }
                    val base = header.copyOfRange(5, HEADER_BYTES)
                    var counter = 0L
                    var total = 0L
                    var shortChunkSeen = false
                    while (true) {
                        val lengthBytes = readExact(input, 4)
                        val length = ((lengthBytes[0].toLong() and 0xff) shl 24) or
                            ((lengthBytes[1].toLong() and 0xff) shl 16) or
                            ((lengthBytes[2].toLong() and 0xff) shl 8) or
                            (lengthBytes[3].toLong() and 0xff)
                        if (length == 0L) {
                            val tag = readExact(input, TAG_BYTES)
                            val verified = cipher(
                                Cipher.DECRYPT_MODE, base, counter, header, kind, id, true,
                            ).doFinal(tag)
                            require(verified.isEmpty() && input.read() == -1) {
                                "Invalid evidence terminator or trailing bytes"
                            }
                            break
                        }
                        require(!shortChunkSeen) { "Data follows a partial evidence chunk" }
                        require(length in (TAG_BYTES + 1).toLong()..(CHUNK_BYTES + TAG_BYTES).toLong()) {
                            "Invalid evidence chunk length"
                        }
                        val sealed = readExact(input, length.toInt())
                        val plaintext = cipher(
                            Cipher.DECRYPT_MODE, base, counter, header, kind, id, false,
                        ).doFinal(sealed)
                        require(plaintext.isNotEmpty() && plaintext.size <= CHUNK_BYTES)
                        total += plaintext.size
                        require(total <= maxPlaintextBytes) { "Evidence exceeds plaintext size limit" }
                        output.write(plaintext)
                        shortChunkSeen = plaintext.size < CHUNK_BYTES
                        counter++
                    }
                    require(total > 0) { "Evidence is empty" }
                    output.fd.sync()
                }
            }
            target.setReadable(false, false)
            target.setWritable(false, false)
            target.setReadable(true, true)
            target.setWritable(true, true)
            target
        } catch (error: Exception) {
            target.delete()
            throw error
        }
    }

    /** Reap only native-owned interrupted transfer files; unknown entries fail closed. */
    fun reapPendingDownloads(directory: File, force: Boolean = false) = synchronized(gate) {
        if (!directory.exists()) return@synchronized
        safeDirectory(directory)
        val pending = File(directory, ".pending")
        if (!pending.exists()) return@synchronized
        require(pending.isDirectory && !Files.isSymbolicLink(pending.toPath())) {
            "Unsafe pending evidence directory"
        }
        val cutoff = System.currentTimeMillis() - 60 * 60 * 1000
        val items = pending.listFiles() ?: error("Cannot inspect pending evidence")
        val pattern = Regex("\\.download-[A-Fa-f0-9-]{36}")
        for (item in items) {
            require(pattern.matches(item.name) && item.isFile &&
                !Files.isSymbolicLink(item.toPath())) {
                "Unknown pending evidence entry; refusing cleanup"
            }
            if (force || item.lastModified() < cutoff) {
                require(item.delete()) { "Interrupted evidence could not be removed" }
            }
        }
        if (pending.listFiles()?.isEmpty() == true) {
            require(pending.delete()) { "Pending evidence directory could not be removed" }
        }
    }

    fun vaultFile(directory: File, kind: String, id: String): File {
        require(kind == "photo" || kind == "video")
        decodeId(id)
        safeDirectory(directory)
        reapPendingDownloads(directory)
        val extension = if (kind == "photo") "jpg" else "mp4"
        return File(directory, "$kind-$id.$extension.lwenc")
    }

    fun openLocal(directory: File, kind: String, id: String): File {
        val encrypted = vaultFile(directory, kind, id)
        require(encrypted.isFile && !Files.isSymbolicLink(encrypted.toPath()))
        val decrypted = File(directory, ".decrypted")
        prepare(decrypted)
        val max = if (kind == "photo") 16L * 1024 * 1024 else MAX_BYTES
        return decryptToTemp(encrypted, decrypted, kind, id, max)
    }

    fun closePreview(directory: File, kind: String, id: String) = synchronized(gate) {
        require(kind == "photo" || kind == "video")
        decodeId(id)
        val decrypted = File(directory, ".decrypted")
        if (decrypted.exists()) {
            require(decrypted.isDirectory && !Files.isSymbolicLink(decrypted.toPath()))
            decrypted.listFiles()?.forEach { file ->
                if (file.name.startsWith("laptopwatch-$kind-$id-") &&
                    (file.name.endsWith(".jpg") || file.name.endsWith(".mp4"))) {
                    require(file.isFile && !Files.isSymbolicLink(file.toPath()))
                    require(file.delete()) { "Private preview could not be removed" }
                }
            }
        }
    }

    fun deleteLocal(directory: File, kind: String, id: String) = synchronized(gate) {
        val encrypted = vaultFile(directory, kind, id)
        require(encrypted.isFile && !Files.isSymbolicLink(encrypted.toPath()))
        require(encrypted.delete()) { "Private encrypted evidence could not be removed" }
        closePreview(directory, kind, id)
    }

    /** One-use migration from the former plaintext Android app-private evidence path. */
    fun migrateLegacy(oldDirectory: File, newDirectory: File) = synchronized(gate) {
        if (!oldDirectory.exists()) return@synchronized
        require(oldDirectory.isDirectory && !Files.isSymbolicLink(oldDirectory.toPath()))
        reapPendingDownloads(oldDirectory, force = true)
        safeDirectory(newDirectory)
        reapPendingDownloads(newDirectory)
        val entries = oldDirectory.listFiles() ?: error("Cannot inspect legacy evidence")
        val pattern = Regex("(photo|video)-([a-f0-9]{32})\\.(jpg|mp4)")
        val decrypted = File(newDirectory, ".decrypted")
        prepare(decrypted)
        for (raw in entries) {
            val match = pattern.matchEntire(raw.name)
                ?: error("Unknown legacy evidence entry; refusing destructive migration")
            require(raw.isFile && !Files.isSymbolicLink(raw.toPath()) && raw.length() in 1..MAX_BYTES)
            val kind = match.groupValues[1]
            val id = match.groupValues[2]
            val ext = match.groupValues[3]
            require((kind == "photo" && ext == "jpg") || (kind == "video" && ext == "mp4"))
            val target = vaultFile(newDirectory, kind, id)
            if (!target.exists()) {
                encryptFile(raw, target, kind, id,
                    if (kind == "photo") 16L * 1024 * 1024 else MAX_BYTES)
            }
            val check = decryptToTemp(
                target, decrypted, kind, id,
                if (kind == "photo") 16L * 1024 * 1024 else MAX_BYTES,
            )
            try {
                require(sha256(raw) == sha256(check)) {
                    "Legacy and encrypted evidence differ; original preserved"
                }
            } finally {
                check.delete()
            }
            require(raw.delete()) { "Legacy evidence could not be removed after verification" }
        }
        require(oldDirectory.delete()) { "Legacy evidence folder could not be removed" }
    }

    fun deleteAllLocal(directory: File) = synchronized(gate) {
        if (!directory.exists()) {
            destroyKey()
            return@synchronized
        }
        require(directory.isDirectory && !Files.isSymbolicLink(directory.toPath()))
        reapPendingDownloads(directory, force = true)
        val entries = directory.listFiles() ?: error("Cannot inspect private evidence")
        for (entry in entries) {
            if (entry.name == ".decrypted") {
                require(entry.isDirectory && !Files.isSymbolicLink(entry.toPath()))
                entry.listFiles()?.forEach { preview ->
                    require(preview.isFile && !Files.isSymbolicLink(preview.toPath()) &&
                        preview.name.matches(Regex("laptopwatch-(photo|video)-[a-f0-9]{32}-[A-Za-z0-9-]+\\.(jpg|mp4)")))
                    require(preview.delete())
                }
                require(entry.delete())
            } else {
                require(entry.isFile && !Files.isSymbolicLink(entry.toPath()) &&
                    entry.name.matches(Regex("(photo-[a-f0-9]{32}[.]jpg|video-[a-f0-9]{32}[.]mp4)[.]lwenc")))
                require(entry.delete())
            }
        }
        require(directory.delete())
        destroyKey()
    }

    private fun sha256(file: File): ByteArray {
        val digest = MessageDigest.getInstance("SHA-256")
        FileInputStream(file).use { input ->
            val buffer = ByteArray(16_384)
            while (true) {
                val count = input.read(buffer)
                if (count < 0) break
                if (count > 0) digest.update(buffer, 0, count)
            }
        }
        return digest.digest()
    }

    fun destroyKey() = synchronized(gate) {
        val store = KeyStore.getInstance("AndroidKeyStore")
        store.load(null)
        if (store.containsAlias(ALIAS)) store.deleteEntry(ALIAS)
    }

    fun prepare(directory: File) = synchronized(gate) {
        safeDirectory(directory)
        val cutoff = System.currentTimeMillis() - 60 * 60 * 1000
        directory.listFiles()?.forEach { file ->
            if (file.isFile && !Files.isSymbolicLink(file.toPath()) && file.lastModified() < cutoff) {
                file.delete()
            }
        }
    }
}
