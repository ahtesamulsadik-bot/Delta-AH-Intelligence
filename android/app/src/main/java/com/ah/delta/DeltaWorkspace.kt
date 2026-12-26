package com.ah.delta

import androidx.compose.animation.AnimatedContent
import androidx.compose.animation.fadeIn
import androidx.compose.animation.fadeOut
import androidx.compose.animation.togetherWith
import androidx.compose.animation.core.tween
import androidx.compose.foundation.BorderStroke
import androidx.compose.foundation.background
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.text.selection.SelectionContainer
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import kotlinx.coroutines.launch
import org.json.JSONObject

private val DeltaCyan = Color(0xFF72D8F5)
private val DeltaViolet = Color(0xFF9C8BFF)
private val DeltaMuted = Color(0xFF8D98AE)

private data class DeltaDestination(val title: String, val symbol: String, val subtitle: String)

private val deltaDestinations = listOf(
    DeltaDestination("New Chat", "＋", "Start a fresh conversation"),
    DeltaDestination("Chat History", "◷", "Previous conversations"),
    DeltaDestination("Dashboard", "▦", "Your AI workspace overview"),
    DeltaDestination("Model Center", "◈", "Download and manage the on-device model"),
    DeltaDestination("Voice Center", "♫", "Speech input and playback"),
    DeltaDestination("Files & Knowledge", "▤", "Documents and knowledge library"),
    DeltaDestination("Memory Center", "◎", "Review and control saved context"),
    DeltaDestination("Tools Center", "⌘", "Available tools and permissions"),
    DeltaDestination("Security Center", "◇", "Account and privacy controls"),
    DeltaDestination("System Activity", "⌁", "Connection and app diagnostics"),
    DeltaDestination("Settings", "⚙", "Appearance and app preferences"),
    DeltaDestination("About Delta", "Δ", "Product identity and version")
)

