"""
Plain dataclasses used as the lingua-franca between pipeline stages
(parsing -> cleaning -> chunking -> embedding -> storage). Keeping these
separate from the SQLAlchemy ORM models means the ingestion pipeline can be
tested and run without a database connection.
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import StrEnum


class Category(StrEnum):
    QURAN = "quran"
    HADITH = "hadith"
    TAFSIR = "tafsir"
    FIQH = "fiqh"


@dataclass(slots=True)
class BookMetadata:
    """One row of the curated whitelist, including optional provenance."""

    title: str
    author: str
    school: str
    category: Category
    language: str = "ar"
    license: str | None = None
    storage_uri: str | None = None
    edition: str | None = None
    publisher: str | None = None
    publication_year: str | None = None
    review_status: str = "pending"
    authority_rank: int = 50


@dataclass(slots=True)
class Chunk:
    """A single retrievable unit, ready for embedding."""

    chunk_id: str
    book_title: str
    chunk_text: str
    page_number: str | None = None
    volume: str | None = None
    chapter: str | None = None
    token_count: int = 0
