# Android Removable Storage Acceptance Runbook

# v1.3 storage scope correction — 2026-12-19

This current scope supersedes older secondary-backup instructions below.

- The SD card is Delta's primary persistent data volume.
- Exactly one separate encrypted USB backup target is required.
- A third or secondary physical backup is **not** required.
- The USB target must be a different removable volume from the SD primary volume. The Android app compares volume IDs but cannot prove the physical device identity; owner confirmation is required.
- Do not format either volume or write model artifacts until filesystem, free capacity and exact artifact size are verified.
- Physical acceptance for the new SD-primary implementation has not been performed. The prior Pendrive microSD test below is only basic plain-file persistence evidence, not Delta SD-primary or encrypted USB-backup acceptance.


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

## Physical evidence — owner-confirmed Pendrive microSD

Owner confirmed that the 7.44 GB microSD under test is the card from the 8 GB Pendrive. The card was tested through the Android-accessible volume below. This owner confirmation supersedes the earlier mistaken classification of `FA40-0D1F` as the phone's original SD card.

- Date: 2026-12-18 (Asia/Dhaka; exact test time not recorded)
- Phone: Samsung Galaxy A10, Android 11 (owner context)
- Target medium: owner-confirmed 8 GB Pendrive microSD
- Volume ID / accessible path: `FA40-0D1F` / `/storage/FA40-0D1F`
- Filesystem: sdfat (reported as vfat:32 in mount options)
- Reported capacity: 7.4 GB (Settings reported 7.44 GB)
- Space used at initial identification: 1.97 MB; later `df -h` showed 2.4–2.5 MB
- Test file: `/storage/FA40-0D1F/DELTA_USB_ACCEPTANCE/test_1797606103.txt`
- Plain-file write/read test: PASS; the command compared the write and read SHA-256 values and reported PASS.
- Reconnect test: PASS; after the owner reconnected the card through the Pendrive/OTG setup, the test file was present and readable.
- SHA-256 observed after reconnect: `3639302a3af0acbc6405569d096a2ee43e23bdca10d85dae32141a45d5f09eed`
- Limitation: the initial write/read command did not print its hash values, so an exact before/after hash comparison across the physical reconnect is not independently evidenced. The reconnect check proves that the file remained present and readable; it does not prove cryptographic equality across reconnect.
- Delta application backup/read-back checksum: NOT TESTED
- Secondary-medium backup: NOT TESTED
- Full-profile restore/recovery: NOT TESTED
- Owner acceptance: owner confirmed the card identity and requested the test; basic storage test accepted.

This evidence is limited to basic file persistence. It is not a PASS for encrypted backup, recovery, secondary backup, or full-profile restore.

## Earlier non-target observations

Earlier plain-file testing on `/storage/C883-B74C` verified read/write and reconnect persistence, but the owner stated that this was not the target 8 GB Pendrive. Do not count it as Pendrive evidence.
