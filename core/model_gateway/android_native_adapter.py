"""In-process adapter for the Android JNI llama.cpp runtime.

The engine object is supplied by the Android bootstrap. Desktop tests inject a
fake engine; no localhost HTTP server or Termux process is involved.
"""
from __future__ import annotations

import asyncio
from typing import Any, Mapping

from .provider import ProviderRequestError, ProviderUnavailableError


MODEL_ID = "smollm2-360m-q2_k"
CONTEXT_LENGTH = 256
MAX_OUTPUT_TOKENS = 64
_ALLOWED_ROLES = {"system", "user", "assistant"}


class NativeGenerationError(RuntimeError):
    """JNI generation failed; safe stage label for diagnostics."""


class NativeTokenizationError(RuntimeError):
    """JNI token counting failed; safe stage label for diagnostics."""


def format_chatml(messages: list[Mapping[str, Any]]) -> str:
    """Render the shared ChatML instruction template, including the assistant generation prefix."""
    if not isinstance(messages, list) or not messages:
        raise ProviderRequestError("At least one chat message is required.")
    parts: list[str] = []
    for index, message in enumerate(messages):
        if not isinstance(message, Mapping):
            raise ProviderRequestError(f"Message {index} must be an object.")
        role = message.get("role")
        content = message.get("content")
        if role not in _ALLOWED_ROLES or not isinstance(content, str):
            raise ProviderRequestError(f"Message {index} has an invalid role or content.")
        if not content.strip():
            raise ProviderRequestError(f"Message {index} is empty.")
        parts.append(f"<|im_start|>{role}\n{content}<|im_end|>\n")
    return "".join(parts) + "<|im_start|>assistant\n"


class AndroidNativeAdapter:
    """ProviderAdapter implementation backed by the app's NativeLlama JNI object."""

    def __init__(self, engine, model_id: str = MODEL_ID, context_length: int = CONTEXT_LENGTH):
        if engine is None:
            raise ValueError("A native Android inference engine is required.")
        if not isinstance(model_id, str) or not model_id.strip():
            raise ValueError("Model ID must be a non-empty string.")
        if type(context_length) is not int or context_length < 64:
            raise ValueError("Context length must be at least 64 tokens.")
        self._engine = engine
        self._model_id = model_id
        self._context_length = context_length

    def _prompt(self, messages) -> str:
        prompt = format_chatml(messages)
        if self._model_id.startswith("qwen3"):
            prompt += "<think>\n\n</think>\n\n"
        return prompt

    def _loaded(self) -> bool:
        try:
            return bool(self._engine.isLoaded())
        except Exception:
            return False

    async def generate(self, request: Mapping[str, Any]) -> Mapping[str, Any]:
        if not self._loaded():
            raise ProviderUnavailableError("The on-device model is not loaded.")
        messages = request.get("messages")
        prompt = self._prompt(messages)
        options = request.get("generation_options") or {}
        requested = request.get("max_output_tokens")
        if requested is None:
            requested = MAX_OUTPUT_TOKENS
        if type(requested) is not int or requested < 1:
            raise ProviderRequestError("Output token limit is invalid.")
        max_tokens = min(requested, MAX_OUTPUT_TOKENS)

        try:
            content = await asyncio.to_thread(self._engine.generate, prompt, max_tokens)
        except Exception as exc:
            # JNI failures are not retried: inference may already have advanced state.
            stage_error = NativeGenerationError()
            stage_error.__cause__ = exc
            raise ProviderUnavailableError("On-device inference failed.") from stage_error
        if not isinstance(content, str) or not content.strip():
            raise ProviderUnavailableError("On-device inference returned no text.")
        stats = ""
        try:
            stats = str(self._engine.lastError())
        except Exception:
            pass
        return {
            "model": self._model_id,
            "content": content.strip(),
            "finish_reason": "stop",
            "usage": {},
            "metadata": {"provider": "android-jni", "stats": stats, "context_length": self._context_length},
        }

    async def count_tokens(self, messages):
        if not self._loaded():
            raise ProviderUnavailableError("The on-device model is not loaded.")
        prompt = self._prompt(messages)
        try:
            count = await asyncio.to_thread(self._engine.countTokens, prompt)
        except Exception as exc:
            stage_error = NativeTokenizationError()
            stage_error.__cause__ = exc
            raise ProviderUnavailableError("On-device tokenization failed.") from stage_error
        if type(count) is not int or count < 1:
            raise ProviderRequestError("On-device tokenizer returned an invalid token count.")
        return count

    async def health(self) -> Mapping[str, Any]:
        return {"status": "ready" if self._loaded() else "unavailable"}

    async def list_models(self):
        return [{"id": self._model_id}] if self._loaded() else []

    async def capabilities(self):
        return {
            "context_length": self._context_length,
            "chat": True,
            "vision": False,
        }


class UnavailableAndroidAdapter:
    """Safe default before a verified model has been loaded into JNI."""

    async def generate(self, request: Mapping[str, Any]) -> Mapping[str, Any]:
        raise ProviderUnavailableError("No verified on-device model is loaded.")

    async def health(self) -> Mapping[str, Any]:
        return {"status": "unavailable"}

    async def list_models(self):
        return []

    async def capabilities(self):
        return {"context_length": CONTEXT_LENGTH, "chat": False, "vision": False}
