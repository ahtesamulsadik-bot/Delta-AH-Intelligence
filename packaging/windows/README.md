# Windows PC package (Batch 10)

The Windows build is a portable, unsigned PyInstaller one-folder package for the Delta local application API and web UI.

## Build

Requirements:
- Windows 10/11 x64
- Python 3.12 x64
- Internet access during dependency installation/build only

From PowerShell at the repository root:

```powershell
Set-ExecutionPolicy -Scope Process Bypass
.\scripts\build_windows.ps1
```

Output:
- `dist\windows\Delta\Delta.exe`
- SHA-256 is printed at the end of a successful build.

## Runtime dependencies and data

- Owner credentials and encrypted profile data are stored under the current user's `%LOCALAPPDATA%\AH Intelligence\Delta\data`, not beside the executable in Program Files.
- The package includes the Delta Python API and web UI.
- A compatible local `llama-server` process and the model files are external runtime dependencies. This package does not bundle the multi-gigabyte model or claim inference availability.
- The API binds to localhost only by default. Do not expose it on a LAN or the public internet without a separately reviewed authenticated TLS deployment design.

## Release restrictions

- This package is unsigned and is not a production release.
- Do not distribute it as a verified installer until Windows smoke tests, dependency review, malware scanning, recovery/restore tests and owner approval pass.
- A later release job must record the exact source commit, Python/PyInstaller versions, package SHA-256 and build log.
