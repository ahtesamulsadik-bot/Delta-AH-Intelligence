# Symphony native runtime — integration gates

**Branch:** `rebuild/symphony-single-device`  
**Target:** Symphony i68, Android 9 / API 28 / `armeabi-v7a`  
**Status:** Native JNI runtime, local model manager and application routing are implemented on the rebuild branch. The latest combined CI run and actual-device tests remain pending.

## Verified evidence

- Pinned llama.cpp revision builds for Android ARM32 with NDK r27c.
- CI has successfully built a debug APK with the JNI runtime and verified that it packages `libdelta_native.so`, `libllama.so`, `libggml.so`, `libggml-base.so`, and `libggml-cpu.so` under `lib/armeabi-v7a/`.
- The extracted native libraries were independently inspected as ELF32 / ARM / EABI5.
- JNI explicitly converts Java UTF-16 to standard UTF-8 and generated UTF-8 back to Java UTF-16.
- The Android-native Python adapter and Qwen3 ChatML formatter have passed automated unit tests.
- CI now runs Python syntax compilation for the Android bootstrap, runtime, application API and native adapter.
- A pinned Qwen3-0.6B Q4_0 candidate record stores its immutable repository revision and expected SHA-256.
- Kotlin model manager downloads the pinned artifact to app-private storage, enforces HTTPS redirects, caps file size, verifies SHA-256, stages the download and activates only the verified file.
- The first-run UI now presents local model setup rather than a server URL/API-key form.
- Android bootstrap selects the JNI adapter and retains the existing authenticated application API, memory, history and tools path. Remote gateway restore and endpoint configuration are disabled for this single-device Android edition.
- Native token counting is exposed to Python so the gateway can reserve context for the bounded local output.
- A memory preflight requires at least 600 MB of currently available memory before attempting model load.

## Latest combined validation

The newest workflow run is queued/in progress for the current integration. Do not call the latest MainActivity, JNI tokenizer, or model-memory-guard changes build-verified until that run completes successfully.

## Remaining acceptance gates

1. **Fresh APK gate:** the newest CI run must compile the latest Kotlin model manager/UI, JNI tokenizer and C++ runtime, then package the APK.
2. **Artifact gate:** inspect the newest APK again and confirm all five required ARM32 shared libraries are packaged.
3. **Download gate:** test a real model download on the phone, including interruption, retry, checksum mismatch rejection and low-storage behavior. Do not load partial or unverified files.
4. **Native inference gate:** load the Qwen3 candidate on the actual Symphony i68 and record peak memory, cold-start time, first-token latency and sustained tokens/second.
5. **Conversation gate:** test Bangla, Banglish and English, recent history, identity/personality instructions, memory context, exact token budgeting and context-limit messaging.
6. **Stability gate:** test at least 20 consecutive turns, app background/foreground recovery, logout/login, unload/reload and low-memory conditions.
7. **Data gate:** confirm the existing encrypted owner credential, memory store, chat journal, backup, files, audit and permissions remain intact. Model setup must not move or delete legacy user data.
8. **Release gate:** only after the above passes should the branch be considered for review/merge. The `main` branch remains untouched.

## Known limitations

- JNI uses greedy sampling and caps output at 96 tokens for this device profile.
- Native generation is synchronous; user-visible streaming and safe mid-generation cancellation are not implemented.
- The Qwen3 candidate remains provisional. Its 429 MB download size does not predict peak RAM or response quality.
- The 600 MB memory preflight is a conservative gate, not a guarantee against Android low-memory process termination.
- CI build success cannot prove the model will fit or perform acceptably on the physical Symphony phone.

## Exit criteria

Do not describe Delta as working offline local chat until the current APK passes installation, model download/checksum, JNI load, end-to-end authenticated chat, data-preservation and physical-device stability tests on Symphony i68.
