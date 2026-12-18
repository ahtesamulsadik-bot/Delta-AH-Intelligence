# Delta — AH Intelligence

**Owner:** AH SaDiK  
**Creator:** AH Intelligence

Delta is a cross-platform personal AI assistant and agent system.

## Project principles
- Owner-controlled AI and data.
- Android and PC support.
- Online, Offline and Auto operating modes.
- Bangla, Banglish and English communication.
- Encrypted personal data and credential storage.
- Permission-controlled tools and agents.
- Versioned improvements with owner approval.
- Free and open-source-first infrastructure.

## Primary model candidate
Qwen3-30B-A3B — pending feasibility and license verification.

## Development roadmap
Exactly 10 batches, followed by integration, security review and release testing.

## Current development status

- Batch 6 — Tools, Permissions & Coding Workspace: implementation complete; Windows CI passed 127 tests. Owner end-to-end acceptance remains pending, so it has not been merged to `main`.
- Batch 7 — Web, Files & Document Library: implementation in progress on `batch-7-web-files-document-library`.
- Current Batch 7 capabilities: authenticated workspace file create/read/hash-guarded update/move, confirmed local uploads, read-only duplicate preview, PDF/DOCX/TXT ingestion, document search, TXT/Markdown/DOCX generation, public web search and URL source capture.
- Latest Batch 7 Windows CI passed 187 tests (one platform-specific skip) and the UI JavaScript syntax check. Owner workflow acceptance and durable document-library validation remain pending.
- The model/runtime, Android/PC device acceptance, USB portability and first release remain separate project gates.

See [Project Status](docs/PROJECT_STATUS.md) and [Batch 7 Scope & Acceptance](docs/web/BATCH_7_SCOPE_AND_ACCEPTANCE.md).