@Composable
internal fun DeltaWorkspaceScreen(onLogout: () -> Unit) {
    var selected by remember { mutableStateOf("New Chat") }
    var conversationToOpen by remember { mutableStateOf<String?>(null) }
    var configureModelOnChat by remember { mutableStateOf(false) }
    var drawerOpen by remember { mutableStateOf(false) }
    val drawerState = rememberDrawerState(if (drawerOpen) DrawerValue.Open else DrawerValue.Closed)
    val scope = rememberCoroutineScope()

    LaunchedEffect(drawerOpen) {
        if (drawerOpen) drawerState.open() else drawerState.close()
    }
    LaunchedEffect(selected) {
        if (selected == "New Chat" && configureModelOnChat) {
            configureModelOnChat = false
        }
    }
    LaunchedEffect(Unit) {
        // First login opens the local-model setup when no verified model is ready.
        val modelStatus = runCatching { DeltaApi.modelStatus().optString("status", "unavailable") }
            .getOrDefault("unavailable")
        if (modelStatus != "ready") {
            configureModelOnChat = true
        }
    }

    ModalNavigationDrawer(
        drawerState = drawerState,
        gesturesEnabled = true,
        drawerContent = {
            ModalDrawerSheet(
                drawerContainerColor = Color.Black,
                drawerContentColor = Color.White,
                modifier = Modifier.width(310.dp)
            ) {
                Column(Modifier.fillMaxWidth().padding(20.dp)) {
                    Row(verticalAlignment = Alignment.CenterVertically) {
                        Surface(
                            color = Color(0xFF1E2A43),
                            shape = RoundedCornerShape(13.dp),
                            border = BorderStroke(1.dp, Cyan.copy(alpha = .5f))
                        ) {
                            Text("AH", Modifier.padding(horizontal = 12.dp, vertical = 9.dp),
                                color = Color.White, fontWeight = FontWeight.Black, fontSize = 19.sp)
                        }
                        Spacer(Modifier.width(12.dp))
                        Column {
                            Text("DELTA AI", color = Color.White, fontWeight = FontWeight.Black,
                                letterSpacing = 2.sp, fontSize = 17.sp)
                            Text("AH INTELLIGENCE", color = Muted, fontSize = 9.sp,
                                letterSpacing = 2.sp)
                        }
                    }
                    Spacer(Modifier.height(22.dp))
                    Text("WORKSPACE", color = Cyan, fontSize = 10.sp, letterSpacing = 2.sp)
                    Spacer(Modifier.height(8.dp))
                    deltaDestinations.forEach { destination ->
                        NavigationDrawerItem(
                            label = { Text(destination.title, fontSize = 13.sp) },
                            icon = { Text(destination.symbol, fontSize = 17.sp, color = Cyan) },
                            selected = selected == destination.title,
                            onClick = {
                                if (destination.title == "New Chat") conversationToOpen = null
                                selected = destination.title
                                drawerOpen = false
                                scope.launch { drawerState.close() }
                            },
                            colors = NavigationDrawerItemDefaults.colors(
                                selectedContainerColor = Violet.copy(alpha = .18f),
                                selectedTextColor = Color.White,
                                unselectedTextColor = Color(0xFFBEC7D9),
                                selectedIconColor = Cyan,
                                unselectedIconColor = Muted
                            )
                        )
                    }
                    Spacer(Modifier.height(14.dp))
                    HorizontalDivider(color = Color(0xFF293248))
                    NavigationDrawerItem(
                        label = { Text("Sign out", fontSize = 13.sp) },
                        icon = { Text("⇥", color = Color(0xFFFF9292), fontSize = 18.sp) },
                        selected = false,
                        onClick = { drawerOpen = false; onLogout() }
                    )
                }
            }
        }
    ) {
        Box(Modifier.fillMaxSize().background(Color.Black)) {
            AnimatedContent(
                targetState = selected,
                transitionSpec = { fadeIn(tween(180)) togetherWith fadeOut(tween(120)) },
                label = "delta-workspace-page"
            ) { page ->
                when (page) {
                    "New Chat" -> ChatScreen(onLogout = onLogout, initialConversationId = conversationToOpen, openModelSettingsOnStart = configureModelOnChat)
                    "Chat History" -> DeltaHistoryPage(onOpenConversation = { id ->
                        conversationToOpen = id
                        selected = "New Chat"
                    })
                    "Dashboard" -> DeltaDashboardPage()

                    "Model Center" -> DeltaModelCenterPage(onConfigure = { conversationToOpen = null; configureModelOnChat = true; selected = "New Chat" })

                    "Voice Center" -> DeltaVoiceCenterPage(onOpenChat = { conversationToOpen = null; selected = "New Chat" })
                    "Files & Knowledge" -> DeltaLiveDataPage(title = "Files & Knowledge",
                        subtitle = "Available document actions from the authenticated backend",
                        load = { DeltaApi.documentToolsStatus() })
                    "Memory Center" -> DeltaLiveDataPage(title = "Memory Center",
                        subtitle = "Owner review queue — this read-only screen does not change saved memory",
                        load = { DeltaApi.learningReview() })
                    "Tools Center" -> DeltaLiveDataPage(title = "Tools Center",
                        subtitle = "Available tools and current policy metadata",
                        load = { DeltaApi.toolsStatus() })
                    "Security Center" -> DeltaLiveDataPage(title = "Security Center",
                        subtitle = "Authenticated Delta identity configuration (read-only)",
                        load = { DeltaApi.identityStatus() })
                    "System Activity" -> DeltaActivityPage()
                    "Settings" -> DeltaSettingsPage()
                    else -> DeltaInfoPage(
                        title = "About Delta",
                        subtitle = "AH Intelligence",
                        rows = listOf("Delta AI", "AH Intelligence", "Application version", "Open-source components"),
                        note = "Delta is a personal AI application. Its actual capabilities depend on the connected model and enabled services."
                    )
                }
            }

            if (selected != "New Chat") {
                Surface(
                    modifier = Modifier.align(Alignment.TopStart).padding(start = 14.dp, top = 14.dp),
                    color = Color(0xFF171717),
                    shape = RoundedCornerShape(13.dp),
                    border = BorderStroke(1.dp, Violet.copy(alpha = .35f))
                ) {
                    TextButton(onClick = { drawerOpen = true }) {
                        Text("☰  MENU", color = Color.White, fontSize = 11.sp)
                    }
                }
            } else {
                Surface(
                    modifier = Modifier.align(Alignment.TopStart).padding(start = 10.dp, top = 6.dp),
                    color = Color.Black.copy(alpha = .94f),
                    shape = RoundedCornerShape(12.dp)
                ) {
                    TextButton(onClick = { drawerOpen = true }) {
                        Text("☰", color = Color.White, fontSize = 19.sp)
                    }
                }
            }
        }
    }
}

