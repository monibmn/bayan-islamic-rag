"""
Chunk Generator: turns cleaned paragraphs into retrievable chunks, applying
different rules per category as specified in the project brief:

    Quran:  1 verse  = 1 chunk
    Hadith: 1 hadith = 1 chunk
    Tafsir: 500-800 tokens (sliding window over paragraphs)
    Fiqh:   300-500 tokens (sliding window over paragraphs)

Token counts are approximated with whitespace splitting, which is adequate
for sizing chunks in Arabic/Persian text without pulling in a tokenizer
dependency at ingestion time. The embedding model's own tokenizer is what
actually matters for truncation, and BGE-M3 supports sequences far longer
than our largest (800-token) chunk.
"""

from __future__ import annotations

from app.models.domain import Category, Chunk
from app.parsers.csv_parser import RawParagraph

_TAFSIR_RANGE = (500, 800)
_FIQH_RANGE = (300, 500)


def _approx_tokens(text: str) -> int:
    return len(text.split())


def _windowed_chunks(
    paragraphs: list[RawParagraph],
    book_title: str,
    min_tokens: int,
    max_tokens: int,
) -> list[Chunk]:
    """Greedily group consecutive paragraphs until the window's token budget
    is reached, so a chunk never splits mid-paragraph but stays within range.
    """
    chunks: list[Chunk] = []
    buffer_paragraphs: list[RawParagraph] = []
    buffer_tokens = 0
    seq = 0

    def flush():
        nonlocal buffer_paragraphs, buffer_tokens, seq
        if not buffer_paragraphs:
            return
        seq += 1
        text = "\n".join(p.text for p in buffer_paragraphs)
        first, last = buffer_paragraphs[0], buffer_paragraphs[-1]
        page_range = (
            first.paragraph_no
            if first.paragraph_no == last.paragraph_no
            else f"{first.paragraph_no}-{last.paragraph_no}"
        )
        chunks.append(
            Chunk(
                chunk_id=f"{book_title}:{seq}",
                book_title=book_title,
                chunk_text=text,
                page_number=page_range,
                token_count=_approx_tokens(text),
            )
        )
        buffer_paragraphs = []
        buffer_tokens = 0

    for p in paragraphs:
        p_tokens = _approx_tokens(p.text)
        if buffer_tokens + p_tokens > max_tokens and buffer_tokens >= min_tokens:
            flush()
        buffer_paragraphs.append(p)
        buffer_tokens += p_tokens
        if buffer_tokens >= max_tokens:
            flush()

    flush()  # trailing partial window
    return chunks


def _one_per_paragraph(paragraphs: list[RawParagraph], book_title: str) -> list[Chunk]:
    """Used for Quran (1 verse = 1 chunk) and Hadith (1 hadith = 1 chunk),
    where the source CSV's paragraph granularity already matches the
    desired chunk granularity.
    """
    chunks: list[Chunk] = []
    for p in paragraphs:
        chunks.append(
            Chunk(
                chunk_id=f"{book_title}:{p.paragraph_no}",
                book_title=book_title,
                chunk_text=p.text,
                page_number=p.paragraph_no,
                token_count=_approx_tokens(p.text),
            )
        )
    return chunks


def generate_chunks(paragraphs: list[RawParagraph], book_title: str, category: Category) -> list[Chunk]:
    if category in (Category.QURAN, Category.HADITH):
        return _one_per_paragraph(paragraphs, book_title)
    if category == Category.TAFSIR:
        return _windowed_chunks(paragraphs, book_title, *_TAFSIR_RANGE)
    if category == Category.FIQH:
        return _windowed_chunks(paragraphs, book_title, *_FIQH_RANGE)
    raise ValueError(f"Unknown category: {category}")
