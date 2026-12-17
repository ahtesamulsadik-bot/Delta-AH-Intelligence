package com.ah.delta

import android.content.Context
import android.security.keystore.KeyGenParameterSpec
import android.security.keystore.KeyProperties
import org.json.JSONArray
import org.json.JSONObject
import java.io.File
import java.io.FileOutputStream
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

    suspend fun load(context: Context): ChatSnapshot? =
        withContext(Dispatchers.IO) {
            val file = journalFile(context)
            if (!file.exists()) return@withContext null

            val encrypted = file.readBytes()
            require(encrypted.size >= 32) {
                "Journal file is incomplete."
            }

            require(magic.indices.all {
                encrypted[it] == magic[it]
            }) {
                "Unknown journal format."
            }

            val nonce = encrypted.copyOfRange(4, 16)
            val payload = encrypted.copyOfRange(16, encrypted.size)

            val cipher = Cipher.getInstance("AES/GCM/NoPadding")
            cipher.init(
                Cipher.DECRYPT_MODE,
                getKey(),
                GCMParameterSpec(128, nonce)
            )

            val plaintext = cipher.doFinal(payload)
            val json = JSONObject(
                String(plaintext, Charsets.UTF_8)
            )

            require(json.optInt("schema") == FORMAT) {
                "Unsupported journal version."
            }

            val array = json.getJSONArray("messages")
            val messages = ArrayList<ChatMessage>(array.length())

            for (i in 0 until array.length()) {
                val item = array.getJSONObject(i)
                messages.add(
                    ChatMessage(
                        role = item.getString("role"),
                        text = item.getString("text"),
                        status = item.optString("status", "complete")
                    )
                )
            }

            ChatSnapshot(
                conversationId = json.getString("conversation_id"),
                messages = messages
            )
        }

    suspend fun save(
        context: Context,
        conversationId: String,
        messages: List<ChatMessage>
    ) = withContext(Dispatchers.IO) {
        writeAtomic(context, journalFile(context), encrypt(conversationId, messages))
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
            val live = journalFile(context)
            if (live.exists()) {
                writeAtomic(
                    context,
                    File(context.filesDir, "delta-chat-journal.pre-restore"),
                    live.readBytes()
                )
            }
            Files.move(
                staged.toPath(), live.toPath(),
                StandardCopyOption.ATOMIC_MOVE, StandardCopyOption.REPLACE_EXISTING
            )
            requireNotNull(load(context)) { "Restored journal is unreadable." }
        }

    fun discardStaged(context: Context) {
        stagedFile(context).delete()
    }
}