@Composable
private fun DeltaSettingsPage() {
    val context = androidx.compose.ui.platform.LocalContext.current.applicationContext
    val prefs = remember { context.getSharedPreferences("delta-user-settings", android.content.Context.MODE_PRIVATE) }
    var language by remember { mutableStateOf(prefs.getString("voice_language", "bn-BD") ?: "bn-BD") }
    var personality by remember { mutableStateOf(prefs.getString("personality_mode", "default") ?: "default") }
    var autoSpeak by remember { mutableStateOf(prefs.getBoolean("auto_speak", true)) }
    LazyColumn(modifier = Modifier.fillMaxSize().padding(horizontal = 20.dp),
        contentPadding = PaddingValues(top = 78.dp, bottom = 28.dp), verticalArrangement = Arrangement.spacedBy(12.dp)) {
        item {
            Text("AH INTELLIGENCE / DELTA", color = DeltaCyan, fontSize = 10.sp, letterSpacing = 2.sp)
            Text("Settings", color = Color.White, fontSize = 28.sp, fontWeight = FontWeight.ExtraBold)
            Text("Saved on this device", color = DeltaMuted, fontSize = 12.sp)
        }
        item {
            Surface(modifier = Modifier.fillMaxWidth(), color = Color(0xFF111111), shape = RoundedCornerShape(16.dp),
                border = BorderStroke(1.dp, Color(0xFF303030))) {
                Column(Modifier.padding(16.dp), verticalArrangement = Arrangement.spacedBy(10.dp)) {
                    Text("DEFAULT RESPONSE LANGUAGE", color = DeltaCyan, fontSize = 10.sp, letterSpacing = 1.sp)
                    Row(horizontalArrangement = Arrangement.spacedBy(6.dp)) {
                        listOf("bn-BD" to "বাংলা", "en-US" to "English", "banglish" to "Banglish").forEach { (value, label) ->
                            ModeButton(label, language == value) { language = value; prefs.edit().putString("voice_language", value).apply() }
                        }
                    }
                    Text("PERSONALITY", color = DeltaCyan, fontSize = 10.sp, letterSpacing = 1.sp)
                    Column(verticalArrangement = Arrangement.spacedBy(6.dp)) {
                        Row(horizontalArrangement = Arrangement.spacedBy(6.dp)) {
                            listOf("default", "friendly").forEach { value ->
                                ModeButton(value.uppercase(), personality == value) { personality = value; prefs.edit().putString("personality_mode", value).apply() }
                            }
                        }
                        Row(horizontalArrangement = Arrangement.spacedBy(6.dp)) {
                            listOf("professional", "concise").forEach { value ->
                                ModeButton(value.uppercase(), personality == value) { personality = value; prefs.edit().putString("personality_mode", value).apply() }
                            }
                        }
                    }
                    Row(verticalAlignment = Alignment.CenterVertically) {
                        Column(Modifier.weight(1f)) {
                            Text("Automatic voice playback", color = Color.White, fontSize = 13.sp)
                            Text("Read assistant responses aloud", color = DeltaMuted, fontSize = 11.sp)
                        }
                        Switch(checked = autoSpeak, onCheckedChange = { value ->
                            autoSpeak = value; prefs.edit().putBoolean("auto_speak", value).apply()
                        })
                    }
                }
            }
        }
        item {
            DeltaStatusCard("APPEARANCE", "Black theme is fixed in this release.")
            DeltaStatusCard("STORAGE", "Encrypted chat journal remains on the selected primary SD card.")
        }
    }
}
@Composable
private fun DeltaVoiceCenterPage(onOpenChat: () -> Unit) {
    LazyColumn(modifier = Modifier.fillMaxSize().padding(horizontal = 20.dp),
        contentPadding = PaddingValues(top = 78.dp, bottom = 28.dp), verticalArrangement = Arrangement.spacedBy(12.dp)) {
        item {
            Text("AH INTELLIGENCE / DELTA", color = DeltaCyan, fontSize = 10.sp, letterSpacing = 2.sp)
            Text("Voice Center", color = Color.White, fontSize = 28.sp, fontWeight = FontWeight.ExtraBold)
            Text("Speech controls currently live in the chat composer.", color = DeltaMuted, fontSize = 12.sp)
        }
        item { DeltaStatusCard("SUPPORTED INPUT", "Microphone speech recognition") }
        item { DeltaStatusCard("SUPPORTED OUTPUT", "Android text-to-speech") }
        item { DeltaStatusCard("LANGUAGES", "Bangla · English · Banglish response routing") }
        item { DeltaStatusCard("AUTO PLAYBACK", "Configure in Settings → Automatic voice playback") }
        item { Button(onClick = onOpenChat) { Text("OPEN VOICE CHAT") } }
        item { Text("Microphone access is requested by Android only when you tap the microphone. Language and automatic playback preferences are saved on this device.",
            color = DeltaMuted, fontSize = 11.sp) }
    }
}
@Composable
private fun DeltaLiveDataPage(title: String, subtitle: String, load: suspend () -> JSONObject) {
    val scope = rememberCoroutineScope()
    var data by remember { mutableStateOf<JSONObject?>(null) }
    var loading by remember { mutableStateOf(true) }
    var error by remember { mutableStateOf("") }
    fun refresh() {
        scope.launch {
            loading = true
            error = ""
            try { data = load() }
            catch (e: Exception) { error = e.message ?: "Backend data unavailable." }
            finally { loading = false }
        }
    }
    LaunchedEffect(Unit) { refresh() }
    LazyColumn(modifier = Modifier.fillMaxSize().padding(horizontal = 20.dp),
        contentPadding = PaddingValues(top = 78.dp, bottom = 28.dp),
        verticalArrangement = Arrangement.spacedBy(12.dp)) {
        item {
            Text("AH INTELLIGENCE / DELTA", color = DeltaCyan, fontSize = 10.sp, letterSpacing = 2.sp)
            Row(verticalAlignment = Alignment.CenterVertically) {
                Text(title, color = Color.White, fontSize = 26.sp, fontWeight = FontWeight.ExtraBold, modifier = Modifier.weight(1f))
                TextButton(onClick = { refresh() }, enabled = !loading) { Text("REFRESH", color = DeltaCyan) }
            }
            Text(subtitle, color = DeltaMuted, fontSize = 12.sp)
        }
        if (loading) item { LinearProgressIndicator(Modifier.fillMaxWidth()) }
        if (error.isNotBlank()) item { DeltaStatusCard("REQUEST ERROR", error) }
        val result = data
        if (!loading && error.isBlank() && result != null) {
            when (title) {
                "Files & Knowledge" -> {
                    val tools = result.optJSONArray("tools")
                    if (tools == null || tools.length() == 0) item {
                        DeltaEmptyState("Document tools unavailable", "No document actions are currently registered. Refresh after checking your owner session.")
                    } else items((0 until tools.length()).toList()) { index ->
                        DeltaToolCard(tools.optJSONObject(index) ?: JSONObject())
                    }
                }
                "Tools Center" -> {
                    val tools = result.optJSONArray("tools")
                    if (tools == null || tools.length() == 0) item {
                        DeltaEmptyState("No tools available", "No tools are currently registered for this workspace.")
                    } else items((0 until tools.length()).toList()) { index ->
                        DeltaToolCard(tools.optJSONObject(index) ?: JSONObject())
                    }
                }
                "Memory Center" -> {
                    val entries = result.optJSONArray("items")
                    if (entries == null || entries.length() == 0) item {
                        DeltaEmptyState("Your review queue is empty", "There are no memory items waiting for owner review. Saved memory has not been changed.")
                    } else items((0 until entries.length()).toList()) { index ->
                        DeltaStructuredCard("MEMORY ITEM " + (index + 1), entries.optJSONObject(index) ?: JSONObject())
                    }
                }
                "Security Center" -> {
                    val identity = result.optJSONObject("identity") ?: result
                    item { DeltaStatusCard("IDENTITY STATUS", "Authenticated configuration · Read only") }
                    item { DeltaStructuredCard("DELTA IDENTITY", identity) }
                }
                else -> {
                    if (result.length() == 0) item { DeltaEmptyState("Nothing to display", "No information is currently available.") }
                    else item { DeltaStructuredCard(title.uppercase(), result) }
                }
            }
        }
    }
}

