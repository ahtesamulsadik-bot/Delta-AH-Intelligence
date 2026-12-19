package com.ah.delta

import android.content.Context
import android.os.ParcelFileDescriptor
import android.net.Uri
import android.provider.DocumentsContract
import androidx.documentfile.provider.DocumentFile
import java.io.ByteArrayOutputStream
import java.security.MessageDigest
import java.text.SimpleDateFormat
import java.util.Date
import java.util.Locale

/** Backup files on the SAF-selected storage. Existing backups are never overwritten or deleted. */
object BackupStorage {
    private const val FOLDER = "Delta-Backups"
    private const val MAX_BYTES = 16 * 1024 * 1024
    private const val SECONDARY_PREFS = "delta_secondary_backup_storage"
    private const val SECONDARY_URI = "selected_tree_uri"

    /**
     * SAF tree URIs can differ while pointing at folders on the same storage
     * volume. Compare Android external-storage volume IDs, not full URIs.
     * This proves distinct volumes, not distinct physical devices: the owner
     * must still confirm that the selected secondary medium is physically separate.
     * Unknown providers fail closed because their volume identity is not verifiable.
     */
    private fun storageVolumeId(uri: Uri): String? {
        if (uri.authority != "com.android.externalstorage.documents") return null
        return try {
            DocumentsContract.getTreeDocumentId(uri)
                .substringBefore(':')
                .takeIf { it.isNotBlank() }
        } catch (_: Exception) {
            null
        }
    }

    private fun requireDistinctStorageVolume(context: Context, secondary: Uri) {
        val primary = UsbSafManager.selectedTreeUri(context)
            ?: error("Select the primary backup storage first.")
        val primaryVolume = storageVolumeId(primary)
        val secondaryVolume = storageVolumeId(secondary)
        require(
            primaryVolume != null && secondaryVolume != null &&
                primaryVolume != secondaryVolume
        ) {
            "Secondary backup must use a different storage volume. " +
                "Choose phone internal storage or another removable drive, and verify it is physically separate."
        }
    }

    private fun root(context: Context): DocumentFile =
        requireNotNull(UsbSafManager.getRoot(context)) {
            UsbSafManager.inspect(context).message
        }

    fun persistSecondaryTree(context: Context, uri: Uri) {
        requireDistinctStorageVolume(context, uri)
        val flags = android.content.Intent.FLAG_GRANT_READ_URI_PERMISSION or
            android.content.Intent.FLAG_GRANT_WRITE_URI_PERMISSION
        context.contentResolver.takePersistableUriPermission(uri, flags)
        val root = DocumentFile.fromTreeUri(context, uri)
            ?: error("Secondary storage is unavailable.")
        require(root.exists() && root.isDirectory && root.canRead() && root.canWrite()) {
            "Secondary storage must be connected and writable."
        }
        context.getSharedPreferences(SECONDARY_PREFS, Context.MODE_PRIVATE)
            .edit().putString(SECONDARY_URI, uri.toString()).apply()
    }

    fun secondaryStorageReady(context: Context): Boolean {
        val raw = context.getSharedPreferences(SECONDARY_PREFS, Context.MODE_PRIVATE)
            .getString(SECONDARY_URI, null) ?: return false
        return try {
            val uri = Uri.parse(raw)
            requireDistinctStorageVolume(context, uri)
            val permission = context.contentResolver.persistedUriPermissions
                .firstOrNull { it.uri == uri }
            val root = DocumentFile.fromTreeUri(context, uri)
            permission?.isReadPermission == true && permission.isWritePermission &&
                root != null && root.exists() && root.isDirectory && root.canWrite()
        } catch (_: Exception) {
            false
        }
    }

    fun writeSecondary(context: Context, bytes: ByteArray, sha256: String): String {
        val raw = context.getSharedPreferences(SECONDARY_PREFS, Context.MODE_PRIVATE)
            .getString(SECONDARY_URI, null)
            ?: error("Select a separate secondary backup location first.")
        val uri = Uri.parse(raw)
        requireDistinctStorageVolume(context, uri)
        val permission = context.contentResolver.persistedUriPermissions
            .firstOrNull { it.uri == uri }
        require(permission?.isReadPermission == true && permission.isWritePermission) {
            "Secondary storage permission was lost."
        }
        val root = DocumentFile.fromTreeUri(context, uri)
            ?: error("Secondary storage is disconnected.")
        require(root.exists() && root.isDirectory && root.canWrite()) {
            "Secondary storage is disconnected or read-only."
        }
        return writeToRoot(context, root, bytes, sha256)
    }

    fun list(context: Context): List<DocumentFile> =
        root(context).findFile(FOLDER)?.listFiles()
            ?.filter { it.isFile && it.name?.endsWith(".dbk") == true }
            ?.sortedByDescending { it.name }
            ?: emptyList()

    fun listSecondary(context: Context): List<DocumentFile> {
        val raw = context.getSharedPreferences(SECONDARY_PREFS, Context.MODE_PRIVATE)
            .getString(SECONDARY_URI, null) ?: return emptyList()
        return try {
            val uri = Uri.parse(raw)
            val permission = context.contentResolver.persistedUriPermissions
                .firstOrNull { it.uri == uri }
            if (permission?.isReadPermission != true) return emptyList()
            DocumentFile.fromTreeUri(context, uri)
                ?.findFile(FOLDER)?.listFiles()
                ?.filter { it.isFile && it.name?.endsWith(".dbk") == true }
                ?.sortedByDescending { it.name }
                ?: emptyList()
        } catch (_: Exception) {
            emptyList()
        }
    }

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
    fun write(context: Context, bytes: ByteArray, sha256: String): String =
        writeToRoot(context, root(context), bytes, sha256)

    private fun writeToRoot(
        context: Context, root: DocumentFile, bytes: ByteArray, sha256: String
    ): String {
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
