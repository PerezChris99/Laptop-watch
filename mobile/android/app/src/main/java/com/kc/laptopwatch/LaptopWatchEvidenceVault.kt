package com.kc.laptopwatch

import android.security.keystore.KeyGenParameterSpec
import android.security.keystore.KeyProperties
import java.io.ByteArrayOutputStream
import java.io.File
import java.io.FileInputStream
import java.io.FileOutputStream
import java.nio.file.Files
import java.nio.file.StandardCopyOption
import java.security.KeyStore
import java.security.SecureRandom
import javax.crypto.Cipher
import javax.crypto.KeyGenerator
import javax.crypto.SecretKey
import javax.crypto.spec.GCMParameterSpec

/** AndroidKeyStore-backed authenticated evidence vault.
 * Format: LWEV1 || 96-bit random nonce base || repeated length+ciphertext+tag ||
 * zero length + authenticated empty terminator. Plaintext is never returned
 * until every record and the terminal record have authenticated.
 */
internal object LaptopWatchEvidenceVault {
    private const val ALIAS = "com.kc.laptopwatch.evidence.aesgcm.v1"
    private const val MAGIC_TEXT = "LWEV1"
    private const val CHUNK_BYTES = 1024 * 1024
    private const val TAG_BYTES = 16
    private const val HEADER_BYTES = 17
    private const val MAX_BYTES = 128L * 1024 * 1024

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
                // A fresh 96-bit random base plus a monotonic per-file counter
                // guarantees unique nonces for each chunk under this key.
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
        require(!Files.isSymbolicLink(directory.toPath()))
        if (!directory.exists()) require(directory.mkdirs()) { "Private evidence directory unavailable" }
        require(directory.isDirectory && !Files.isSymbolicLink(directory.toPath()))
        directory.setReadable(false, false)
        directory.setWritable(false, false)
        directory.setExecutable(false, false)
        directory.setReadable(true, true)
        directory.setWritable(true, true)
        directory.setExecutable(true, true)
    }

    private fun readChunk(input: FileInputStream): ByteArray {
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

    fun encryptFile(source: File, target: File, kind: String, id: String): Long {
        require(kind == "photo" || kind == "video")
        decodeId(id)
        require(source.isFile && !Files.isSymbolicLink(source.toPath()))
        require(source.length() in 1..MAX_BYTES) { "Evidence size limit exceeded" }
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
            FileInputStream(source).use { input ->
                FileOutputStream(temporary).use { output ->
                    output.write(header)
                    while (true) {
                        val chunk = readChunk(input)
                        if (chunk.isEmpty()) break
                        require(counter < 0xffffffffL) { "Evidence has too many chunks" }
                        val sealed = cipher(
                            Cipher.ENCRYPT_MODE, base, counter, header, kind, id, false,
                        ).doFinal(chunk)
                        output.write(byteArrayOf(
                            (sealed.size ushr 24).toByte(), (sealed.size ushr 16).toByte(),
                            (sealed.size ushr 8).toByte(), sealed.size.toByte(),
                        ))
                        output.write(sealed)
                        total += chunk.size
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
            }
            Files.move(temporary.toPath(), target.toPath(), StandardCopyOption.ATOMIC_MOVE)
            target.setReadable(false, false)
            target.setWritable(false, false)
            target.setReadable(true, true)
            target.setWritable(true, true)
            return target.length()
        } catch (error: Exception) {
            temporary.delete()
            target.delete()
            throw error
        }
    }

    fun decryptToTemp(source: File, directory: File, kind: String, id: String): File {
        require(kind == "photo" || kind == "video")
        decodeId(id)
        require(source.isFile && !Files.isSymbolicLink(source.toPath()))
        require(source.length() in (HEADER_BYTES + 4L + TAG_BYTES)..(MAX_BYTES + 8192L))
        safeDirectory(directory)
        val target = File.createTempFile("laptopwatch-$kind-$id-", if (kind == "photo") ".jpg" else ".mp4", directory)
        try {
            FileInputStream(source).use { input ->
                FileOutputStream(target).use { output ->
                    val header = ByteArray(HEADER_BYTES)
                    require(input.read(header) == HEADER_BYTES && header.copyOfRange(0, 5)
                        .contentEquals(MAGIC_TEXT.toByteArray(Charsets.US_ASCII))) {
                        "Invalid encrypted evidence header"
                    }
                    val base = header.copyOfRange(5, HEADER_BYTES)
                    var counter = 0L
                    var total = 0L
                    var shortChunkSeen = false
                    while (true) {
                        val lengthBytes = ByteArray(4)
                        require(input.read(lengthBytes) == 4) { "Truncated encrypted evidence" }
                        val length = ((lengthBytes[0].toLong() and 0xff) shl 24) or
                            ((lengthBytes[1].toLong() and 0xff) shl 16) or
                            ((lengthBytes[2].toLong() and 0xff) shl 8) or
                            (lengthBytes[3].toLong() and 0xff)
                        if (length == 0L) {
                            val tag = ByteArray(TAG_BYTES)
                            require(input.read(tag) == TAG_BYTES) { "Truncated evidence terminator" }
                            val verified = cipher(
                                Cipher.DECRYPT_MODE, base, counter, header, kind, id, true,
                            ).doFinal(tag)
                            require(verified.isEmpty() && input.read() == -1) {
                                "Invalid evidence terminator"
                            }
                            break
                        }
                        require(!shortChunkSeen) { "Data follows a partial evidence chunk" }
                        require(length in (TAG_BYTES + 1).toLong()..(CHUNK_BYTES + TAG_BYTES).toLong()) {
                            "Invalid evidence chunk length"
                        }
                        val sealed = ByteArray(length.toInt())
                        var offset = 0
                        while (offset < sealed.size) {
                            val read = input.read(sealed, offset, sealed.size - offset)
                            require(read > 0) { "Truncated encrypted evidence chunk" }
                            offset += read
                        }
                        val plaintext = cipher(
                            Cipher.DECRYPT_MODE, base, counter, header, kind, id, false,
                        ).doFinal(sealed)
                        require(plaintext.isNotEmpty() && plaintext.size <= CHUNK_BYTES)
                        total += plaintext.size
                        require(total <= MAX_BYTES) { "Evidence exceeds plaintext size limit" }
                        output.write(plaintext)
                        shortChunkSeen = plaintext.size < CHUNK_BYTES
                        counter++
                    }
                    require(total > 0)
                    output.fd.sync()
                }
            }
            return target
        } catch (error: Exception) {
            target.delete()
            throw error
        }
    }

    fun prepare(directory: File) {
        safeDirectory(directory)
        val cutoff = System.currentTimeMillis() - 60 * 60 * 1000
        directory.listFiles()?.forEach { file ->
            if (file.isFile && !Files.isSymbolicLink(file.toPath()) && file.lastModified() < cutoff) {
                file.delete()
            }
        }
    }
}
