# Delta First-Release Testing Log

Date: 2026-12-19
Base commit: c4e2283e0752e7cda810eed5046a22816e210a62
Testing branch: testing/first-release-acceptance

## Test sequence and current evidence

### Step 1 — Repository and CI baseline audit

- Confirmed `main` and `testing/first-release-acceptance` both pointed to base commit `c4e2283e0752e7cda810eed5046a22816e210a62` at audit start.
- No push-triggered workflow run exists for the merge commit on `main`.
- `.github/workflows/delta-tests.yml` has a `pull_request` trigger targeting `main`, but its `push.branches` list omits both `main` and `testing/first-release-acceptance`.
- The workflow currently runs Python unittest discovery, JavaScript syntax validation, Android `assembleDebug`, and a preserved Windows package job.
- The repository has 41 Python test modules under `tests/`.
- Android source tree currently contains `src/main` only; no `src/test` or `src/androidTest` tree was found. Android CI is therefore a compile/package check, not automated UI/device acceptance.
- `docs/release/QA_TEST_MATRIX.md` and `docs/release/ANDROID_FIRST_RELEASE_AUDIT_2026-12-19.md` contain pre-merge statements that PR #5 is unmerged and that the Android remote gateway adapter is absent. Those statements conflict with the current merged main state and must be reconciled in a documentation pass. This is a documentation finding, not proof of live connectivity.
- Main commit `c4e2283` has no post-merge push CI run. Earlier green CI on PR head `045ba22` is pre-merge evidence and must not be described as a post-merge run.
- A separate historical workflow run on commit `f4f4ecaaa79c797f5f48c9d49445660c0b64427e` completed successfully, but it is not the current main commit and is not accepted as current-main test evidence.

## Step 1 result — automated baseline PASS

- Baseline run `50440605894` on branch commit `1d72044b41fb4bd8108aefe4011c3925e4be5060`: all three jobs passed; 321 Python tests passed with one platform-specific skip; JavaScript syntax validation, Android debug APK build and unsigned Windows package/benchmark passed.
- Patched run `50440701706` on exact head `f0964254ed367b2c8a8727471a6ab2d1e1d80d91`: all three jobs passed; 323 Python tests passed with one platform-specific skip; both new redirect regression tests passed; JavaScript syntax validation, Android debug APK build and unsigned Windows package/benchmark passed.
- These runs validate code in the testing PR against the current merged main base. They do not establish physical-device, real-model, or USB hardware acceptance.

## Step 2 result — security fix PASS in CI

- Finding: the standard Python URL opener followed HTTP redirects and forwarded the bearer Authorization header to the redirect target in a local reproduction.
- Fix: the remote Delta Gateway adapter now uses a redirect-rejecting opener. Redirects are treated as request failures; the credential is not forwarded.
- Regression tests: redirect handler rejects redirect targets; a local two-server test confirms the bearer token is not sent to the redirected server.
- Both tests passed in run `50440701706`.

## Current findings still open

- CI push trigger omits `main`; workflow update to include `main` is being prepared so post-merge pushes are tested automatically.
- Android has no `src/test` or `src/androidTest` source tree; CI Android evidence is build/package only.
- QA matrix and earlier Android-first audit contain pre-merge statements and need reconciliation.
- Physical device, Kaggle, and USB tests are outside GitHub Actions and remain pending.

## Ordered next steps

2. Run the full automated regression suite and Android/packaging CI against the current merged code.
3. Review authentication, permissions, gateway boundaries, SSRF protections, backup encryption, restore rollback, and recovery behavior at code level.
4. Review Android app lifecycle, local API boundary, remote model configuration, SAF storage and update behavior; record missing automated coverage.
5. Owner Kaggle session: verify actual Qwen GGUF load, GPU placement, real generation and telemetry.
6. Owner phone session: verify Android install, login, remote HTTPS model connection, live chat, restart and offline behavior.
7. Owner storage session: verify encrypted backup, hash before/after reconnect, restore, secondary physical medium, read-only and permission-loss handling.
8. Verify Android upgrade/recovery with non-production data.
9. Update QA/status/release documentation from observed evidence. Do not sign, publish, or release without explicit owner authorization.

## Safety / release rules

- Do not expose loopback-only Kaggle services or use an unreviewed public tunnel.
- Do not place tokens, passwords, recovery codes or signing secrets in Git.
- Do not claim real inference, physical Android acceptance, encrypted USB recovery or Android rollback from unit tests or build success.
- Keep all testing changes on this branch until review and CI pass. No release or signing action is authorized by this log.
