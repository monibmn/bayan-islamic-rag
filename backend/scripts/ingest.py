"""Auditable, idempotent ingestion pipeline for Bayan v7.

Usage:
    python scripts/ingest.py \
        --raw-dir ../data/raw_csv \
        --whitelist ../data/whitelist/books_metadata.csv

Pipeline stages:
    1. Load books_metadata.csv (whitelist)   -> Metadata Extractor
    2. Scan raw_dir, keep whitelisted books   -> CSV Loader (guarded)
    3. Clean each book's paragraphs           -> Cleaner
    4. Chunk by category rules               -> Chunk Generator
    5. Embed every chunk with BGE-M3         -> Embedding Pipeline
    6. Attach checksums, normalized text and embedding provenance
    7. Atomically upsert sources + chunks into pgvector

Safe to re-run: sources are upserted by (title, author) and old chunks
are replaced rather than appended.
"""

from __future__ import annotations

import argparse
import hashlib
import logging
from pathlib import Path

import numpy as np
from tqdm import tqdm

from app.chunking.chunkers import generate_chunks
from app.cleaning.cleaner import clean_paragraphs
from app.config import get_settings
from app.database.models import KnowledgeState, Source, SourceChunk
from app.database.session import db_session
from app.embeddings.embedder import embed_texts
from app.parsers.csv_parser import iter_whitelisted_csvs, parse_csv
from app.parsers.metadata import load_books_metadata, whitelisted_titles
from app.retrieval.hybrid_search import normalize_query
from app.services.cache import answer_cache

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
logger = logging.getLogger("ingest")


def _sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def ingest_book(
    title: str,
    csv_path: Path,
    registry,
    *,
    review_status: str | None = None,
    authority_rank: int | None = None,
) -> int:
    """Process a single whitelisted book end-to-end. Returns chunk count."""
    meta = registry[title]
    effective_review = review_status or meta.review_status
    effective_authority = meta.authority_rank if authority_rank is None else authority_rank

    raw_paragraphs = parse_csv(csv_path)
    cleaned = clean_paragraphs(raw_paragraphs)
    if not cleaned:
        logger.warning("Book '%s' produced 0 usable paragraphs after cleaning; skipping.", title)
        return 0

    chunks = generate_chunks(cleaned, book_title=title, category=meta.category)
    if not chunks:
        return 0

    settings = get_settings()
    embeddings: np.ndarray = embed_texts(
        [c.chunk_text for c in chunks], batch_size=settings.embedding_batch_size
    )

    # FIX: numpy arrays raise "truth value is ambiguous" with plain `if not arr`.
    # Use .size to check for an empty array instead.
    if embeddings.size == 0:
        logger.warning("Book '%s': embedding returned empty array; skipping.", title)
        return 0
    if embeddings.shape != (len(chunks), settings.embedding_dim):
        raise ValueError(
            f"Unexpected embedding shape {embeddings.shape}; "
            f"expected ({len(chunks)}, {settings.embedding_dim})"
        )

    with db_session() as db:
        source = db.query(Source).filter_by(title=title, author=meta.author).one_or_none()
        if source is None:
            source = Source(
                title=title,
                author=meta.author,
                school=meta.school,
                category=meta.category.value,
                language=meta.language,
                license=meta.license,
                storage_uri=meta.storage_uri or csv_path.name,
                edition=meta.edition,
                publisher=meta.publisher,
                publication_year=meta.publication_year,
                review_status=effective_review,
                authority_rank=effective_authority,
                checksum=_sha256_file(csv_path),
            )
            db.add(source)
            db.flush()  # get source.id before inserting chunks
        else:
            source.school = meta.school
            source.category = meta.category.value
            source.language = meta.language
            source.license = meta.license
            source.storage_uri = meta.storage_uri or csv_path.name
            source.edition = meta.edition
            source.publisher = meta.publisher
            source.publication_year = meta.publication_year
            source.status = "active"
            source.review_status = effective_review
            source.authority_rank = effective_authority
            source.checksum = _sha256_file(csv_path)
            db.query(SourceChunk).filter_by(source_id=source.id).delete()

        seen_hashes: set[str] = set()
        for chunk, vector in zip(chunks, embeddings, strict=True):
            content_hash = hashlib.sha256(chunk.chunk_text.encode("utf-8")).hexdigest()
            if content_hash in seen_hashes:
                logger.warning("Book '%s': duplicate chunk skipped (%s)", title, content_hash[:12])
                continue
            seen_hashes.add(content_hash)
            db.add(
                SourceChunk(
                    source_id=source.id,
                    chunk_text=chunk.chunk_text,
                    normalized_text=normalize_query(chunk.chunk_text),
                    content_hash=content_hash,
                    page_number=chunk.page_number,
                    volume=chunk.volume,
                    chapter=chunk.chapter,
                    token_count=chunk.token_count,
                    embedding=vector.tolist(),
                    embedding_model=settings.embedding_model,
                    embedding_version="v1",
                )
            )

        state = db.get(KnowledgeState, 1)
        if state is None:
            db.add(KnowledgeState(id=1, revision=1))
        else:
            state.revision += 1

    # Rotate the answer-cache namespace only after the database transaction
    # commits successfully, so subsequent questions cannot reuse stale evidence.
    answer_cache.clear()
    return len(seen_hashes)


def main() -> None:
    parser = argparse.ArgumentParser(description="Ingest whitelisted Shamela books into pgvector.")
    parser.add_argument("--raw-dir", type=Path, required=True, help="Directory of raw Shamela CSV exports")
    parser.add_argument("--whitelist", type=Path, required=True, help="Path to books_metadata.csv")
    parser.add_argument(
        "--review-status",
        choices=("pending", "reviewed", "verified"),
        default=None,
        help="Override the per-source human review state from metadata",
    )
    parser.add_argument(
        "--authority-rank",
        type=int,
        choices=range(0, 101),
        default=None,
        metavar="0..100",
        help="Override the per-source authority score from metadata",
    )
    args = parser.parse_args()

    registry = load_books_metadata(args.whitelist)
    logger.info("Whitelist loaded: %d books", len(registry))

    matches = iter_whitelisted_csvs(args.raw_dir, whitelisted_titles(registry))

    missing = whitelisted_titles(registry) - set(matches.keys())
    if missing:
        logger.warning("Whitelisted books NOT found in %s: %s", args.raw_dir, missing)

    total_chunks = 0
    for title, path in tqdm(matches.items(), desc="Ingesting"):
        n = ingest_book(
            title,
            path,
            registry,
            review_status=args.review_status,
            authority_rank=args.authority_rank,
        )
        logger.info("  %-40s -> %d chunks", title, n)
        total_chunks += n

    logger.info("Done. %d books ingested, %d total chunks.", len(matches), total_chunks)


if __name__ == "__main__":
    main()
