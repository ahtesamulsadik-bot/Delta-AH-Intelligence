"""Best-effort credential detection and sensitivity levels.

Pattern matching cannot catch every secret. It is a safety net, not a vault.
"""

import re
import unicodedata

SENSITIVITY_LEVELS = {"public": 0, "normal": 1, "private": 2, "sensitive": 3}
UNKNOWN_LEVEL = 99  # unrecognised labels are never retrievable (fail closed)

_BANGLA_PASSWORD = unicodedata.normalize("NFC", "পাসওয়ার্ড")

_KEY_WORDS = (
    r"(?:password|passwd|passcode|pwd|api[\s_-]?key|secret(?:[\s_-]?key)?|"
    r"(?:access|refresh|auth)[\s_-]?token|token|private[\s_-]?key|"
    r"recovery[\s_-]?(?:key|code)|otp|pin|cvv|" + _BANGLA_PASSWORD + ")"
)

_SENSITIVE_KEY = re.compile(rf"(?<![a-z]){_KEY_WORDS}s?(?![a-z])", re.IGNORECASE)

_TEXT_PATTERNS = tuple(
    re.compile(pattern, re.IGNORECASE)
    for pattern in (
        rf"(?<![a-z]){_KEY_WORDS}\s*(?:is\b|=|:|holo\b|hocche\b|হলো|হচ্ছে)\s*\S+",
        r"-----BEGIN [A-Z ]*PRIVATE KEY-----",
        r"\bsk-[A-Za-z0-9_-]{16,}",
        r"\bgh[pousr]_[A-Za-z0-9]{20,}",
        r"\bgithub_pat_[A-Za-z0-9_]{20,}",
        r"\bhf_[A-Za-z0-9]{20,}",
        r"\bAKIA[0-9A-Z]{16}\b",
        r"\bAIza[0-9A-Za-z_-]{30,}",
        r"\beyJ[A-Za-z0-9_-]{8,}\.[A-Za-z0-9_-]{8,}\.[A-Za-z0-9_-]{8,}",
        r"\bbearer\s+[A-Za-z0-9._~+/-]{16,}",
        r"\b[a-z][a-z0-9+.-]*://[^\s/:@]+:[^\s/@]+@",
    )
)


def sensitivity_level(label: str) -> int:
    return SENSITIVITY_LEVELS.get(label, UNKNOWN_LEVEL)


def contains_secret(value) -> bool:
    """Recursively scan strings and dict keys for likely credentials."""
    if isinstance(value, str):
        value = unicodedata.normalize("NFC", value)
        return any(pattern.search(value) for pattern in _TEXT_PATTERNS)
    if isinstance(value, dict):
        for key, item in value.items():
            if _SENSITIVE_KEY.search(unicodedata.normalize("NFC", str(key))) and item not in (None, "", False):
                return True
            if contains_secret(str(key)) or contains_secret(item):
                return True
        return False
    if isinstance(value, (list, tuple)):
        return any(contains_secret(item) for item in value)
    return False
