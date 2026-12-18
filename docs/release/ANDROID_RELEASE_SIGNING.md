# Android Release Signing Setup

Status: workflow and Gradle signing support are implemented; owner signing secrets are not yet configured.

## Security rules

- The release keystore must be created and retained by the owner.
- Never commit the keystore, passwords, or Base64 keystore contents to Git.
- Do not upload the keystore as a workflow artifact or send it in chat.
- Keep at least two secure offline copies of the keystore and its passwords. Losing the keystore prevents signing compatible future updates.
- The CI release job only builds and publishes the signed APK when all four repository secrets exist.

## Create the owner keystore in Termux

Run this in a private folder on the owner's phone. Choose strong passwords and keep them private:

```bash
mkdir -p ~/delta-signing
cd ~/delta-signing
keytool -genkeypair -v -keystore delta-release.jks -alias delta-release -keyalg RSA -keysize 4096 -validity 10000
```

The command prompts for the keystore password, key password, and certificate details. Do not paste passwords into a command line or chat. For simplicity, use the same strong password for the keystore and key when prompted, and record it securely.

Create the Base64 value without line breaks:

```bash
base64 -w 0 delta-release.jks > delta-release.jks.base64
```

The Base64 file is just another copy of the private signing key. Do not share it publicly or commit it.

## Add four GitHub Actions repository secrets

Open the repository Settings → Secrets and variables → Actions → New repository secret. Add:

| Secret name | Value |
|---|---|
| `DELTA_ANDROID_KEYSTORE_BASE64` | Entire one-line content of `delta-release.jks.base64` |
| `DELTA_ANDROID_KEYSTORE_PASSWORD` | Keystore password |
| `DELTA_ANDROID_KEY_ALIAS` | `delta-release` |
| `DELTA_ANDROID_KEY_PASSWORD` | Key password |

Paste secret values directly into GitHub's secret form only. Never put them in an issue, pull request, workflow file, or chat.

## Build and verify

After all four secrets are configured, run the `Delta Python Tests` workflow using the `Run workflow` action on branch `batch-10-integration-qa-first-release`. The `android-release` job will:

1. Restore the keystore into the runner's temporary directory.
2. Build `assembleRelease`.
3. Verify the APK signature with Android `apksigner`.
4. Generate a SHA-256 checksum.
5. Upload `delta-android-signed-release` for 30 days.

The release APK is not considered ready until the signed artifact exists, signature verification passes, and device-level acceptance is completed. The debug variant is compiled only as a CI check and is not published as an installable artifact.
