package com.ah.delta

import android.util.Base64
import android.content.ClipData
import android.content.ClipboardManager
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.text.KeyboardOptions
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.graphics.Color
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
    onJournalRestored: (ChatSnapshot) -> Unit,
    onOwnerLocked: () -> Unit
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
    var staged by remember { mutableStateOf(ChatJournal.hasStaged(context)) }
    var currentOwnerPassword by remember { mutableStateOf("") }
    var newOwnerPassword by remember { mutableStateOf("") }
    var rotationRecoveryCode by remember { mutableStateOf("") }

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
        files = withContext(Dispatchers.IO) {
            (BackupStorage.list(context) + BackupStorage.listSecondary(context))
                .distinctBy { it.uri.toString() }
                .sortedByDescending { it.name }
        }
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
                                val result = DeltaApi.profileBackupCreate(
                                    password, ChatJournal.exportPortable(context)
                                )
                                val packageBytes = Base64.decode(
                                    result.getString("package"), Base64.DEFAULT
                                )
                                val name = withContext(Dispatchers.IO) {
                                    BackupStorage.write(
                                        context, packageBytes, result.getString("sha256")
                                    )
                                }
                                val secondaryStatus = withContext(Dispatchers.IO) {
                                    if (!BackupStorage.secondaryStorageReady(context)) {
                                        "Secondary copy not created: select a separate writable storage."
                                    } else {
                                        try {
                                            val secondaryName = BackupStorage.writeSecondary(
                                                context, packageBytes, result.getString("sha256")
                                            )
                                            "Secondary verified: $secondaryName"
                                        } catch (e: Exception) {
                                            "Secondary copy failed: ${e.message}"
                                        }
                                    }
                                }
                                password = ""
                                confirm = ""
                                status = "Primary verified: $name. $secondaryStatus"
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
                                    val result = DeltaApi.profileBackupPreview(password, data)
                                    val chat = result.optJSONObject("journal")
                                        ?.let { ChatJournal.parsePortable(it) }
                                    preview = Preview(
                                        result.getString("restore_token"),
                                        file.name ?: "backup",
                                        result.getJSONObject("manifest"),
                                        chat
                                    )
                                    password = ""
                                    confirm = ""
                                    replaceChat = false
                                    status = ""
                                }
                            }
                        ) { Text(file.name ?: "backup", fontSize = 11.sp) }
                    }

                    Divider()
                    Text("OWNER PASSWORD ROTATION", color = Violet, fontSize = 11.sp)
                    PasswordField("Current owner password", currentOwnerPassword, !busy) {
                        currentOwnerPassword = it
                    }
                    PasswordField("New owner password (12+ characters)", newOwnerPassword, !busy) {
                        newOwnerPassword = it
                    }
                    Button(
                        enabled = !busy && currentOwnerPassword.length >= 12 &&
                            newOwnerPassword.length >= 12 &&
                            currentOwnerPassword != newOwnerPassword,
                        onClick = {
                            launchAction {
                                val result = DeltaApi.rotatePassword(
                                    currentOwnerPassword, newOwnerPassword
                                )
                                currentOwnerPassword = ""
                                newOwnerPassword = ""
                                rotationRecoveryCode = result.optString("recovery_code")
                                if (rotationRecoveryCode.isBlank()) {
                                    status = "Password rotated. Sign in again with the new password."
                                    onOwnerLocked()
                                }
                            }
                        }
                    ) { Text("ROTATE OWNER PASSWORD") }
                } else {
                    val s = selected.summary
                    val counts = s.getJSONObject("counts")
                    Text(
                        "${selected.fileName}\nCreated: ${s.getString("created_at")}\n" +
                            "Memory records: ${counts.getInt("memory")}\n" +
                            "Documents: ${counts.getInt("documents")}\n" +
                            "Agents: ${counts.getInt("agents")}, tasks: ${counts.getInt("tasks")}\n" +
                            "Proposals: ${counts.getInt("proposals")}, vault entries: ${counts.getInt("vault")}\n" +
                            "Server chat messages: ${counts.getInt("chat")}",
                        fontSize = 12.sp
                    )
                    Text(
                        "This restores the complete encrypted profile and replaces current server-side profile data. " +
                            "Keep a separate verified backup before continuing.",
                        color = Color(0xFFFFC477), fontSize = 11.sp
                    )
                    CheckLine(
                        "Also replace the local Android chat journal",
                        replaceChat, !busy && selected.chat != null
                    ) { replaceChat = it }
                    Button(enabled = !busy, onClick = {
                        launchAction {
                            val chat = selected.chat.takeIf { replaceChat }
                            ChatJournal.discardStaged(context)
                            if (chat != null) ChatJournal.stageRestore(context, chat)
                            val result = try {
                                DeltaApi.profileBackupRestore(selected.token)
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
                            status = "Full-profile restore complete. Memory, documents, agents, tasks, proposals and vault were restored."
                        }
                    }) { Text("CONFIRM RESTORE") }
                    TextButton(enabled = !busy, onClick = { preview = null }) {
                        Text("CANCEL")
                    }
                }
            }
        }
    )
    if (rotationRecoveryCode.isNotBlank()) {
        AlertDialog(
            onDismissRequest = {},
            title = { Text("SAVE NEW RECOVERY CODE") },
            text = {
                Column(verticalArrangement = Arrangement.spacedBy(8.dp)) {
                    Text(
                        "The previous owner credentials had no recovery code. Save this new code separately.",
                        fontSize = 12.sp
                    )
                    Text(rotationRecoveryCode, color = Cyan, fontSize = 13.sp)
                    TextButton(onClick = {
                        val clipboard = context.getSystemService(
                            android.content.Context.CLIPBOARD_SERVICE
                        ) as ClipboardManager
                        clipboard.setPrimaryClip(
                            ClipData.newPlainText("Delta recovery code", rotationRecoveryCode)
                        )
                    }) { Text("COPY CODE") }
                }
            },
            confirmButton = {
                TextButton(onClick = {
                    rotationRecoveryCode = ""
                    onOwnerLocked()
                }) { Text("I STORED IT — LOCK DELTA") }
            }
        )
    }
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
