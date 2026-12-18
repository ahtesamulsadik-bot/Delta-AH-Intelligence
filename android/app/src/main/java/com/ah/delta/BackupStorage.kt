package com.ah.delta

import android.content.Context
import android.os.ParcelFileDescriptor
import androidx.documentfile.provider.DocumentFile
import java.io.ByteArrayOutputStream
import java.security.MessageDigest
import java.text.SimpleDateFormat
import java.util.Date
import java.util.Locale

/** Backup files on the SAF-selected storage. Existing backups are never overwritten or deleted. */
object BackupStorage {
    private const val FOLDER = "Delta-Backups"
    private const val MAX_BYTES = 64 * 1024 * 1024

    private fun root(context: Context): DocumentFile =
        requireNotNull(UsbSafManager.getRoot(context)) {
            UsbSafManager.inspect(context).message
        }

    fun list(context: Context): List<DocumentFile> =
        root(context).findFile(FOLDER)?.listFiles()
            ?.filter { it.isFile && it.name?.endsWith(".dbk") == true }
            ?.sortedByDescending { it.name }
            ?: emptyList()

    fun read(context: Context, file: DocumentFile): ByteArray {
        val input = requireNotNull(context.contentResolver.openInputStream(file.uri)) {
            "Backup file cannot be opened."
        }
        return input.use { stream ->
            val output = ByteArrayOutputStream()
            val buffer = ByteArray(64 * 1024)
            while (true) {
                val count = stream.read(buffer)
                if (count < 0) break
                require(output.size() + count <= MAX_BYTES) { "Backup file is too large." }
                output.write(buffer, 0, count)
            }
            output.toByteArray()
        }
    }

    /** Write to a .part file, read it back, verify SHA-256, and only then rename. */
    fun write(context: Context, bytes: ByteArray, sha256: String): String {
        val root = root(context)
        val folder = root.findFile(FOLDER) ?: root.createDirectory(FOLDER)
        requireNotNull(folder) { "Backup folder cannot be created." }

        val stamp = SimpleDateFormat("yyyyMMdd-HHmmss-SSS", Locale.US).format(Date())
        val name = "delta-$stamp.dbk"
        check(folder.findFile(name) == null && folder.findFile("$name.part") == null) {
            "A backup with this name already exists. Refresh and retry."
        }
        val part = requireNotNull(
            folder.createFile("application/octet-stream", "$name.part")
        ) { "Backup file cannot be created." }

        try {
            val descriptor = requireNotNull(
                context.contentResolver.openFileDescriptor(part.uri, "w")
            ) { "Backup file cannot be opened." }
            ParcelFileDescriptor.AutoCloseOutputStream(descriptor).use {
                it.write(bytes)
                it.flush()
                it.fd.sync()
            }
            val actual = MessageDigest.getInstance("SHA-256")
                .digest(read(context, part))
                .joinToString("") { "%02x".format(it) }
            check(actual == sha256) { "Verification failed after writing." }
            check(part.renameTo(name)) { "Storage could not finalize the file." }
            val finalized = requireNotNull(folder.findFile(name)) {
                "Storage did not expose the finalized backup."
            }
            val finalHash = MessageDigest.getInstance("SHA-256")
                .digest(read(context, finalized))
                .joinToString("") { "%02x".format(it) }
            check(finalHash == sha256) { "Final backup verification failed after rename." }
            check(UsbSafManager.inspect(context).state == UsbSafManager.State.AVAILABLE) {
                "External storage disconnected after write. Reconnect and verify the backup."
            }
            return name
        } catch (e: Exception) {
            try {
                part.delete()
            } catch (_: Exception) {
                // Disconnected storage: a leftover .part file is never listed.
            }
            throw IllegalStateException(
                "Backup not saved: ${e.message}. Older backups were not changed."
            )
        }
    }
}
