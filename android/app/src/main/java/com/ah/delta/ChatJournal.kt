package com.ah.delta

import android.content.Context
import androidx.documentfile.provider.DocumentFile
import android.security.keystore.KeyGenParameterSpec
import android.security.keystore.KeyProperties
import org.json.JSONArray
import org.json.JSONObject
import java.io.File
import java.io.FileOutputStream
import java.io.ByteArrayOutputStream
import java.nio.file.Files
import java.nio.file.StandardCopyOption
import java.security.KeyStore
import javax.crypto.Cipher
import javax.crypto.KeyGenerator
import javax.crypto.SecretKey
import javax.crypto.spec.GCMParameterSpec
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.withContext

data class ChatMessage(
    val role: String,
    val text: String,
    val status: String = "complete"
)

data class ChatSnapshot(
    val conversationId: String,
    val messages: List<ChatMessage>
)

object ChatJournal {
    private const val ALIAS = "delta_chat_journal_key_v1"
    private const val FORMAT = 1
    private val magic = byteArrayOf(0x44, 0x43, 0x48, 0x31)

    private fun getKey(): SecretKey {
        val store = KeyStore.getInstance("AndroidKeyStore")
        store.load(null)

        val existing = store.getKey(ALIAS, null)
        if (existing is SecretKey) return existing

        val generator = KeyGenerator.getInstance(
            KeyProperties.KEY_ALGORITHM_AES,
            "AndroidKeyStore"
        )

        generator.init(
            KeyGenParameterSpec.Builder(
                ALIAS,
                KeyProperties.PURPOSE_ENCRYPT or
                    KeyProperties.PURPOSE_DECRYPT
            )
                .setKeySize(256)
                .setBlockModes(KeyProperties.BLOCK_MODE_GCM)
                .setEncryptionPaddings(
                    KeyProperties.ENCRYPTION_PADDING_NONE
                )
                .setRandomizedEncryptionRequired(true)
                .build()
        )

        return generator.generateKey()
    }

    private fun journalFile(context: Context) =
        File(context.filesDir, "delta-chat-journal.enc")

    private const val PRIMARY_PREFIX = "delta-chat-journal-"

    private fun primaryFiles(context: Context): List<DocumentFile> {
        val root = requireNotNull(DeltaPrimaryStorage.getRoot(context)) {
            DeltaPrimaryStorage.inspect(context).message
        }
        return root.listFiles()
            .filter { it.isFile && it.name?.startsWith(PRIMARY_PREFIX) == true && it.name?.endsWith(".enc") == true }
            .sortedByDescending { it.name ?: "" }
    }

    private fun writePrimaryBytes(context: Context, encrypted: ByteArray, prune: Boolean = true): DocumentFile {
        require(encrypted.size <= 8 * 1024 * 1024) { "Encrypted chat journal exceeds storage limit." }
        val root = requireNotNull(DeltaPrimaryStorage.getRoot(context)) {
            DeltaPrimaryStorage.inspect(context).message
        }
        val name = PRIMARY_PREFIX + System.currentTimeMillis().toString().padStart(13, '0') +
            "-" + java.util.UUID.randomUUID().toString() + ".enc"
        val target = requireNotNull(root.createFile("application/octet-stream", name)) {
            "Could not create the encrypted journal on the SD card."
        }
        try {
            val output = requireNotNull(context.contentResolver.openOutputStream(target.uri, "w")) {
                "Could not write the encrypted journal to the SD card."
            }
            output.use { it.write(encrypted); it.flush() }
            val input = requireNotNull(context.contentResolver.openInputStream(target.uri)) {
                "Could not verify the SD-card journal."
            }
            val verified = readBounded(input)
            require(verified.contentEquals(encrypted)) {
                "SD-card journal read-back verification failed."
            }
            // Retain two verified encrypted generations per conversation.
            // This preserves multi-chat history and one recovery generation.
            if (prune) prunePrimaryFiles(context)
        } catch (e: Exception) {
            runCatching { target.delete() }
            throw e
        }
        return target
    }

    private fun readBounded(input: java.io.InputStream): ByteArray {
        return input.use { stream ->
            val output = ByteArrayOutputStream()
            val buffer = ByteArray(64 * 1024)
            while (true) {
                val count = stream.read(buffer)
                if (count < 0) break
                require(output.size() + count <= 8 * 1024 * 1024) {
                    "Encrypted chat journal exceeds the read limit."
                }
                output.write(buffer, 0, count)
            }
            val bytes = output.toByteArray()
            require(bytes.size >= 32) { "Encrypted chat journal is incomplete." }
            bytes
        }
    }

    private fun prunePrimaryFiles(context: Context) {
        val retainedByConversation = mutableMapOf<String, Int>()
        val keep = mutableSetOf<String>()
        primaryFiles(context).forEach { file ->
            val name = file.name ?: return@forEach
            val snapshot = runCatching {
                val input = requireNotNull(context.contentResolver.openInputStream(file.uri))
                decode(readBounded(input))
            }.getOrNull()
            if (snapshot == null) {
                keep.add(name)
            } else {
                val count = retainedByConversation[snapshot.conversationId] ?: 0
                if (count < 2) {
                    keep.add(name)
                    retainedByConversation[snapshot.conversationId] = count + 1
                }
            }
        }
        primaryFiles(context).filter { (it.name ?: "") !in keep }.forEach { file ->
            runCatching { file.delete() }
        }
    }

