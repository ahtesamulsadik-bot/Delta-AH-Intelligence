# Delta — Symphony Single-Device Architecture v2.0

**Owner:** AH SaDiK  
**Creator/community:** AH Intelligence  
**Owner direction:** 2026-12-25  
**Status:** Active implementation baseline; hardware feasibility gates remain open.

## 1. Authority and scope

This plan records the owner's 2026-12-25 direction and supersedes conflicting v1.3 assumptions for the next Delta implementation:

- The Symphony i68 is the only target device for this Delta edition.
- Samsung Galaxy A10, a second-phone model server, LAN pairing, remote IP/port configuration and cross-phone inference are out of scope.
- Delta must be a usable Android APK on Symphony i68. The owner opens the APK and chats in the app.
- The owner must not be required to configure a model endpoint, API key, model ID, server process or Termux command.
- Existing source and user data must be audited and preserved. Do not delete old code or data as part of the rebuild without a separately verified migration and explicit approval.
- This plan does not claim that local inference or any feature is already working. Hardware and model acceptance require real evidence.

Target constraints currently reported by the owner:
- Android 9 Go
- ARM32 userspace / Android ABI `armeabi-v7a`
- Termux architecture `arm`
- 1.5 GB RAM
- 16 GB internal storage

The Android app must declare and test `armeabi-v7a`. Do not silently assume ARM64 because the CPU may report `armv8l`.

## 2. Product outcome

Delta is a single-device personal assistant. Its normal flow is:

1. Install and open the Delta APK.
2. Complete first-run owner setup once.
3. Delta detects device ABI, available memory and local model state.
4. If the chosen model is absent, Delta offers/starts a verified first-run download with clear progress and storage checks.
5. Delta loads the local model automatically when resources permit.
6. The owner opens Chat and sends messages without configuring a provider.
7. Conversations and supported local features remain available offline.

No false-ready state is allowed. UI must distinguish app ready, model downloading, model loading, model ready, low-memory, unsupported runtime, model missing and inference failure.

## 3. Target architecture

### Android application
- Kotlin + Jetpack Compose UI.
- Native Android lifecycle and permissions.
- One Android app install and lifecycle; no separately installed or user-managed Termux/server process.
- App-private model/runtime metadata and local data. User-selected removable storage may be an optional model destination only after SAF and filesystem checks; it is not a required startup dependency.
- Keep the app installable on Android 9 (API 28).

### Local inference
- Embed an Android-native inference library in the APK using JNI.
- Investigate llama.cpp Android integration and build the native library for `armeabi-v7a` using a pinned upstream revision and Android NDK.
- Call the engine through a typed Kotlin/JNI interface; do not launch Termux, localhost HTTP servers or an executable copied from another phone.
- Model files are separate downloadable assets, not embedded wholesale in the APK.
- Use bounded context, small generation limits, one inference at a time and memory-aware loading/unloading.
- Provide cancellation and clean native-resource release on screen/app lifecycle transitions.
- No arbitrary native code or downloaded executable is run.

### Application services
- Kotlin repositories/services for chat, model lifecycle, local conversation persistence, settings, files and permission-gated actions.
- Retain/reuse reviewed Kotlin security and storage code where compatible.
- Keep the current Chaquopy backend temporarily for existing owner authentication, memory, documents, tools and backup while the native model bridge is introduced. Its loopback API is an internal app component only, not a separately installed server. The chat path must not depend on Termux, a second phone, remote IP or an externally started localhost process. Remove the model endpoint configuration requirement; replace the remote HTTP model adapter with the in-process JNI bridge.
- Keep credentials and local owner authentication separate from ordinary chat history.
- No API key is required for the on-device local model. Optional online services, if later added, must be clearly optional and separately authenticated.

## 4. Model decision process

No final model is locked until the target-phone benchmark passes.

### Candidate A — Qwen3-0.6B GGUF Q4_0 (official quantization)
- Official Qwen GGUF repository reports a Q4_0 artifact of approximately 429 MB.
- Qwen3 reports support for 119 languages and dialects, explicitly including Bengali.
- Candidate because it offers the best documented multilingual direction among the small models reviewed.
- Memory use on Symphony is unknown and may still be too high at 1.5 GB total device RAM.
- Test with a small context (initially 256–512 tokens), one thread and strict generation limits.
- Official model card: `Qwen/Qwen3-0.6B-GGUF`.

### Candidate A-low-memory — Qwen3-0.6B GGUF Q2_K
- A third-party quantized repository lists a Q2_K artifact of approximately 347 MB.
- Smaller file, but Q2 quantization has significant quality loss and the artifact is not the official Qwen-hosted quantization.
- Consider only if the official Q4_0 model fails memory acceptance and the exact artifact/license/checksum are reviewed before use.

### Candidate B — SmolLM2-360M Q2_K
- The owner already has a 209 MB GGUF and has previously run this model through an ARM32 llama.cpp server on Symphony.
- Use as a compatibility/fallback candidate, not as proof that the same runtime is integrated into the APK.
- English-centric model; Bangla quality must be evaluated.

