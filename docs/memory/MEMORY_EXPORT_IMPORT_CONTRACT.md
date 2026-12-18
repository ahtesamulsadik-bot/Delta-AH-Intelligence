# Delta Memory Export / Import Contract

Version: 1.0.0
Status: Design contract

## 1. Purpose

Define a portable, verifiable and encrypted format for exporting
and importing Delta memory records across devices and installations.

This contract defines requirements. It does not claim that a
production export/import engine has been implemented.

## 2. Export package

A memory export package contains:

- A manifest describing the export.
- A records data file containing exported memory records.
- Encryption applied to the complete package.
- Integrity metadata for the records data file.

The manifest is stored inside the encrypted package. The package
must not expose private memory records in plaintext.

## 3. Manifest fields

Required fields:

- format: delta-memory-export
- format_version: export format version
- schema_version: memory record schema version
- export_id: unique export identifier
- exported_at: ISO 8601 timestamp
- owner_id: owner identity reference
- record_count: number of exported records
- records_path: relative path to the records file
- records_sha256: SHA-256 digest of the exact records-file bytes
- encryption: encryption metadata

The manifest must not contain passwords, encryption keys,
recovery secrets, access tokens or credential-vault contents.

## 4. Encryption requirements

- Encryption is mandatory for persistent export packages.
- Use an established authenticated-encryption implementation.
- Do not implement cryptographic primitives manually.
- Derive or obtain keys using an established secure key-management
  design.
- Never store the decryption key or password in the package.
- Keep recovery material separate from the export package.
- Reject packages that claim to be unencrypted.
- Do not expose decrypted records in logs or diagnostic output.

The exact cryptographic suite and KDF parameters must be selected
and reviewed during implementation.

## 5. Export workflow

1. Authenticate the owner.
2. Show the export scope and record count.
3. Exclude credentials and prohibited sensitive material.
4. Validate every selected memory record.
5. Create a consistent export snapshot.
6. Serialize records using the declared schema version.
7. Calculate SHA-256 over the exact records-file bytes.
8. Create the manifest.
9. Encrypt the complete package.
10. Verify the resulting package before reporting success.

Export must not modify or delete the original memory records.

## 6. Import workflow

1. Authenticate the owner.
2. Request the required decryption authorization.
3. Decrypt into a restricted temporary staging area.
4. Validate package format and manifest.
5. Validate the records-file checksum.
6. Validate every record against its supported schema.
7. Verify owner identity compatibility.
8. Detect duplicate IDs and conflicting versions.
9. Display an import preview.
10. Require owner approval before applying changes.
11. Apply accepted changes transactionally.
12. Record an audit event without logging private record contents.

Temporary decrypted data must be protected and securely cleaned up
according to the platform's supported storage guarantees.

## 7. Conflict policy

- Never silently overwrite an existing record.
- Never silently merge conflicting content.
- Identical record IDs and versions may be classified as duplicates.
- Different versions require conflict review.
- Records belonging to another owner must be rejected unless an
  explicitly designed owner-transfer process authorizes them.
- Import must support a dry-run that makes no persistent changes.

## 8. Integrity and compatibility

- SHA-256 is used to detect changes to the records file.
- Authenticated encryption protects package confidentiality and
  authenticity.
- A checksum alone is not proof of authenticity.
- Unsupported format or schema versions must be rejected safely.
- Preserve source metadata and record provenance.
- Import must not silently discard unknown data.

## 9. Failure handling

If decryption, validation, checksum verification, owner matching
or conflict review fails, no persistent memory changes may occur.

Import should be atomic: either all approved changes are committed,
or none are committed.

## 10. Privacy and audit

Audit metadata may include operation ID, timestamp, result,
record count and owner reference.

Audit logs must not contain passwords, keys, tokens or complete
private memory contents.

## 11. Implementation boundary

This contract does not implement encryption, archive creation,
database transactions, cross-device synchronization or recovery.

Those require separately tested implementation components.
