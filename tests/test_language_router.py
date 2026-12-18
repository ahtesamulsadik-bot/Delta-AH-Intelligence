import unittest

from core.language_router import (
    detect_input_language,
    language_instruction,
)

class LanguageRouterTests(unittest.TestCase):
    def test_bengali_script(self):
        self.assertEqual(detect_input_language("আমি বাংলায় কথা বলি"), "bn")

    def test_romanized_bangla(self):
        self.assertEqual(detect_input_language("Ami valo achi"), "banglish")

    def test_english(self):
        self.assertEqual(detect_input_language("How are you today?"), "en")

    def test_response_modes(self):
        for mode in ("auto", "bn", "en", "banglish"):
            self.assertTrue(language_instruction(mode))

    def test_invalid_mode_rejected(self):
        with self.assertRaises(ValueError):
            language_instruction("unknown")

if __name__ == "__main__":
    unittest.main()
