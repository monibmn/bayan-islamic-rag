from __future__ import annotations

import re
from dataclasses import dataclass

from app.retrieval.text_normalization import normalize_query
from typing import Any

RetrievedChunk = Any

_CITATION_RE = re.compile(r"\[(\d+)]")
_SENTENCE_SPLIT_RE = re.compile(r"(?<=[.!؟])\s+|\n+")

_SAFE_REPLACEMENTS = (
    (re.compile(r"\bمی\s*باشد\b|\bمی‌باشد\b"), "است"),
    (re.compile(r"\bگفته‌است\b"), "گفته است"),
    (re.compile(r"\bبه عنوان\b"), "به‌عنوان"),
    (re.compile(r"\bفحش\s+و\s+منکر\b"), "فحشا و منکر"),
    (re.compile(r"\bمذکور\s+شده\s+است\b"), "بیان شده است"),
    (re.compile(r"\bفرایند\s+ذکر\s+(?:خداوند|خدا)\b"), "یاد خدا"),
)
_AWKWARD_PATTERNS = (
    (re.compile(r"وظیفه\s+(?:مذکور|بیان)"), "عبارت فارسی طبیعی نیست"),
    (re.compile(r"به‌عنوان\s+یک\s+وسیله\s+مانع"), "عبارت فارسی طبیعی نیست"),
    (re.compile(r"مقدار\s+ثواب\s+یا\s+نقص"), "برداشت فراتر از متن منبع است"),
    (re.compile(r"سطح\s+عقیده\s+و\s+اخلاص"), "برداشت فراتر از متن منبع است"),
    (re.compile(r"کل\s+عمل|تمام\s+اعمال\s+بدون\s+استثنا"), "ادعای مطلق پشتیبانی نشده است"),
)
_SENSITIVE_CLAIMS = {
    "ثواب": ("ثواب", "اجر", "أجر", "حسنة", "حسنات"),
    "پاداش": ("پاداش", "ثواب", "اجر", "أجر", "حسنة", "حسنات"),
    "وظیفه": ("وظیفه", "واجب", "فرض", "فريضة", "فریضه", "كتب"),
    "اعتبار": ("اعتبار", "قبول", "تقبل", "اجر", "أجر"),
    "گناه": ("گناه", "اثم", "إثم", "ذنب"),
    "واجب": ("واجب", "فرض", "فريضة", "فریضه"),
    "فرض": ("فرض", "فريضة", "فریضه", "واجب"),
    "حرام": ("حرام", "حرم", "تحريم", "تحریم"),
    "باطل": ("باطل", "بطلان"),
    "قبول": ("قبول", "تقبل", "يتقبل", "پذیرفته"),
    "اخلاص": ("اخلاص", "إخلاص", "مخلص", "خالص"),
    "عقیده": ("عقیده", "عقيدة", "ایمان", "ايمان"),
}
_CONCEPT_SUPPORT = {
    "نماز": ("نماز", "الصلاة", "الصلوة", "صلات"),
    "یاد": ("یاد", "ذكر", "ذکر", "لذكري", "لذکری"),
    "بازدار": ("تنهى", "تنهی", "بازدار"),
    "فحشا": ("الفحشاء", "فحشا"),
    "منکر": ("المنكر", "منکر"),
    "مراقبت": ("حافظوا", "حفظ", "مراقبت"),
    "برپایی": ("اقيموا", "أقيموا", "اقم", "أقم", "برپا", "اقامه"),
    "نیت": ("النيات", "النية", "نوى", "نیت", "نيات"),
    "قصد": ("النيات", "النية", "نوى", "قصد", "نيات"),
    "هجرت": ("هجرته", "هاجر", "هجرت"),
}


@dataclass(frozen=True, slots=True)
class QualityValidation:
    valid: bool
    reason: str = "ok"


def normalize_persian_synthesis(text: str) -> str:
    value = str(text or "").replace("\r\n", "\n").replace("\r", "\n").strip()
    value = value.replace("ك", "ک").replace("ي", "ی")
    for pattern, replacement in _SAFE_REPLACEMENTS:
        value = pattern.sub(replacement, value)
    value = re.sub(r"[ \t]{2,}", " ", value)
    value = re.sub(r"\s+([،؛.!؟])", r"\1", value)
    value = re.sub(r"\n{3,}", "\n\n", value)
    return value.strip()


def _sentences(text: str) -> list[str]:
    return [part.strip() for part in _SENTENCE_SPLIT_RE.split(text) if part.strip()]


def _cited_chunks(sentence: str, chunks: list[RetrievedChunk]) -> list[RetrievedChunk]:
    result: list[RetrievedChunk] = []
    for raw in _CITATION_RE.findall(sentence):
        index = int(raw)
        if 1 <= index <= len(chunks) and chunks[index - 1] not in result:
            result.append(chunks[index - 1])
    return result


def _evidence_text(chunks: list[RetrievedChunk]) -> str:
    return normalize_query(" ".join(chunk.chunk_text for chunk in chunks))


def validate_persian_quality(
    text: str,
    chunks: list[RetrievedChunk],
    *,
    min_sentences: int = 1,
    max_sentences: int = 6,
) -> QualityValidation:
    answer = normalize_persian_synthesis(text)
    sentences = _sentences(answer)
    if not (min_sentences <= len(sentences) <= max_sentences):
        return QualityValidation(False, f"پاسخ باید بین {min_sentences} تا {max_sentences} جمله باشد")
    for pattern, reason in _AWKWARD_PATTERNS:
        if pattern.search(answer):
            return QualityValidation(False, reason)

    all_evidence = _evidence_text(chunks)
    for claim, markers in _SENSITIVE_CLAIMS.items():
        if claim in answer and not any(normalize_query(marker) in all_evidence for marker in markers):
            return QualityValidation(False, f"ادعای «{claim}» شاهد صریح ندارد")

    for sentence in sentences:
        cited = _cited_chunks(sentence, chunks)
        if not cited:
            return QualityValidation(False, "یک جمله بدون ارجاع معتبر است")
        evidence = _evidence_text(cited)
        normalized_sentence = normalize_query(sentence)
        for concept, markers in _CONCEPT_SUPPORT.items():
            if normalize_query(concept) in normalized_sentence and not any(
                normalize_query(marker) in evidence for marker in markers
            ):
                return QualityValidation(False, f"مفهوم «{concept}» با شاهد ارجاع‌شده هم‌خوان نیست")
    return QualityValidation(True)
