# Owner Scope Change — 2026-12-19

## Decisions

1. **Live Cross-Device Sync:** Cancelled as an active first-release software project. Its existing local device-registry/offline-queue foundations and documentation are preserved. Live pairing, network transport, automatic peer replay, and network conflict handling are not first-release work.
2. **PC platform and PC theme:** Suspended for the first release. Existing PC/Windows code, tests, packaging work, and documentation must remain preserved. No new PC-only feature or theme work should be undertaken until the owner resumes it.
3. **First-release focus:** Android-first, with shared backend/core features only where needed by the Android release.
4. **USB backup and restore:** Remain in scope; they are not the same as live network sync.
5. **PR #5:** Remains Draft and unmerged. This scope change does not authorize merging, signing, publishing, or releasing PR #5.

## Documents

- PC architecture and future work: [PC Platform Master Plan](PC_PLATFORM_MASTER_PLAN.md)
- Cancelled sync project technical handoff: [Live Cross-Device Sync Cancellation & Handoff](CANCELLED_LIVE_CROSS_DEVICE_SYNC_HANDOFF.md)

## Release work that remains active

- Verify real Qwen3-30B-A3B inference and model/runtime compatibility in the planned Kaggle environment.
- Complete secure model access needed by the Android client; do not expose the loopback application API publicly or use an unreviewed tunnel.
- Complete the cross-batch security/regression audit and refresh evidence against the final candidate commit.
- Perform Android installation/runtime acceptance on a real supported phone.
- Perform encrypted USB backup/read-back/restore, secondary physical backup, disconnect/reconnect, and recovery acceptance on real storage.
- Complete Android-relevant update/recovery behavior and verify rollback compatibility; PC-specific update lifecycle remains deferred.
- Prepare release notes, supported-device statement, model/runtime limitations, and recovery instructions.
- Release only after all critical/high security issues are resolved and the owner explicitly approves.

## Preserved but deferred

- Windows portable package and package rollback implementation on the Batch 10 working branch.
- PC desktop shell/theme and Windows runtime lifecycle improvements.
- PC physical acceptance and Windows rollback drill.
- Existing local sync registry/queue and live-sync design documentation.

## Governance

This owner scope change supersedes earlier roadmap statements that treated Live Cross-Device Sync and PC acceptance as first-release blockers. It does not erase their code or historical plans. Every future scope expansion requires a fresh owner instruction.
