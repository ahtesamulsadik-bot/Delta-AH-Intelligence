from pathlib import Path

p = Path("android/app/src/main/java/com/ah/delta/MainActivity.kt")
s = p.read_text()

def replace_once(old, new, label):
    global s
    n = s.count(old)
    if n != 1:
        raise SystemExit(f"STOP: {label}: expected 1 match, found {n}")
    s = s.replace(old, new, 1)

# Imports
anchor = "import androidx.activity.compose.setContent\n"
replace_once(
    anchor,
    anchor +
    "import androidx.activity.compose.rememberLauncherForActivityResult\n"
    "import androidx.activity.result.contract.ActivityResultContracts\n",
    "activity result imports"
)

# State and picker launcher
anchor = '''    var journalReady by remember { mutableStateOf(false) }
    var conversationId by remember { mutableStateOf(UUID.randomUUID().toString()) }
'''
replacement = '''    var journalReady by remember { mutableStateOf(false) }
    var storageStatus by remember {
        mutableStateOf(UsbSafManager.Status(
            UsbSafManager.State.NOT_SELECTED,
            message = "No external storage selected."
        ))
    }
    var conversationId by remember { mutableStateOf(UUID.randomUUID().toString()) }

    val storagePicker = rememberLauncherForActivityResult(
        contract = ActivityResultContracts.OpenDocumentTree()
    ) { uri ->
        if (uri != null) {
            storageStatus = UsbSafManager.persistSelectedTree(context, uri)
        }
    }

    LaunchedEffect(Unit) {
        storageStatus = UsbSafManager.inspect(context)
    }
'''
replace_once(anchor, replacement, "storage state and picker")

# UI insertion below workspace header
anchor = '''        Spacer(Modifier.height(14.dp))

        LazyColumn(
'''
replacement = '''        Spacer(Modifier.height(10.dp))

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
            }
        }

        Spacer(Modifier.height(10.dp))

        LazyColumn(
'''
replace_once(anchor, replacement, "storage picker UI")

p.write_text(s)
print("ANDROID STORAGE PICKER INTEGRATED")
print("Selection, permission persistence, status refresh and clear controls added.")
print("No tests or builds were run.")
