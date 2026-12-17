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

    fun selectedTreeUri(context: Context): Uri? {
        val value = context.getSharedPreferences(PREFS, Context.MODE_PRIVATE)
            .getString(KEY_TREE_URI, null)
        return value?.let { Uri.parse(it) }
    }

    fun persistSelectedTree(context: Context, uri: Uri): Status {
        return try {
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
            ?: return Status(State.NOT_SELECTED, message = "No external storage selected.")

        return try {
            val permission = context.contentResolver.persistedUriPermissions
                .firstOrNull { it.uri == uri }

            if (permission == null || !permission.isReadPermission) {
                return Status(State.PERMISSION_LOST, message = "Storage permission is missing.")
            }

            val root = DocumentFile.fromTreeUri(context, uri)
                ?: return Status(State.DISCONNECTED, message = "Storage is unavailable.")

            if (!root.exists() || !root.isDirectory || !root.canRead()) {
                return Status(State.DISCONNECTED, message = "Storage is disconnected or inaccessible.")
            }

            if (!permission.isWritePermission || !root.canWrite()) {
                return Status(
                    State.READ_ONLY,
                    root.name,
                    "Storage is readable but not writable."
                )
            }

            Status(State.AVAILABLE, root.name, "External storage is available.")
        } catch (_: SecurityException) {
            Status(State.PERMISSION_LOST, message = "Storage permission is no longer valid.")
        } catch (e: Exception) {
            Status(State.DISCONNECTED, message = "Storage check failed: ${e.message}")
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
