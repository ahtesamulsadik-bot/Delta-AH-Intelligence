import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]


class LearningReviewUiTests(unittest.TestCase):
    def test_owner_review_controls_are_present(self):
        html = (ROOT / "web" / "index.html").read_text(encoding="utf-8")
        for element_id in (
            "openLearningReview", "learningReviewPanel", "learningReviewItems",
            "learningReviewStatus", "refreshLearningReview", "backFromLearningReview",
        ):
            with self.subTest(element_id=element_id):
                self.assertIn(f'id="{element_id}"', html)

    def test_review_ui_uses_authenticated_api_and_explicit_decisions(self):
        js = (ROOT / "web" / "app.js").read_text(encoding="utf-8")
        self.assertIn('api("/api/v1/learning/review")', js)
        self.assertIn('api("/api/v1/learning/review/decision"', js)
        self.assertIn('["approve", "reject"]', js)
        self.assertIn('memory_id: item.memory_id, decision', js)

    def test_proposed_content_is_rendered_as_text_not_html(self):
        js = (ROOT / "web" / "app.js").read_text(encoding="utf-8")
        start = js.index("function renderLearningReview(items)")
        end = js.index("async function loadLearningReview()", start)
        renderer = js[start:end]
        self.assertIn("content.textContent", renderer)
        self.assertIn("evidence.textContent", renderer)
        self.assertNotIn("innerHTML", renderer)


if __name__ == "__main__":
    unittest.main()
