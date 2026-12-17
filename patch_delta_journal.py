from pathlib import Path

p = Path("android/app/src/main/java/com/ah/delta/MainActivity.kt")
s = p.read_text()

def once(old, new, name):
    global s
    n = s.count(old)
    if n != 1:
        raise SystemExit(f"STOP {name}: expected 1 match, got {n}")
    s = s.replace(old, new, 1)

once(
    "import androidx.compose.ui.graphics.*",
    "import androidx.compose.ui.graphics.*\nimport androidx.compose.ui.platform.LocalContext",
    "context import"
)

once(
    "private data class ChatMessage(val role: String, val text: String)",
    "",
    "duplicate ChatMessage"
)

old_state = '''    val scope = rememberCoroutineScope()
    var input by remember { mutableStateOf("") }
    var busy by remember { mutableStateOf(false) }
    var error by remember { mutableStateOf("") }
    val conversationId = remember { UUID.randomUUID().toString() }
    val messages = remember {
        mutableStateListOf(
            ChatMessage("assistant", "Welcome back. Your Delta workspace is ready.")
        )
    }
'''

new_state = '''    val scope = rememberCoroutineScope()
    val context = LocalContext.current.applicationContext
    var input by remember { mutableStateOf("") }
    var busy by remember { mutableStateOf(false) }
    var error by remember { mutableStateOf("") }
    var journalReady by remember { mutableStateOf(false) }
    var conversationId by remember { mutableStateOf(UUID.randomUUID().toString()) }
    val messages = remember { mutableStateListOf<ChatMessage>() }

    LaunchedEffect(Unit) {
        try {
            val snapshot = ChatJournal.load(context)
            if (snapshot != null) {
                conversationId = snapshot.conversationId
                messages.addAll(snapshot.messages)
            } else {
                messages.add(
                    ChatMessage("assistant", "Welcome back. Your Delta workspace is ready.")
                )
                ChatJournal.save(context, conversationId, messages.toList())
            }
            journalReady = true
        } catch (e: Exception) {
            error = "Recovery journal unavailable: ${e.message ?: "Unknown error"}"
        }
    }
'''

once(old_state, new_state, "ChatScreen state")

old_send = '''                onClick = {
                    val prompt = input.trim()
                    if (prompt.isNotEmpty() && !busy) {
                        input = ""
                        messages.add(ChatMessage("user", prompt))
                        busy = true
                        error = ""
                        scope.launch {
                            try {
                                val answer = DeltaApi.chat(prompt, conversationId)
                                messages.add(ChatMessage("assistant", answer))
                            } catch (e: Exception) {
                                error = e.message ?: "Message failed"
                            } finally {
                                busy = false
                            }
                        }
                    }
                },
                enabled = input.isNotBlank() && !busy,
'''

new_send = '''                onClick = {
                    val prompt = input.trim()
                    if (prompt.isNotEmpty() && !busy && journalReady) {
                        input = ""
                        val userIndex = messages.size
                        messages.add(ChatMessage("user", prompt, "pending"))
                        busy = true
                        error = ""
                        scope.launch {
                            try {
                                ChatJournal.save(context, conversationId, messages.toList())
                                val answer = DeltaApi.chat(prompt, conversationId)
                                messages[userIndex] = messages[userIndex].copy(status = "complete")
                                messages.add(ChatMessage("assistant", answer))
                                ChatJournal.save(context, conversationId, messages.toList())
                            } catch (e: Exception) {
                                error = e.message ?: "Message failed"
                                try {
                                    ChatJournal.save(context, conversationId, messages.toList())
                                } catch (_: Exception) {
                                    error = "Journal save failed. " + error
                                }
                            } finally {
                                busy = false
                            }
                        }
                    }
                },
                enabled = input.isNotBlank() && !busy && journalReady,
'''

once(old_send, new_send, "send handler")

once(
    "onValueChange = { input = input }",
    "onValueChange = { input = it }",
    "input state bug"
)

p.write_text(s)
print("CHAT JOURNAL INTEGRATION PATCHED")
