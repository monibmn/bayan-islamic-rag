from __future__ import annotations

import json
import re
from functools import lru_cache
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

from pydantic import BaseModel, Field

from app.config import get_settings


class TranslationPayload(BaseModel):
    translated_text: str = Field(min_length=1, max_length=30_000)


class EvidenceTranslationItem(BaseModel):
    index: int = Field(ge=1)
    translated_text: str = Field(min_length=1, max_length=5000)


class EvidenceTranslationsPayload(BaseModel):
    items: list[EvidenceTranslationItem] = Field(default_factory=list, max_length=12)


_LANGUAGE_NAMES = {
    "fa": "natural Persian",
    "ar": "clear Modern Standard Arabic",
    "ku": "clear Sorani Kurdish",
    "en": "clear English",
}


def _strip_json_fence(value: str) -> str:
    text = value.strip()
    if text.startswith("```"):
        text = re.sub(r"^```(?:json)?\s*", "", text, flags=re.IGNORECASE)
        text = re.sub(r"\s*```$", "", text)
    return text.strip()


class OllamaTranslationService:
    """Offline translation boundary backed only by the local Ollama server."""

    def __init__(self) -> None:
        settings = get_settings()
        self._base_url = settings.ollama_base_url.rstrip("/")
        self._model = settings.ollama_translation_model
        self._timeout = settings.ollama_timeout_seconds

    @property
    def model_label(self) -> str:
        return f"ollama/{self._model}"

    def _request(self, path: str, payload: dict | None = None, timeout: int | None = None) -> dict:
        body = None
        headers: dict[str, str] = {}
        method = "GET"
        if payload is not None:
            body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
            headers["Content-Type"] = "application/json; charset=utf-8"
            method = "POST"

        request = Request(
            f"{self._base_url}{path}",
            data=body,
            headers=headers,
            method=method,
        )
        try:
            with urlopen(request, timeout=timeout or self._timeout) as response:
                return json.loads(response.read().decode("utf-8"))
        except (HTTPError, URLError, TimeoutError, json.JSONDecodeError) as exc:
            raise RuntimeError(f"Ollama request failed: {path}") from exc

    def assert_available(self) -> None:
        payload = self._request("/api/tags", timeout=5)
        names = {
            str(model.get("name") or model.get("model") or "")
            for model in payload.get("models", [])
        }
        if self._model not in names and not any(
            name.startswith(self._model.split(":", 1)[0] + ":") for name in names
        ):
            raise RuntimeError(
                f"Ollama model is not installed: {self._model}"
            )

    def _chat_json(self, system_prompt: str, user_prompt: str, max_tokens: int) -> dict:
        result = self._request(
            "/api/chat",
            {
                "model": self._model,
                "stream": False,
                "format": "json",
                "keep_alive": "15m",
                "options": {
                    "temperature": 0,
                    "num_predict": max_tokens,
                    "top_p": 0.9,
                    "repeat_penalty": 1.05,
                },
                "messages": [
                    {"role": "system", "content": system_prompt},
                    {"role": "user", "content": user_prompt},
                ],
            },
        )
        content = str((result.get("message") or {}).get("content") or "")
        if not content:
            raise RuntimeError("Ollama returned an empty translation")
        try:
            return json.loads(_strip_json_fence(content))
        except json.JSONDecodeError as exc:
            raise RuntimeError("Ollama returned invalid translation JSON") from exc

    @staticmethod
    def _validate_markers(source: str, translated: str) -> None:
        source_markers = re.findall(r"\[\d+]", source)
        translated_markers = re.findall(r"\[\d+]", translated)
        if source_markers != translated_markers:
            raise ValueError("Translation changed citation markers")

    def translate_text(
        self,
        text: str,
        target_language: str,
        source_language: str | None = None,
    ) -> tuple[str, str]:
        target = _LANGUAGE_NAMES.get(target_language, _LANGUAGE_NAMES["fa"])
        system = (
            "You are a precise offline translation engine. "
            "Translate only; never explain, summarize, add facts, add doctrine, "
            "change references, or answer the text as a question. "
            'Return strict JSON: {"translated_text":"..."}.'
        )
        prompt = f"""Source language: {source_language or "auto-detect"}
Target language: {target}

Preserve exactly:
- citation markers such as [1] and [2],
- Quran and hadith numbers,
- names, URLs, code, formatting and paragraph boundaries.

TEXT:
{text}
"""
        payload = TranslationPayload.model_validate(
            self._chat_json(system, prompt, max_tokens=5000)
        )
        self._validate_markers(text, payload.translated_text)
        return payload.translated_text, self.model_label

    def translate_evidence(
        self,
        evidence: list[tuple[int, str]],
        target_language: str,
    ) -> tuple[dict[int, str], str]:
        target = _LANGUAGE_NAMES.get(target_language, _LANGUAGE_NAMES["fa"])
        serialized = "\n\n".join(
            f"<item index=\"{index}\">\n{text}\n</item>"
            for index, text in evidence
        )
        system = (
            "You are a precise offline translation engine for source evidence. "
            "Translate every item independently. Do not add commentary, rulings, "
            "grading, citations or missing text. Return strict JSON with this shape: "
            '{"items":[{"index":1,"translated_text":"..."}]}.'
        )
        prompt = f"""Target language: {target}

Return one item for every input index. Preserve proper names, numbers,
Quran/hadith locators and meaning.

ITEMS:
{serialized}
"""
        payload = EvidenceTranslationsPayload.model_validate(
            self._chat_json(system, prompt, max_tokens=6500)
        )
        expected = {index for index, _ in evidence}
        translations = {item.index: item.translated_text for item in payload.items}
        if set(translations) != expected:
            raise ValueError("Ollama evidence translation indexes do not match input")
        return translations, self.model_label


@lru_cache
def get_ollama_translation_service() -> OllamaTranslationService:
    return OllamaTranslationService()
