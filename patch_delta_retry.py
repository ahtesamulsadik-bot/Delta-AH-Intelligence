from pathlib import Path

p = Path("android/app/src/main/java/com/ah/delta/MainActivity.kt")
s = p.read_text()

old_list = """            items(messages) { item ->
                MessageBubble(item)
            }"""

new_list = """            items(messages) { item ->
                MessageBubble(item, onRetry = {
                    val pendingIndex = messages.indexOfFirst { it === item }

                    if (
                        pendingIndex >= 0 &&
                        item.role == "user" &&
                        item.status == "pending" &&
                        !busy
                    ) {
                        busy = true
                        error = "Retrying: the previous request may already have reached Delta."

                        scope.launch {
                            try {
                                ChatJournal.save(
                                    context,
                                    conversationId,
                                    messages.toList()
                                )

                                val answer = DeltaApi.chat(
                                    item.text,
                                    conversationId
                                )

                                messages[pendingIndex] =
                                    messages[pendingIndex].copy(status = "complete")

                                messages.add(ChatMessage("assistant", answer))

                                ChatJournal.save(
                                    context,
                                    conversationId,
                                    messages.toList()
                                )
                                error = ""
                            } catch (e: Exception) {
                                error = "Retry result uncertain: " +
                                    (e.message ?: "Request failed")

                                try {
                                    ChatJournal.save(
                                        context,
                                        conversationId,
                                        messages.toList()
                                    )
                                } catch (_: Exception) {
                                    error = "Journal save failed. " + error
                                }
                            } finally {
                                busy = false
                            }
                        }
                    }
                })
            }"""

old_bubble = """@Composable
private fun MessageBubble(message: ChatMessage) {"""

new_bubble = """@Composable
private fun MessageBubble(
    message: ChatMessage,
    onRetry: (() -> Unit)? = null
) {"""

if old_list not in s:
    raise SystemExit("STOP: Chat list block did not match.")

if old_bubble not in s:
    raise SystemExit("STOP: MessageBubble declaration did not match.")

s = s.replace(old_list, new_list, 1)
s = s.replace(old_bubble, new_bubble, 1)

old_end = """            Text(message.text, color = Color(0xFFE9ECF6), lineHeight = 22.sp)
        }
    }
}"""

new_end = """            Text(message.text, color = Color(0xFFE9ECF6), lineHeight = 22.sp)

            if (user && message.status == "pending" && onRetry != null) {
                Spacer(Modifier.height(8.dp))
                TextButton(onClick = onRetry) {
                    Text(
                        "RETRY — MAY SUBMIT AGAIN",
                        color = Color(0xFFFFC477),
                        fontSize = 10.sp
                    )
                }
            }
        }
    }
}"""

if old_end not in s:
    raise SystemExit("STOP: MessageBubble body did not match.")

s = s.replace(old_end, new_end, 1)
p.write_text(s)

print("MANUAL RETRY PATCH APPLIED")
