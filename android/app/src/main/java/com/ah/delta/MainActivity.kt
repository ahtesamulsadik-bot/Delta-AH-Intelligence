package com.ah.delta

import android.os.Bundle
import android.content.ClipData
import android.content.ClipboardManager
import android.Manifest
import android.content.pm.PackageManager
import android.util.Base64
import androidx.activity.ComponentActivity
import com.chaquo.python.Python
import androidx.activity.compose.setContent
import androidx.activity.compose.rememberLauncherForActivityResult
import androidx.activity.result.contract.ActivityResultContracts
import androidx.compose.animation.*
import androidx.compose.animation.core.*
import androidx.compose.foundation.*
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.text.BasicTextField
import androidx.compose.foundation.text.selection.SelectionContainer
import androidx.compose.foundation.text.KeyboardOptions
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.ui.*
import androidx.compose.ui.draw.*
import androidx.compose.ui.focus.FocusRequester
import androidx.compose.ui.focus.focusRequester
import androidx.compose.ui.graphics.*
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.input.*
import androidx.compose.ui.unit.*
import kotlinx.coroutines.*
import org.json.JSONObject
import org.json.JSONArray
import java.net.HttpURLConnection
import java.net.URL
import java.net.URLEncoder
import java.util.UUID
import java.security.SecureRandom

private const val API = "http://127.0.0.1:8765"

class MainActivity : ComponentActivity() {
    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        setContent { DeltaApp() }
    }
}



/** The server answered and refused, so nothing was applied. */
internal class ApiException(message: String) : Exception(message)

internal object DeltaApi {
    @Volatile private var accessToken: String? = null
    @Volatile var lastStats: String = ""
    @Volatile private var localClientToken: String? = null

    fun getOrCreateLocalClientToken(): String {
        localClientToken?.let { return it }
        val tokenBytes = ByteArray(32).also { SecureRandom().nextBytes(it) }
        val generated = Base64.encodeToString(
            tokenBytes,
            Base64.URL_SAFE or Base64.NO_WRAP or Base64.NO_PADDING
        )
        localClientToken = generated
        return generated
    }

    private suspend fun request(
        path: String,
        method: String = "GET",
        body: JSONObject? = null
    ): JSONObject = withContext(Dispatchers.IO) {
        val connection = (URL("$API$path").openConnection() as HttpURLConnection)
        try {
            connection.requestMethod = method
            connection.connectTimeout = 5000
            connection.readTimeout = 600000
            connection.setRequestProperty("Accept", "application/json")
            localClientToken?.let {
                connection.setRequestProperty("X-Delta-Local-Token", it)
            }
            accessToken?.let {
                connection.setRequestProperty("Authorization", "Bearer $it")
            }

            if (body != null) {
                connection.doOutput = true
                connection.setRequestProperty("Content-Type", "application/json")
                connection.outputStream.use {
                    it.write(body.toString().toByteArray(Charsets.UTF_8))
                }
            }

            val code = connection.responseCode
            val stream = if (code in 200..299)
                connection.inputStream else connection.errorStream

            val text = stream?.bufferedReader()?.use { it.readText() } ?: "{}"
            val json = JSONObject(text)

            if (code !in 200..299) {
                throw ApiException(json.optString("error", "Request failed: $code"))
            }
            json
        } finally {
            connection.disconnect()
        }
    }

    suspend fun profileBackupCreate(password: String, journal: JSONObject?) = request(
        "/api/v1/profile-backup/create",
        "POST",
        JSONObject().put("backup_password", password)
            .put("journal", journal ?: JSONObject.NULL)
    )

    suspend fun profileBackupPreview(password: String, packageData: String) = request(
        "/api/v1/profile-backup/preview",
        "POST",
        JSONObject().put("backup_password", password).put("package", packageData)
    )

    suspend fun profileBackupRestore(token: String) = request(
        "/api/v1/profile-backup/restore",
        "POST",
        JSONObject().put("restore_token", token).put("owner_approved", true)
    )

    suspend fun recoverPassword(recoveryCode: String, newPassword: String) = request(
        "/api/v1/security/password/recover",
        "POST",
        JSONObject().put("recovery_code", recoveryCode).put("new_password", newPassword)
    )

    suspend fun rotatePassword(currentPassword: String, newPassword: String) = request(
        "/api/v1/security/password/rotate",
        "POST",
        JSONObject().put("current_password", currentPassword).put("new_password", newPassword)
    )

    suspend fun health() = request("/api/v1/health")

    suspend fun modelStatus() = request("/api/v1/model/status")

    suspend fun configureModel(endpoint: String, model: String, token: String) = request(
        "/api/v1/model/configure", "POST",
        JSONObject().put("endpoint", endpoint.trim())
            .put("model", model.trim()).put("token", token)
    )

    suspend fun session() = request("/api/v1/session")

    suspend fun login(password: String): JSONObject {
        val result = request(
            "/api/v1/login",
            "POST",
            JSONObject().put("password", password).put("client", "android")
        )
        val token = result.optString("access_token", "")
        if (token.isBlank()) throw Exception("Android session token missing.")
        accessToken = token
        return result
    }

    suspend fun setup(password: String) =
        request("/api/v1/setup", "POST", JSONObject().put("password", password))

    suspend fun logout() {
        try {
            request("/api/v1/logout", "POST", JSONObject())
        } finally {
            accessToken = null
        }
    }

    suspend fun toolsStatus() = request("/api/v1/tools")
    suspend fun documentToolsStatus() = request("/api/v1/documents/tools")
    suspend fun learningReview() = request("/api/v1/learning/review")
    suspend fun identityStatus() = request("/api/v1/identity")
    suspend fun conversations(): List<ConversationSummary> {
        val result = request("/api/v1/conversations")
        val array = result.optJSONArray("conversations") ?: return emptyList()
        return (0 until array.length()).mapNotNull { index ->
            val item = array.optJSONObject(index) ?: return@mapNotNull null
            val id = item.optString("conversation_id")
            if (id.isBlank()) return@mapNotNull null
            ConversationSummary(
                id = id,
                title = item.optString("title", "Untitled conversation"),
                preview = item.optString("preview", ""),
                messageCount = item.optInt("message_count", 0)
            )
        }
    }

