package com.ah.delta

import android.app.ActivityManager
import android.content.Context
import android.os.StatFs
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.currentCoroutineContext
import kotlinx.coroutines.ensureActive
import kotlinx.coroutines.withContext
import java.io.File
import java.io.FileOutputStream
import java.net.HttpURLConnection
import java.net.URL
import java.security.MessageDigest

/**
 * App-managed, checksum-gated download for the first Symphony model candidate.
 *
 * The candidate is not considered selected for production until the actual
 * Symphony memory and quality acceptance tests pass.
 */
object DeltaModelManager {
    const val MODEL_ID = "qwen3-0.6b-q4_0"
    const val FILE_NAME = "Qwen3-0.6B-Q4_0.gguf"
    const val EXPECTED_SHA256 =
        "da2572f16c06133561ce56accaa822216f2391ef4d37fba427801cd6736417d4"
    const val MODEL_URL =
        "https://huggingface.co/ggml-org/Qwen3-0.6B-GGUF/resolve/a41486f827d17edd055fe6b3b0ba3f8d427c0519/Qwen3-0.6B-Q4_0.gguf"

    private const val MAX_DOWNLOAD_BYTES = 500L * 1024L * 1024L
    private const val MIN_FREE_BYTES = 650L * 1024L * 1024L
    private const val BUFFER_SIZE = 64 * 1024

    sealed class State {
        data class Ready(val file: File) : State()
        data class Missing(val message: String) : State()
        data class Invalid(val message: String) : State()
    }

    fun modelFile(context: Context): File =
        File(File(context.filesDir, "models"), FILE_NAME)

    fun hasLoadMemory(context: Context): Boolean {
        val manager = context.getSystemService(Context.ACTIVITY_SERVICE) as? ActivityManager
            ?: return false
        val memory = ActivityManager.MemoryInfo()
        manager.getMemoryInfo(memory)
        return !memory.lowMemory && memory.availMem >= 600L * 1024L * 1024L
    }

    suspend fun inspect(context: Context): State = withContext(Dispatchers.IO) {
        val file = modelFile(context)
        if (!file.isFile) return@withContext State.Missing("Model has not been downloaded.")
        if (file.length() !in 1..MAX_DOWNLOAD_BYTES) {
            return@withContext State.Invalid("Stored model size is outside the accepted limit.")
        }
        val actual = sha256(file)
        if (!actual.equals(EXPECTED_SHA256, ignoreCase = true)) {
            return@withContext State.Invalid("Model checksum does not match the approved artifact.")
        }
        State.Ready(file)
    }

    suspend fun download(
        context: Context,
        onProgress: (downloadedBytes: Long, totalBytes: Long) -> Unit = { _, _ -> }
    ): File = withContext(Dispatchers.IO) {
        val existing = modelFile(context)
        if (existing.isFile && existing.length() in 1..MAX_DOWNLOAD_BYTES
            && sha256(existing).equals(EXPECTED_SHA256, ignoreCase = true)) {
            return@withContext existing
        }

        val modelsDir = existing.parentFile
            ?: throw IllegalStateException("Model storage directory is unavailable.")
        if (!modelsDir.exists() && !modelsDir.mkdirs()) {
            throw IllegalStateException("Delta could not create its model directory.")
        }
        val free = StatFs(modelsDir.absolutePath).availableBytes
        if (free < MIN_FREE_BYTES) {
            throw IllegalStateException("At least 650 MB of free storage is required for model verification.")
        }

        val part = File(modelsDir, "$FILE_NAME.download")
        if (part.exists() && !part.delete()) {
            throw IllegalStateException("An incomplete model download could not be cleared.")
        }

        var connection: HttpURLConnection? = null
        var downloaded = 0L
        var lastProgressUpdate = 0L
        val digest = MessageDigest.getInstance("SHA-256")
        try {
            var currentUrl = URL(MODEL_URL)
            var response: HttpURLConnection? = null
            for (redirect in 0..8) {
                currentCoroutineContext().ensureActive()
                val next = (currentUrl.openConnection() as HttpURLConnection).apply {
                    instanceFollowRedirects = false
                    connectTimeout = 20_000
                    readTimeout = 30_000
                    requestMethod = "GET"
                    setRequestProperty("User-Agent", "Delta-Android/0.3")
                    setRequestProperty("Accept-Encoding", "identity")
                }
                val code = next.responseCode
                if (code in 300..399) {
                    val location = next.getHeaderField("Location")
                    next.disconnect()
                    if (location.isNullOrBlank() || redirect == 8) {
                        throw IllegalStateException("Model download redirect could not be validated.")
                    }
                    val redirected = URL(currentUrl, location)
                    if (redirected.protocol != "https") {
                        throw IllegalStateException("Model download redirects must remain HTTPS.")
                    }
                    currentUrl = redirected
                    continue
                }
                if (code !in 200..299) {
                    next.disconnect()
                    throw IllegalStateException("Model download failed with HTTP $code.")
                }
                response = next
                break
            }
            connection = response ?: throw IllegalStateException("Model download did not produce a response.")

            val declaredLength = connection.contentLengthLong
            if (declaredLength > MAX_DOWNLOAD_BYTES) {
                throw IllegalStateException("Model artifact exceeds the approved download size limit.")
            }

            connection.inputStream.use { input ->
                FileOutputStream(part).use { output ->
                    val buffer = ByteArray(BUFFER_SIZE)
                    while (true) {
                        currentCoroutineContext().ensureActive()
                        val count = input.read(buffer)
                        if (count < 0) break
                        downloaded += count
                        if (downloaded > MAX_DOWNLOAD_BYTES) {
                            throw IllegalStateException("Model artifact exceeded the approved download size limit.")
                        }
                        digest.update(buffer, 0, count)
                        output.write(buffer, 0, count)
                        if (downloaded - lastProgressUpdate >= 1024L * 1024L || (declaredLength > 0 && downloaded == declaredLength)) {
                            lastProgressUpdate = downloaded
                            onProgress(downloaded, if (declaredLength > 0) declaredLength else -1L)
                        }
                    }
                    output.fd.sync()
                }
            }

            val actualHash = digest.digest().joinToString("") { "%02x".format(it) }
            if (!actualHash.equals(EXPECTED_SHA256, ignoreCase = true)) {
                throw IllegalStateException("Downloaded model checksum verification failed.")
            }

            // Keep any previous invalid artifact instead of silently deleting it.
            val previous = File(modelsDir, "$FILE_NAME.previous-invalid")
            if (existing.exists()) {
                if (previous.exists()) {
                    throw IllegalStateException("A previous unverified model is already preserved.")
                }
                if (!existing.renameTo(previous)) {
                    throw IllegalStateException("Could not preserve the previous model artifact.")
                }
            }
            if (!part.renameTo(existing)) {
                if (previous.exists()) previous.renameTo(existing)
                throw IllegalStateException("Verified model could not be activated atomically.")
            }
            existing
        } catch (error: Exception) {
            if (part.exists()) part.delete()
            throw error
        } finally {
            connection?.disconnect()
        }
    }

    private fun sha256(file: File): String {
        val digest = MessageDigest.getInstance("SHA-256")
        file.inputStream().buffered().use { input ->
            val buffer = ByteArray(BUFFER_SIZE)
            while (true) {
                val count = input.read(buffer)
                if (count < 0) break
                digest.update(buffer, 0, count)
            }
        }
        return digest.digest().joinToString("") { "%02x".format(it) }
    }
}
