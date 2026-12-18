# Batch 7 — Web, Files & Document Library

Status: Initial implementation in progress; Windows acceptance pending.
Baseline: `batch-6-tools-permissions-workspace` at `cfb566ecda0f591e136201318e86091d9d863e26`.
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
- Web fetching must reject non-HTTP(S) schemes, credentials in URLs, localhost/private/link-local/reserved IP destinations, unsafe redirects and oversized responses. Apply DNS/IP checks at connection time to reduce SSRF and rebinding risk. Do not fetch arbitrary user-supplied local paths.
- Store source metadata and content separately; never log secrets or full private document contents.
- Duplicate detection is read-only and reports candidate groups with stable identifiers, size, hashes and paths. No delete or overwrite occurs during preview.
- Any future duplicate cleanup or destructive file operation requires a fresh one-use owner confirmation bound to the exact file IDs, hashes and action. Confirmation must be checked at execution time against current file state.
- Existing-file updates require the SHA-256 from a prior read, revalidation at planning and execution, and a fresh one-use owner confirmation bound to the replacement. Blind overwrites are disabled; uploads and generated documents are create-only.
- Fail closed if authentication, permission checks, path validation, audit persistence or limits are unavailable.
- No external AI/API provider or paid service is required. Web access is optional and must report unavailable/offline honestly.

## 4. Initial supported formats

- Plain text: TXT, Markdown and bounded source-code/text formats.
- PDF: text extraction only; no OCR in this batch unless a later scope amendment is approved.
- DOCX: text extraction only; do not execute macros or embedded objects.
- Generated outputs: TXT, Markdown and DOCX using local libraries. PDF generation is excluded from the initial implementation.

## 5. Acceptance gates

- Local file upload is bounded to 5 MiB, uses a separate prepare/commit flow, checks SHA-256 against approved metadata and consumes a one-use confirmation ticket. Existing targets are never overwritten.

- Authenticated API integration tests for file list/read/write and document search.
- Unauthenticated requests are rejected before reading request bodies or touching files.
- Traversal, absolute paths, symlink escapes, special files, protected paths and oversized inputs are rejected.
- Duplicate preview is deterministic and read-only; test that source files remain unchanged.
- Ingestion tests for TXT, DOCX and PDF fixtures; malformed/unsupported documents fail safely.
- Search tests prove bounded, deterministic retrieval and source attribution.
- Web adapter tests cover URL scheme validation, private/reserved IP rejection, redirect revalidation, response-size limits, timeout and content-type handling. Network-dependent tests must use controlled local fixtures and must not depend on arbitrary public websites.
- Generated file writes are confined, bounded, auditable and never silently overwrite; existing targets are rejected.
- Audit failure prevents side effects.
- All existing regression tests continue to pass on the selected Windows CI runner.
- Owner end-to-end acceptance before Batch 7 closure.

## 6. Explicit exclusions

- Specialist agents and self-improvement (Batch 8).
- Encryption container, credential vault, USB recovery and sync (Batch 9).
- First-release packaging (Batch 10).
- OCR, spreadsheet calculation engines, archive extraction, macro execution, arbitrary shell/code execution, cloud-drive connectors, paid APIs and remote AI services.
- Automatic duplicate deletion or destructive cleanup.

## 7. Rollback

Batch 7 is isolated on `batch-7-web-files-document-library`. Revert the Batch 7 commit(s) or restore the prior branch ref. Ingested indexes and captured-source records must be rebuildable from source files/metadata; do not mutate original documents during ingestion.

## 8. Known limitations until verified

Initial implementation includes authenticated workspace file list/read/write/move, local file upload, read-only duplicate preview, PDF/DOCX/TXT ingestion, bounded document search, TXT/Markdown/DOCX generation and query-based public web search, direct URL fetch and source capture. Search uses the public DuckDuckGo HTML page without an API key; availability and markup may change. Uploads are capped at 5 MiB and hash-bound to a one-use owner confirmation. The search index and captured source content are process-local and are lost on application restart; documents must be re-ingested and web sources re-fetched. Web search uses DuckDuckGo's public HTML interface and direct URL capture; no paid search API or API key is used. Search results are revalidated as public HTTP(S) destinations. The external HTML interface may change or become unavailable. Latest branch-head Windows CI passed: 187 tests passed (one platform-specific FIFO skip), plus `node --check web/app.js`. Owner workflow acceptance and durable-library behavior remain open. API overwrites, automatic deletion, OCR and PDF generation remain disabled.
