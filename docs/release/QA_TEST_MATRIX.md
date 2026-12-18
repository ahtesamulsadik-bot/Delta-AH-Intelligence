# Delta Batch 10 — QA Test Matrix

This matrix records evidence, not intended behavior. A test is only marked PASS when a dated run/device record exists.

| Area | Automated coverage | Manual acceptance | Current state |
|---|---|---|---|
| Owner authentication | Credential, session, recovery and password-rotation unit tests | First setup, recovery code stored separately, logout/re-login on Android and Windows | Automated tests present; run `50310092841` passed |
| Memory encryption | AES-GCM, owner binding, tamper and persistence tests | Reopen an existing profile after password rotation/recovery | Automated coverage present |
| Document library | Ingestion, bounded search, encrypted SQLite migration/restart/tamper tests | Restore documents from a portable profile | Automated coverage present |
| Agents and shared tasks | Permission, task concurrency, encrypted migration/restart tests | Verify owner-only control in integrated app | Automated coverage present |
| Credential vault | Encrypted vault and redaction tests | Backup/restore a test credential and confirm explicit lookup only | Automated coverage present |
| Full-profile backup | Section checksum, owner binding, wrong password and tamper tests | Create backup from Android UI and inspect both physical copies | Automated coverage present; hardware pending |
| Full-profile restore | Preview token, explicit approval, live HTTP integration and rollback tests across memory/documents/vault (run `50303193314`: 261 tests passed, one skip) | Restore to a clean second device and verify every section | Automated PASS; device acceptance pending |
| USB primary storage | SAF write/read-back checksum and no-overwrite code | Disconnect/reconnect during copy; test read-only media and permission loss | Manual hardware acceptance pending |
| Secondary storage | Separate SAF tree and read-back checksum | Use a different physical drive, then restore from it | Manual hardware acceptance pending |
| Offline queue | Restart, optimistic version and conflict-resolution tests | Resolve a real two-device conflict | Local queue tests present; live transport not implemented |
| Android app | Batch 10 CI run `50303844306`: Android Gradle `assembleDebug` PASS on the current Batch 10 branch head | Install, launch, permissions, screen-size and storage tests on supported phone | Build PASS; physical-device acceptance pending |
| Windows PC | PyInstaller one-folder package and packaged localhost health smoke test passed in CI run `50302754361`; unsigned artifact uploaded | Install/uninstall and run on supported Windows version | Package + localhost smoke PASS; device smoke test pending |
| Performance | Host-side encrypted-store/full-profile benchmark passed in CI run `50303590090`; baseline JSON uploaded with unsigned Windows artifact | Startup, memory, backup/restore and inference timing on Android/Windows | Host baseline PASS; device profiling not started |
| Release package integrity | Deterministic SHA-256 manifest, file inventory, tamper and path-validation tests; Windows build creates and verifies manifest | Verify downloaded package manifest and checksum on target PC | Implementation and Windows build-time verification passed in run `50310092841` |
| Release/rollback | Draft rollback plan added in `docs/release/ROLLBACK_PLAN.md` | Install previous stable build and restore verified backup | Plan drafted; rollback drill not run |

## Latest integrated CI evidence

- Current Batch 10 branch-head push run `50310092841` at commit `3a84c36f4ae7ad879651f28b1b987708cad844a7`: all three jobs completed successfully — unit tests/JavaScript syntax, Android debug APK build, and Windows package + benchmark + artifact upload.
- Python unittest suite: 271 tests passed; one POSIX FIFO-only test skipped on Windows.
- Deterministic release manifest generation and verification passed during the Windows package build. The package remains unsigned and unreleased.
- The Windows executable is unsigned and remains a test artifact, not a production release.

## Automated evidence

- Python unittest suite: `python -m unittest discover -s tests -v`.
- Web JavaScript syntax: `node --check web/app.js`.
- Android debug build: `gradle -p android assembleDebug`.
- CI runs must be tied to the exact immutable commit SHA in the final report.

## Manual evidence record template

For each manual run, record:
- Date and local time.
- Device model, OS version and app commit/build.
- Storage provider and whether the secondary device is physically separate.
- Test case and exact steps performed.
- Expected and observed result.
- Backup file SHA-256 before and after copy/restore.
- Whether any data was lost, duplicated, exposed or left in an incomplete state.
- Owner acceptance decision.

## Release rule

Do not publish a production package while any critical/high security test is failing, any profile section is missing from restore, recovery cannot be completed, or USB/secondary-backup acceptance is unverified.


## Cross-batch coding audit — latest CI PASS

- Added bounded model-runtime response reads, remote HTTPS enforcement and truthful model readiness reporting.
- Disabled owner-facing and agent-facing test execution until a real OS sandbox is implemented.
- Added deterministic Windows package SHA-256 manifest generation and verification; the manifest explicitly labels the artifact as unreleased.
- Run `50310092841` passed on the exact branch-head commit listed above.
