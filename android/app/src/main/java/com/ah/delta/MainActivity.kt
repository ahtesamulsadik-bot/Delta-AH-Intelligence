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
            connection.readTimeout = 180000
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
        return result.getJSONObject("message").getString("content")
    }
}

private val Night = Color(0xFF090B14)
internal val Panel = Color(0xFF151A29)
internal val Violet = Color(0xFF9B85FF)
internal val Cyan = Color(0xFF62D9E8)
internal val Muted = Color(0xFF929BB1)

@Composable
private fun DeltaApp() {
    var authenticated by remember { mutableStateOf(false) }
    var checking by remember { mutableStateOf(true) }
    var error by remember { mutableStateOf("") }
    val appContext = LocalContext.current.applicationContext
    var storageStatus by remember { mutableStateOf(DeltaPrimaryStorage.inspect(appContext)) }

    val storagePicker = rememberLauncherForActivityResult(
        contract = ActivityResultContracts.OpenDocumentTree()
    ) { uri ->
        if (uri != null) {
            storageStatus = DeltaPrimaryStorage.persistSelectedTree(appContext, uri)
            error = if (storageStatus.state == DeltaPrimaryStorage.State.AVAILABLE) {
                "SD card verified. Starting Delta on SD storage…"
            } else {
                storageStatus.message
            }
        }
    }

    LaunchedEffect(storageStatus.state) {
        if (storageStatus.state != DeltaPrimaryStorage.State.AVAILABLE) {
            checking = false
            return@LaunchedEffect
        }
        checking = true
        try {
            val dataRoot = requireNotNull(DeltaPrimaryStorage.appDataDirectory(appContext)) {
                "No app-scoped data directory is available on the selected SD card."
            }
            val localToken = DeltaApi.getOrCreateLocalClientToken()
            withContext(Dispatchers.IO) {
                Python.getInstance()
                    .getModule("delta_android_bootstrap")
                    .callAttr("start_server", dataRoot.absolutePath, localToken)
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
                    storageStatus.state != DeltaPrimaryStorage.State.AVAILABLE -> "storage"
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
                    "storage" -> StorageSetupScreen(
                        status = storageStatus,
                        error = error,
                        onSelect = { storagePicker.launch(DeltaPrimaryStorage.selectedTreeUri(appContext)) }
                    )
                    "chat" -> ChatScreen(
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
            "Delta stores its encrypted memory, profile and chat data on the SD card. Connect the card, then select its root folder. Phone internal storage is not accepted as the primary data location.",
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
    val transition = rememberInfiniteTransition(label = "ambient")
    val drift by transition.animateFloat(
        initialValue = -30f,
        targetValue = 30f,
        animationSpec = infiniteRepeatable(
            tween(7000, easing = FastOutSlowInEasing),
            RepeatMode.Reverse
        ),
        label = "drift"
    )
    val pulse by transition.animateFloat(
        initialValue = 0.12f,
        targetValue = 0.27f,
        animationSpec = infiniteRepeatable(
            tween(4000),
            RepeatMode.Reverse
        ),
        label = "pulse"
    )

    Box(
        Modifier.fillMaxSize().background(
            Brush.verticalGradient(listOf(Night, Color(0xFF111528), Night))
        )
    ) {
        Box(
            Modifier
                .offset(x = drift.dp, y = (-100).dp)
                .size(270.dp)
                .align(Alignment.TopEnd)
                .background(
                    Brush.radialGradient(
                        listOf(Violet.copy(alpha = pulse), Color.Transparent)
                    ),
                    CircleShape
                )
        )
        Box(
            Modifier
                .offset(x = (-drift).dp, y = 100.dp)
                .size(250.dp)
                .align(Alignment.BottomStart)
                .background(
                    Brush.radialGradient(
                        listOf(Cyan.copy(alpha = pulse * .65f), Color.Transparent)
                    ),
                    CircleShape
                )
        )
    }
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
private fun ModeButton(text: String, selected: Boolean, onClick: () -> Unit) {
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
private fun ChatScreen(onLogout: () -> Unit) {
    val scope = rememberCoroutineScope()
    val activityContext = LocalContext.current
    val context = activityContext.applicationContext
    var input by remember { mutableStateOf("") }
    var personalityMode by remember { mutableStateOf("default") }
    var voiceLanguage by remember { mutableStateOf("bn-BD") }
    var voiceStatus by remember { mutableStateOf("Voice ready") }
    var autoSpeak by remember { mutableStateOf(true) }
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
    var modelName by remember { mutableStateOf("qwen3-30b-a3b-q4_k_m") }
    var modelEndpoint by remember { mutableStateOf("") }
    var modelToken by remember { mutableStateOf("") }
    var showModelSettings by remember { mutableStateOf(false) }
    var modelConfigBusy by remember { mutableStateOf(false) }
    val messages = remember { mutableStateListOf<ChatMessage>() }

    val storagePicker = rememberLauncherForActivityResult(
        contract = ActivityResultContracts.OpenDocumentTree()
    ) { uri ->
        if (uri != null) {
            storageStatus = UsbSafManager.persistSelectedTree(context, uri)
        }
    }

    val primaryStoragePicker = rememberLauncherForActivityResult(
        contract = ActivityResultContracts.OpenDocumentTree()
    ) { uri ->
        if (uri != null) {
            journalReady = false
            primaryStorageStatus = DeltaPrimaryStorage.persistSelectedTree(context, uri)
            if (primaryStorageStatus.state == DeltaPrimaryStorage.State.AVAILABLE) {
                scope.launch {
                    try {
                        val snapshot = ChatJournal.load(context)
                        messages.clear()
                        if (snapshot != null) {
                            conversationId = snapshot.conversationId
                            messages.addAll(snapshot.messages)
                        } else {
                            conversationId = UUID.randomUUID().toString()
                            messages.add(ChatMessage("assistant", "Your SD-backed Delta workspace is ready."))
                        }
                        journalReady = true
                        error = "SD card verified as primary chat storage."
                    } catch (e: Exception) {
                        journalReady = false
                        error = e.message ?: "SD-card journal migration failed."
                    }
                }
            } else {
                error = primaryStorageStatus.message
            }
        }
    }

    LaunchedEffect(Unit) {
        storageStatus = UsbSafManager.inspect(context)
        primaryStorageStatus = DeltaPrimaryStorage.inspect(context)
    }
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
            }

            val primaryReady =
                DeltaPrimaryStorage.inspect(context).state == DeltaPrimaryStorage.State.AVAILABLE
            if (primaryReady) {
                try {
                    val remoteMessages = DeltaApi.conversation(conversationId)
                    if (remoteMessages.isNotEmpty()) {
                        messages.clear()
                        messages.addAll(remoteMessages)
                        ChatJournal.save(context, conversationId, messages.toList())
                    } else if (snapshot == null) {
                        ChatJournal.save(context, conversationId, messages.toList())
                    }
                } catch (syncError: Exception) {
                    error = "Server history unavailable; using local journal."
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
            title = { Text("MODEL CONNECTION") },
            text = {
                Column(verticalArrangement = Arrangement.spacedBy(8.dp)) {
                    Text("Use an owner-controlled HTTPS gateway endpoint. The token is kept in memory only and must be entered again after the app process restarts.", color = Muted, fontSize = 11.sp)
                    OutlinedTextField(value = modelEndpoint, onValueChange = { modelEndpoint = it }, label = { Text("HTTPS gateway URL") }, singleLine = true)
                    OutlinedTextField(value = modelName, onValueChange = { modelName = it }, label = { Text("Model ID") }, singleLine = true)
                    OutlinedTextField(value = modelToken, onValueChange = { modelToken = it }, label = { Text("Gateway bearer token") }, singleLine = true, visualTransformation = PasswordVisualTransformation())
                }
            },
            confirmButton = {
                TextButton(enabled = !modelConfigBusy && modelEndpoint.isNotBlank() && modelName.isNotBlank() && modelToken.length >= 32,
                    onClick = {
                        scope.launch {
                            modelConfigBusy = true
                            try {
                                DeltaApi.configureModel(modelEndpoint, modelName, modelToken)
                                modelToken = ""
                                val status = DeltaApi.modelStatus()
                                modelStatus = status.optString("status", "unavailable")
                                status.optString("model").takeIf { it.isNotBlank() }?.let { modelName = it }
                                error = if (modelStatus == "ready") "" else "Gateway configured; model status: $modelStatus"
                                showModelSettings = false
                            } catch (e: Exception) {
                                error = e.message ?: "Model gateway configuration failed."
                            } finally { modelConfigBusy = false }
                        }
                    }) { Text(if (modelConfigBusy) "CONNECTING…" else "CONNECT MODEL") }
            },
            dismissButton = { TextButton(enabled = !modelConfigBusy, onClick = { showModelSettings = false }) { Text("CANCEL") } }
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

    Column(Modifier.fillMaxSize().imePadding().padding(16.dp)) {
        Row(
            Modifier.fillMaxWidth(),
            verticalAlignment = Alignment.CenterVertically,
            horizontalArrangement = Arrangement.SpaceBetween
        ) {
            BrandHeader()
            TextButton(onClick = onLogout) {
                Text("LOCK", color = Color(0xFFFF9292), fontSize = 11.sp)
            }
        }

        Spacer(Modifier.height(20.dp))
        Row(verticalAlignment = Alignment.CenterVertically) {
            Column(Modifier.weight(1f)) {
                Text("YOUR WORKSPACE", color = Cyan, fontSize = 9.sp, letterSpacing = 2.sp)
                Text("Delta Assistant", fontSize = 23.sp, fontWeight = FontWeight.Bold)
            }
            Column(horizontalAlignment = Alignment.End) {
                Surface(
                    color = if (modelStatus == "ready") Color(0xFF18382F) else Color(0xFF49302A),
                    shape = RoundedCornerShape(30.dp)
                ) {
                    Text("● MODEL " + modelStatus.uppercase(), Modifier.padding(horizontal = 11.dp, vertical = 7.dp),
                        color = if (modelStatus == "ready") Color(0xFF8BE2B5) else Color(0xFFFFC08A), fontSize = 9.sp)
                }
                TextButton(onClick = { showModelSettings = true }) {
                    Text("MODEL SETTINGS", color = Cyan, fontSize = 9.sp)
                }
            }
        }

        Spacer(Modifier.height(10.dp))

        Row(
            modifier = Modifier.fillMaxWidth(),
            verticalAlignment = Alignment.CenterVertically,
            horizontalArrangement = Arrangement.SpaceBetween
        ) {
            Text("PERSONALITY", color = Cyan, fontSize = 10.sp)
            TextButton(onClick = {
                personalityMode = when (personalityMode) {
                    "default" -> "friendly"
                    "friendly" -> "professional"
                    "professional" -> "concise"
                    else -> "default"
                }
            }) {
                Text(personalityMode.uppercase(), color = Violet, fontSize = 11.sp)
                Text("  ↻", color = Cyan)
            }
        }

        Surface(
            modifier = Modifier.fillMaxWidth(),
            color = Panel,
            shape = RoundedCornerShape(14.dp),
            border = BorderStroke(1.dp, Cyan.copy(alpha = .25f))
        ) {
            Column(Modifier.padding(12.dp)) {
                Text("PRIMARY SD CARD STORAGE", color = Cyan, fontSize = 9.sp, letterSpacing = 1.5.sp)
                Spacer(Modifier.height(5.dp))
                Text(
                    primaryStorageStatus.displayName?.let { "${primaryStorageStatus.message} ($it)" }
                        ?: primaryStorageStatus.message,
                    color = if (primaryStorageStatus.state == DeltaPrimaryStorage.State.AVAILABLE)
                        Color(0xFF8BE2B5) else Color(0xFFFFA0A0),
                    fontSize = 11.sp
                )
                Text(
                    "Select the SD card here. Delta writes encrypted chat data to this location; the USB drive is reserved for the single encrypted backup.",
                    color = Muted, fontSize = 9.sp
                )
                Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                    TextButton(onClick = {
                        primaryStoragePicker.launch(DeltaPrimaryStorage.selectedTreeUri(context))
                    }) { Text("SELECT SD CARD", color = Cyan, fontSize = 10.sp) }
                    TextButton(onClick = {
                        primaryStorageStatus = DeltaPrimaryStorage.inspect(context)
                    }) { Text("REFRESH", color = Color.White, fontSize = 10.sp) }
                    if (primaryStorageStatus.state != DeltaPrimaryStorage.State.NOT_SELECTED) {
                        TextButton(onClick = {
                            DeltaPrimaryStorage.clearSelection(context)
                            journalReady = false
                            primaryStorageStatus = DeltaPrimaryStorage.inspect(context)
                        }) { Text("CLEAR", color = Color(0xFFFF9292), fontSize = 10.sp) }
                    }
                }
            }
        }

        Surface(
            modifier = Modifier.fillMaxWidth(),
            color = Panel,
            shape = RoundedCornerShape(14.dp),
            border = BorderStroke(1.dp, Violet.copy(alpha = .25f))
        ) {
            Column(Modifier.padding(12.dp)) {
                Text(
                    "EXTERNAL STORAGE",
                    color = Cyan,
                    fontSize = 9.sp,
                    letterSpacing = 1.5.sp
                )
                Spacer(Modifier.height(5.dp))
                Text(
                    storageStatus.displayName?.let {
                        "${storageStatus.message} ($it)"
                    } ?: storageStatus.message,
                    color = when (storageStatus.state) {
                        UsbSafManager.State.AVAILABLE -> Color(0xFF8BE2B5)
                        UsbSafManager.State.NOT_SELECTED -> Muted
                        else -> Color(0xFFFFA0A0)
                    },
                    fontSize = 11.sp
                )
                Spacer(Modifier.height(5.dp))
                Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                    TextButton(onClick = {
                        storagePicker.launch(UsbSafManager.selectedTreeUri(context))
                    }) {
                        Text("SELECT STORAGE", color = Cyan, fontSize = 10.sp)
                    }
                    TextButton(onClick = {
                        storageStatus = UsbSafManager.inspect(context)
                    }) {
                        Text("REFRESH", color = Color.White, fontSize = 10.sp)
                    }
                    if (storageStatus.state != UsbSafManager.State.NOT_SELECTED) {
                        TextButton(onClick = {
                            UsbSafManager.clearSelection(context)
                            storageStatus = UsbSafManager.inspect(context)
                        }) {
                            Text("CLEAR", color = Color(0xFFFF9292), fontSize = 10.sp)
                        }
                    }
                }
                TextButton(onClick = { showBackup = true }, enabled = !busy) {
                    Text("BACKUP & RESTORE", color = Violet, fontSize = 10.sp)
                }
            }
        }

        Spacer(Modifier.height(8.dp))
        Column(Modifier.fillMaxWidth().background(Panel, RoundedCornerShape(12.dp)).padding(8.dp)) {
            Row(horizontalArrangement = Arrangement.spacedBy(4.dp),
                verticalAlignment = Alignment.CenterVertically) {
                TextButton(onClick = { voiceLanguage = "bn-BD" }) {
                    Text("বাংলা", color = if (voiceLanguage == "bn-BD") Cyan else Muted)
                }
                TextButton(onClick = { voiceLanguage = "en-US" }) {
                    Text("English", color = if (voiceLanguage == "en-US") Cyan else Muted)
                }
                TextButton(onClick = { voiceLanguage = "banglish" }) {
                    Text("Banglish", color = if (voiceLanguage == "banglish") Cyan else Muted)
                }
                TextButton(onClick = {
                    if (activityContext.checkSelfPermission(Manifest.permission.RECORD_AUDIO)
                        == PackageManager.PERMISSION_GRANTED) {
                        voiceController.listen(recognitionLanguage)
                    } else micPermission.launch(Manifest.permission.RECORD_AUDIO)
                }) { Text("MIC", color = Cyan) }
                TextButton(onClick = {
                    autoSpeak = !autoSpeak
                    if (!autoSpeak) voiceController.stopSpeaking()
                }) { Text(if (autoSpeak) "VOICE ON" else "VOICE OFF", color = Violet) }
                TextButton(onClick = { voiceController.stopSpeaking() }) {
                    Text("STOP", color = Color(0xFFFF9292))
                }
            }
            Text(voiceStatus, color = Muted, fontSize = 10.sp)
        }

        Spacer(Modifier.height(8.dp))

        LazyColumn(
            Modifier.weight(1f).fillMaxWidth(),
            verticalArrangement = Arrangement.spacedBy(12.dp),
            contentPadding = PaddingValues(vertical = 12.dp)
        ) {
            items(messages) { item ->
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
                                    conversationId,
                                    personalityMode,
                                    responseLanguage
                                )

                                messages[pendingIndex] =
                                    messages[pendingIndex].copy(status = "complete")

                                messages.add(ChatMessage("assistant", answer))
                                if (autoSpeak) voiceController.speak(answer, voiceLanguage)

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
            }
            if (busy) {
                item {
                    Row(verticalAlignment = Alignment.CenterVertically) {
                        CircularProgressIndicator(
                            Modifier.size(15.dp), color = Cyan, strokeWidth = 2.dp
                        )
                        Spacer(Modifier.width(10.dp))
                        Text("Delta is thinking…", color = Muted, fontSize = 12.sp)
                    }
                }
            }
        }

        if (error.isNotBlank()) {
            Text(error, color = Color(0xFFFF8888), fontSize = 12.sp)
        }

        Row(
            Modifier
                .fillMaxWidth()
                .clip(RoundedCornerShape(17.dp))
                .background(Panel)
                .border(1.dp, Violet.copy(alpha = .3f), RoundedCornerShape(17.dp))
                .padding(8.dp),
            verticalAlignment = Alignment.CenterVertically
        ) {
            OutlinedTextField(
                value = input,
                onValueChange = { input = it },
                modifier = Modifier.weight(1f),
                placeholder = { Text("Message Delta…", color = Muted) },
                maxLines = 5,
                shape = RoundedCornerShape(12.dp),
                colors = OutlinedTextFieldDefaults.colors(
                    focusedBorderColor = Color.Transparent,
                    unfocusedBorderColor = Color.Transparent,
                    focusedTextColor = Color.White,
                    unfocusedTextColor = Color.White
                )
            )
            Spacer(Modifier.width(7.dp))
            Button(
                onClick = {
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
                                val answer = DeltaApi.chat(prompt, conversationId, personalityMode, responseLanguage)
                                messages[userIndex] = messages[userIndex].copy(status = "complete")
                                messages.add(ChatMessage("assistant", answer))
                                if (autoSpeak) voiceController.speak(answer, voiceLanguage)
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
                enabled = input.isNotBlank() && !busy && journalReady && modelStatus == "ready",
                modifier = Modifier.size(48.dp),
                contentPadding = PaddingValues(0.dp),
                shape = RoundedCornerShape(13.dp),
                colors = ButtonDefaults.buttonColors(containerColor = Violet)
            ) {
                Text("↑", fontSize = 25.sp, color = Color.White)
            }
        }
        Spacer(Modifier.height(5.dp))
        Text(
            "PRIVATE SESSION  •  LOCAL DELTA API",
            Modifier.align(Alignment.CenterHorizontally),
            color = Muted,
            fontSize = 9.sp,
            letterSpacing = 1.sp
        )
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
}