@Composable
private fun DeltaToolCard(tool: JSONObject) {
    val id = tool.optString("tool_id", "Unnamed tool")
    val description = tool.optString("description", "No description provided.")
    val capability = tool.optString("capability", "General")
    val confirmation = tool.optBoolean("requires_confirmation", false)
    Surface(modifier = Modifier.fillMaxWidth(), color = Color(0xFF111318),
        shape = RoundedCornerShape(16.dp), border = BorderStroke(1.dp, Color(0xFF303748))) {
        Column(Modifier.padding(16.dp), verticalArrangement = Arrangement.spacedBy(8.dp)) {
            Text(id, color = Color.White, fontSize = 15.sp, fontWeight = FontWeight.Bold)
            Text(description, color = DeltaMuted, fontSize = 12.sp)
            Row(verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                Surface(color = Color(0xFF1A2930), shape = RoundedCornerShape(8.dp)) {
                    Text(capability, color = DeltaCyan, fontSize = 10.sp, modifier = Modifier.padding(horizontal = 9.dp, vertical = 6.dp))
                }
                Surface(color = if (confirmation) Color(0xFF38291A) else Color(0xFF183126), shape = RoundedCornerShape(8.dp)) {
                    Text(if (confirmation) "OWNER CONFIRMATION" else "NO CONFIRMATION",
                        color = if (confirmation) Color(0xFFFFC477) else Color(0xFF83DDB0),
                        fontSize = 9.sp, modifier = Modifier.padding(horizontal = 9.dp, vertical = 6.dp))
                }
            }
        }
    }
}

