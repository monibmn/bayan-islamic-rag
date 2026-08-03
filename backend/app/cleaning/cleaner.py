"""
Cleaning rules applied to every raw paragraph before chunking.

Responsibilities (per project brief):
    * Remove empty rows
    * Remove broken / unrecoverable text
    * Remove duplicate page content
    * Strip invalid characters
"""
from __future__ import annotations

import re

import ftfy

from app.parsers.csv_parser import RawParagraph

# Control characters, zero-width joiners, and other artifacts commonly found
# in OCR'd / scraped Shamela text.
_INVALID_CHARS_RE = re.compile(r"[\u200b\u200c\u200d\ufeff\x00-\x08\x0b\x0c\x0e-\x1f]")
_MULTI_SPACE_RE = re.compile(r"[ \t]{2,}")
_MULTI_NEWLINE_RE = re.compile(r"\n{3,}")

# Heuristic: a "broken" paragraph is mostly digits/punctuation/garbage rather
# than actual Arabic/Persian script.
_ARABIC_BLOCK_RE = re.compile(r"[\u0600-\u06FF]")


def clean_text(raw: str) -> str:
    text = ftfy.fix_text(raw)
    text = _INVALID_CHARS_RE.sub("", text)
    text = _MULTI_SPACE_RE.sub(" ", text)
    text = _MULTI_NEWLINE_RE.sub("\n\n", text)
    return text.strip()


def is_broken(text: str, min_length: int = 3, min_script_ratio: float = 0.2) -> bool:
    """Heuristic check for unusable text: too short, or too little Arabic
    script relative to overall length (suggests OCR garbage or encoding noise).
    """
    if len(text) < min_length:
        return True
    script_chars = len(_ARABIC_BLOCK_RE.findall(text))
    if script_chars / max(len(text), 1) < min_script_ratio:
        return True
    return False


def clean_paragraphs(paragraphs: list[RawParagraph]) -> list[RawParagraph]:
    """Apply cleaning + drop empty/broken/duplicate paragraphs.

    Deduplication is scoped per (book_name, paragraph_no) plus exact text
    match, which catches the common Shamela export bug of repeating the
    final paragraph of a page across adjacent rows.
    """
    seen: set[tuple[str, str]] = set()
    cleaned: list[RawParagraph] = []

    for p in paragraphs:
        text = clean_text(p.text)
        if not text or is_broken(text):
            continue

        dedup_key = (p.book_name, text)
        if dedup_key in seen:
            continue
        seen.add(dedup_key)

        cleaned.append(
            RawParagraph(
                book_number=p.book_number,
                book_name=p.book_name,
                paragraph_no=p.paragraph_no,
                text=text,
                source_file=p.source_file,
            )
        )

    return cleaned
