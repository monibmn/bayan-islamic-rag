from __future__ import annotations

from app.config import get_settings
from app.retrieval.vector_search import RetrievedChunk


def _compact(text: str, limit: int) -> str:
    clean = " ".join((text or "").split())
    return clean if len(clean) <= limit else clean[:limit].rstrip() + "…"


def build_context(chunks: list[RetrievedChunk]) -> str:
    remaining = get_settings().max_context_chars
    blocks: list[str] = []
    for index, chunk in enumerate(chunks, start=1):
        metadata = [
            f"source_index={index}",
            f"book={chunk.book_title}",
            f"author={chunk.author or 'unknown'}",
            f"volume={chunk.volume or 'unknown'}",
            f"page={chunk.page_number or 'unknown'}",
            f"chapter={chunk.chapter or 'unknown'}",
            f"verse={chunk.verse_key or 'unknown'}",
            f"hadith={chunk.hadith_number or 'unknown'}",
        ]
        header = " | ".join(metadata)
        allowance = min(2200, max(0, remaining - len(header) - 20))
        if allowance < 150:
            break
        block = f"<source {header}>\n{_compact(chunk.chunk_text, allowance)}\n</source>"
        blocks.append(block)
        remaining -= len(block)
    return "\n\n".join(blocks)


def build_citations(chunks: list[RetrievedChunk]) -> list[dict]:
    return [
        {
            "index": index,
            "chunk_id": chunk.chunk_id,
            "source_id": chunk.source_id,
            "book": chunk.book_title,
            "author": chunk.author,
            "volume": chunk.volume,
            "page": chunk.page_number,
            "chapter": chunk.chapter,
            "verse_key": chunk.verse_key,
            "hadith_number": chunk.hadith_number,
            "excerpt": _compact(chunk.chunk_text, 700),
            "relevance_score": round(chunk.relevance_score, 4),
            "authority_rank": chunk.authority_rank,
            "verified": chunk.review_status == "verified",
        }
        for index, chunk in enumerate(chunks, start=1)
    ]