@Composable
private fun DeltaStructuredCard(heading: String, value: JSONObject) {
    Surface(modifier = Modifier.fillMaxWidth(), color = Color(0xFF111318),
        shape = RoundedCornerShape(16.dp), border = BorderStroke(1.dp, Color(0xFF303748))) {
        Column(Modifier.padding(16.dp), verticalArrangement = Arrangement.spacedBy(10.dp)) {
            Text(heading, color = DeltaCyan, fontSize = 10.sp, letterSpacing = 1.5.sp, fontWeight = FontWeight.Bold)
            value.keys().asSequence().forEach { key ->
                val raw = value.opt(key)
                if (raw is JSONObject || raw is org.json.JSONArray) {
                    Text(key.replace('_', ' ').uppercase(), color = DeltaMuted, fontSize = 10.sp, fontWeight = FontWeight.Bold)
                    Text(raw.toString().replace("[", "").replace("]", "").replace("\"", "").replace(",", " · "),
                        color = Color(0xFFE6E8EF), fontSize = 12.sp, lineHeight = 18.sp)
                } else {
                    val display = when (raw) {
                        is Boolean -> if (raw) "Enabled" else "Disabled"
                        JSONObject.NULL, null -> "Not set"
                        else -> raw.toString()
                    }
                    Row(verticalAlignment = Alignment.Top, modifier = Modifier.fillMaxWidth()) {
                        Text(key.replace('_', ' ').replaceFirstChar { it.uppercase() },
                            color = DeltaMuted, fontSize = 12.sp, modifier = Modifier.weight(1f))
                        Spacer(Modifier.width(12.dp))
                        Text(display, color = if (raw is Boolean && raw) Color(0xFF83DDB0) else Color(0xFFE6E8EF),
                            fontSize = 12.sp, fontWeight = FontWeight.Medium, modifier = Modifier.weight(1.2f))
                    }
                    HorizontalDivider(color = Color(0xFF292F3B))
                }
            }
        }
    }
}

@Composable
private fun DeltaEmptyState(title: String, description: String) {
    Surface(modifier = Modifier.fillMaxWidth(), color = Color(0xFF111318),
        shape = RoundedCornerShape(16.dp), border = BorderStroke(1.dp, Color(0xFF303748))) {
        Column(Modifier.padding(20.dp), verticalArrangement = Arrangement.spacedBy(8.dp)) {
            Text("✓", color = DeltaCyan, fontSize = 22.sp, fontWeight = FontWeight.Bold)
            Text(title, color = Color.White, fontSize = 16.sp, fontWeight = FontWeight.Bold)
            Text(description, color = DeltaMuted, fontSize = 12.sp, lineHeight = 18.sp)
        }
    }
}
@Composable
private fun DeltaDashboardPage() {
    val scope = rememberCoroutineScope()
    var backend by remember { mutableStateOf("Checking…") }
    var model by remember { mutableStateOf("Checking…") }
    var session by remember { mutableStateOf("Checking…") }
    var error by remember { mutableStateOf("") }
    fun refresh() {
        scope.launch {
            error = ""
            try {
                backend = DeltaApi.health().optString("status", "unknown").uppercase()
                model = DeltaApi.modelStatus().let {
                    val name = it.optString("model", "").takeIf { value -> value.isNotBlank() && value != "null" }
                    it.optString("status", "unknown").uppercase() + (name?.let { value -> " · " + value } ?: "")
                }
                session = if (DeltaApi.session().optBoolean("authenticated")) "AUTHENTICATED" else "LOCKED"
            } catch (e: Exception) { error = e.message ?: "Status request failed." }
        }
    }
    LaunchedEffect(Unit) { refresh() }
    LazyColumn(modifier = Modifier.fillMaxSize().padding(horizontal = 20.dp),
        contentPadding = PaddingValues(top = 78.dp, bottom = 28.dp),
        verticalArrangement = Arrangement.spacedBy(12.dp)) {
        item {
            Text("AH INTELLIGENCE / DELTA", color = DeltaCyan, fontSize = 10.sp, letterSpacing = 2.sp)
            Row(verticalAlignment = Alignment.CenterVertically) {
                Text("Dashboard", color = Color.White, fontSize = 28.sp, fontWeight = FontWeight.ExtraBold, modifier = Modifier.weight(1f))
                TextButton(onClick = { refresh() }) { Text("REFRESH", color = DeltaCyan) }
            }
        }
        item { DeltaStatusCard("LOCAL BACKEND", backend) }
        item { DeltaStatusCard("MODEL CONNECTION", model) }
        item { DeltaStatusCard("OWNER SESSION", session) }
        if (error.isNotBlank()) item { Text(error, color = Color(0xFFFF9292), fontSize = 12.sp) }
        item { Text("Status values are read live from the embedded Delta API. Model availability does not mean a model file is running locally.",
            color = DeltaMuted, fontSize = 11.sp) }
    }
}

