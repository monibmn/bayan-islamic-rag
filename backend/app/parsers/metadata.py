"""
Metadata Extractor: loads the curated books_metadata.csv whitelist and
exposes it both as typed records and as a lookup table keyed by title.

This file is the single source of truth for which curated books are allowed
into the knowledge base. The explicit cap prevents accidental bulk ingestion.
"""

from __future__ import annotations

from pathlib import Path

import pandas as pd

from app.models.domain import BookMetadata, Category

REQUIRED_COLUMNS = {"title", "author", "school", "category", "language"}


def _optional(row, name: str) -> str | None:
    value = row.get(name)
    if pd.isna(value) or not str(value).strip():
        return None
    if isinstance(value, float) and value.is_integer():
        return str(int(value))
    return str(value).strip()


def load_books_metadata(csv_path: Path) -> dict[str, BookMetadata]:
    """Load books_metadata.csv into a dict keyed by book title.

    Raises a clear error if the curated whitelist is malformed or exceeds
    the safety cap, rather than silently ingesting too much data.
    """
    df = pd.read_csv(csv_path, encoding="utf-8")
    df.columns = [c.strip().lower() for c in df.columns]

    missing = REQUIRED_COLUMNS - set(df.columns)
    if missing:
        raise ValueError(f"books_metadata.csv missing column(s): {missing}")

    if len(df) > 100:
        raise ValueError(f"books_metadata.csv lists {len(df)} books; the configured safety cap is 100.")

    registry: dict[str, BookMetadata] = {}
    for _, row in df.iterrows():
        required_values = {name: _optional(row, name) for name in REQUIRED_COLUMNS}
        empty = [name for name, value in required_values.items() if value is None]
        if empty:
            raise ValueError(f"books_metadata.csv has empty required value(s): {sorted(empty)}")
        title = required_values["title"] or ""
        if title in registry:
            raise ValueError(f"Duplicate title in books_metadata.csv: {title}")
        language = required_values["language"] or "ar"
        if language not in {"fa", "ar", "ku", "en"}:
            raise ValueError(f"Unsupported language for {title}: {language}")
        review_status = _optional(row, "review_status") or "pending"
        if review_status not in {"pending", "reviewed", "verified"}:
            raise ValueError(f"Invalid review_status for {title}: {review_status}")
        authority_value = _optional(row, "authority_rank")
        authority_number = float(authority_value) if authority_value is not None else 50.0
        if not authority_number.is_integer():
            raise ValueError(f"authority_rank for {title} must be a whole number")
        authority_rank = int(authority_number)
        if not 0 <= authority_rank <= 100:
            raise ValueError(f"authority_rank for {title} must be between 0 and 100")
        registry[title] = BookMetadata(
            title=title,
            author=required_values["author"] or "",
            school=required_values["school"] or "",
            category=Category((required_values["category"] or "").lower()),
            language=language,
            license=_optional(row, "license"),
            storage_uri=_optional(row, "storage_uri"),
            edition=_optional(row, "edition"),
            publisher=_optional(row, "publisher"),
            publication_year=_optional(row, "publication_year"),
            review_status=review_status,
            authority_rank=authority_rank,
        )
    return registry


def whitelisted_titles(registry: dict[str, BookMetadata]) -> set[str]:
    return set(registry.keys())
