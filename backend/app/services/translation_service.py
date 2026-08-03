from __future__ import annotations

from app.config import get_settings
from app.services.gemini_service import get_gemini_service
from app.services.ollama_translation_service import get_ollama_translation_service

LANGUAGE_LABELS = {
    "fa": "فارسی",
    "ar": "العربية",
    "ku": "کوردی",
    "en": "English",
}


def supported_languages() -> list[str]:
    settings = get_settings()
    return [lang.strip() for lang in settings.supported_languages.split(",") if lang.strip()]


def normalize_language(language: str | None) -> str:
    if not language:
        return "fa"
    lang = language.strip().lower()
    aliases = {
        "persian": "fa",
        "farsi": "fa",
        "arabic": "ar",
        "kurdish": "ku",
        "kurdi": "ku",
        "sorani": "ku",
        "english": "en",
    }
    lang = aliases.get(lang, lang)
    return lang if lang in supported_languages() else "fa"


def language_label(language: str | None) -> str:
    return LANGUAGE_LABELS.get(normalize_language(language), "فارسی")


def detect_language(text: str) -> str:
    if not text:
        return "fa"
    lowered = f" {text.casefold()} "
    if any(char in text for char in "ەێڵۆڕڤ") or any(word in lowered for word in (" لە ", " بۆ ", " ئەم ", " چۆن ")):
        return "ku"
    if any(char in text for char in "پچژگ") or any(
        word in lowered
        for word in (" است ", " را ", " می ", " چرا ", " چگونه ", " چیست ", " برای ", " من ", " شما ")
    ):
        return "fa"
    if any("\u0600" <= char <= "\u06ff" for char in text):
        return "ar"
    return "en"


def language_instruction(language: str | None) -> str:
    lang = normalize_language(language)
    return {
        "fa": "پاسخ را به فارسی روان و طبیعی بنویس.",
        "ar": "اكتب الإجابة بالعربية الفصحى الواضحة.",
        "ku": "وەڵامەکە بە کوردیی سۆرانی و بە شێوەیەکی ڕوون بنووسە.",
        "en": "Write the answer in clear English.",
    }[lang]


def translate_offline(
    text: str,
    target_language: str,
    source_language: str | None = None,
) -> tuple[str, str]:
    settings = get_settings()
    if (
        not settings.offline_translation_enabled
        or settings.translation_provider.casefold() != "ollama"
    ):
        raise RuntimeError("Offline Ollama translation is disabled")
    return get_ollama_translation_service().translate_text(
        text=text,
        target_language=normalize_language(target_language),
        source_language=normalize_language(source_language) if source_language else None,
    )


def translate_evidence_offline(
    evidence: list[tuple[int, str]],
    target_language: str,
) -> tuple[dict[int, str], str]:
    settings = get_settings()
    if (
        not settings.offline_translation_enabled
        or settings.translation_provider.casefold() != "ollama"
    ):
        raise RuntimeError("Offline Ollama translation is disabled")
    return get_ollama_translation_service().translate_evidence(
        evidence=evidence,
        target_language=normalize_language(target_language),
    )


def summarize_online(text: str, language: str, max_sentences: int) -> tuple[str, str]:
    settings = get_settings()
    if not settings.llm_enabled:
        raise RuntimeError("Online summarization is disabled")
    return get_gemini_service().summarize_text(
        text=text,
        language=normalize_language(language),
        max_sentences=max_sentences,
    )
