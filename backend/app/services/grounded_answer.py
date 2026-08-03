from __future__ import annotations

import re

from typing import Any

RetrievedChunk = Any
from app.services.response_quality import normalize_persian_synthesis

_CITATION_RE = re.compile(r"\[(\d+)]")

_HEADINGS = {
    "fa": {
        "analysis": "پاسخ کوتاه و تحلیلی:",
        "basis": "این جمع‌بندی فقط با استناد به شواهد زیر تهیه شده است.",
        "sources": "منابع و شواهد مورد استناد:",
        "original": "متن اصلی:",
        "translation": "ترجمه مدل:",
    },
    "ar": {
        "analysis": "إجابة تحليلية موجزة:",
        "basis": "أُعد هذا الملخص بالاستناد إلى الأدلة الآتية فقط.",
        "sources": "المصادر والأدلة:",
        "original": "النص الأصلي:",
        "translation": "ترجمة النموذج:",
    },
    "ku": {
        "analysis": "وەڵامی کورت و شیکاری:",
        "basis": "ئەم کورتەیە تەنها بە پشتبەستن بە بەڵگەکانی خوارەوە ئامادە کراوە.",
        "sources": "سەرچاوە و بەڵگەکان:",
        "original": "دەقی سەرەکی:",
        "translation": "وەرگێڕانی مۆدێل:",
    },
    "en": {
        "analysis": "Brief grounded analysis:",
        "basis": "This synthesis is based only on the evidence below.",
        "sources": "Sources and evidence:",
        "original": "Original text:",
        "translation": "Model translation:",
    },
}


def compact_cited_evidence(
    answer: str,
    chunks: list[RetrievedChunk],
) -> tuple[str, list[RetrievedChunk]]:
    used: list[int] = []
    for raw in _CITATION_RE.findall(answer):
        index = int(raw)
        if 1 <= index <= len(chunks) and index not in used:
            used.append(index)
    if not used:
        return answer, chunks
    mapping = {old: new for new, old in enumerate(used, start=1)}
    compacted = _CITATION_RE.sub(lambda match: f"[{mapping.get(int(match.group(1)), int(match.group(1)))}]", answer)
    return compacted, [chunks[index - 1] for index in used]


def _excerpt(text: str, limit: int) -> str:
    primary = (text or "").split("__________", 1)[0].strip()
    clean = " ".join(primary.split())
    return clean if len(clean) <= limit else clean[:limit].rstrip() + "…"


def _locator(chunk: RetrievedChunk) -> str:
    parts: list[str] = []
    if chunk.verse_key:
        parts.append(f"verse {chunk.verse_key}")
    if chunk.hadith_number:
        parts.append(f"hadith {chunk.hadith_number}")
    if chunk.volume:
        parts.append(f"volume {chunk.volume}")
    if chunk.page_number:
        parts.append(f"page {chunk.page_number}")
    if chunk.chapter:
        parts.append(str(chunk.chapter))
    return " — ".join(parts) or "source passage"


def compose_answer(
    analysis: str,
    chunks: list[RetrievedChunk],
    language: str,
    translations: dict[int, str] | None,
    excerpt_chars: int,
) -> str:
    labels = _HEADINGS.get(language, _HEADINGS["fa"])
    analysis = normalize_persian_synthesis(analysis) if language == "fa" else analysis.strip()
    blocks: list[str] = [labels["sources"]]
    translations = translations or {}
    for index, chunk in enumerate(chunks, start=1):
        block = (
            f"[{index}] {chunk.book_title} — {_locator(chunk)}\n"
            f"{labels['original']} {_excerpt(chunk.chunk_text, excerpt_chars)}"
        )
        translated = translations.get(index)
        if translated:
            block += f"\n{labels['translation']} {translated.strip()}"
        blocks.append(block)
    return (
        f"{labels['analysis']}\n{analysis}\n\n"
        f"{labels['basis']}\n\n"
        + "\n\n".join(blocks)
    )


def evidence_only_answer(
    chunks: list[RetrievedChunk],
    language: str,
    translations: dict[int, str] | None,
    excerpt_chars: int,
) -> str:
    refs = "".join(f"[{index}]" for index in range(1, len(chunks) + 1))
    fallback = {
        "fa": f"شواهد مرتبط پیدا شد، اما برای جلوگیری از افزودن برداشت تأییدنشده فقط خود شواهد نمایش داده می‌شوند {refs}.",
        "ar": f"عُثر على أدلة مرتبطة، لكن لتجنب استنتاج غير موثق تُعرض الأدلة نفسها فقط {refs}.",
        "ku": f"بەڵگەی پەیوەندیدار دۆزرایەوە، بەڵام بۆ ڕێگریکردن لە لێکدانەوەی بێ پشتگیری تەنها بەڵگەکان نیشان دەدرێن {refs}.",
        "en": f"Relevant evidence was found; to avoid unsupported interpretation, only the evidence is shown {refs}.",
    }[language]
    return compose_answer(fallback, chunks, language, translations, excerpt_chars)