@Composable
private fun DeltaActivityPage() {
    val scope = rememberCoroutineScope()
    var backend by remember { mutableStateOf("Checking…") }
    var model by remember { mutableStateOf("Checking…") }
    var session by remember { mutableStateOf("Checking…") }
    var checkedAt by remember { mutableStateOf("Not checked yet") }
    var error by remember { mutableStateOf("") }
    fun refresh() {
        scope.launch {
            error = ""
            backend = "Checking…"; model = "Checking…"; session = "Checking…"
            try {
                backend = DeltaApi.health().optString("status", "unknown").uppercase()
                val state = DeltaApi.modelStatus()
                model = state.optString("status", "unknown").uppercase()
                session = if (DeltaApi.session().optBoolean("authenticated")) "UNLOCKED" else "LOCKED"
                checkedAt = java.text.SimpleDateFormat("HH:mm:ss", java.util.Locale.getDefault()).format(java.util.Date())
            } catch (e: Exception) {
                error = e.message ?: "Diagnostics request failed."
            }
        }
    }
    LaunchedEffect(Unit) { refresh() }
    LazyColumn(Modifier.fillMaxSize().padding(horizontal = 20.dp),
        contentPadding = PaddingValues(top = 78.dp, bottom = 28.dp),
        verticalArrangement = Arrangement.spacedBy(12.dp)) {
        item {
            Text("AH INTELLIGENCE / DELTA", color = DeltaCyan, fontSize = 10.sp, letterSpacing = 2.sp)
            Row(verticalAlignment = Alignment.CenterVertically) {
                Text("System Activity", color = Color.White, fontSize = 26.sp, fontWeight = FontWeight.ExtraBold, modifier = Modifier.weight(1f))
                TextButton(onClick = { refresh() }) { Text("CHECK", color = DeltaCyan) }
            }
            Text("Live local diagnostics", color = DeltaMuted, fontSize = 12.sp)
        }
        item { DeltaStatusCard("LOCAL BACKEND", backend) }
        item { DeltaStatusCard("NATIVE MODEL", model) }
        item { DeltaStatusCard("OWNER SESSION", session) }
        item { DeltaStatusCard("LAST CHECK", checkedAt) }
        if (error.isNotBlank()) item { DeltaStatusCard("DIAGNOSTIC ERROR", error) }
        item { DeltaEmptyState("Privacy protected", "Diagnostics show service status only. Chat messages, passwords and private memory are not displayed here.") }
    }
}

