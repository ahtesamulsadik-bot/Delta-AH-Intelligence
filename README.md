# Delta — AH Intelligence

**Owner:** AH SaDiK  
**Creator:** AH Intelligence

Delta is a cross-platform personal AI assistant and agent system for Android and Windows PC, designed around owner-controlled data, encrypted storage, permission-controlled tools and multilingual interaction.

## Project principles
- Owner-controlled AI, identity and personal data.
- Android and Windows PC support.
- Online, offline and automatic operating modes, with honest capability reporting.
- Bangla, Banglish and English communication.
- Encrypted personal data, backups and credential storage.
- Permission-controlled tools and agents; sensitive actions require owner approval.
- Versioned improvements with owner approval.
- Free and open-source-first infrastructure.

## Primary model candidate
Qwen3-30B-A3B remains the primary candidate. Real inference, license/quantization compatibility and supported-device performance are not yet accepted; a successful application build does not prove model inference.

## Development status
- Batches 1–8: implementation history is recorded in [Project Status](docs/PROJECT_STATUS.md); Batch 7 and Batch 8 are merged into `main`.
- Batch 9: encrypted profile, recovery, backup/restore and offline sync queue implementation is in draft PR #4. Physical USB and recovery acceptance is still required.
- Batch 10: integration and QA changes are in draft PR #5, stacked on Batch 9.
- Latest Batch 10 branch-head CI run `50310092841`, commit `3a84c36f4ae7ad879651f28b1b987708cad844a7`: 271 Python tests passed, one Windows-only platform skip; JavaScript syntax validation, Android debug APK build, Windows portable package, benchmark and release-manifest verification passed.
- The Windows artifact is unsigned and unreleased. No production release is claimed.

## Known limitations and remaining gates
- Live cross-device sync transport is not implemented; the encrypted offline queue is not a network transport.
- Real model inference is not verified by CI and requires a compatible running model runtime.
- Physical Android/Windows installation, USB disconnect/reconnect, separate-drive restore, recovery and device performance acceptance remain outstanding.
- Automated application rollback and physical rollback drills remain outstanding.
- Untrusted code execution is disabled because no OS-level sandbox is claimed.

## Release governance
No merge of the stacked Batch 9/10 drafts, signing, publication or production release until the remaining software and physical acceptance gates pass and the owner approves.

See [Project Status](docs/PROJECT_STATUS.md), [QA Test Matrix](docs/release/QA_TEST_MATRIX.md), and [Coding Completion Plan](docs/release/CODING_COMPLETION_PLAN.md).