### Candidate C — SmolLM2-135M-Instruct Q4_K_M
- The owner has a verified local artifact (SHA-256: `bda484992f9655d22504b14e57985257fa6a86937c61f957cf99c10a3bcae169`).
- Smallest fallback for runtime bring-up and low-memory tests; expected capability is limited.
- Do not select it as the default chat model solely because its file is small.

Model acceptance measures:
- model load success on the actual Symphony i68;
- peak and steady-state memory;
- cold-start time and tokens/second;
- stability during repeated turns;
- Bangla, Banglish and English response quality;
- app background/foreground recovery;
- behavior under low-memory conditions.

## 5. Model lifecycle and zero-configuration UX

The app owns the model lifecycle:
- detect supported ABI and runtime capability;
- inspect local model manifest, size and SHA-256;
- download only the selected approved artifact over HTTPS;
- resume/retry safely where supported;
- verify checksum before activation;
- atomically activate a verified model;
- load/unload with explicit status;
- recover from interrupted download or failed load;
- retain a known-good model until a replacement passes verification.

There is no user-facing endpoint, API key, model ID or server URL configuration screen. A diagnostic page may show model name, artifact version, checksum status and local engine status, but these are read-only diagnostics rather than connection setup.

## 6. User experience

Primary navigation:
- Chat
- History
- Memory
- Files & Library
- Tools
- Voice
- Settings
- Device & Model Status

The first screen after unlock should be Chat. Model preparation should happen automatically or with a clear first-run action. Do not block access to local notes/history/settings when inference is unavailable.

## 7. Security and privacy

- Model files are untrusted input: validate manifest, expected size and checksum before load.
- No secrets in model metadata, logs or chat exports.
- Keep local data encrypted using reviewed Android-compatible cryptographic primitives.
- Use Android app sandbox and least-privilege permissions.
- File writes, destructive actions, external intents and sensitive device actions require explicit owner confirmation.
- Treat model output as untrusted; it cannot grant itself permissions or execute arbitrary commands.
- No shell execution, arbitrary downloaded plugins or unrestricted code execution in the first release.
- Network access is limited to explicit model download and owner-requested online features; local chat must work without a network.

## 8. Remove, retire or replace

Remove from the active single-device user flow:
- second-phone/Symphony LAN server pairing (Symphony is now the app device);
- Samsung A10 as a Delta node;
- remote endpoint, API key and model-ID configuration;
- Termux server startup requirement;
- external localhost model-server dependency as a required chat dependency;
- SD-card selection as a mandatory login prerequisite;
- cloud/Kaggle/Colab inference as a required chat dependency.

Preserve compatible history, encryption, identity, backup, tools and document components after audit. Do not delete historical branches or data. Replace only the app integration paths that prevent a self-contained Symphony experience.

## 9. Implementation stages

1. **Audit and baseline:** inspect current Android app, Python backend, storage, security and tests; record reuse/remove/replace matrix.
2. **Native runtime feasibility:** build a pinned llama.cpp Android JNI library for ARM32 in CI; run a native smoke test on Symphony before broad UI work.
3. **Model benchmark:** compare candidate A/B/C on real Symphony; select the best stable model based on memory, speed and language quality.
4. **Native chat integration:** implement JNI engine lifecycle, prompt formatting, streaming/cancellation and chat response path.
5. **Local app data:** integrate owner setup, encrypted conversations, settings and recovery without requiring an SD card.
6. **Automatic model manager:** download, resume, verify, activate and recover model artifacts inside the app.
7. **Workspace features:** port compatible memory, files/library, voice and permission-gated tools in priority order.
8. **UX rebuild:** make Chat the default surface; remove manual model connection setup.
9. **Device acceptance:** install APK on Symphony; test first run, real inference, offline chat, restart recovery, memory pressure and storage.
10. **Release candidate:** produce unsigned/debug acceptance APK and evidence report; signing/publication/release still requires owner approval.

## 10. Definition of done

The first usable Delta release is not complete until:
- APK installs and launches on Symphony i68 / Android 9 / ARM32;
- no second phone, Termux service, IP address, endpoint or API key is needed;
- a verified local model loads inside the APK;
- real chat inference works from the Chat screen;
- Bangla, Banglish and English are evaluated and limitations documented;
- chat persists across app restart;
- offline chat works after model download;
- memory pressure and failure states are handled without falsely claiming success;
- no critical security regression is introduced;
- exact APK, source revision, test results and known limitations are reported.

A successful compile or mocked inference test is not proof of device acceptance.

## 11. Governance and progress reporting

- Work on an isolated branch; do not rewrite `main` during implementation.
- Keep changes small and test-focused. Preserve a rollback point.
- Report evidence-backed progress by stage.
- Separate source implementation, CI build, model benchmark and physical-device acceptance.
- Do not publish, sign or release without explicit owner approval.
