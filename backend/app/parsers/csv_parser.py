"""
Reads raw Maktaba Shamela CSV exports into a normalized in-memory record.

Each source CSV is expected to have the columns described in the project
brief:

    Unnamed: 0, Book_Number, Book_name, Paragraph_No, Text

We deliberately do not assume every CSV is perfectly well-formed (Shamela
exports are notoriously inconsistent), so missing/renamed columns are
handled defensively rather than raising on the first bad file.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

import pandas as pd

# Some Shamela export batches use slightly different header casing/spelling.
# Map every variant we've seen onto a canonical name.
_COLUMN_ALIASES = {
    "book_number": "book_number",
    "book_no": "book_number",
    "book_name": "book_name",
    "bookname": "book_name",
    "paragraph_no": "paragraph_no",
    "paragraph_number": "paragraph_no",
    "page_no": "paragraph_no",
    "text": "text",
    "content": "text",
}


@dataclass(slots=True)
class RawParagraph:
    """One row of a source CSV, after column normalization."""

    book_number: str
    book_name: str
    paragraph_no: str
    text: str
    source_file: str


def _normalize_columns(df: pd.DataFrame) -> pd.DataFrame:
    rename_map = {}
    for col in df.columns:
        key = col.strip().lower().replace(" ", "_")
        if key in _COLUMN_ALIASES:
            rename_map[col] = _COLUMN_ALIASES[key]
    return df.rename(columns=rename_map)


def parse_csv(path: Path) -> list[RawParagraph]:
    """Parse a single Shamela CSV file into a list of RawParagraph records.

    Rows missing a usable `text` value are skipped (handled later by the
    cleaner too, but skipping here avoids passing garbage downstream).
    """
    try:
        df = pd.read_csv(path, encoding="utf-8")
    except UnicodeDecodeError:
        df = pd.read_csv(path, encoding="utf-16")

    df = _normalize_columns(df)

    required = {"book_name", "text"}
    missing = required - set(df.columns)
    if missing:
        raise ValueError(f"{path.name}: missing required column(s) {missing}")

    if "book_number" not in df.columns:
        df["book_number"] = ""
    if "paragraph_no" not in df.columns:
        df["paragraph_no"] = range(1, len(df) + 1)

    records: list[RawParagraph] = []
    for _, row in df.iterrows():
        text = row.get("text")
        if pd.isna(text):
            continue
        records.append(
            RawParagraph(
                book_number=str(row.get("book_number", "")).strip(),
                book_name=str(row.get("book_name", "")).strip(),
                paragraph_no=str(row.get("paragraph_no", "")).strip(),
                text=str(text),
                source_file=path.name,
            )
        )
    return records


def peek_book_name(path: Path) -> str | None:
    """Cheaply read just enough of a CSV to learn its Book_name, without
    loading the full file. Shamela exports carry the title as data (the
    Book_name column), not as a reliable filename convention, so this is
    the only safe way to filter 6500 files down to the whitelist without
    fully parsing every single one.
    """
    try:
        preview = pd.read_csv(path, encoding="utf-8", nrows=1)
    except UnicodeDecodeError:
        preview = pd.read_csv(path, encoding="utf-16", nrows=1)
    except Exception:
        return None

    preview = _normalize_columns(preview)
    if "book_name" not in preview.columns or preview.empty:
        return None
    value = preview.iloc[0]["book_name"]
    return str(value).strip() if pd.notna(value) else None


def iter_whitelisted_csvs(raw_dir: Path, whitelisted_titles: set[str]) -> dict[str, Path]:
    """Scan `raw_dir` and return only the CSV files whose internal Book_name
    matches the whitelist, mapped as {book_title: path}. This is the
    safety guard that prevents accidentally loading all 6500 books — only
    a 1-row peek is read per file during the scan, not the full content.
    """
    matches: dict[str, Path] = {}
    for p in sorted(raw_dir.glob("*.csv")):
        title = peek_book_name(p)
        if title in whitelisted_titles:
            matches[title] = p
    return matches
