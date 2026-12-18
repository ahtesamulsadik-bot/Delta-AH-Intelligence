"""Bounded, non-executing text extraction for Batch 7 document ingestion."""
from __future__ import annotations

from dataclasses import dataclass
import hashlib
import io
import re
import zipfile
from xml.etree import ElementTree

from core.documents.workspace import DocumentWorkspace, DocumentWorkspaceError


MAX_DOCUMENT_BYTES = 10 * 1024 * 1024
MAX_EXTRACTED_CHARS = 1_000_000
MAX_DOCX_ENTRIES = 256
MAX_DOCX_EXPANDED_BYTES = 20 * 1024 * 1024
MAX_PDF_PAGES = 200

TEXT_EXTENSIONS = {
    ".txt", ".md", ".markdown", ".rst", ".py", ".js", ".jsx", ".ts",
    ".tsx", ".json", ".yaml", ".yml", ".toml", ".ini", ".cfg", ".log",
    ".csv", ".xml", ".html", ".htm", ".css", ".kt", ".java", ".c", ".h",
    ".cpp", ".hpp", ".rs", ".go", ".sh", ".bat", ".ps1", ".sql",
}
DOCX_NS = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"


class DocumentIngestionError(RuntimeError):
    """Raised when a document is unsupported, malformed or exceeds limits."""


@dataclass(frozen=True)
class IngestedDocument:
    source_id: str
    path: str
    title: str
    media_type: str
    size: int
    sha256: str
    text: str


def _normalize_text(value: str) -> str:
    value = value.replace("\x00", "")
    value = re.sub(r"\r\n?", "\n", value)
    value = re.sub(r"[\t\f\v]+", " ", value)
    value = re.sub(r"\n{3,}", "\n\n", value)
    return value.strip()


def _extract_docx(data: bytes) -> str:
    try:
        with zipfile.ZipFile(io.BytesIO(data)) as archive:
            infos = archive.infolist()
            if len(infos) > MAX_DOCX_ENTRIES:
                raise DocumentIngestionError("DOCX contains too many archive entries.")
            total = 0
            for info in infos:
                if info.filename.startswith(("/", "\\")) or ".." in info.filename.split("/"):
                    raise DocumentIngestionError("DOCX contains an unsafe archive path.")
                total += info.file_size
                if total > MAX_DOCX_EXPANDED_BYTES:
                    raise DocumentIngestionError("DOCX expanded content exceeds the limit.")
                if info.compress_size and info.file_size > info.compress_size * 200:
                    raise DocumentIngestionError("DOCX compression ratio exceeds the limit.")
            try:
                xml_data = archive.read("word/document.xml")
            except KeyError:
                raise DocumentIngestionError("DOCX main document content is missing.") from None
    except DocumentIngestionError:
        raise
    except (OSError, zipfile.BadZipFile, RuntimeError):
        raise DocumentIngestionError("Invalid DOCX document.") from None

    if len(xml_data) > MAX_DOCX_EXPANDED_BYTES:
        raise DocumentIngestionError("DOCX XML exceeds the limit.")
    try:
        root = ElementTree.fromstring(xml_data)
    except ElementTree.ParseError:
        raise DocumentIngestionError("Malformed DOCX XML.") from None
    pieces = []
    total_chars = 0
    for node in root.iter(DOCX_NS + "t"):
        text = node.text or ""
        total_chars += len(text)
        if total_chars > MAX_EXTRACTED_CHARS:
            raise DocumentIngestionError("Extracted document text exceeds the limit.")
        pieces.append(text)
    return _normalize_text("\n".join(pieces))


def _extract_pdf(data: bytes) -> str:
    try:
        from pypdf import PdfReader
    except ImportError:
        raise DocumentIngestionError("PDF support requires the optional pypdf dependency.") from None
    try:
        reader = PdfReader(io.BytesIO(data), strict=True)
        if reader.is_encrypted:
            raise DocumentIngestionError("Encrypted PDFs are not supported for ingestion.")
        if len(reader.pages) > MAX_PDF_PAGES:
            raise DocumentIngestionError("PDF page count exceeds the limit.")
        pieces = []
        total_chars = 0
        for page in reader.pages:
            text = page.extract_text() or ""
            total_chars += len(text)
            if total_chars > MAX_EXTRACTED_CHARS:
                raise DocumentIngestionError("Extracted document text exceeds the limit.")
            pieces.append(text)
        return _normalize_text("\n".join(pieces))
    except DocumentIngestionError:
        raise
    except Exception:
        raise DocumentIngestionError("Invalid or unreadable PDF document.") from None


class DocumentIngestor:
    """Read and extract text only; never execute macros, scripts or embedded objects."""

    def __init__(
        self,
        workspace: DocumentWorkspace,
        *,
        max_document_bytes: int = MAX_DOCUMENT_BYTES,
        max_extracted_chars: int = MAX_EXTRACTED_CHARS,
    ):
        if type(max_document_bytes) is not int or not 1 <= max_document_bytes <= MAX_DOCUMENT_BYTES:
            raise ValueError("Invalid document size limit.")
        if type(max_extracted_chars) is not int or not 1 <= max_extracted_chars <= MAX_EXTRACTED_CHARS:
            raise ValueError("Invalid extracted text limit.")
        self.workspace = workspace
        self.max_document_bytes = max_document_bytes
        self.max_extracted_chars = max_extracted_chars

    def ingest(self, path: str) -> IngestedDocument:
        try:
            data = self.workspace.read_bytes(path)
        except DocumentWorkspaceError as exc:
            raise DocumentIngestionError(str(exc)) from None
        if len(data) > self.max_document_bytes:
            raise DocumentIngestionError("Document exceeds the ingestion size limit.")
        suffix = self.workspace._relative(path).suffix.casefold()
        if suffix in TEXT_EXTENSIONS:
            try:
                text = data.decode("utf-8-sig")
            except UnicodeError:
                raise DocumentIngestionError("Text document must use UTF-8 encoding.") from None
            media_type = "text/plain"
        elif suffix == ".docx":
            text = _extract_docx(data)
            media_type = "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
        elif suffix == ".pdf":
            text = _extract_pdf(data)
            media_type = "application/pdf"
        else:
            raise DocumentIngestionError("Unsupported document format.")
        text = _normalize_text(text)
        if len(text) > self.max_extracted_chars:
            raise DocumentIngestionError("Extracted document text exceeds the limit.")
        digest = hashlib.sha256(data).hexdigest()
        source_id = hashlib.sha256((path + "\n" + digest).encode("utf-8")).hexdigest()
        return IngestedDocument(
            source_id=source_id,
            path=self.workspace._relative(path).as_posix(),
            title=self.workspace._relative(path).name,
            media_type=media_type,
            size=len(data),
            sha256=digest,
            text=text,
        )
