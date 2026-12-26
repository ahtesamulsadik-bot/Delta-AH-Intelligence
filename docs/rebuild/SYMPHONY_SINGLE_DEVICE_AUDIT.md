# Symphony Single-Device Rebuild — Initial Repository Audit

**Audit date:** 2026-12-25  
**Audited baseline:** `main` at `f6e86d58a3ad11d2771d2db287a2ee9bf13b4072`  
**Working branch:** `rebuild/symphony-single-device`

## 1. Confirmed current Android implementation

- Android module: Kotlin + Jetpack Compose.
- Minimum Android API: 26; target API: 35.
- ABI filters currently include `armeabi-v7a` and `arm64-v8a`.
- Chaquopy embeds Python 3.11 and packages the Delta `core/`, identity manifest, bootstrap, scripts and schemas.
- On startup, `MainActivity.kt` calls `delta_android_bootstrap.start_server(...)`; the bootstrap starts a Python HTTP server on loopback port 8765 in the app process.
- Android chat calls `http://127.0.0.1:8765/api/v1/chat`.
- The Python bootstrap currently configures a llama.cpp HTTP adapter at `http://127.0.0.1:8081` and sets `model_gateway_configured = False`.
- The Android API client exposes `/api/v1/model/configure`; the workspace contains a Model Center destination describing model/server connection.
- `DeltaModelArtifact.kt` is metadata-only for the old Qwen3-30B SD artifact; it does not load GGUF bytes or run inference.
- Android owner authentication, chat journal, crypto bridge, backup components, voice controller and workspace screens already exist and are candidates for reuse after focused review.

## 2. Symphony target facts supplied by owner

- Device: Symphony i68.
- Android: 9 Go (API 28).
- ABI: `armeabi-v7a`.
- Termux architecture: `arm`.
- RAM: approximately 1.5 GB.
- Internal storage: approximately 16 GB.
- A 209 MB SmolLM2-360M Q2_K GGUF was previously run with an ARM32 llama.cpp server in Termux.
- A 105 MB SmolLM2-135M Q4_K_M GGUF was checksum-verified on the separate Samsung device; it is not the target device's active model selection.

## 3. Reuse / replace / remove matrix

| Area | Decision | Reason |
|---|---|---|
| Compose chat/workspace UI | Reuse and simplify | Existing UI can be refocused on Chat-first usage. |
| Owner login and crypto bridge | Reuse after review | Existing local owner auth and crypto are useful. |
| Chat journal/history | Reuse after storage-path audit | Preserve conversations and recovery. |
| Backup/restore | Preserve; simplify device assumptions | Keep owner-controlled encrypted backup. |
| Voice controller | Preserve for later device testing | Microphone/TTS behavior still needs real acceptance. |
| Python business logic | Reuse incrementally | Memory, identity, documents and tools already use it. |
| Python loopback API | Transitional internal bridge | It is app-embedded, not a second phone/server; can remain while local inference is integrated. |
| Remote llama.cpp HTTP adapter | Replace for local chat | It currently requires a separate runtime endpoint. |
| Manual Model Center configuration | Remove from normal UX | Owner must not enter endpoint, model ID or API key. |
| Old Qwen3-30B SD artifact flow | Retire from first-run path | Not suitable for Symphony's memory/storage constraints. |
| Required SD-card selection | Remove as login prerequisite | Single-device app must work from private app storage; optional removable storage can be added later. |
| Samsung/Symphony pairing | Remove | Symphony is the only device. |

## 4. Key implementation decision

To minimize risky rewrites, keep the existing embedded Chaquopy backend temporarily for owner auth, memory, documents, tools and backup. Replace only the model execution boundary first:

1. Build a pinned llama.cpp native library for `armeabi-v7a`.
2. Expose a narrow JNI bridge from Kotlin.
3. Call that bridge from a new in-process Python model adapter through Chaquopy, or directly from the chat repository if the bridge is cleaner.
4. Keep the loopback API strictly internal during migration; it must not call an external Termux process or remote IP.
5. Remove manual model endpoint/token/model-ID setup from the owner-facing app.

The final design may remove the loopback API later, but doing so is not a prerequisite for a reliable single-phone chat path.

## 5. Model candidates — not yet selected

- Qwen3-0.6B GGUF Q4_0 (official Qwen-hosted GGUF): approximately 429 MB. Qwen3's official model information lists 119 languages and dialects, including Bengali. This is the leading quality/language candidate, but memory fit is unverified.
- Qwen3-0.6B GGUF Q2_K (third-party quantization): approximately 347 MB. Potential lower-memory alternative; significant quality loss is documented, and the exact quantized artifact must be reviewed before adoption.
- SmolLM2-360M Q2_K: approximately 209 MB and already used on Symphony through an ARM32 Termux runtime. Best known compatibility baseline, but language quality is a concern.
- SmolLM2-135M-Instruct Q4_K_M: small fallback for smoke tests; expected assistant capability is limited.

The exact model is selected only after a real Symphony test measuring peak RAM, cold load, generation speed, repeated-turn stability and Bangla/Banglish/English quality.

## 6. Audit limitations

- This is a source-level audit, not a physical-device test.
- No new APK has been built in this rebuild branch yet.
- No JNI inference is integrated yet.
- The ARM32 native build workflow is a feasibility experiment; its first attempt failed during Android SDK package installation before CMake or llama.cpp compilation. This does not establish whether llama.cpp supports the target ABI.
- Existing CI results in older status documents are historical and are not proof of the new runtime or Symphony acceptance.