@Composable
private fun DeltaModelCenterPage(onConfigure: () -> Unit) {
    val scope = rememberCoroutineScope()
    var status by remember { mutableStateOf("Checking model gateway…") }
    var modelName by remember { mutableStateOf("") }
    var reason by remember { mutableStateOf("") }
    var error by remember { mutableStateOf("") }
    fun refresh() {
        scope.launch {
            error = ""
            try {
                val result = DeltaApi.modelStatus()
                status = result.optString("status", "unknown").uppercase()
                modelName = result.optString("model", "").takeIf { it.isNotBlank() && it != "null" } ?: "Not reported"
                reason = result.optString("reason", "")
            } catch (e: Exception) { error = e.message ?: "Model status unavailable." }
        }
    }
    LaunchedEffect(Unit) { refresh() }
    LazyColumn(modifier = Modifier.fillMaxSize().padding(horizontal = 20.dp),
        contentPadding = PaddingValues(top = 78.dp, bottom = 28.dp), verticalArrangement = Arrangement.spacedBy(12.dp)) {
        item {
            Text("AH INTELLIGENCE / DELTA", color = DeltaCyan, fontSize = 10.sp, letterSpacing = 2.sp)
            Text("Local Model", color = Color.White, fontSize = 28.sp, fontWeight = FontWeight.ExtraBold)
            Text("On-device inference status", color = DeltaMuted, fontSize = 12.sp)
        }
        item { DeltaStatusCard("GATEWAY STATUS", status) }
        item { DeltaStatusCard("MODEL ID", modelName) }
        if (reason.isNotBlank()) item { DeltaStatusCard("STATUS REASON", reason) }
        if (error.isNotBlank()) item { Text(error, color = Color(0xFFFF9292), fontSize = 12.sp) }
        item {
            Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                Button(onClick = { refresh() }) { Text("REFRESH") }
                OutlinedButton(onClick = onConfigure) { Text("DOWNLOAD / LOAD MODEL") }
            }
        }
        item { Text("Model loading is managed by Delta. READY confirms the native model is loaded; a successful chat test is still required to verify generation.",
            color = DeltaMuted, fontSize = 11.sp) }
    }
}

