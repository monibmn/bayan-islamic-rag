from __future__ import annotations

from types import SimpleNamespace

from app.services.exact_citation import is_exact_request, parse_hadith_number, parse_quran_reference
from app.services.gemini_service import GeminiService, GroundedAnswerPayload
from app.services.grounded_answer import compact_cited_evidence
from app.services.response_quality import normalize_persian_synthesis


def test_exact_reference_parsing_supports_persian_digits():
    assert parse_quran_reference("متن آیه ۱۴ سوره طه را بیان کن") == (20, 14)
    assert parse_quran_reference("قرآن ۲۰:۱۴") == (20, 14)
    assert parse_hadith_number("حدیث شماره ۱ صحیح بخاری") == 1


def test_translation_marker_validation_rejects_drift():
    GeminiService._validate_preserved_markers("متن [1] و [2]", "text [1] and [2]")


def test_grounded_payload_requires_matching_citations():
    payload = GroundedAnswerPayload(
        answerable=True,
        answer="ادعای مستند [1].",
        used_citation_indexes=[1],
    )
    GeminiService.validate_grounded(payload, 1)


def test_compaction_renumbers_used_sources():
    chunks = [SimpleNamespace(name="a"), SimpleNamespace(name="b"), SimpleNamespace(name="c")]
    answer, selected = compact_cited_evidence("نتیجه [2] و [3].", chunks)
    assert answer == "نتیجه [1] و [2]."
    assert [item.name for item in selected] == ["b", "c"]


def test_persian_normalization():
    assert "فحشا و منکر" in normalize_persian_synthesis("فحش و منکر می باشد")


def test_unrelated_numeric_pair_is_not_quran_reference():
    assert parse_quran_reference("نسخه 20:14 برنامه را بررسی کن") is None
    assert not is_exact_request("نسخه 20:14 برنامه را بررسی کن")



def test_translation_provider_is_ollama(monkeypatch):
    from app.services.ollama_translation_service import OllamaTranslationService

    service = OllamaTranslationService()
    assert service.model_label.startswith("ollama/")


def test_ollama_translation_preserves_citation_markers():
    from app.services.ollama_translation_service import OllamaTranslationService

    OllamaTranslationService._validate_markers(
        "نماز با یاد خدا پیوند دارد [1].",
        "Prayer is connected to remembrance of God [1].",
    )
