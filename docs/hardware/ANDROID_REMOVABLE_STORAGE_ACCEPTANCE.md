# Android Removable Storage Acceptance Runbook

Status: procedure only. No physical device result is implied by this document.

## Purpose

Identify the exact removable medium used by the Delta owner before recording USB/SD portability evidence. A successful write to the phone's internal shared storage or its pre-existing SD card is not evidence for the target Pendrive/microSD.

## Safety rules

- Never format, repartition, repair, or delete files during identification.
- Never write to a volume until its identity is confirmed by a controlled remove/reinsert comparison.
- Do not use protected Android paths under `/mnt/media_rw` for ordinary Termux file operations.
- Prefer the user-visible `/storage/<VOLUME_ID>` path when Android exposes it and Termux has permission.
- Keep the phone's original SD card and target microSD clearly distinguished. Do not remove or modify the original card as part of a test unless the owner has explicitly decided to do so.
- Stop if Android reports filesystem errors, read-only state, or unexpected existing data.

## A. Identify the target medium

1. Record the current mount list:
   ```sh
   grep -E 'vold/public|media_rw' /proc/mounts
   df -h
   ```
2. Safely eject and remove only the target Pendrive/adapter or target removable card. Do not remove a different card.
3. Wait five seconds and record the same output.
4. Reconnect only the target medium, wait for Android's storage notification, and record the same output again.
5. The target volume is identified only when a specific volume entry disappears on removal and reappears on reconnection. Record its volume ID, filesystem, reported capacity, and accessible `/storage/<VOLUME_ID>` path.
6. If no unique entry changes, stop and resolve the physical-device ambiguity. Do not guess based on capacity or file contents alone.

## B. Non-destructive read/write check

After the target path is confirmed and the owner confirms it contains no data that must be preserved:

1. Inspect it with `ls -lah <TARGET_PATH>`; do not delete unexpected contents.
2. Create a uniquely named test directory and small text file only on the confirmed target.
3. Read the file back and calculate SHA-256.
4. Safely eject/reconnect the same medium, then verify the file and identical SHA-256.
5. Record the exact path, date/time, device/OS, filesystem, capacity, commands, and observed hash.
6. A matching hash proves only persistence of that test file across reconnect. It does not prove encrypted backup, recovery, read-only handling, secondary backup, or full-profile restore.

## C. Delta application acceptance

Only after the basic medium test passes:

- Use the Delta Android Backup & Restore flow to select the target through Android's Storage Access Framework.
- Create a test full-profile backup and verify the application's read-back checksum.
- Safely disconnect/reconnect and verify the backup is still listed and readable.
- Test a physically separate secondary medium independently.
- Restore only into a designated test profile/device after checking the preview and confirming the operation.
- Record every result as PASS/FAIL/BLOCKED with evidence. Do not infer a PASS from a successful APK build or a plain-file test.

## Evidence record

- Date/time and timezone:
- Phone model / Android version:
- Delta app build / commit:
- Target medium description:
- Volume ID and filesystem:
- Reported capacity:
- Accessible path:
- Remove/reinsert comparison:
- Test file SHA-256 before disconnect:
- Test file SHA-256 after reconnect:
- Delta backup checksum/read-back:
- Secondary-medium result:
- Restore result:
- Unexpected behavior / data loss:
- Owner acceptance:

## Current known status

Earlier plain-file testing on `/storage/C883-B74C` verified read/write and reconnect persistence, but the owner later stated that this was not the target 8 GB Pendrive. Therefore it is not accepted as Pendrive evidence. `FA40-0D1F` was identified by the owner as the phone's original SD card and must not be treated as the target Pendrive.
