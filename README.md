# Delta — AH Intelligence

**Owner:** AH SaDiK  
**Creator:** AH Intelligence

Delta is an owner-controlled personal AI assistant and agent system. The current first-release target is **Android-first**.

## Current owner scope (2026-12-19)

- Live Cross-Device Sync is cancelled as a first-release project. Existing partial foundations are preserved for reference.
- PC platform and PC theme development are suspended for the first release. Existing PC/Windows code and package work are preserved for a later update.
- USB encrypted backup/restore and a physically separate secondary backup remain in the active scope.
- PR #5 (Batch 10) remains Draft and unmerged; no release or merge is implied.

## Active first-release priorities

1. Validate real Qwen3-30B-A3B inference and the Kaggle runtime.
2. Provide a reviewed secure model-access path for Android.
3. Complete security/regression audit and current CI evidence.
4. Complete Android device acceptance and USB backup/recovery drills.
5. Prepare release documentation and obtain owner approval before release.

## Current engineering evidence

- Latest previously verified Batch 10 CI checkpoint: run `50356326527` (316 Python tests passed, one platform-specific skip; Android debug build and preserved Windows package build passed).
- The subsequent model-gateway validation hardening and coordinated seven-workstream audit are in progress on Draft PR #5; its new CI result must pass before claiming the patch is verified.
- Real Qwen inference, Android-to-Kaggle secure connectivity, physical encrypted USB restore, Android update/recovery acceptance and final owner approval remain pending.

## Project documents

- [Current project status](docs/PROJECT_STATUS.md)
- [Android-first first-release audit](docs/release/ANDROID_FIRST_RELEASE_AUDIT_2026-12-19.md)
- [Owner scope change](docs/next_update_plan/OWNER_SCOPE_CHANGE_2026-12-19.md)
- [PC platform master plan](docs/next_update_plan/PC_PLATFORM_MASTER_PLAN.md)
- [Cancelled Live Cross-Device Sync handoff](docs/next_update_plan/CANCELLED_LIVE_CROSS_DEVICE_SYNC_HANDOFF.md)

The detailed PC plan is a future update reference, not authorization to resume PC development. The sync handoff records preserved partial work and explicitly excludes live sync from the first release.
