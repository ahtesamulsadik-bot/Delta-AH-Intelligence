# Symphony native runtime — integration gates

**Branch:** `rebuild/symphony-single-device`  
**Target:** Symphony i68, Android 9 / API 28 / `armeabi-v7a`  
**Status:** ARM32 JNI APK builds and packages correctly in CI. Runtime wiring and physical-device inference remain open.

## Verified evidence

- Pinned llama.cpp revision builds for Android ARM32 with NDK r27c.
- CI verifies the native shared objects as ELF32 / ARM / EABI5.
- Debug APK successfully assembles with CMake/JNI using Gradle 8.9.
- Downloaded APK inspected: it contains `libdelta_native.so`, `libllama.so`, `libggml.so`, `libggml-base.so`, and `libggml-cpu.so` under `lib/armeabi-v7a/`.
- Extracted JNI and llama.cpp libraries independently inspected with `readelf`: ELF32 / ARM / EABI5.
- JNI text conversion now explicitly converts Java UTF-16 to standard UTF-8 and generated UTF-8 back to Java UTF-16.
- Android-native model adapter and Qwen3 ChatML formatter have automated Python tests; the CI test job passed.
- A pinned Qwen3-0.6B Q4_0 candidate manifest records the immutable repository revision and expected SHA-256.
- A Kotlin model download manager now stages the candidate under app-private storage, enforces HTTPS redirects, caps artifact size, verifies SHA-256, and only activates a verified file.

## Still blocking a usable local chat

1. **Current CI gate:** the newest run must compile the UTF conversion changes and Kotlin model manager, then package a fresh APK. The earlier clean APK build is successful, but it predates the latest JNI and model-manager changes.
2. **Model activation gate:** connect the model manager to first-run UX and pass only a checksum-verified model path to JNI. No model should load from an unverified or partial file.
3. **Application-routing gate:** Android chat still calls `DeltaApi.chat()` into the embedded Python API. The bootstrap still constructs the HTTP llama.cpp adapter at `127.0.0.1:8081`. Replace that provider with `AndroidNativeAdapter` while retaining owner authentication, encrypted memory, chat history, backup, files, audit and permission checks.
4. **Prompt/context gate:** Qwen3 ChatML formatting is unit-tested, but native end-to-end responses, stop-token handling, context budgeting and memory/personality instructions have not yet been verified on-device.
5. **Lifecycle gate:** load/unload must be serialized, recover from app backgrounding and memory pressure, and expose a controlled failure state. User-visible cancellation and streaming are not yet implemented.
6. **Storage gate:** the model manager currently uses app-private internal storage. Confirm adequate space on the actual phone and consider removable storage only after SAF and lifecycle tests. Do not move or delete legacy user data as part of model setup.
7. **Device gate:** install the current APK on the actual Symphony i68 and record cold load time, peak memory, token throughput, repeated-turn stability, and Bangla/Banglish/English quality. CI compilation is not proof of runtime viability.

## Known limitations

- JNI currently uses greedy sampling and a bounded 128-token output.
- Native inference is synchronous; no safe interruption/streaming contract is exposed yet.
- The JNI bridge currently accepts a formatted prompt, not a structured message list. The Python adapter formats Qwen3 ChatML before calling it.
- The Kotlin wrapper's static library load can still fail if a device/runtime is incompatible; the UI must surface that state without crashing the entire app.
- The model candidate is provisional. Its 429 MB download size does not predict peak RAM. It must pass actual Symphony memory and language-quality tests before being treated as the default.

## Exit criteria

A stage is complete only when its evidence is recorded: successful CI build, APK library inspection, adapter tests, verified model download, app-level routing/lifecycle tests, and actual Symphony device results. Do not describe the product as working offline local chat until those gates pass.
