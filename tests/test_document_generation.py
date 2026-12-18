import tempfile
import unittest
from pathlib import Path

from core.documents import (
    DocumentGenerationError, DocumentGenerator, DocumentIngestor, DocumentWorkspace,
)


class DocumentGenerationTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.workspace = DocumentWorkspace(Path(self.temp.name) / "workspace")
        self.generator = DocumentGenerator(self.workspace)
        self.ingestor = DocumentIngestor(self.workspace)

    def tearDown(self):
        self.temp.cleanup()

    def test_generate_text_and_markdown(self):
        text = self.generator.generate("reports/summary.txt", "Delta summary")
        markdown = self.generator.generate("reports/summary.md", "# Delta")
        self.assertEqual(text["media_type"], "text/plain")
        self.assertEqual(markdown["media_type"], "text/markdown")
        self.assertEqual(self.workspace.read_text("reports/summary.txt"), "Delta summary")
        self.assertEqual(self.workspace.read_text("reports/summary.md"), "# Delta")

    def test_generate_docx_and_reingest_text(self):
        result = self.generator.generate("reports/summary.docx", "Delta report\nSecond paragraph")
        self.assertTrue(result["generated"])
        document = self.ingestor.ingest("reports/summary.docx")
        self.assertIn("Delta report", document.text)
        self.assertIn("Second paragraph", document.text)

    def test_existing_file_is_not_overwritten_without_approval(self):
        self.generator.generate("summary.txt", "original")
        with self.assertRaises(DocumentGenerationError):
            self.generator.generate("summary.txt", "replacement")
        self.assertEqual(self.workspace.read_text("summary.txt"), "original")

    def test_overwrite_requires_explicit_flag_and_changes_content(self):
        self.generator.generate("summary.txt", "original")
        self.generator.generate("summary.txt", "replacement", allow_overwrite=True)
        self.assertEqual(self.workspace.read_text("summary.txt"), "replacement")

    def test_unsupported_extension_and_oversized_content_are_rejected(self):
        with self.assertRaises(DocumentGenerationError):
            self.generator.generate("summary.pdf", "not supported")
        with self.assertRaises(DocumentGenerationError):
            self.generator.generate("large.txt", "x" * 256001)


if __name__ == "__main__":
    unittest.main()
