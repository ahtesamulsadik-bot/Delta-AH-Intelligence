# Android SD Primary Chat Storage — Implementation Note

Status: implementation branch; no Android build or physical-device acceptance has been run for this change.

## Implemented in this branch

- Added an independent owner-selected SD-card SAF tree (`DeltaPrimaryStorage`). It rejects Android's internal `primary` volume, persists the grant, and checks read/write access on use.
- Kept the USB backup selector separate from the SD primary selector.
- Changed the Android chat journal to write encrypted AES-GCM journal generations to the selected SD tree.
- A journal generation is read back and byte-compared before it is treated as saved. The newest two encrypted generations are retained for recovery.
- Loading tries the newest generation and falls back to an older verified/decryptable generation if a newer write was interrupted.
- Existing app-internal encrypted journal data is retained and copied to SD on first successful SD selection; it is authenticated before copying and verified after write. The internal legacy copy is not deleted.
- Chat send/save is disabled until SD primary storage is selected and available.
- Full-profile USB backup UI now creates and lists one USB-target copy only; the former secondary-copy requirement has been removed from the Android flow.

## Important limitations

- Android SAF does not prove that a removable volume is physically an SD card rather than another removable volume. The owner must select the actual SD card and confirm its identity. Internal phone storage is rejected.
- This change moves the Android chat journal to SD. It does **not yet** move every Python backend data directory, memory database, agent/document store, or credential vault from the app-private internal directory to SD. Those stores need a shared storage-provider migration before SD can be claimed as the complete primary store.
- Existing Android Keystore journal encryption remains device-bound. Portable full-profile backups use the separate backup-password encryption flow.
- USB backup write/read-back, restore, disconnect/reconnect, SD removal, filesystem behavior, and physical Galaxy A10 acceptance remain untested for this branch.
- No filesystem formatting, destructive migration, or large model-file write is performed.
- No Android build was run; the owner has not authorized one.

## Next required work

1. Introduce a provider-neutral Android data-root bridge so the encrypted memory, agent, document, task, proposal and vault stores can use the verified SD volume, not just the chat journal.
2. Migrate existing encrypted and plaintext state only after owner authentication, per-store validation, encrypted read-back and recovery-copy verification. Do not delete originals during migration.
3. Complete the one-USB backup lifecycle, including bounded capacity checks, checksum/read-back, restore preview and recovery tests.
4. Run lightweight Kotlin/static checks; request owner authorization before any Android Gradle build.
5. Defer comprehensive QA until all planned implementation across the ten batches reaches 100%.