    suspend fun restoreConversation(conversationId: String, messages: List<ChatMessage>) = request(
        "/api/v1/conversation/restore", "POST",
        JSONObject().put("conversation_id", conversationId).put("messages", JSONArray().apply {
            messages.takeLast(200).forEach { message ->
                put(JSONObject().put("role", message.role).put("content", message.text))
            }
        })
    )
    suspend fun conversation(conversationId: String): List<ChatMessage> {
        val id = URLEncoder.encode(conversationId, "UTF-8")
        val result = request("/api/v1/conversation?id=$id")
        val array = result.optJSONArray("messages") ?: return emptyList()
        return (0 until array.length()).mapNotNull { index ->
            val item = array.optJSONObject(index) ?: return@mapNotNull null
            val role = item.optString("role")
            val content = item.optString("content")
            if (role !in listOf("user", "assistant") || content.isBlank()) null
            else ChatMessage(role, content)
        }
    }

    suspend fun chat(message: String, conversationId: String, personalityMode: String, responseLanguage: String): String {
        val result = request(
            "/api/v1/chat",
            "POST",
            JSONObject()
                .put("message", message)
                .put("conversation_id", conversationId)
                .put("personality_mode", personalityMode)
                .put("response_language", responseLanguage)
        )
        lastStats = result.optString("stats") + " | " + result.optString("model")
        return result.getJSONObject("message").getString("content")
    }
}

internal data class ConversationSummary(
    val id: String,
    val title: String,
    val preview: String,
    val messageCount: Int
)

private val Night = Color.Black
internal val Panel = Color(0xFF111111)
internal val Violet = Color(0xFF9B85FF)
internal val Cyan = Color(0xFF62D9E8)
internal val Muted = Color(0xFF929BB1)

@Composable
private fun DeltaApp() {
    var authenticated by remember { mutableStateOf(false) }
    var checking by remember { mutableStateOf(true) }
    var error by remember { mutableStateOf("") }
    val appContext = LocalContext.current.applicationContext

    // The embedded Delta owner API must boot from app-private storage.
    // A removable SD card and the optional Termux model server are not login prerequisites.
    LaunchedEffect(Unit) {
        checking = true
        try {
            val dataRoot = java.io.File(appContext.filesDir, "delta-data")
            if (!dataRoot.exists() && !dataRoot.mkdirs()) {
                throw IllegalStateException("Delta could not create its private data directory.")
            }
            val localToken = DeltaApi.getOrCreateLocalClientToken()
            val verifiedModelPath = when (val model = DeltaModelManager.inspect(appContext, DeltaModelManager.MODEL_ID)) {
                is DeltaModelManager.State.Ready ->
                    if (DeltaModelManager.hasLoadMemory(appContext, DeltaModelManager.MODEL_ID)) model.file.absolutePath else ""
                else -> ""
            }
            withContext(Dispatchers.IO) {
                Python.getInstance()
                    .getModule("delta_android_bootstrap")
                    .callAttr(
                        "start_server",
                        dataRoot.absolutePath,
                        localToken,
                        dataRoot.absolutePath,
                        verifiedModelPath
                    )
            }
            DeltaApi.health()
            authenticated = DeltaApi.session().optBoolean("authenticated")
            error = ""
        } catch (e: Exception) {
            error = e.message ?: "Delta embedded backend failed to start"
        }
        checking = false
    }

    MaterialTheme(
        colorScheme = darkColorScheme(
            background = Night,
            surface = Panel,
            primary = Violet,
            secondary = Cyan
        )
    ) {
        Box(Modifier.fillMaxSize()) {
            AnimatedBackdrop()
            AnimatedContent(
                targetState = when {
                    checking -> "loading"
                    authenticated -> "chat"
                    else -> "login"
                },
                transitionSpec = {
                    fadeIn(tween(350)) togetherWith fadeOut(tween(200))
                },
                label = "screen"
            ) { screen ->
                when (screen) {
                    "loading" -> LoadingScreen()
                    "chat" -> DeltaWorkspaceScreen(
                        onLogout = {
                            CoroutineScope(Dispatchers.Main).launch {
                                try { DeltaApi.logout() } catch (_: Exception) {}
                                authenticated = false
                            }
                        }
                    )
                    else -> LoginScreen(
                        initialError = error,
                        onAuthenticated = { authenticated = true }
                    )
                }
            }
        }
    }
}

@Composable
private fun StorageSetupScreen(
    status: DeltaPrimaryStorage.Status,
    error: String,
    onSelect: () -> Unit
) {
    Column(
        Modifier.fillMaxSize().padding(24.dp),
        horizontalAlignment = Alignment.CenterHorizontally,
        verticalArrangement = Arrangement.Center
    ) {
        BrandHeader()
        Spacer(Modifier.height(28.dp))
        Text("SD CARD REQUIRED", color = Cyan, fontSize = 12.sp, letterSpacing = 2.sp)
        Spacer(Modifier.height(12.dp))
        Text(
            "Delta uses the SD card as its primary persistent data location. Encrypted stores and the chat journal are placed there. Some user workspace files still need at-rest encryption. Connect the card, then select its root folder; phone internal storage is not accepted.",
            color = Color(0xFFE9ECF6), fontSize = 14.sp
        )
        Spacer(Modifier.height(12.dp))
        Text(status.message, color = Color(0xFFFFC477), fontSize = 12.sp)
        if (error.isNotBlank()) {
            Spacer(Modifier.height(8.dp))
            Text(error, color = Color(0xFFFF9292), fontSize = 11.sp)
        }
        Spacer(Modifier.height(18.dp))
        Button(onClick = onSelect) { Text("SELECT SD CARD") }
    }
}

@Composable
private fun AnimatedBackdrop() {
    Box(Modifier.fillMaxSize().background(Color.Black))
}