    suspend fun loadAll(context: Context): List<ChatSnapshot> = withContext(Dispatchers.IO) {
        if (DeltaPrimaryStorage.inspect(context).state != DeltaPrimaryStorage.State.AVAILABLE) {
            return@withContext emptyList()
        }
        val latest = linkedMapOf<String, ChatSnapshot>()
        primaryFiles(context).forEach { file ->
            val snapshot = runCatching {
                val input = requireNotNull(context.contentResolver.openInputStream(file.uri))
                decode(readBounded(input))
            }.getOrNull() ?: return@forEach
            if (!latest.containsKey(snapshot.conversationId) && latest.size < 100) {
                latest[snapshot.conversationId] = snapshot
            }
        }
        latest.values.toList()
    }
    private fun readPrimaryBytes(context: Context): ByteArray? {
        val file = primaryFiles(context).firstOrNull() ?: return null
        val input = requireNotNull(context.contentResolver.openInputStream(file.uri)) {
            "SD-card journal cannot be opened."
        }
        return readBounded(input)
    }

    private fun decode(encrypted: ByteArray): ChatSnapshot {
        require(encrypted.size in 32..(8 * 1024 * 1024)) { "Journal file size is invalid." }
        require(magic.indices.all { encrypted[it] == magic[it] }) { "Unknown journal format." }
        val nonce = encrypted.copyOfRange(4, 16)
        val payload = encrypted.copyOfRange(16, encrypted.size)
        val cipher = Cipher.getInstance("AES/GCM/NoPadding")
        cipher.init(Cipher.DECRYPT_MODE, getKey(), GCMParameterSpec(128, nonce))
        val json = JSONObject(String(cipher.doFinal(payload), Charsets.UTF_8))
        require(json.optInt("schema") == FORMAT) { "Unsupported journal version." }
        val array = json.getJSONArray("messages")
        require(array.length() <= 5000) { "Journal message limit exceeded." }
        val messages = ArrayList<ChatMessage>(array.length())
        for (i in 0 until array.length()) {
            val item = array.getJSONObject(i)
            val role = item.getString("role")
            require(role == "user" || role == "assistant") { "Invalid journal role." }
            messages.add(ChatMessage(role, item.getString("text"), item.optString("status", "complete")))
        }
        return ChatSnapshot(json.getString("conversation_id"), messages)
    }

    suspend fun load(context: Context): ChatSnapshot? = withContext(Dispatchers.IO) {
        val status = DeltaPrimaryStorage.inspect(context)
        if (status.state != DeltaPrimaryStorage.State.AVAILABLE) {
            // Once a removable volume has been selected, never silently fall back
            // to an old internal copy when that primary volume is unavailable.
            if (DeltaPrimaryStorage.selectedTreeUri(context) != null) {
                throw IllegalStateException(status.message)
            }
            // Read-only compatibility path for a first migration from older builds.
            val legacy = journalFile(context)
            if (!legacy.exists()) return@withContext null
            return@withContext decode(readBounded(legacy.inputStream()))
        }
        val candidates = primaryFiles(context)
        if (candidates.isNotEmpty()) {
            var lastFailure: Exception? = null
            for (file in candidates) {
                try {
                    val input = requireNotNull(context.contentResolver.openInputStream(file.uri)) {
                        "SD-card journal cannot be opened."
                    }
                    val encrypted = readBounded(input)
                    return@withContext decode(encrypted)
                } catch (e: Exception) {
                    lastFailure = e
                }
            }
            throw IllegalStateException(
                "No verified SD-card journal generation could be opened.",
                lastFailure
            )
        }

        // Safe one-way migration: preserve the old internal encrypted journal,
        // copy its ciphertext to SD, and verify before treating SD as primary.
        val legacy = journalFile(context)
        if (!legacy.exists()) return@withContext null
        val encrypted = readBounded(legacy.inputStream())
        decode(encrypted) // authenticate before copying
        writePrimaryBytes(context, encrypted)
        decode(requireNotNull(readPrimaryBytes(context)))
    }

    suspend fun save(
        context: Context,
        conversationId: String,
        messages: List<ChatMessage>
    ) = withContext(Dispatchers.IO) {
        require(DeltaPrimaryStorage.inspect(context).state == DeltaPrimaryStorage.State.AVAILABLE) {
            "Select and verify the SD card as primary Delta storage before saving chats."
        }
        writePrimaryBytes(context, encrypt(conversationId, messages))
    }

