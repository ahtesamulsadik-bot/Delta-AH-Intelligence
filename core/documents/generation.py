"""Local document generation for bounded TXT, Markdown and DOCX outputs."""
from __future__ import annotations

import io
from pathlib import Path

from core.documents.workspace import DocumentWorkspace, DocumentWorkspaceError


MAX_GENERATED_CHARS = 256_000


class DocumentGenerationError(RuntimeError):
    """Raised when a document cannot be safely generated."""


class DocumentGenerator:
    def __init__(self, workspace: DocumentWorkspace):
        self.workspace = workspace

    def generate(self, path: str, content: str, *, allow_overwrite: bool = False) -> dict:
        if not isinstance(content, str) or len(content) > MAX_GENERATED_CHARS:
            raise DocumentGenerationError("Generated content is invalid or exceeds the limit.")
        suffix = Path(path).suffix.casefold()
        if suffix in {".txt", ".md", ".markdown"}:
            payload = content.encode("utf-8")
            media_type = "text/markdown" if suffix in {".md", ".markdown"} else "text/plain"
        elif suffix == ".docx":
            try:
                from docx import Document
                document = Document()
                document.core_properties.title = Path(path).stem[:255]
                for line in content.splitlines() or [""]:
                    document.add_paragraph(line)
                buffer = io.BytesIO()
                document.save(buffer)
                payload = buffer.getvalue()
                media_type = "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
            except Exception:
                raise DocumentGenerationError("DOCX generation failed.") from None
        else:
            raise DocumentGenerationError("Only TXT, Markdown and DOCX generation are supported.")
        try:
            result = self.workspace.write_bytes(
                path, payload, allow_overwrite=allow_overwrite
            )
        except DocumentWorkspaceError as exc:
            raise DocumentGenerationError(str(exc)) from None
        return {"generated": True, "media_type": media_type, **result}
