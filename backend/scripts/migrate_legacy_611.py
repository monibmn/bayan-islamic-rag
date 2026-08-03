"""Metadata-only migration from Islamic RAG 6.1.1 to Bayan 7.

The embedding vector column is never updated and no embedding model is called.
"""
from __future__ import annotations

import hashlib
from collections import defaultdict
from sqlalchemy import text

from app.config import get_settings
from app.database.session import engine
from app.retrieval.hybrid_search import normalize_query


def columns(conn, table: str) -> set[str]:
    result = conn.execute(
        text("""
            SELECT column_name
            FROM information_schema.columns
            WHERE table_schema='public' AND table_name=:table
        """),
        {"table": table},
    )
    return {str(row[0]) for row in result}


def main() -> None:
    settings = get_settings()
    with engine.begin() as conn:
        dtype = conn.execute(text("""
            SELECT data_type FROM information_schema.columns
            WHERE table_schema='public'
              AND table_name='source_chunks'
              AND column_name='hadith_number'
        """)).scalar_one_or_none()
        if dtype and dtype != "text":
            conn.execute(text("""
                ALTER TABLE source_chunks
                ALTER COLUMN hadith_number TYPE TEXT
                USING hadith_number::TEXT
            """))

        cols = columns(conn, "source_chunks")
        if {"surah_number", "ayah_number", "verse_key"}.issubset(cols):
            conn.execute(text("""
                UPDATE source_chunks
                SET verse_key=surah_number::TEXT || ':' || ayah_number::TEXT
                WHERE verse_key IS NULL
                  AND surah_number IS NOT NULL
                  AND ayah_number IS NOT NULL
            """))
        if {"reference", "verse_key"}.issubset(cols):
            conn.execute(text("""
                UPDATE source_chunks sc
                SET verse_key=sc.reference
                FROM sources s
                WHERE sc.source_id=s.id
                  AND sc.verse_key IS NULL
                  AND s.category='quran'
                  AND sc.reference ~ '^[0-9]+:[0-9]+$'
            """))
        if {"reference", "hadith_number"}.issubset(cols):
            conn.execute(text("""
                UPDATE source_chunks sc
                SET hadith_number=sc.reference
                FROM sources s
                WHERE sc.source_id=s.id
                  AND sc.hadith_number IS NULL
                  AND s.category='hadith'
                  AND sc.reference ~ '^[0-9]+$'
            """))

        conn.execute(text("""
            UPDATE sources
            SET status='active',
                review_status=CASE
                  WHEN review_status IN ('reviewed','verified') THEN review_status
                  ELSE 'reviewed'
                END,
                authority_rank=CASE
                  WHEN category='quran' THEN GREATEST(authority_rank,100)
                  WHEN lower(title) LIKE '%بخاري%'
                    OR lower(title) LIKE '%بخاری%'
                    OR lower(title) LIKE '%bukhari%'
                    THEN GREATEST(authority_rank,95)
                  ELSE GREATEST(authority_rank,70)
                END,
                updated_at=now()
        """))

        rows = conn.execute(text("""
            SELECT id, source_id, chunk_text, normalized_text, content_hash,
                   embedding IS NOT NULL AS has_embedding,
                   embedding_model, embedding_version
            FROM source_chunks
            ORDER BY source_id,id
        """)).mappings().all()

        seen: dict[int, set[str]] = defaultdict(set)
        updates: list[dict] = []
        embedded = 0
        for row in rows:
            chunk_id = int(row["id"])
            source_id = int(row["source_id"])
            chunk_text = str(row["chunk_text"] or "")
            digest = hashlib.sha256(chunk_text.encode("utf-8")).hexdigest()
            if digest in seen[source_id]:
                digest = hashlib.sha256(
                    (chunk_text + "\0legacy-id:" + str(chunk_id)).encode("utf-8")
                ).hexdigest()
            seen[source_id].add(digest)

            has_embedding = bool(row["has_embedding"])
            embedded += int(has_embedding)
            updates.append({
                "id": chunk_id,
                "normalized_text": row["normalized_text"] or normalize_query(chunk_text),
                "content_hash": row["content_hash"] or digest,
                "embedding_model": row["embedding_model"] or (
                    settings.embedding_model if has_embedding else None
                ),
                "embedding_version": row["embedding_version"] or (
                    "legacy-v6.1.1" if has_embedding else None
                ),
            })

        update_sql = text("""
            UPDATE source_chunks
            SET normalized_text=:normalized_text,
                content_hash=:content_hash,
                embedding_model=:embedding_model,
                embedding_version=:embedding_version
            WHERE id=:id
        """)
        for start in range(0, len(updates), 500):
            conn.execute(update_sql, updates[start:start+500])

        conn.execute(text("""
            INSERT INTO knowledge_state(id,revision,updated_at)
            VALUES(1,2,now())
            ON CONFLICT(id) DO UPDATE
            SET revision=knowledge_state.revision+1, updated_at=now()
        """))
        conn.execute(text("ANALYZE sources"))
        conn.execute(text("ANALYZE source_chunks"))

    print(f"LEGACY_MIGRATION_OK chunks={len(rows)} embeddings={embedded}")
    print("Embedding vectors preserved; no embedding model executed.")


if __name__ == "__main__":
    main()
