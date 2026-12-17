package com.ah.delta

import android.util.Base64
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.text.KeyboardOptions
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.text.input.KeyboardType
import androidx.compose.ui.text.input.PasswordVisualTransformation
import androidx.compose.ui.unit.*
import kotlinx.coroutines.*
import org.json.JSONObject

private data class Preview(
    val token: String,
    val fileName: String,
    val summary: JSONObject,
    val chat: ChatSnapshot?
)

@Composable
internal fun BackupDialog(
    onClose: () -> Unit,
    onJournalRestored: (ChatSnapshot) -> Unit
) {
    val context = LocalContext.current.applicationContext
    val scope = rememberCoroutineScope()
    var password by remember { mutableStateOf("") }
    var confirm by remember { mutableStateOf("") }
    var busy by remember { mutableStateOf(false) }
    var status by remember { mutableStateOf("") }
    var files by remember { mutableStateOf(listOf<androidx.documentfile.provider.DocumentFile>()) }
    var preview by remember { mutableStateOf<Preview?>(null) }
    var replaceChat by remember { mutableStateOf(false) }
    var replaceMemory by remember { mutableStateOf(false) }
    var staged by remember { mutableStateOf(ChatJournal.hasStaged(context)) }

    fun launchAction(action: suspend () -> Unit) {
        if (busy) return
        busy = true
        status = "Working…"
        scope.launch {
            try {
                action()
            } catch (e: CancellationException) {
                throw e
            } catch (e: Exception) {
                status = e.message ?: "Operation failed."
            } finally {
                busy = false
                staged = ChatJournal.hasStaged(context)
            }
        }
    }

    suspend fun refresh() {
        files = withContext(Dispatchers.IO) { BackupStorage.list(context) }
    }

    LaunchedEffect(Unit) {
        try {
            refresh()
        } catch (e: Exception) {
            status = e.message ?: "Storage unavailable."
        }
    }

    AlertDialog(
        onDismissRequest = { if (!busy) onClose() },
        confirmButton = {
            TextButton(onClick = onClose, enabled = !busy) { Text("CLOSE") }
        },
        title = { Text("Backup & Restore") },
        text = {
            Column(
                Modifier.verticalScroll(rememberScrollState()),
                verticalArrangement = Arrangement.spacedBy(8.dp)
            ) {
                if (status.isNotBlank()) Text(status, color = Cyan, fontSize = 12.sp)

                if (staged && !busy && preview == null) {
                    Text(
                        "A chat restore is unfinished, so it is unknown whether memory was " +
                            "restored. Apply the restored chat, or discard it and preview again.",
                        fontSize = 12.sp
                    )
                    Row {
                        TextButton(onClick = {
                            launchAction {
                                onJournalRestored(ChatJournal.commitStaged(context))
                                status = "Restored chat applied."
                            }
                        }) { Text("APPLY CHAT") }
                        TextButton(onClick = {
                            ChatJournal.discardStaged(context)
                            staged = false
                        }) { Text("DISCARD") }
                    }
                }

                val selected = preview
                if (selected == null) {
                    PasswordField("Backup password (12+ characters)", password, !busy) {
                        password = it
                    }
                    PasswordField("Repeat (only for a new backup)", confirm, !busy) {
                        confirm = it
                    }
                    Text(
                        "Use a password different from the owner password. " +
                            "A forgotten backup password cannot be recovered.",
                        color = Muted, fontSize = 11.sp
                    )
                    Button(
                        enabled = !busy && password.length >= 12 && password == confirm,
                        onClick = {
                            launchAction {
                                val result = DeltaApi.backupCreate(
                                    password, ChatJournal.exportPortable(context)
                                )
                                val name = withContext(Dispatchers.IO) {
                                    BackupStorage.write(
                                        context,
                                        Base64.decode(result.getString("package"), Base64.DEFAULT),
                                        result.getString("sha256")
                                    )
                                }
                                password = ""
                                confirm = ""
                                val redacted = result.getJSONObject("summary")
                                    .optInt("redacted_messages")
                                status = "Saved $name" +
                                    if (redacted > 0) " ($redacted message(s) redacted)" else ""
                                refresh()
                            }
                        }
                    ) { Text("CREATE BACKUP") }

                    Text("RESTORE: tap a file to preview", color = Violet, fontSize = 11.sp)
                    TextButton(enabled = !busy, onClick = {
                        launchAction { refresh(); status = "${files.size} backup(s) found." }
                    }) { Text("REFRESH LIST") }
                    files.forEach { file ->
                        TextButton(
                            enabled = !busy && password.length >= 12,
                            onClick = {
                                launchAction {
                                    val data = withContext(Dispatchers.IO) {
                                        Base64.encodeToString(
                                            BackupStorage.read(context, file), Base64.NO_WRAP
                                        )
                                    }
                                    val result = DeltaApi.backupPreview(password, data)
                                    val chat = result.optJSONObject("journal")
                                        ?.let { ChatJournal.parsePortable(it) }
                                    preview = Preview(
                                        result.getString("restore_token"),
                                        file.name ?: "backup",
                                        result.getJSONObject("preview"),
                                        chat
                                    )
                                    password = ""
                                    confirm = ""
                                    replaceChat = false
                                    replaceMemory = false
                                    status = ""
                                }
                            }
                        ) { Text(file.name ?: "backup", fontSize = 11.sp) }
                    }
                } else {
                    val s = selected.summary
                    Text(
                        "${selected.fileName}\nCreated: ${s.getString("created_at")}\n" +
                            "Memories: ${s.getInt("records")}, chat messages: ${s.getInt("messages")}\n" +
                            "New: ${s.getInt("new")}, identical: ${s.getInt("duplicates")}\n" +
                            "Newer than this device: ${s.getInt("newer")}\n" +
                            "Kept as on this device: ${s.getInt("kept_local")}\n" +
                            "Blocked (deleted here): ${s.getInt("blocked")}",
                        fontSize = 12.sp
                    )
                    CheckLine(
                        "Replace memories with newer backup versions (may apply deletions)",
                        replaceMemory, !busy && s.getInt("newer") > 0
                    ) { replaceMemory = it }
                    CheckLine(
                        "Replace the chat on this phone",
                        replaceChat, !busy && selected.chat != null
                    ) { replaceChat = it }
                    Button(enabled = !busy, onClick = {
                        launchAction {
                            val chat = selected.chat.takeIf { replaceChat }
                            ChatJournal.discardStaged(context)
                            if (chat != null) ChatJournal.stageRestore(context, chat)
                            val result = try {
                                DeltaApi.backupRestore(selected.token, replaceMemory)
                            } catch (e: ApiException) {
                                ChatJournal.discardStaged(context)
                                preview = null
                                throw e
                            } catch (e: Exception) {
                                preview = null
                                throw Exception(
                                    "No reply from Delta; the restore result is unknown. " +
                                        "Preview again to check."
                                )
                            }
                            if (chat != null) {
                                onJournalRestored(ChatJournal.commitStaged(context))
                            }
                            preview = null
                            status = "Restore complete. Added ${result.getInt("added")}, " +
                                "replaced ${result.getInt("replaced")}."
                        }
                    }) { Text("CONFIRM RESTORE") }
                    TextButton(enabled = !busy, onClick = { preview = null }) {
                        Text("CANCEL")
                    }
                }
            }
        }
    )
}

@Composable
private fun PasswordField(
    label: String,
    value: String,
    enabled: Boolean,
    onChange: (String) -> Unit
) {
    OutlinedTextField(
        value = value,
        onValueChange = onChange,
        enabled = enabled,
        label = { Text(label, fontSize = 11.sp) },
        singleLine = true,
        visualTransformation = PasswordVisualTransformation(),
        keyboardOptions = KeyboardOptions(keyboardType = KeyboardType.Password)
    )
}

@Composable
private fun CheckLine(
    label: String,
    checked: Boolean,
    enabled: Boolean,
    onChange: (Boolean) -> Unit
) {
    Row(verticalAlignment = Alignment.CenterVertically) {
        Checkbox(checked = checked, onCheckedChange = onChange, enabled = enabled)
        Text(label, fontSize = 12.sp)
    }
}
