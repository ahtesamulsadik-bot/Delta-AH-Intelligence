"""Batch 7 document and file workflows."""

from core.documents.generation import DocumentGenerationError, DocumentGenerator
from core.documents.ingestion import DocumentIngestionError, DocumentIngestor, IngestedDocument
from core.documents.library import DocumentLibrary, DocumentSearchError
from core.documents.workspace import DocumentWorkspace, DocumentWorkspaceError
from core.documents.web_research import CapturedSource, WebResearchAdapter, WebResearchError

__all__ = [
    "DocumentGenerationError", "DocumentGenerator",
    "DocumentIngestionError", "DocumentIngestor", "IngestedDocument",
    "DocumentLibrary", "DocumentSearchError",
    "DocumentWorkspace", "DocumentWorkspaceError",
    "CapturedSource", "WebResearchAdapter", "WebResearchError",
]
