$ErrorActionPreference = "Stop"

$RepoRoot = Split-Path -Parent $PSScriptRoot
Set-Location $RepoRoot

python --version
python -m pip install --upgrade pip
python -m pip install -r requirements-windows-package.txt

$PyInstallerArgs = @(
    "--noconfirm",
    "--clean",
    "--onedir",
    "--name", "Delta",
    "--distpath", "dist/windows",
    "--workpath", "build/pyinstaller",
    "--add-data", "web;web",
    "--add-data", "config;config",
    "--add-data", "scripts/validate_memory_record.py;scripts",
    "--add-data", "scripts/validate_memory_export_manifest.py;scripts",
    "--collect-submodules", "core",
    "--collect-all", "cryptography",
    "run_app.py"
)
python -m PyInstaller @PyInstallerArgs

$Executable = Join-Path $RepoRoot "dist/windows/Delta/Delta.exe"
if (-not (Test-Path $Executable -PathType Leaf)) {
    throw "Delta.exe was not created."
}

$PreviousLocalAppData = $env:LOCALAPPDATA
$SmokeRoot = if ($env:RUNNER_TEMP) { $env:RUNNER_TEMP } else { $env:TEMP }
$env:LOCALAPPDATA = Join-Path $SmokeRoot "DeltaSmoke"
$SmokeProcess = $null
$SmokeStdout = Join-Path $SmokeRoot "delta-smoke.stdout.log"
$SmokeStderr = Join-Path $SmokeRoot "delta-smoke.stderr.log"
try {
    $SmokeProcess = Start-Process -FilePath $Executable -WorkingDirectory (Split-Path $Executable) -PassThru -WindowStyle Hidden -RedirectStandardOutput $SmokeStdout -RedirectStandardError $SmokeStderr
    $Ready = $false
    for ($Attempt = 0; $Attempt -lt 30; $Attempt++) {
        $SmokeProcess.Refresh()
        if ($SmokeProcess.HasExited) {
            $Out = if (Test-Path $SmokeStdout) { Get-Content $SmokeStdout -Raw } else { "" }
            $Err = if (Test-Path $SmokeStderr) { Get-Content $SmokeStderr -Raw } else { "" }
            throw "Delta.exe exited before the local health endpoint became ready. STDOUT: $Out STDERR: $Err"
        }
        try {
            $Health = Invoke-RestMethod -Uri "http://127.0.0.1:8765/api/v1/health" -TimeoutSec 2
            if ($Health) {
                $Ready = $true
                break
            }
        } catch {
            Start-Sleep -Seconds 1
        }
    }
    if (-not $Ready) {
        throw "Packaged Delta did not expose the localhost health endpoint."
    }
    Write-Host "WINDOWS PACKAGE SMOKE TEST: PASS"
} finally {
    if ($null -ne $SmokeProcess) {
        $SmokeProcess.Refresh()
        if (-not $SmokeProcess.HasExited) {
            Stop-Process -Id $SmokeProcess.Id -Force
        }
    }
    $env:LOCALAPPDATA = $PreviousLocalAppData
}

$CommitSha = $env:GITHUB_SHA
if (-not $CommitSha) {
    $CommitSha = (git rev-parse HEAD).Trim()
}
python scripts/release_manifest.py --root (Join-Path $RepoRoot "dist/windows/Delta") --version "1.0.0" --commit $CommitSha --artifact-type unsigned-test
if ($LASTEXITCODE -ne 0) {
    throw "Delta package manifest creation or verification failed."
}

$Hash = Get-FileHash -Algorithm SHA256 $Executable
$Manifest = Join-Path $RepoRoot "dist/windows/Delta/release-manifest.json"
$ManifestHash = Get-FileHash -Algorithm SHA256 $Manifest
Write-Host "WINDOWS PACKAGE BUILD: SUCCESS"
Write-Host "Executable: $Executable"
Write-Host "SHA256: $($Hash.Hash)"
Write-Host "Manifest: $Manifest"
Write-Host "Manifest SHA256: $($ManifestHash.Hash)"