@Composable
private fun BrandHeader() {
    Row(
        verticalAlignment = Alignment.CenterVertically,
        horizontalArrangement = Arrangement.spacedBy(12.dp)
    ) {
        Box(
            Modifier
                .size(45.dp)
                .clip(RoundedCornerShape(14.dp))
                .background(Brush.linearGradient(listOf(Violet, Color(0xFF5143A8)))),
            contentAlignment = Alignment.Center
        ) {
            Text("Δ", fontSize = 29.sp, fontWeight = FontWeight.Black, color = Color.White)
        }
        Column {
            Text("DELTA", fontWeight = FontWeight.Black, letterSpacing = 4.sp)
            Text("AH INTELLIGENCE", color = Muted, fontSize = 9.sp, letterSpacing = 2.sp)
        }
    }
}

@Composable
private fun LoadingScreen() {
    Box(Modifier.fillMaxSize(), contentAlignment = Alignment.Center) {
        Column(horizontalAlignment = Alignment.CenterHorizontally) {
            BrandHeader()
            Spacer(Modifier.height(30.dp))
            CircularProgressIndicator(color = Violet)
            Spacer(Modifier.height(12.dp))
            Text("Connecting to Delta", color = Muted)
        }
    }
}

@Composable
private fun LoginScreen(
    initialError: String,
    onAuthenticated: () -> Unit
) {
    var password by remember { mutableStateOf("") }
    var mode by remember { mutableStateOf(false) }
    var recoverMode by remember { mutableStateOf(false) }
    var recoveryInput by remember { mutableStateOf("") }
    var busy by remember { mutableStateOf(false) }
    var error by remember { mutableStateOf(initialError) }
    var recoveryCode by remember { mutableStateOf("") }
    var pendingSetupPassword by remember { mutableStateOf("") }
    val context = LocalContext.current
    val scope = rememberCoroutineScope()

    Box(
        Modifier.fillMaxSize().imePadding().verticalScroll(rememberScrollState()),
        contentAlignment = Alignment.Center
    ) {
        Column(
            Modifier.fillMaxWidth().padding(horizontal = 25.dp),
            horizontalAlignment = Alignment.Start
        ) {
            BrandHeader()
            Spacer(Modifier.height(48.dp))
            Text("PRIVATE INTELLIGENCE", color = Cyan, fontSize = 10.sp, letterSpacing = 3.sp)
            Spacer(Modifier.height(12.dp))
            Text(
                "Your mind.\nYour universe.",
                fontSize = 39.sp,
                lineHeight = 44.sp,
                fontWeight = FontWeight.ExtraBold,
                color = Color.White
            )
            Spacer(Modifier.height(10.dp))
            Text(
                "A personal intelligence workspace,\nunder your control.",
                color = Muted,
                lineHeight = 23.sp
            )
            Spacer(Modifier.height(32.dp))

            Column(
                Modifier
                    .fillMaxWidth()
                    .clip(RoundedCornerShape(24.dp))
                    .background(Panel.copy(alpha = .92f))
                    .border(1.dp, Violet.copy(alpha = .25f), RoundedCornerShape(24.dp))
                    .padding(22.dp)
            ) {
                Text("OWNER ACCESS", color = Violet, fontSize = 10.sp, letterSpacing = 2.sp)
                Spacer(Modifier.height(17.dp))
                Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                    ModeButton("LOGIN", !mode && !recoverMode) {
                        mode = false; recoverMode = false; error = ""
                    }
                    ModeButton("FIRST SETUP", mode) {
                        mode = true; recoverMode = false; error = ""
                    }
                    ModeButton("RECOVER", recoverMode) {
                        mode = false; recoverMode = true; error = ""
                    }
                }
                Spacer(Modifier.height(22.dp))
                if (recoverMode) {
                    Text("RECOVERY CODE", color = Muted, fontSize = 11.sp)
                    OutlinedTextField(
                        value = recoveryInput,
                        onValueChange = { recoveryInput = it; error = "" },
                        modifier = Modifier.fillMaxWidth(),
                        placeholder = { Text("Enter saved recovery code", color = Muted) },
                        singleLine = true,
                        keyboardOptions = KeyboardOptions(keyboardType = KeyboardType.Ascii)
                    )
                    Spacer(Modifier.height(10.dp))
                }
                Text(
                    if (recoverMode) "NEW OWNER PASSWORD" else "OWNER PASSWORD",
                    color = Muted, fontSize = 11.sp
                )
                Spacer(Modifier.height(8.dp))
                OutlinedTextField(
                    value = password,
                    onValueChange = { password = it; error = "" },
                    modifier = Modifier.fillMaxWidth(),
                    placeholder = { Text("Enter password", color = Muted) },
                    singleLine = true,
                    visualTransformation = PasswordVisualTransformation(),
                    keyboardOptions = KeyboardOptions(keyboardType = KeyboardType.Password),
                    shape = RoundedCornerShape(13.dp),
                    colors = OutlinedTextFieldDefaults.colors(
                        focusedBorderColor = Violet,
                        unfocusedBorderColor = Color(0xFF343B50),
                        focusedTextColor = Color.White,
                        unfocusedTextColor = Color.White
                    )
                )
                Spacer(Modifier.height(12.dp))
                if (error.isNotBlank()) {
                    Text(error, color = Color(0xFFFF8888), fontSize = 12.sp)
                    Spacer(Modifier.height(8.dp))
                }
                Button(
                    onClick = {
                        scope.launch {
                            busy = true
                            error = ""
                            try {
                                if (recoverMode) {
                                    DeltaApi.recoverPassword(recoveryInput, password)
                                    recoveryInput = ""
                                    password = ""
                                    recoverMode = false
                                    error = "Password recovered. Sign in with your new password."
                                } else if (mode) {
                                    val setup = DeltaApi.setup(password)
                                    recoveryCode = setup.getString("recovery_code")
                                    pendingSetupPassword = password
                                    password = ""
                                } else {
                                    DeltaApi.login(password)
                                    onAuthenticated()
                                }
                            } catch (e: Exception) {
                                error = e.message ?: "Authentication failed"
                            } finally {
                                busy = false
                            }
                        }
                    },
                    enabled = !busy && password.length >= 12 &&
                        (!recoverMode || recoveryInput.length >= 32),
                    modifier = Modifier.fillMaxWidth().height(52.dp),
                    shape = RoundedCornerShape(13.dp),
                    colors = ButtonDefaults.buttonColors(containerColor = Violet)
                ) {
                    if (busy) {
                        CircularProgressIndicator(
                            Modifier.size(20.dp),
                            color = Color.White,
                            strokeWidth = 2.dp
                        )
                    } else {
                        Text(
                            if (recoverMode) "RECOVER PASSWORD"
                            else if (mode) "CREATE & ENTER DELTA" else "UNLOCK DELTA",
                            fontWeight = FontWeight.Bold,
                            letterSpacing = 1.sp
                        )
                    }
                }
            }
            Spacer(Modifier.height(20.dp))
            Text("SECURE LOCAL SESSION  •  AH INTELLIGENCE", color = Muted, fontSize = 9.sp)
        }
        if (recoveryCode.isNotBlank()) {
            AlertDialog(
                onDismissRequest = {},
                title = { Text("SAVE YOUR DELTA RECOVERY CODE") },
                text = {
                    Column(verticalArrangement = Arrangement.spacedBy(10.dp)) {
                        Text(
                            "This code is shown only once. Store it separately from your phone and owner password. " +
                                "Anyone with this code can reset the owner password.",
                            color = Color(0xFFFFC477), fontSize = 12.sp
                        )
                        SelectionContainer {
                            Text(recoveryCode, color = Cyan, fontSize = 13.sp)
                        }
                        TextButton(onClick = {
                            val clipboard = context.getSystemService(
                                android.content.Context.CLIPBOARD_SERVICE
                            ) as ClipboardManager
                            clipboard.setPrimaryClip(
                                ClipData.newPlainText("Delta recovery code", recoveryCode)
                            )
                        }) { Text("COPY RECOVERY CODE") }
                    }
                },
                confirmButton = {
                    TextButton(onClick = {
                        val passwordToUse = pendingSetupPassword
                        recoveryCode = ""
                        pendingSetupPassword = ""
                        scope.launch {
                            try {
                                DeltaApi.login(passwordToUse)
                                onAuthenticated()
                            } catch (e: Exception) {
                                error = e.message ?: "Login failed after setup."
                            }
                        }
                    }) { Text("I STORED IT — CONTINUE") }
                }
            )
        }
    }
}

