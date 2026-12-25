import asyncio
import unittest

from core.model_gateway.android_native_adapter import (
    AndroidNativeAdapter,
    format_qwen3_chat,
)
from core.model_gateway.provider import ProviderRequestError, ProviderUnavailableError


class FakeNativeEngine:
    def __init__(self, loaded=True):
        self.loaded = loaded
        self.calls = []

    def isLoaded(self):
        return self.loaded

    def generate(self, prompt, max_tokens):
        self.calls.append((prompt, max_tokens))
        return "উত্তর"

    def countTokens(self, prompt):
        self.count_prompt = prompt
        return 17


class AndroidNativeAdapterTests(unittest.TestCase):
    def test_qwen3_chat_template_preserves_bengali_and_history(self):
        prompt = format_qwen3_chat([
            {"role": "system", "content": "বাংলায় উত্তর দাও"},
            {"role": "user", "content": "হ্যালো"},
            {"role": "assistant", "content": "হ্যালো!"},
            {"role": "user", "content": "কেমন আছ?"},
        ])
        self.assertIn("<|im_start|>system\nবাংলায় উত্তর দাও<|im_end|>\n", prompt)
        self.assertIn("<|im_start|>assistant\nহ্যালো!<|im_end|>\n", prompt)
        self.assertTrue(prompt.endswith("<|im_start|>assistant\n"))

    def test_invalid_messages_are_rejected(self):
        for messages in ([], [{"role": "tool", "content": "x"}],
                         [{"role": "user", "content": ""}],
                         [{"role": "user", "content": None}]):
            with self.subTest(messages=messages):
                with self.assertRaises(ProviderRequestError):
                    format_qwen3_chat(messages)

    def test_generate_uses_native_engine_and_clamps_output(self):
        engine = FakeNativeEngine()
        adapter = AndroidNativeAdapter(engine)
        result = asyncio.run(adapter.generate({
            "messages": [{"role": "user", "content": "হাই"}],
            "generation_options": {"temperature": 0.7},
            "max_output_tokens": 500,
        }))
        self.assertEqual(result["content"], "উত্তর")
        self.assertEqual(result["model"], "qwen3-0.6b-q4_0")
        self.assertEqual(engine.calls[0][1], 128)
        self.assertTrue(engine.calls[0][0].endswith("<|im_start|>assistant\n"))

    def test_count_tokens_uses_the_same_chat_template_as_generation(self):
        engine = FakeNativeEngine()
        adapter = AndroidNativeAdapter(engine)
        count = asyncio.run(adapter.count_tokens([
            {"role": "system", "content": "বাংলায় উত্তর দাও"},
            {"role": "user", "content": "হ্যালো"},
        ]))
        self.assertEqual(count, 17)
        self.assertIn("<|im_start|>system", engine.count_prompt)
        self.assertTrue(engine.count_prompt.endswith("<|im_start|>assistant\n"))

    def test_generation_failure_has_safe_stage_in_exception_chain(self):
        class BrokenEngine(FakeNativeEngine):
            def generate(self, prompt, max_tokens):
                raise IllegalStateException("private native details")

        class IllegalStateException(Exception):
            pass

        adapter = AndroidNativeAdapter(BrokenEngine())
        with self.assertRaises(ProviderUnavailableError) as caught:
            asyncio.run(adapter.generate({
                "messages": [{"role": "user", "content": "hi"}],
                "max_output_tokens": 16,
            }))
        self.assertEqual(type(caught.exception.__cause__).__name__, "NativeGenerationError")
        self.assertEqual(type(caught.exception.__cause__.__cause__).__name__, "IllegalStateException")
        self.assertNotIn("private native details", str(caught.exception))

    def test_tokenization_failure_has_safe_stage_in_exception_chain(self):
        class BrokenEngine(FakeNativeEngine):
            def countTokens(self, prompt):
                raise IllegalStateException("private native details")

        class IllegalStateException(Exception):
            pass

        adapter = AndroidNativeAdapter(BrokenEngine())
        with self.assertRaises(ProviderUnavailableError) as caught:
            asyncio.run(adapter.count_tokens([{"role": "user", "content": "hi"}]))
        self.assertEqual(type(caught.exception.__cause__).__name__, "NativeTokenizationError")
        self.assertEqual(type(caught.exception.__cause__.__cause__).__name__, "IllegalStateException")
        self.assertNotIn("private native details", str(caught.exception))

    def test_unloaded_engine_is_not_ready_and_does_not_generate(self):
        engine = FakeNativeEngine(loaded=False)
        adapter = AndroidNativeAdapter(engine)
        self.assertEqual(asyncio.run(adapter.health())["status"], "unavailable")
        with self.assertRaises(ProviderUnavailableError):
            asyncio.run(adapter.generate({
                "messages": [{"role": "user", "content": "hi"}],
                "max_output_tokens": 16,
            }))
        self.assertEqual(engine.calls, [])


if __name__ == "__main__":
    unittest.main()
