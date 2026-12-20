package com.ah.delta

import android.content.Context
import androidx.documentfile.provider.DocumentFile

/**
 * Metadata-only reference to the owner-stored Qwen artifact.
 * Never opens GGUF bytes, computes a checksum, loads a runtime, or starts inference.
 */
object DeltaModelArtifact {
    const val FILE_NAME = "Qwen3-30B-A3B-Q4_K_M.gguf"
    const val EXPECTED_SIZE_BYTES = 18_556_685_824L
    const val EXPECTED_SHA256 =
        "0d003f6662faee786ed5da3e31b29c978de5ae5d275c8794c606a7f3c01aa8f5"

    enum class State { SD_NOT_SELECTED, SD_UNAVAILABLE, MODEL_NOT_FOUND, SIZE_MISMATCH, STORED_SIZE_MATCH }

    data class Status(val state: State, val message: String)

    fun inspect(context: Context): Status {
        val treeUri = DeltaPrimaryStorage.selectedTreeUri(context)
            ?: return Status(State.SD_NOT_SELECTED, "Select the SD card first.")

        return try {
            val selectedRoot = DocumentFile.fromTreeUri(context, treeUri)
                ?: return Status(State.SD_UNAVAILABLE, "Selected SD-card folder is unavailable.")
            if (!selectedRoot.exists() || !selectedRoot.isDirectory || !selectedRoot.canRead()) {
                return Status(State.SD_UNAVAILABLE, "SD card is disconnected or inaccessible.")
            }

            val deltaFolder = if (selectedRoot.name.equals("DELTA", ignoreCase = true)) {
                selectedRoot
            } else {
                selectedRoot.findFile("DELTA")
            } ?: return Status(State.MODEL_NOT_FOUND, "DELTA folder was not found on the selected SD card.")

            val modelsFolder = deltaFolder.findFile("Models")
                ?: return Status(State.MODEL_NOT_FOUND, "DELTA/Models folder was not found.")
            val model = modelsFolder.findFile(FILE_NAME)
                ?: return Status(State.MODEL_NOT_FOUND, "$FILE_NAME was not found in DELTA/Models.")
            if (!model.exists() || !model.isFile) {
                return Status(State.MODEL_NOT_FOUND, "The expected model file is unavailable.")
            }

            val actualSize = model.length()
            if (actualSize != EXPECTED_SIZE_BYTES) {
                return Status(
                    State.SIZE_MISMATCH,
                    "Model file exists, but its size is $actualSize bytes; expected $EXPECTED_SIZE_BYTES bytes."
                )
            }
            Status(
                State.STORED_SIZE_MATCH,
                "Model file found; size matches. SHA-256 was verified externally at download. APK has not read or rechecked model bytes."
            )
        } catch (_: SecurityException) {
            Status(State.SD_UNAVAILABLE, "SD-card permission is unavailable.")
        } catch (_: Exception) {
            Status(State.SD_UNAVAILABLE, "Could not inspect SD-card model metadata.")
        }
    }
}
