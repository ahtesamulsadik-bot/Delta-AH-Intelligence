# Delta package activation and rollback

This helper adds a verified directory-slot deployment workflow for portable packages.
It is software-side rollback support, not a signed installer or a substitute for device
acceptance testing.

## Layout

The deployment root contains:
- `candidate/`: newly extracted package; must contain a valid `release-manifest.json`.
- `current/`: active package.
- `previous/`: last active package retained for rollback.

## Windows procedure

1. Stop Delta completely before changing package directories (Windows may lock running files).
2. Extract the new unsigned package into `candidate`.
3. Run `python scripts/package_rollback.py activate --root "C:\\AH-Delta"`.
4. If the new build fails acceptance, stop Delta and run
   `python scripts/package_rollback.py rollback --root "C:\\AH-Delta"`.
5. After an interrupted operation, run
   `python scripts/package_rollback.py recover --root "C:\\AH-Delta"`
   before attempting another activation.

Every slot is verified against its manifest before it is activated. The helper refuses
symlink slots, invalid manifests, an existing recovery journal and unverified rollback
targets. The journal allows deterministic recovery from the directory-rename windows.
Keep the deployment root on one local filesystem; cross-volume moves are not supported.

## Limits

- The package remains unsigned and is not production-released.
- This helper does not stop processes, install Windows services, update Android APKs,
  bypass Android package-signature/downgrade rules, or migrate user data.
- Android application rollback remains constrained by package signing/version rules
  and needs a separate owner-tested upgrade/restore path.
- A physical Windows rollback drill is still required before release.
