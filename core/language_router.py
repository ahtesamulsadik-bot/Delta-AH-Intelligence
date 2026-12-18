"""Language routing for Delta text and voice conversations."""

import re

SUPPORTED_RESPONSE_LANGUAGES = (
    "auto", "bn", "en", "banglish", "bn-BD", "en-US"
)

_ROMAN_BANGLA = {
    "ami", "amar", "amra", "tumi", "tomar", "apni", "apnar",
    "kemon", "keno", "ki", "kothay", "korbo", "koro", "korte",
    "hobe", "ache", "achi", "acchi", "ase", "asey", "nai",
    "bhalo", "valo", "dhonnobad", "bangla", "bujhi", "bujhte",
    "chai", "dao", "dau", "hoy", "na", "eta", "ota", "ekta",
    "kaj", "koro", "kor", "kortesi", "korchi", "parbo",
    "paro", "dorkar", "thik", "abar", "suru", "shuru",
    "kirokom", "kotha", "bol", "bolo", "bolbo", "hobe"
}

def detect_input_language(text: str) -> str:
    """Conservative script and vocabulary based language detection."""
    if not isinstance(text, str) or not text.strip():
        return "en"

    if any("\u0980" <= char <= "\u09ff" for char in text):
        return "bn"

    words = set(re.findall(r"[a-z]+", text.lower()))
    matches = len(words & _ROMAN_BANGLA)

    # Avoid classifying a long English message from one ambiguous word.
    if matches and (matches >= 2 or len(words) <= 4):
        return "banglish"

    return "en"


def language_instruction(language: str = "auto", user_text: str = "") -> str:
    """Return an explicit response-language instruction."""
    if language not in SUPPORTED_RESPONSE_LANGUAGES:
        raise ValueError("Unsupported response language.")

    if language == "bn-BD":
        language = "bn"
    elif language == "en-US":
        language = "en"

    if language == "auto":
        language = detect_input_language(user_text)

    if language == "bn":
        return "Respond in natural Bengali using বাংলা script."
    if language == "en":
        return "Respond in clear, natural English."
    return (
        "Respond in Banglish: Bengali language written in Latin script. "
        "Do not switch to English unless needed."
    )