@Composable
internal fun ModeButton(text: String, selected: Boolean, onClick: () -> Unit) {
    Surface(
        onClick = onClick,
        shape = RoundedCornerShape(9.dp),
        color = if (selected) Violet.copy(alpha = .2f) else Color.Transparent,
        border = BorderStroke(
            1.dp,
            if (selected) Violet.copy(alpha = .7f) else Color(0xFF343B50)
        )
    ) {
        Text(
            text,
            Modifier.padding(horizontal = 13.dp, vertical = 9.dp),
            color = if (selected) Color.White else Muted,
            fontSize = 10.sp,
            fontWeight = FontWeight.Bold
        )
    }
}

@Composable
internal fun ChatScreen(onLogout: () -> Unit, initialConversationId: String? = null, openModelSettingsOnStart: Boolean = false) {
    val scope = rememberCoroutineScope()
    val activityContext = LocalContext.current
    val context = activityContext.applicationContext
    val preferences = remember(context) { context.getSharedPreferences("delta-user-settings", android.content.Context.MODE_PRIVATE) }
    var input by remember { mutableStateOf("") }
    var personalityMode by remember { mutableStateOf(preferences.getString("personality_mode", "default") ?: "default") }
    var voiceLanguage by remember { mutableStateOf(preferences.getString("voice_language", "bn-BD") ?: "bn-BD") }
    var voiceStatus by remember { mutableStateOf("Voice ready") }
    var autoSpeak by remember { mutableStateOf(preferences.getBoolean("auto_speak", true)) }
    val responseLanguage = when (voiceLanguage) {
        "bn-BD" -> "bn"
        "banglish" -> "banglish"
        else -> "en"
    }
    val recognitionLanguage = if (voiceLanguage == "banglish") "en-US" else voiceLanguage

    val voiceController = remember(activityContext) {
        DeltaVoiceController(activityContext,
            onResult = { input = it },
            onStatus = { voiceStatus = it })
    }
    DisposableEffect(voiceController) {
        onDispose { voiceController.destroy() }
    }
    val micPermission = rememberLauncherForActivityResult(
        ActivityResultContracts.RequestPermission()
    ) { granted ->
        if (granted) voiceController.listen(recognitionLanguage)
        else voiceStatus = "Microphone permission denied"
    }
    var busy by remember { mutableStateOf(false) }
    var error by remember { mutableStateOf("") }
    var journalReady by remember { mutableStateOf(false) }
    var showBackup by remember { mutableStateOf(false) }
    var showFreshJournalConfirmation by remember { mutableStateOf(false) }
    var storageStatus by remember {
        mutableStateOf(UsbSafManager.Status(
            UsbSafManager.State.NOT_SELECTED,
            message = "No external storage selected."
        ))
    }
    var primaryStorageStatus by remember {
        mutableStateOf(DeltaPrimaryStorage.Status(
            DeltaPrimaryStorage.State.NOT_SELECTED,
            message = "Select the SD card for primary Delta data."
        ))
    }
    var conversationId by remember { mutableStateOf(UUID.randomUUID().toString()) }
    var modelStatus by remember { mutableStateOf("unavailable") }
    var modelName by remember { mutableStateOf(DeltaModelManager.MODEL_ID) }
    var selectedModelId by remember { mutableStateOf(DeltaModelManager.MODEL_ID) }
    var modelSelectionExpanded by remember { mutableStateOf(false) }
    var modelDownloadProgress by remember { mutableFloatStateOf(0f) }
    var modelDownloadMessage by remember { mutableStateOf("The local model is not loaded.") }
    var showModelSettings by remember { mutableStateOf(openModelSettingsOnStart) }
    var modelConfigBusy by remember { mutableStateOf(false) }
    val messages = remember { mutableStateListOf<ChatMessage>() }

    val storagePicker = rememberLauncherForActivityResult(
        contract = ActivityResultContracts.OpenDocumentTree()
    ) { uri ->
        if (uri != null) {
            storageStatus = UsbSafManager.persistSelectedTree(context, uri)
        }
    }

    LaunchedEffect(Unit) {
        storageStatus = UsbSafManager.inspect(context)
        primaryStorageStatus = DeltaPrimaryStorage.inspect(context)
    }
    LaunchedEffect(initialConversationId) {
        try {
            val requestedId = initialConversationId
            val snapshot = if (!requestedId.isNullOrBlank()) {
                ChatJournal.loadAll(context).firstOrNull { it.conversationId == requestedId }
            } else {
                ChatJournal.load(context)
            }
            if (!requestedId.isNullOrBlank()) conversationId = requestedId
            else if (snapshot != null) conversationId = snapshot.conversationId
            if (snapshot != null) messages.addAll(snapshot.messages)
            else if (requestedId.isNullOrBlank()) {
                messages.add(ChatMessage("assistant", "Welcome back. Your Delta workspace is ready."))
            }

            val primaryReady = DeltaPrimaryStorage.inspect(context).state == DeltaPrimaryStorage.State.AVAILABLE
            if (primaryReady) {
                try {
                    val remoteMessages = DeltaApi.conversation(conversationId)
                    if (remoteMessages.isNotEmpty()) {
                        messages.clear()
                        messages.addAll(remoteMessages)
                        ChatJournal.save(context, conversationId, messages.toList())
                    } else if (snapshot != null) {
                        DeltaApi.restoreConversation(conversationId, snapshot.messages)
                    } else if (requestedId.isNullOrBlank()) {
                        ChatJournal.save(context, conversationId, messages.toList())
                    } else {
                        error = "This conversation is no longer available in the local journal or backend."
                    }
                } catch (syncError: Exception) {
                    if (snapshot == null) error = "Conversation could not be synchronized: ${syncError.message}"
                    else error = "Server history unavailable; using local encrypted journal."
                }
            } else {
                error = "Select the SD card as primary storage before sending or saving chats."
            }
            journalReady = primaryReady
        } catch (e: Exception) {
            error = "Recovery journal unavailable: ${e.message ?: "Unknown error"}"
            journalReady = false
        }
    }
    LaunchedEffect(Unit) {
        while (isActive) {
            try {
                val status = DeltaApi.modelStatus()
                modelStatus = status.optString("status", "unavailable")
                status.optString("model").takeIf { it.isNotBlank() && it != "null" }?.let { modelName = it }
            } catch (_: Exception) { modelStatus = "unavailable" }
            delay(30_000)
        }
    }

    if (showModelSettings) {
        AlertDialog(
            onDismissRequest = { if (!modelConfigBusy) showModelSettings = false },
            title = { Text("DELTA LOCAL MODEL") },
            text = {
                Column(verticalArrangement = Arrangement.spacedBy(10.dp)) {
                    Text(
                        "Choose a local model. Smaller models answer faster but less well. Delta verifies each file before loading it on this phone.",
                        color = Muted,
                        fontSize = 12.sp
                    )
                    TextButton(onClick = { modelSelectionExpanded = true }, enabled = !modelConfigBusy) {
                        Text(DeltaModelManager.modelSpec(selectedModelId).displayName)
                    }
                    DropdownMenu(
                        expanded = modelSelectionExpanded,
                        onDismissRequest = { modelSelectionExpanded = false }
                    ) {
                        DeltaModelManager.MODELS.forEach { model ->
                            DropdownMenuItem(
                                text = { Text(model.displayName) },
                                onClick = {
                                    selectedModelId = model.id
                                    modelSelectionExpanded = false
                                    modelDownloadMessage = "Selected ${model.displayName}"
                                }
                            )
                        }
                    }
                    Text(modelDownloadMessage, color = if (modelStatus == "ready") Cyan else Muted, fontSize = 11.sp)
                    if (modelConfigBusy) {
                        if (modelDownloadProgress > 0f) {
                            LinearProgressIndicator(progress = modelDownloadProgress, modifier = Modifier.fillMaxWidth())
                        } else {
                            LinearProgressIndicator(modifier = Modifier.fillMaxWidth())
                        }
                    }
                    Text(
                        if (modelStatus == "ready") "LOCAL MODEL READY" else "STATUS: ${modelStatus.uppercase()}",
                        color = if (modelStatus == "ready") Cyan else Color(0xFFFFC477),
                        fontSize = 10.sp
                    )
                }
            },
            confirmButton = {
                TextButton(
                    enabled = !modelConfigBusy,
                    onClick = {
                        scope.launch {
                            modelConfigBusy = true
                            modelDownloadProgress = 0f
                            modelDownloadMessage = "Checking storage and downloading the verified model…"
                            try {
                                val file = DeltaModelManager.download(context, selectedModelId) { downloaded, total ->
                                    scope.launch {
                                        modelDownloadProgress = if (total > 0L) {
                                            (downloaded.toFloat() / total.toFloat()).coerceIn(0f, 1f)
                                        } else 0f
                                        modelDownloadMessage = if (total > 0L) {
                                            "Downloaded ${downloaded / (1024 * 1024)} / ${total / (1024 * 1024)} MB"
                                        } else {
                                            "Downloaded ${downloaded / (1024 * 1024)} MB"
                                        }
                                    }
                                }
                                modelDownloadMessage = "Checksum verified. Checking available memory…"
                                if (!DeltaModelManager.hasLoadMemory(context, selectedModelId)) {
                                    val requiredMb = DeltaModelManager.modelSpec(selectedModelId).minimumLoadMemoryBytes / (1024 * 1024)
                                    throw IllegalStateException("Delta needs at least ${requiredMb} MB of currently available memory to attempt loading this model.")
                                }
                                modelDownloadMessage = "Checksum verified. Loading the model…"
                                withContext(Dispatchers.IO) {
                                    Python.getInstance()
                                        .getModule("delta_android_bootstrap")
                                        .callAttr("activate_local_model", file.absolutePath, selectedModelId)
                                }
                                val status = DeltaApi.modelStatus()
                                modelStatus = status.optString("status", "unavailable")
                                modelName = status.optString("model", selectedModelId)
                                if (modelStatus == "ready") {
                                    modelDownloadMessage = "Verified model loaded. Local chat is ready."
                                    error = ""
                                    showModelSettings = false
                                } else {
                                    modelDownloadMessage = "Model file is verified, but this phone could not load it."
                                    error = "Local model status: $modelStatus"
                                }
                            } catch (e: Exception) {
                                modelDownloadMessage = e.message ?: "Local model download or load failed."
                                error = modelDownloadMessage
                            } finally {
                                modelConfigBusy = false
                                modelDownloadProgress = 0f
                            }
                        }
                    }
                ) { Text(if (modelConfigBusy) "PREPARING…" else "DOWNLOAD & LOAD") }
            },
            dismissButton = {
                TextButton(
                    enabled = !modelConfigBusy,
                    onClick = { showModelSettings = false }
                ) { Text("CLOSE") }
            }
        )
    }

    // The dialog is modal, so chat cannot be sent while a backup or restore runs.
    if (showBackup) {
        BackupDialog(
            onClose = { showBackup = false },
            onOwnerLocked = onLogout,
            onJournalRestored = { snapshot ->
                conversationId = snapshot.conversationId
                messages.clear()
                messages.addAll(snapshot.messages)
                journalReady = true
                error = ""
            }
        )
    }

    if (showFreshJournalConfirmation) {
        AlertDialog(
            onDismissRequest = { if (!busy) showFreshJournalConfirmation = false },
            title = { Text("CREATE A FRESH CHAT JOURNAL?") },
            text = {
                Text(
                    "Delta will create and verify a new encrypted journal using this installation's Android Keystore key. Existing SD-card journal files will not be deleted, renamed, or overwritten. Old chats will not appear in the new conversation.",
                    color = Muted,
                    fontSize = 12.sp
                )
            },
            confirmButton = {
                TextButton(
                    enabled = !busy,
                    onClick = {
                        showFreshJournalConfirmation = false
                        busy = true
                        scope.launch {
                            try {
                                val fresh = ChatJournal.createFresh(context)
                                conversationId = fresh.conversationId
                                messages.clear()
                                messages.addAll(fresh.messages)
                                primaryStorageStatus = DeltaPrimaryStorage.inspect(context)
                                journalReady = true
                                error = ""
                            } catch (e: Exception) {
                                journalReady = false
                                error = "Fresh journal recovery failed: ${e.message ?: "unknown error"}"
                            } finally {
                                busy = false
                            }
                        }
                    }
                ) { Text("CREATE NEW JOURNAL") }
            },
            dismissButton = {
                TextButton(
                    enabled = !busy,
                    onClick = { showFreshJournalConfirmation = false }
                ) { Text("CANCEL") }
            }
        )
    }

    var menuExpanded by remember { mutableStateOf(false) }
    val primaryStoragePicker = rememberLauncherForActivityResult(
        contract = ActivityResultContracts.OpenDocumentTree()
    ) { uri ->
        if (uri != null) {
            primaryStorageStatus = DeltaPrimaryStorage.persistSelectedTree(context, uri)
            scope.launch {
                if (primaryStorageStatus.state == DeltaPrimaryStorage.State.AVAILABLE) {
                    try {
                        val snapshot = ChatJournal.load(context)
                        messages.clear()
                        if (snapshot != null) {
                            conversationId = snapshot.conversationId
                            messages.addAll(snapshot.messages)
                        } else {
                            messages.add(ChatMessage("assistant", "Welcome to Delta. Start a conversation below."))
                        }
                        journalReady = true
                        error = ""
                    } catch (e: Exception) {
                        journalReady = false
                        error = "Chat journal could not be opened: ${e.message ?: "unknown error"}"
                    }
                } else {
                    journalReady = false
                    error = primaryStorageStatus.message
                }
            }
        }
    }

    Column(Modifier.fillMaxSize().background(Color(0xFF000000)).imePadding()) {
        Row(
            Modifier.fillMaxWidth().padding(start = 14.dp, end = 12.dp, top = 8.dp, bottom = 8.dp),
            verticalAlignment = Alignment.CenterVertically
        ) {
            IconButton(onClick = { menuExpanded = true }) {
                Text("☰", color = Color.White, fontSize = 22.sp)
            }
            Column(Modifier.weight(1f)) {
                Text("DELTA", color = Color.White, fontSize = 16.sp,
                    fontWeight = FontWeight.ExtraBold, letterSpacing = 2.sp)
                Text("AH INTELLIGENCE", color = Muted, fontSize = 8.sp, letterSpacing = 2.sp)
            }
            Surface(
                color = if (modelStatus == "ready") Color(0xFF123629) else Color(0xFF30251F),
                shape = RoundedCornerShape(30.dp)
            ) {
                Text(
                    "● " + modelStatus.uppercase(),
                    Modifier.padding(horizontal = 10.dp, vertical = 7.dp),
                    color = if (modelStatus == "ready") Color(0xFF8BE2B5) else Color(0xFFFFC08A),
                    fontSize = 9.sp,
                    fontWeight = FontWeight.SemiBold
                )
            }
            IconButton(onClick = onLogout) {
                Text("Ⅱ", color = Color(0xFFFF9292), fontSize = 18.sp)
            }
        }

        DropdownMenu(expanded = menuExpanded, onDismissRequest = { menuExpanded = false }) {
            DropdownMenuItem(text = { Text("New chat") }, onClick = {
                menuExpanded = false
                conversationId = UUID.randomUUID().toString()
                messages.clear()
                messages.add(ChatMessage("assistant", "New conversation started."))
                error = ""
                if (journalReady) scope.launch {
                    runCatching { ChatJournal.save(context, conversationId, messages.toList()) }
                        .onFailure { error = "Could not save new chat: ${it.message}" }
                }
            })
            DropdownMenuItem(text = { Text("Model connection settings") }, onClick = {
                menuExpanded = false; showModelSettings = true
            })
            DropdownMenuItem(text = { Text("Select primary SD card") }, onClick = {
                menuExpanded = false
                primaryStoragePicker.launch(DeltaPrimaryStorage.selectedTreeUri(context))
            })
            DropdownMenuItem(text = { Text("Select USB backup") }, onClick = {
                menuExpanded = false
                storagePicker.launch(UsbSafManager.selectedTreeUri(context))
            })
            DropdownMenuItem(text = { Text("Backup & restore") }, onClick = {
                menuExpanded = false; showBackup = true
            })
            DropdownMenuItem(text = { Text("Local model") }, onClick = {
                menuExpanded = false
                showModelSettings = true
            })
            DropdownMenuItem(text = { Text("Voice settings") }, onClick = {
                menuExpanded = false
                voiceStatus = "Choose language or use the microphone controls below."
            })
            DropdownMenuItem(text = { Text("Lock Delta") }, onClick = {
                menuExpanded = false; onLogout()
            })
        }

        Row(
            Modifier.fillMaxWidth().padding(horizontal = 18.dp, vertical = 8.dp),
            verticalAlignment = Alignment.CenterVertically
        ) {
            Column(Modifier.weight(1f)) {
                Text("New Chat", color = Color.White, fontSize = 22.sp, fontWeight = FontWeight.Bold)
                Text(
                    if (journalReady) "Private conversation" else "Select your SD card to enable chat history",
                    color = if (journalReady) Muted else Color(0xFFFFC477),
                    fontSize = 11.sp
                )
            }
            TextButton(onClick = { showModelSettings = true }) {
                Text("MODEL", color = Cyan, fontSize = 10.sp)
            }
        }

        if (!journalReady) {
            Surface(
                Modifier.fillMaxWidth().padding(horizontal = 16.dp, vertical = 6.dp),
                color = Color(0xFF171717),
                shape = RoundedCornerShape(14.dp),
                border = BorderStroke(1.dp, Color(0xFF454545))
            ) {
                Column(Modifier.padding(14.dp)) {
                    Text("PRIMARY STORAGE", color = Cyan, fontSize = 10.sp, letterSpacing = 1.sp)
                    Spacer(Modifier.height(6.dp))
                    Text(primaryStorageStatus.message, color = Color(0xFFE0E0E0), fontSize = 12.sp)
                    TextButton(onClick = {
                        primaryStoragePicker.launch(DeltaPrimaryStorage.selectedTreeUri(context))
                    }) { Text("SELECT SD CARD", color = Color.White) }
                    if (primaryStorageStatus.state == DeltaPrimaryStorage.State.AVAILABLE) {
                        Text(
                            "If the encrypted journal cannot be opened, create a new one. Existing files will be preserved.",
                            color = Muted,
                            fontSize = 11.sp
                        )
                        TextButton(
                            enabled = !busy,
                            onClick = { showFreshJournalConfirmation = true }
                        ) { Text("CREATE FRESH JOURNAL", color = Cyan) }
                    }
                }
            }
        }

        LazyColumn(
            Modifier.weight(1f).fillMaxWidth().padding(horizontal = 16.dp),
            verticalArrangement = Arrangement.spacedBy(12.dp),
            contentPadding = PaddingValues(top = 14.dp, bottom = 16.dp)
        ) {
            items(messages) { item ->
                MessageBubble(item, onRetry = {
                    val pendingIndex = messages.indexOfFirst { it === item }
                    if (pendingIndex >= 0 && item.role == "user" &&
                        item.status == "failed" && !busy) {
                        busy = true
                        scope.launch {
                            try {
                                val answer = DeltaApi.chat(item.text, conversationId,
                                    personalityMode, responseLanguage)
                                messages[pendingIndex] = messages[pendingIndex].copy(status = "complete")
                                messages.add(ChatMessage("assistant", answer))
                                if (autoSpeak) voiceController.speak(answer, voiceLanguage)
                                ChatJournal.save(context, conversationId, messages.toList())
                                error = ""
                            } catch (e: Exception) {
                                messages[pendingIndex] = messages[pendingIndex].copy(status = "failed")
                                error = "Retry failed: ${e.message ?: "request error"}"
                            } finally { busy = false }
                        }
                    }
                })
            }
            if (busy) item {
                Row(verticalAlignment = Alignment.CenterVertically) {
                    CircularProgressIndicator(Modifier.size(16.dp), color = Cyan, strokeWidth = 2.dp)
                    Spacer(Modifier.width(10.dp))
                    Text("Delta is thinking…", color = Muted, fontSize = 12.sp)
                }
            }
        }

        if (error.isNotBlank()) {
            Text(error, Modifier.fillMaxWidth().padding(horizontal = 18.dp, vertical = 4.dp),
                color = Color(0xFFFF9292), fontSize = 11.sp)
        }

        Column(
            Modifier.fillMaxWidth().background(Color(0xFF101010))
                .padding(start = 12.dp, end = 12.dp, top = 8.dp, bottom = 6.dp)
        ) {
            Row(
                Modifier.fillMaxWidth().clip(RoundedCornerShape(22.dp))
                    .background(Color(0xFF202020))
                    .border(1.dp, Color(0xFF383838), RoundedCornerShape(22.dp))
                    .padding(horizontal = 8.dp, vertical = 5.dp),
                verticalAlignment = Alignment.Bottom
            ) {
                IconButton(onClick = { menuExpanded = true }, modifier = Modifier.size(42.dp)) {
                    Text("＋", color = Color(0xFFE0E0E0), fontSize = 25.sp)
                }
                OutlinedTextField(
                    value = input,
                    onValueChange = { input = it },
                    modifier = Modifier.weight(1f),
                    placeholder = { Text("Message Delta", color = Muted) },
                    maxLines = 5,
                    shape = RoundedCornerShape(18.dp),
                    colors = OutlinedTextFieldDefaults.colors(
                        focusedBorderColor = Color.Transparent,
                        unfocusedBorderColor = Color.Transparent,
                        focusedTextColor = Color.White,
                        unfocusedTextColor = Color.White,
                        cursorColor = Color.White
                    )
                )
                IconButton(
                    onClick = {
                        if (activityContext.checkSelfPermission(Manifest.permission.RECORD_AUDIO)
                            == PackageManager.PERMISSION_GRANTED) {
                            voiceController.listen(recognitionLanguage)
                        } else micPermission.launch(Manifest.permission.RECORD_AUDIO)
                    },
                    modifier = Modifier.size(42.dp)
                ) { Text("🎙", fontSize = 18.sp) }
                IconButton(
                    onClick = {
                        val prompt = input.trim()
                        if (prompt.isNotEmpty() && !busy && journalReady && modelStatus == "ready") {
                            input = ""
                            val userIndex = messages.size
                            messages.add(ChatMessage("user", prompt, "pending"))
                            busy = true
                            error = ""
                            scope.launch {
                                try {
                                    ChatJournal.save(context, conversationId, messages.toList())
                                    val answer = DeltaApi.chat(prompt, conversationId,
                                        personalityMode, responseLanguage)
                                    messages[userIndex] = messages[userIndex].copy(status = "complete")
                                    messages.add(ChatMessage("assistant", answer))
                                    error = DeltaApi.lastStats
                                    if (autoSpeak) voiceController.speak(answer, voiceLanguage)
                                    ChatJournal.save(context, conversationId, messages.toList())
                                } catch (e: Exception) {
                                    messages[userIndex] = messages[userIndex].copy(status = "failed")
                                    error = e.message ?: "Message failed"
                                    runCatching { ChatJournal.save(context, conversationId, messages.toList()) }
                                } finally { busy = false }
                            }
                        }
                    },
                    enabled = input.isNotBlank() && !busy && journalReady && modelStatus == "ready",
                    modifier = Modifier.size(44.dp).background(
                        if (input.isNotBlank() && journalReady && modelStatus == "ready")
                            Violet else Color(0xFF3A3A3A), CircleShape
                    )
                ) { Text("↑", color = Color.White, fontSize = 24.sp) }
            }
            Row(
                Modifier.fillMaxWidth().padding(top = 4.dp),
                horizontalArrangement = Arrangement.SpaceBetween,
                verticalAlignment = Alignment.CenterVertically
            ) {
                Row(verticalAlignment = Alignment.CenterVertically) {
                    TextButton(onClick = { voiceLanguage = "bn-BD"; preferences.edit().putString("voice_language", voiceLanguage).apply() }) {
                        Text("বাংলা", color = if (voiceLanguage == "bn-BD") Cyan else Muted, fontSize = 10.sp)
                    }
                    TextButton(onClick = { voiceLanguage = "en-US"; preferences.edit().putString("voice_language", voiceLanguage).apply() }) {
                        Text("EN", color = if (voiceLanguage == "en-US") Cyan else Muted, fontSize = 10.sp)
                    }
                    TextButton(onClick = { voiceLanguage = "banglish"; preferences.edit().putString("voice_language", voiceLanguage).apply() }) {
                        Text("BN-EN", color = if (voiceLanguage == "banglish") Cyan else Muted, fontSize = 10.sp)
                    }
                }
                Row(verticalAlignment = Alignment.CenterVertically) {
                    TextButton(onClick = {
                        personalityMode = when (personalityMode) {
                            "default" -> "friendly"
                            "friendly" -> "professional"
                            "professional" -> "concise"
                            else -> "default"
                        }
                        preferences.edit().putString("personality_mode", personalityMode).apply()
                    }) { Text(personalityMode.uppercase(), color = Violet, fontSize = 9.sp) }
                    TextButton(onClick = {
                        autoSpeak = !autoSpeak
                        preferences.edit().putBoolean("auto_speak", autoSpeak).apply()
                        if (!autoSpeak) voiceController.stopSpeaking()
                    }) { Text(if (autoSpeak) "VOICE ON" else "VOICE OFF", color = Muted, fontSize = 9.sp) }
                }
            }
        }
    }
}