    /**
     * Starts a new encrypted journal without pruning, renaming, or deleting
     * any existing SD-card journal generation.
     */
    suspend fun createFresh(context: Context): ChatSnapshot = withContext(Dispatchers.IO) {
        require(DeltaPrimaryStorage.inspect(context).state == DeltaPrimaryStorage.State.AVAILABLE) {
            "Select and verify the SD card as primary Delta storage before recovery."
        }
        val fresh = ChatSnapshot(
            java.util.UUID.randomUUID().toString(),
            listOf(ChatMessage("assistant", "Welcome to Delta. Your new private chat is ready."))
        )
        val encrypted = encrypt(fresh.conversationId, fresh.messages)
        val target = writePrimaryBytes(context, encrypted, prune = false)
        val input = requireNotNull(context.contentResolver.openInputStream(target.uri)) {
            "The new encrypted journal could not be reopened for verification."
        }
        val verified = decode(readBounded(input))
        require(verified == fresh) {
            "The new encrypted journal did not pass authentication and content verification."
        }
        verified
    }

    private fun toJson(conversationId: String, messages: List<ChatMessage>): JSONObject {
        require(conversationId.isNotBlank() && conversationId.length <= 128) {
            "Invalid conversation ID."
        }
        require(messages.size <= 5000) {
            "Journal message limit reached."
        }

        val array = JSONArray()
        messages.forEach { message ->
            array.put(
                JSONObject()
                    .put("role", message.role)
                    .put("text", message.text)
                    .put("status", message.status)
            )
        }

        return JSONObject()
            .put("schema", FORMAT)
            .put("conversation_id", conversationId)
            .put("messages", array)
    }

    private fun encrypt(conversationId: String, messages: List<ChatMessage>): ByteArray {
        val json = toJson(conversationId, messages)
        val cipher = Cipher.getInstance("AES/GCM/NoPadding")
        cipher.init(Cipher.ENCRYPT_MODE, getKey())
        val body = cipher.doFinal(json.toString().toByteArray(Charsets.UTF_8))
        return magic + cipher.iv + body
    }

    private fun writeAtomic(context: Context, target: File, bytes: ByteArray) {
        val temporary = File(context.filesDir, "delta-chat-journal.tmp")

        try {
            FileOutputStream(temporary).use { output ->
                output.write(bytes)
                output.fd.sync()
            }

            try {
                Files.move(
                    temporary.toPath(),
                    target.toPath(),
                    StandardCopyOption.ATOMIC_MOVE,
                    StandardCopyOption.REPLACE_EXISTING
                )
            } catch (_: java.nio.file.AtomicMoveNotSupportedException) {
                Files.move(
                    temporary.toPath(),
                    target.toPath(),
                    StandardCopyOption.REPLACE_EXISTING
                )
            }
        } finally {
            if (temporary.exists()) temporary.delete()
        }
    }

    // Portable export/import. The plaintext JSON never touches disk here.

    private fun stagedFile(context: Context) =
        File(context.filesDir, "delta-chat-journal.restore")

    suspend fun exportPortable(context: Context): JSONObject? =
        load(context)?.let { toJson(it.conversationId, it.messages) }

    fun parsePortable(json: JSONObject): ChatSnapshot {
        require(json.getInt("schema") == FORMAT) { "Unsupported journal version." }
        val id = json.getString("conversation_id")
        val array = json.getJSONArray("messages")
        require(id.isNotBlank() && id.length <= 128 && array.length() <= 5000) {
            "Invalid chat journal."
        }
        val messages = (0 until array.length()).map { i ->
            val item = array.getJSONObject(i)
            val role = item.get("role")
            val text = item.get("text")
            val status = item.optString("status", "complete")
            require(
                (role == "user" || role == "assistant") && text is String &&
                    (status == "complete" || status == "pending")
            ) { "Invalid chat message." }
            ChatMessage(role as String, text as String, status)
        }
        return ChatSnapshot(id, messages)
    }

    fun hasStaged(context: Context) = stagedFile(context).exists()

    /** Encrypts the restored chat with this device's Keystore key; live data is unchanged. */
    suspend fun stageRestore(context: Context, snapshot: ChatSnapshot) =
        withContext(Dispatchers.IO) {
            writeAtomic(
                context, stagedFile(context),
                encrypt(snapshot.conversationId, snapshot.messages)
            )
        }

    /** Keeps the replaced journal as a recovery copy, then promotes the staged one. */
    suspend fun commitStaged(context: Context): ChatSnapshot =
        withContext(Dispatchers.IO) {
            val staged = stagedFile(context)
            require(staged.exists()) { "No staged chat restore." }
            require(DeltaPrimaryStorage.inspect(context).state == DeltaPrimaryStorage.State.AVAILABLE) {
                "Select and verify the SD card before restoring the chat journal."
            }
            val encrypted = readBounded(staged.inputStream())
            val expected = decode(encrypted)
            writePrimaryBytes(context, encrypted)
            val restored = requireNotNull(load(context)) { "Restored journal is unreadable." }
            require(restored == expected) { "Restored journal verification returned a different generation." }
            staged.delete()
            restored
        }

    fun discardStaged(context: Context) {
        stagedFile(context).delete()
    }
}