@Composable
private fun DeltaStatusCard(label: String, value: String) {
    Surface(modifier = Modifier.fillMaxWidth(), color = Color(0xFF111111),
        shape = RoundedCornerShape(15.dp), border = BorderStroke(1.dp, Color(0xFF303030))) {
        Column(Modifier.padding(16.dp)) {
            Text(label, color = DeltaCyan, fontSize = 9.sp, letterSpacing = 1.5.sp)
            Spacer(Modifier.height(7.dp))
            Text(value, color = Color.White, fontSize = 14.sp, fontWeight = FontWeight.SemiBold)
        }
    }
}
@Composable
private fun DeltaHistoryPage(onOpenConversation: (String) -> Unit) {
    val scope = rememberCoroutineScope()
    val context = androidx.compose.ui.platform.LocalContext.current.applicationContext
    var conversations by remember { mutableStateOf<List<ConversationSummary>>(emptyList()) }
    var loading by remember { mutableStateOf(true) }
    var error by remember { mutableStateOf("") }
    var query by remember { mutableStateOf("") }
    fun refresh() {
        scope.launch {
            loading = true
            error = ""
            try {
                val local = ChatJournal.loadAll(context).map { snapshot ->
                    val firstUser = snapshot.messages.firstOrNull { it.role == "user" }?.text ?: "Untitled conversation"
                    val latest = snapshot.messages.lastOrNull()?.text ?: ""
                    ConversationSummary(snapshot.conversationId, firstUser.take(120), latest.take(240), snapshot.messages.size)
                }
                val remote = runCatching { DeltaApi.conversations() }.getOrDefault(emptyList())
                conversations = (local + remote).distinctBy { it.id }
            } catch (e: Exception) {
                error = e.message ?: "Could not load conversation history."
            } finally {
                loading = false
            }
        }
    }
    LaunchedEffect(Unit) { refresh() }
    val filtered = conversations.filter { query.isBlank() || it.title.contains(query, true) || it.preview.contains(query, true) }
    LazyColumn(modifier = Modifier.fillMaxSize().padding(horizontal = 18.dp),
        contentPadding = PaddingValues(top = 76.dp, bottom = 28.dp),
        verticalArrangement = Arrangement.spacedBy(10.dp)) {
        item {
            Text("AH INTELLIGENCE / DELTA", color = DeltaCyan, fontSize = 10.sp, letterSpacing = 2.sp)
            Spacer(Modifier.height(8.dp))
            Row(verticalAlignment = Alignment.CenterVertically) {
                Column(Modifier.weight(1f)) {
                    Text("Chat History", color = Color.White, fontSize = 28.sp, fontWeight = FontWeight.ExtraBold)
                    Text("Conversations stored by the current Delta backend", color = DeltaMuted, fontSize = 12.sp)
                }
                TextButton(onClick = { refresh() }, enabled = !loading) { Text("REFRESH", color = DeltaCyan, fontSize = 10.sp) }
            }
            Spacer(Modifier.height(12.dp))
            OutlinedTextField(value = query, onValueChange = { query = it }, modifier = Modifier.fillMaxWidth(),
                singleLine = true, placeholder = { Text("Search loaded conversations") },
                colors = OutlinedTextFieldDefaults.colors(focusedTextColor = Color.White, unfocusedTextColor = Color.White,
                    focusedBorderColor = DeltaViolet, unfocusedBorderColor = Color(0xFF383838)))
        }
        if (loading) item { LinearProgressIndicator(Modifier.fillMaxWidth()) }
        else if (error.isNotBlank()) item { Text(error, color = Color(0xFFFFA0A0), fontSize = 12.sp) }
        else if (filtered.isEmpty()) item {
            Surface(modifier = Modifier.fillMaxWidth(), color = Color(0xFF111111), shape = RoundedCornerShape(16.dp),
                border = BorderStroke(1.dp, Color(0xFF303030))) {
                Column(Modifier.padding(18.dp)) {
                    Text(if (conversations.isEmpty()) "No server conversations yet" else "No matching conversations",
                        color = Color.White, fontWeight = FontWeight.SemiBold)
                    Spacer(Modifier.height(5.dp))
                    Text(if (conversations.isEmpty()) "Chats appear here after they have been sent to this backend."
                        else "Try another search phrase.", color = DeltaMuted, fontSize = 12.sp)
                }
            }
        } else items(filtered, key = { it.id }) { conversation ->
            Surface(onClick = { onOpenConversation(conversation.id) }, modifier = Modifier.fillMaxWidth(),
                color = Color(0xFF111111), shape = RoundedCornerShape(16.dp), border = BorderStroke(1.dp, Color(0xFF303030))) {
                Column(Modifier.padding(15.dp)) {
                    Text(conversation.title.ifBlank { "Untitled conversation" }, color = Color.White,
                        fontSize = 14.sp, fontWeight = FontWeight.SemiBold, maxLines = 2)
                    if (conversation.preview.isNotBlank()) { Spacer(Modifier.height(5.dp));
                        Text(conversation.preview, color = DeltaMuted, fontSize = 12.sp, maxLines = 2) }
                    Spacer(Modifier.height(8.dp))
                    Text("MESSAGE COUNT: " + conversation.messageCount + "  ·  OPEN", color = DeltaCyan, fontSize = 10.sp)
                }
            }
        }
    }
}
@Composable
private fun DeltaInfoPage(
    title: String,
    subtitle: String,
    rows: List<String>,
    note: String
) {
    LazyColumn(
        modifier = Modifier.fillMaxSize().padding(horizontal = 20.dp),
        contentPadding = PaddingValues(top = 78.dp, bottom = 28.dp),
        verticalArrangement = Arrangement.spacedBy(12.dp)
    ) {
        item {
            Text("AH INTELLIGENCE  /  DELTA", color = Cyan, fontSize = 10.sp,
                letterSpacing = 2.sp)
            Spacer(Modifier.height(10.dp))
            Text(title, color = Color.White, fontSize = 29.sp, fontWeight = FontWeight.ExtraBold)
            Spacer(Modifier.height(5.dp))
            Text(subtitle, color = Muted, fontSize = 13.sp)
        }
        item {
            Surface(
                modifier = Modifier.fillMaxWidth(),
                color = Color(0xFF111111),
                shape = RoundedCornerShape(20.dp),
                border = BorderStroke(1.dp, Violet.copy(alpha = .3f))
            ) {
                Column(Modifier.padding(18.dp)) {
                    Text("DELTA WORKSPACE", color = Violet, fontSize = 10.sp,
                        letterSpacing = 2.sp, fontWeight = FontWeight.Bold)
                    Spacer(Modifier.height(8.dp))
                    Text(note, color = Color(0xFFCAD2E2), fontSize = 13.sp, lineHeight = 20.sp)
                }
            }
        }
        items(rows) { row ->
            Surface(
                modifier = Modifier.fillMaxWidth(),
                color = Color(0xFF111111),
                shape = RoundedCornerShape(15.dp),
                border = BorderStroke(1.dp, Color(0xFF293248))
            ) {
                Row(
                    modifier = Modifier.fillMaxWidth().padding(horizontal = 16.dp, vertical = 17.dp),
                    verticalAlignment = Alignment.CenterVertically
                ) {
                    Text("◇", color = Cyan, fontSize = 17.sp)
                    Spacer(Modifier.width(13.dp))
                    Text(row, color = Color(0xFFE9ECF6), fontSize = 13.sp,
                        modifier = Modifier.weight(1f))
                    Text("›", color = Muted, fontSize = 22.sp)
                }
            }
        }
    }
}