@Composable
private fun MessageBubble(
    message: ChatMessage,
    onRetry: (() -> Unit)? = null
) {
    val user = message.role == "user"
    Row(
        Modifier.fillMaxWidth(),
        horizontalArrangement = if (user) Arrangement.End else Arrangement.Start
    ) {
        Column(
            Modifier
                .widthIn(max = 320.dp)
                .clip(RoundedCornerShape(17.dp))
                .background(if (user) Color(0xFF332C59) else Panel.copy(alpha = .96f))
                .border(
                    1.dp,
                    if (user) Violet.copy(alpha = .25f) else Color(0xFF30384A),
                    RoundedCornerShape(17.dp)
                )
                .padding(14.dp)
        ) {
            Text(
                if (user) "YOU" else "DELTA",
                color = if (user) Cyan else Violet,
                fontSize = 9.sp,
                letterSpacing = 2.sp,
                fontWeight = FontWeight.Bold
            )
            Spacer(Modifier.height(6.dp))
            Text(message.text, color = Color(0xFFE9ECF6), lineHeight = 22.sp)

            if (user && message.status == "failed" && onRetry != null) {
                Spacer(Modifier.height(8.dp))
                TextButton(onClick = onRetry) {
                    Text(
                        "RETRY MESSAGE",
                        color = Color(0xFFFFC477),
                        fontSize = 10.sp
                    )
                }
            }
        }
    }
}
