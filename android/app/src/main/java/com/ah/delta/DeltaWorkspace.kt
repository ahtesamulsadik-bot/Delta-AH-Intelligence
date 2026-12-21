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

private val DeltaCyan = Color(0xFF72D8F5)
private val DeltaViolet = Color(0xFF9C8BFF)
private val DeltaMuted = Color(0xFF8D98AE)

private data class DeltaDestination(val title: String, val symbol: String, val subtitle: String)

private val deltaDestinations = listOf(
    DeltaDestination("New Chat", "＋", "Start a fresh conversation"),
    DeltaDestination("Chat History", "◷", "Previous conversations"),
    DeltaDestination("Dashboard", "▦", "Your AI workspace overview"),
    DeltaDestination("Model Center", "◈", "Models and server connection"),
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
    var drawerOpen by remember { mutableStateOf(false) }
    val drawerState = rememberDrawerState(if (drawerOpen) DrawerValue.Open else DrawerValue.Closed)
    val scope = rememberCoroutineScope()

    LaunchedEffect(drawerOpen) {
        if (drawerOpen) drawerState.open() else drawerState.close()
    }

    ModalNavigationDrawer(
        drawerState = drawerState,
        gesturesEnabled = true,
        drawerContent = {
            ModalDrawerSheet(
                drawerContainerColor = Color(0xFF101625),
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
        Box(Modifier.fillMaxSize().background(Color(0xFF090B14))) {
            AnimatedContent(
                targetState = selected,
                transitionSpec = { fadeIn(tween(180)) togetherWith fadeOut(tween(120)) },
                label = "delta-workspace-page"
            ) { page ->
                when (page) {
                    "New Chat" -> ChatScreen(onLogout)
                    "Chat History" -> DeltaInfoPage(
                        title = "Chat History",
                        subtitle = "Your conversations",
                        rows = listOf("Recent conversations", "Search conversations", "Pinned conversations", "Archived conversations"),
                        note = "Conversation history is available through the current local journal. Search, pin and archive controls will be connected to the journal in the next implementation pass."
                    )
                    "Dashboard" -> DeltaInfoPage(
                        title = "Dashboard",
                        subtitle = "Your AI workspace at a glance",
                        rows = listOf("AI workspace", "Current device", "Local backend", "Model connection"),
                        note = "Live values will be shown only when the corresponding backend status is available."
                    )
                    "Model Center" -> DeltaInfoPage(
                        title = "Model Center",
                        subtitle = "Manage the intelligence engine",
                        rows = listOf("Active model", "Symphony LAN server", "Online / Offline / Auto mode", "Connection health", "Model capabilities"),
                        note = "Open New Chat and choose MODEL SETTINGS to configure the authenticated model endpoint. Model details and connection status are not fabricated."
                    )
                    "Voice Center" -> DeltaInfoPage(
                        title = "Voice Center",
                        subtitle = "Speech interaction",
                        rows = listOf("Voice input", "Text-to-speech", "Language: Bangla / English", "Automatic playback"),
                        note = "Voice controls are available in the chat workspace. Additional voice preferences will be wired to persistent settings."
                    )
                    "Files & Knowledge" -> DeltaInfoPage(
                        title = "Files & Knowledge",
                        subtitle = "Your personal knowledge workspace",
                        rows = listOf("Document library", "Import files", "Supported formats", "Search knowledge"),
                        note = "The library interface is prepared; file indexing and retrieval will be connected only to supported backend capabilities."
                    )
                    "Memory Center" -> DeltaInfoPage(
                        title = "Memory Center",
                        subtitle = "Review what Delta can retain",
                        rows = listOf("Memory overview", "Review saved context", "Edit memory", "Privacy controls"),
                        note = "Memory controls must be backed by the encrypted memory service before they can change stored data."
                    )
                    "Tools Center" -> DeltaInfoPage(
                        title = "Tools Center",
                        subtitle = "Controlled capabilities",
                        rows = listOf("Available tools", "Permission requests", "Action confirmations", "Tool activity"),
                        note = "Tools will remain disabled unless their permission and confirmation policies are implemented."
                    )
                    "Security Center" -> DeltaInfoPage(
                        title = "Security Center",
                        subtitle = "Account and data protection",
                        rows = listOf("Owner authentication", "Encrypted storage", "Session controls", "Backup and restore"),
                        note = "Existing owner authentication and encrypted backup features remain in the current security flow."
                    )
                    "System Activity" -> DeltaInfoPage(
                        title = "System Activity",
                        subtitle = "Operational visibility",
                        rows = listOf("Backend health", "Model connection events", "Recent errors", "Diagnostics"),
                        note = "Diagnostics should report measured events and errors only; no synthetic uptime or performance claims."
                    )
                    "Settings" -> DeltaInfoPage(
                        title = "Settings",
                        subtitle = "Personalize Delta",
                        rows = listOf("Appearance", "Language", "Voice preferences", "Notifications", "Privacy"),
                        note = "The current release keeps a lightweight dark visual system. Persistent setting controls will be added with their storage wiring."
                    )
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
                    color = Color(0xFF1B2234),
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
                    color = Color(0xFF101625).copy(alpha = .94f),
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
                color = Color(0xFF151A29),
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
                color = Color(0xFF151A29),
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
