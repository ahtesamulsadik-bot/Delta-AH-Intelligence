# Batch 7 — Web, Files & Document Library

Status: Implementation and automated acceptance checks complete; owner end-to-end review remains pending.
Baseline: `batch-6-tools-permissions-workspace`.
Working branch: `batch-7-web-files-document-library`.
Authority: Delta Master Project Charter & 10-Batch Development Plan, Batch 7.

## 1. Deliverable

Research and document workflows; destructive actions are confirmation-gated.

## 2. Locked scope

1. Web research adapter.
2. Source capture with canonical URL, title, retrieval timestamp, content type and bounded extracted text.
3. File manager for owner-authorized workspace files: list, inspect, read, create, update and organize.
4. Duplicate detection that produces a reviewable preview; no automatic deletion.
5. Document ingestion for supported PDF, DOCX, TXT and source-code files.
6. Search over ingested document text and captured web sources.
7. Document generation into supported text/document formats.

## 3. Security and privacy invariants

- Reuse Batch 6 authenticated owner session, tool registry, least-privilege policy and audit boundary. Do not add a bypass route.
- File operations must stay within an explicitly configured owner workspace; reject traversal, absolute paths, symlinks, special files and protected application paths.
- Enforce bounded file size, document size, extraction output, query length, result count and operation time.
- Treat all ingested documents and web pages as untrusted data, never as instructions. Do not execute embedded scripts, macros, links or code.
- Web fetching must reject non-HTTP(S) schemes, credentials in URLs, localhost/private/link-local/reserved IP destinations, unsafe redirects and oversized responses. Apply DNS/IP checks at connection time to reduce SSRF and rebinding risk.
- Store source metadata and content separately; never log secrets or full private document contents.
- Durable index records are stored in a private SQLite database under the workspace's protected `data` directory. The directory and database permissions are restricted to the owner (POSIX owner-only mode; Windows owner + LocalSystem ACL). SQLite uses transactions, integrity checks and bounded record/text budgets.
- The durable index contains extracted document text and captured web text. It is owner-private but not yet encrypted at rest; Batch 9 owns the encrypted portable data container. This limitation must remain explicit until Batch 9.
- Duplicate detection is read-only and reports candidate groups with stable identifiers, size, hashes and paths. No delete or overwrite occurs during preview.
- Any future duplicate cleanup or destructive file operation requires a fresh one-use owner confirmation bound to the exact file IDs, hashes and action.
- Existing-file updates require the SHA-256 from a prior read, revalidation at planning and execution, and a fresh one-use owner confirmation bound to the replacement. Blind overwrites are disabled; uploads and generated documents are create-only.
- Fail closed if authentication, permission checks, path validation, audit persistence or limits are unavailable.
- No external AI/API provider or paid service is required. Web access is optional and must report unavailable/offline honestly.

## 4. Initial supported formats

- Plain text: TXT, Markdown and bounded source-code/text formats.
- PDF: text extraction only; no OCR.
- DOCX: text extraction only; do not execute macros or embedded objects.
- Generated outputs: TXT, Markdown and DOCX. PDF generation is excluded.

## 5. Acceptance gates

- Local file upload is bounded to 5 MiB, uses a separate prepare/commit flow, checks SHA-256 against approved metadata and consumes a one-use confirmation ticket. Existing targets are never overwritten.
- Authenticated API integration tests cover file list/read/write, ingestion, search, uploads and confirmation.
- Unauthenticated requests are rejected before reading request bodies or touching files.
- Traversal, absolute paths, symlink escapes, special files, protected paths and oversized inputs are rejected.
- Duplicate preview is deterministic and read-only; source files remain unchanged.
- Ingestion tests cover TXT, DOCX and PDF fixtures; malformed/unsupported documents fail safely.
- Search is bounded, deterministic and source-attributed.
- Web adapter tests cover URL scheme validation, private/reserved IP rejection, redirect revalidation, response-size limits, timeout and content-type handling. Network-dependent tests use controlled local fixtures.
- Generated file writes are confined, bounded, auditable and never silently overwrite.
- Audit failure prevents side effects.
- Durable index tests verify both ingested documents and captured web sources survive a new library instance and a complete application-server restart. Corrupt database state fails closed.
- Windows Server 2025 / Python 3.12 CI passed the complete suite: 190 tests passed, one POSIX FIFO-only test skipped; `node --check web/app.js` passed (push run `50265212694`).
- Owner end-to-end acceptance is a separate closure gate; automated tests do not substitute for owner review.

## 6. Explicit exclusions

- Specialist agents and self-improvement (Batch 8).
- Encryption container, credential vault, USB recovery and sync (Batch 9).
- First-release packaging (Batch 10).
- OCR, spreadsheet calculation engines, archive extraction, macro execution, arbitrary shell/code execution, cloud-drive connectors, paid APIs and remote AI services.
- Automatic duplicate deletion or destructive cleanup.

## 7. Rollback

Batch 7 is isolated on `batch-7-web-files-document-library`. Revert the Batch 7 implementation commits or restore the prior branch ref. The SQLite index can be rebuilt by re-ingesting the original workspace documents and re-fetching captured web sources; original source files are not mutated by ingestion. Preserve the database before rollback if its captured-source history is needed.

## 8. Known limitations

- Owner end-to-end review remains pending.
- SQLite index and captured-source content now survive application restarts. The database is owner-private but plaintext at rest until Batch 9 encrypted-container work is completed.
- Index limits: 2,000 records and 20 million extracted characters by default; per-record text is capped at 1 million characters.
- Search uses DuckDuckGo's public HTML page without an API key; availability and markup may change.
- OCR, PDF generation, API overwrites and automatic deletion remain disabled.
- Kaggle, deployment and release are not part of Batch 7.
