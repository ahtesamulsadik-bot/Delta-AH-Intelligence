import io
import tempfile
import unittest
import zipfile
from pathlib import Path
from pypdf import PdfWriter

from core.documents import (
    DocumentIngestionError, DocumentIngestor, DocumentLibrary,
    DocumentSearchError, DocumentWorkspace,
)


def make_docx(text):
    xml = (
        '<?xml version="1.0" encoding="UTF-8"?>'
        '<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">'
        '<w:body><w:p><w:r><w:t>' + text +
        '</w:t></w:r></w:p></w:body></w:document>'
    )
    output = io.BytesIO()
    with zipfile.ZipFile(output, "w", zipfile.ZIP_DEFLATED) as archive:
        archive.writestr("[Content_Types].xml", "<Types/>")
        archive.writestr("word/document.xml", xml)
    return output.getvalue()


class DocumentIngestionTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.workspace = DocumentWorkspace(Path(self.temp.name) / "workspace")
        self.ingestor = DocumentIngestor(self.workspace)

    def tearDown(self):
        self.temp.cleanup()

    def test_ingest_utf8_text(self):
        self.workspace.write_text("notes.txt", "Delta research notes\nBangla: বাংলা")
        document = self.ingestor.ingest("notes.txt")
        self.assertEqual(document.title, "notes.txt")
        self.assertIn("Delta research notes", document.text)
        self.assertIn("বাংলা", document.text)
        self.assertEqual(document.media_type, "text/plain")
        self.assertEqual(len(document.sha256), 64)

    def test_ingest_docx_text_without_executing_embedded_content(self):
        self.workspace.write_bytes("report.docx", make_docx("Quarterly report text"))
        document = self.ingestor.ingest("report.docx")
        self.assertEqual(document.media_type,
                         "application/vnd.openxmlformats-officedocument.wordprocessingml.document")
        self.assertEqual(document.text, "Quarterly report text")

    def test_valid_pdf_is_ingested_with_bounded_text_extraction(self):
        writer = PdfWriter()
        writer.add_blank_page(width=72, height=72)
        output = io.BytesIO()
        writer.write(output)
        self.workspace.write_bytes("blank.pdf", output.getvalue())
        document = self.ingestor.ingest("blank.pdf")
        self.assertEqual(document.media_type, "application/pdf")
        self.assertEqual(document.text, "")

    def test_encrypted_pdf_is_rejected(self):
        writer = PdfWriter()
        writer.add_blank_page(width=72, height=72)
        writer.encrypt("owner-password")
        output = io.BytesIO()
        writer.write(output)
        self.workspace.write_bytes("encrypted.pdf", output.getvalue())
        with self.assertRaises(DocumentIngestionError):
            self.ingestor.ingest("encrypted.pdf")

    def test_invalid_docx_is_rejected(self):
        self.workspace.write_bytes("broken.docx", b"not a zip")
        with self.assertRaises(DocumentIngestionError):
            self.ingestor.ingest("broken.docx")

    def test_unsupported_extension_is_rejected(self):
        self.workspace.write_bytes("archive.zip", b"PK")
        with self.assertRaises(DocumentIngestionError):
            self.ingestor.ingest("archive.zip")

    def test_invalid_utf8_text_is_rejected(self):
        self.workspace.write_bytes("bad.txt", b"\xff\xfe\xfa")
        with self.assertRaises(DocumentIngestionError):
            self.ingestor.ingest("bad.txt")

    def test_ingestion_rejects_protected_path(self):
        with self.assertRaises(DocumentIngestionError):
            self.ingestor.ingest("../private.txt")

    def test_pdf_support_requires_parser_and_rejects_malformed_file(self):
        self.workspace.write_bytes("bad.pdf", b"%PDF-not-valid")
        with self.assertRaises(DocumentIngestionError):
            self.ingestor.ingest("bad.pdf")


class DocumentLibraryTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.library = DocumentLibrary(max_records=3)

    def tearDown(self):
        self.temp.cleanup()

    def test_add_and_search_documents(self):
        class Doc:
            source_id = "doc-1"
            title = "Delta Architecture"
            text = "The Delta architecture includes secure document search."
            path = "docs/architecture.txt"

        self.library.add_document(Doc())
        results = self.library.search("secure document")
        self.assertEqual(len(results), 1)
        self.assertEqual(results[0]["source_id"], "doc-1")
        self.assertEqual(results[0]["source_kind"], "document")
        self.assertIn("secure document", results[0]["snippet"])

    def test_add_and_search_captured_web_sources(self):
        self.library.add_source(
            source_id="web-1", title="Official Documentation",
            text="Reference guide for Python documentation.",
            url="https://example.org/guide",
        )
        result = self.library.search("Python reference")[0]
        self.assertEqual(result["source_kind"], "web_source")
        self.assertEqual(result["url"], "https://example.org/guide")

    def test_duplicate_source_id_updates_existing_record(self):
        self.library.add_source(source_id="web-1", title="First", text="alpha",
                                url="https://example.org/1")
        self.library.add_source(source_id="web-1", title="Second", text="beta",
                                url="https://example.org/2")
        self.assertEqual(len(self.library), 1)
        self.assertEqual(self.library.search("beta")[0]["title"], "Second")

    def test_capacity_and_query_limits(self):
        for index in range(3):
            self.library.add_source(source_id=f"src-{index}", title="Title",
                                    text="content", url=f"https://example.org/{index}")
        with self.assertRaises(DocumentSearchError):
            self.library.add_source(source_id="fourth", title="Title", text="x",
                                    url="https://example.org/4")
        for query in ("", "   ", "x" * 513):
            with self.assertRaises(DocumentSearchError):
                self.library.search(query)
        with self.assertRaises(DocumentSearchError):
            self.library.search("content", limit=21)

    def test_total_text_budget_is_enforced_and_updates_are_accounted(self):
        library = DocumentLibrary(max_records=3, max_total_chars=8)
        library.add_source(source_id="one", title="One", text="123456", url="https://example.org/1")
        library.add_source(source_id="one", title="One", text="123", url="https://example.org/1")
        library.add_source(source_id="two", title="Two", text="12345", url="https://example.org/2")
        with self.assertRaises(DocumentSearchError):
            library.add_source(source_id="three", title="Three", text="x", url="https://example.org/3")

    def test_no_match_returns_empty_results(self):
        self.library.add_source(source_id="web-1", title="Docs", text="alpha beta",
                                url="https://example.org")
        self.assertEqual(self.library.search("unrelated"), [])


    def test_document_and_web_records_survive_library_restart(self):
        database = Path(self.temp.name) / "private-data" / "library.sqlite3"
        library = DocumentLibrary(storage_path=database)

        class Doc:
            source_id = "persistent-doc-1"
            title = "Persistent Delta Notes"
            text = "durable document content survives restart"
            path = "notes/persistent.txt"

        library.add_document(Doc())
        library.add_source(
            source_id="persistent-web-1", title="Persistent Web Source",
            text="captured web source survives restart",
            url="https://example.org/persistent", captured_at=123.5,
        )
        self.assertEqual(len(library), 2)
        self.assertTrue(database.is_file())

        reopened = DocumentLibrary(storage_path=database)
        self.assertEqual(len(reopened), 2)
        doc_result = reopened.search("durable document")[0]
        self.assertEqual(doc_result["source_id"], "persistent-doc-1")
        self.assertEqual(doc_result["path"], "notes/persistent.txt")
        web_result = reopened.search("captured web")[0]
        self.assertEqual(web_result["source_id"], "persistent-web-1")
        self.assertEqual(web_result["url"], "https://example.org/persistent")
        self.assertEqual(web_result["captured_at"], 123.5)

    def test_persistent_library_rejects_corrupt_database(self):
        database = Path(self.temp.name) / "private-data" / "library.sqlite3"
        database.parent.mkdir(parents=True)
        database.write_bytes(b"not a sqlite database")
        with self.assertRaises(DocumentSearchError):
            DocumentLibrary(storage_path=database)



if __name__ == "__main__":
    unittest.main()
