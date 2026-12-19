package com.ah.delta

import android.content.Context
import android.content.Intent
import android.net.Uri
import androidx.documentfile.provider.DocumentFile
import android.os.storage.StorageManager
import java.io.File

/**
 * Owner-selected SD-card location for Delta's primary Android data root and chat journal.
 *
 * SAF does not reliably distinguish an SD card from every USB OTG provider.
 * The UI therefore asks the owner to select the SD card explicitly; this
 * component verifies the persisted grant and writable directory, not hardware
 * identity. It never formats, deletes, or re-partitions storage.
 */
object DeltaPrimaryStorage {
    private const val PREFS = "delta_primary_sd_storage"
    private const val KEY_TREE_URI = "selected_sd_tree_uri"

    enum class State { AVAILABLE, NOT_SELECTED, DISCONNECTED, PERMISSION_LOST, READ_ONLY }

    data class Status(
        val state: State,
        val displayName: String? = null,
        val message: String
    )

    fun selectedTreeUri(context: Context): Uri? {
        val raw = context.getSharedPreferences(PREFS, Context.MODE_PRIVATE)
            .getString(KEY_TREE_URI, null) ?: return null
        return runCatching { Uri.parse(raw) }.getOrNull()
    }

    private fun requireRemovableVolume(uri: Uri) {
        require(uri.authority == "com.android.externalstorage.documents") {
            "Choose the SD card from Android's external storage picker."
        }
        val volume = android.provider.DocumentsContract.getTreeDocumentId(uri)
            .substringBefore(':')
        require(volume.isNotBlank() && !volume.equals("primary", ignoreCase = true)) {
            "Phone internal storage cannot be selected as the SD primary storage."
        }
    }

    fun persistSelectedTree(context: Context, uri: Uri): Status {
        return try {
            requireRemovableVolume(uri)
            val flags = Intent.FLAG_GRANT_READ_URI_PERMISSION or
                Intent.FLAG_GRANT_WRITE_URI_PERMISSION
            context.contentResolver.takePersistableUriPermission(uri, flags)
            val root = DocumentFile.fromTreeUri(context, uri)
                ?: return Status(State.DISCONNECTED, message = "Selected SD folder is unavailable.")
            require(root.exists() && root.isDirectory && root.canRead()) {
                "Selected SD folder is not readable."
            }
            context.getSharedPreferences(PREFS, Context.MODE_PRIVATE)
                .edit().putString(KEY_TREE_URI, uri.toString()).commit()
            inspect(context)
        } catch (e: SecurityException) {
            Status(State.PERMISSION_LOST, message = "SD-card permission could not be saved.")
        } catch (e: Exception) {
            Status(State.DISCONNECTED, message = "SD-card selection failed: ${e.message}")
        }
    }

    fun inspect(context: Context): Status {
        val uri = selectedTreeUri(context)
            ?: return Status(State.NOT_SELECTED, message = "Select the SD card for primary Delta storage.")
        return try {
            requireRemovableVolume(uri)
            val permission = context.contentResolver.persistedUriPermissions
                .firstOrNull { it.uri == uri }
            if (permission == null || !permission.isReadPermission) {
                return Status(State.PERMISSION_LOST, message = "SD-card access permission is missing.")
            }
            val root = DocumentFile.fromTreeUri(context, uri)
                ?: return Status(State.DISCONNECTED, message = "SD card is unavailable.")
            if (!root.exists() || !root.isDirectory || !root.canRead()) {
                return Status(State.DISCONNECTED, message = "SD card is disconnected or inaccessible.")
            }
            if (!permission.isWritePermission || !root.canWrite()) {
                return Status(State.READ_ONLY, root.name, "SD card is readable but not writable.")
            }
            if (appDataDirectory(context) == null) {
                return Status(
                    State.DISCONNECTED,
                    root.name,
                    "Android did not expose an app-scoped data directory on this selected removable volume."
                )
            }
            Status(State.AVAILABLE, root.name, "SD card is ready as primary Delta storage.")
        } catch (_: SecurityException) {
            Status(State.PERMISSION_LOST, message = "SD-card permission is no longer valid.")
        } catch (e: Exception) {
            Status(State.DISCONNECTED, message = "SD-card check failed: ${e.message}")
        }
    }

    /**
     * Resolve the app-private external-files directory on the same removable
     * volume selected through SAF. This path is usable by the embedded Python
     * backend while remaining inside Android's app-scoped storage sandbox.
     */
    fun appDataDirectory(context: Context): File? {
        val uri = selectedTreeUri(context) ?: return null
        val volumeId = runCatching {
            android.provider.DocumentsContract.getTreeDocumentId(uri).substringBefore(':')
        }.getOrNull()?.takeIf { it.isNotBlank() && !it.equals("primary", true) } ?: return null
        val manager = context.getSystemService(StorageManager::class.java) ?: return null
        val appVolume = context.getExternalFilesDirs(null)
            .filterNotNull()
            .firstOrNull { directory ->
                val volume = runCatching { manager.getStorageVolume(directory) }.getOrNull()
                volume?.isRemovable == true &&
                    volume.uuid?.equals(volumeId, ignoreCase = true) == true
            } ?: return null
        return File(appVolume, "delta-data")
    }

    fun getRoot(context: Context): DocumentFile? {
        if (inspect(context).state != State.AVAILABLE) return null
        return selectedTreeUri(context)?.let { DocumentFile.fromTreeUri(context, it) }
    }

    fun clearSelection(context: Context) {
        val uri = selectedTreeUri(context)
        if (uri != null) {
            runCatching {
                context.contentResolver.releasePersistableUriPermission(
                    uri,
                    Intent.FLAG_GRANT_READ_URI_PERMISSION or Intent.FLAG_GRANT_WRITE_URI_PERMISSION
                )
            }
        }
        context.getSharedPreferences(PREFS, Context.MODE_PRIVATE)
            .edit().remove(KEY_TREE_URI).commit()
    }
}
