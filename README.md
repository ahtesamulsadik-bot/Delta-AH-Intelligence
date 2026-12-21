# Delta — AH Intelligence

**Owner:** AH SaDiK  
**Creator/community:** AH Intelligence

Delta is an owner-controlled personal AI assistant and agent system. The owner-approved architecture and development baseline is [Delta Architecture Plan v1.3](docs/DELTA_ARCHITECTURE_PLAN_V1.3.md).

## Current product scope

- **First release:** Android-first. The APK is a lightweight control centre; it does not host the 30B model locally.
- **PC/Windows:** suspended for the first release. Existing code is preserved; no PC-only scope expansion.
- **Live cross-device sync:** cancelled for the first release. Preserve local offline queue and conflict-resolution primitives; do not add pairing or network transport.
- **Storage:** SD card is primary storage. Exactly one encrypted USB backup is required. Model-artifact inclusion in the USB backup is configurable.
- **Compute:** provider-neutral gateway and on-demand cloud compute. No provider is currently selected. A remote provider may need a staged model copy; the SD card is not directly mounted into a cloud runtime. The downloaded GGUF artifact is storage-only under the current owner instruction; do not load, execute or run inference with it without separate explicit permission.
- **Security:** personal data is encrypted; USB possession alone must not unlock the profile.
- **Governance:** comprehensive QA begins only after all planned implementation across the ten batches is complete. No signing, publication or release without explicit owner approval.

## Current engineering evidence

- Architecture plan v1.3 was merged through PR #12 (commit `96ce38b58a76c28122d1397f5706f32d674c7d03`).
- Project status and changelog were reconciled through PR #13 (commit `7cb6637ceafdd3026316ad6fb81c7fb53c3dff32`).
- Historical branch-head CI run `50440701706` on commit `f0964254ed367b2c8a8727471a6ab2d1e1d80d91` passed 323 Python tests (one platform-specific skip), JavaScript syntax validation, Android debug APK build and the unsigned Windows package/benchmark job. This is not a fresh CI result for the current main after later merges.
- Real Qwen inference, authenticated remote ingress from Android, physical Android acceptance, SD-card model placement, USB restore/recovery and Android update/recovery remain unverified.

## Project documents

- [Current project status](docs/PROJECT_STATUS.md)
- [Architecture plan v1.3](docs/DELTA_ARCHITECTURE_PLAN_V1.3.md)
- [System architecture](docs/architecture/SYSTEM_ARCHITECTURE.md)
- [Android-first first-release audit](docs/release/ANDROID_FIRST_RELEASE_AUDIT_2026-12-19.md)

Historical planning documents for PC and live sync remain references only and do not override v1.3.
