package com.ah.delta

import android.content.Context
import android.net.Uri
import androidx.documentfile.provider.DocumentFile

object UsbSafManager {
    private const val PREFS = "delta_external_storage"
    private const val KEY_TREE_URI = "selected_tree_uri"

    enum class State {
        AVAILABLE,
        NOT_SELECTED,
        DISCONNECTED,
        PERMISSION_LOST,
        READ_ONLY
    }

    data class Status(
        val state: State,
        val displayName: String? = null,
        val message: String
    )

    private fun externalVolumeId(uri: Uri): String? {
        if (uri.authority != "com.android.externalstorage.documents") return null
        return runCatching {
            android.provider.DocumentsContract.getTreeDocumentId(uri)
                .substringBefore(':')
                .takeIf { it.isNotBlank() && !it.equals("primary", ignoreCase = true) }
        }.getOrNull()
    }

    private fun requireSeparateUsbVolume(context: Context, uri: Uri) {
        val backupVolume = externalVolumeId(uri)
            ?: error("Choose a removable USB storage volume.")
        val sdUri = DeltaPrimaryStorage.selectedTreeUri(context)
            ?: error("Select the SD card as primary storage first.")
        val sdVolume = externalVolumeId(sdUri)
            ?: error("The selected SD primary volume cannot be verified.")
        require(!backupVolume.equals(sdVolume, ignoreCase = true)) {
            "USB backup must be on a different removable volume from the SD primary storage."
        }
    }

    fun selectedTreeUri(context: Context): Uri? {
        val value = context.getSharedPreferences(PREFS, Context.MODE_PRIVATE)
            .getString(KEY_TREE_URI, null)
        return value?.let { Uri.parse(it) }
    }

    fun persistSelectedTree(context: Context, uri: Uri): Status {
        return try {
            requireSeparateUsbVolume(context, uri)
            val flags = android.content.Intent.FLAG_GRANT_READ_URI_PERMISSION or
                android.content.Intent.FLAG_GRANT_WRITE_URI_PERMISSION

            context.contentResolver.takePersistableUriPermission(uri, flags)

            context.getSharedPreferences(PREFS, Context.MODE_PRIVATE)
                .edit()
                .putString(KEY_TREE_URI, uri.toString())
                .apply()

            inspect(context)
        } catch (_: SecurityException) {
            Status(State.PERMISSION_LOST, message = "Storage permission could not be saved.")
        } catch (e: Exception) {
            Status(State.DISCONNECTED, message = "Storage is unavailable: ${e.message}")
        }
    }

    fun inspect(context: Context): Status {
        val uri = selectedTreeUri(context)
            ?: return Status(State.NOT_SELECTED, message = "No separate USB backup storage selected.")

        return try {
            requireSeparateUsbVolume(context, uri)
            val permission = context.contentResolver.persistedUriPermissions
                .firstOrNull { it.uri == uri }

            if (permission == null || !permission.isReadPermission) {
                return Status(State.PERMISSION_LOST, message = "USB backup storage permission is missing.")
            }

            val root = DocumentFile.fromTreeUri(context, uri)
                ?: return Status(State.DISCONNECTED, message = "USB backup storage is unavailable.")

            if (!root.exists() || !root.isDirectory || !root.canRead()) {
                return Status(State.DISCONNECTED, message = "USB backup storage is disconnected or inaccessible.")
            }

            if (!permission.isWritePermission || !root.canWrite()) {
                return Status(
                    State.READ_ONLY,
                    root.name,
                    "USB backup storage is readable but not writable."
                )
            }

            Status(State.AVAILABLE, root.name, "Separate USB backup storage is available.")
        } catch (_: SecurityException) {
            Status(State.PERMISSION_LOST, message = "USB backup storage permission is no longer valid.")
        } catch (e: Exception) {
            Status(State.DISCONNECTED, message = "USB backup storage check failed: ${e.message}")
        }
    }

    fun getRoot(context: Context): DocumentFile? {
        if (inspect(context).state != State.AVAILABLE) return null
        return selectedTreeUri(context)?.let {
            DocumentFile.fromTreeUri(context, it)
        }
    }

    fun clearSelection(context: Context) {
        val uri = selectedTreeUri(context)
        if (uri != null) {
            try {
                context.contentResolver.releasePersistableUriPermission(
                    uri,
                    android.content.Intent.FLAG_GRANT_READ_URI_PERMISSION or
                        android.content.Intent.FLAG_GRANT_WRITE_URI_PERMISSION
                )
            } catch (_: Exception) {
                // Continue clearing the saved selection.
            }
        }

        context.getSharedPreferences(PREFS, Context.MODE_PRIVATE)
            .edit()
            .remove(KEY_TREE_URI)
            .apply()
    }
}
