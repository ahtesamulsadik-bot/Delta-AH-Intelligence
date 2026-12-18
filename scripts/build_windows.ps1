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
    "--collect-submodules", "core",
    "--collect-all", "cryptography",
    "run_app.py"
)
python -m PyInstaller @PyInstallerArgs

$Executable = Join-Path $RepoRoot "dist/windows/Delta/Delta.exe"
if (-not (Test-Path $Executable -PathType Leaf)) {
    throw "Delta.exe was not created."
}

$Hash = Get-FileHash -Algorithm SHA256 $Executable
Write-Host "WINDOWS PACKAGE BUILD: SUCCESS"
Write-Host "Executable: $Executable"
Write-Host "SHA256: $($Hash.Hash)"
