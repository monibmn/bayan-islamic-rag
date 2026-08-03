"""Production schema baseline and Phase 7 trust metadata."""

from alembic import op

revision = "20260722_01"
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("CREATE EXTENSION IF NOT EXISTS vector")
    op.execute("CREATE EXTENSION IF NOT EXISTS pg_trgm")
    op.execute("""
    CREATE TABLE IF NOT EXISTS sources (
      id SERIAL PRIMARY KEY, title TEXT NOT NULL, author TEXT, school TEXT,
      category TEXT NOT NULL, language TEXT NOT NULL DEFAULT 'ar', license TEXT,
      status TEXT NOT NULL DEFAULT 'active', storage_uri TEXT, edition TEXT,
      publisher TEXT, publication_year TEXT, review_status TEXT NOT NULL DEFAULT 'pending',
      authority_rank INTEGER NOT NULL DEFAULT 50 CHECK (authority_rank BETWEEN 0 AND 100),
      checksum TEXT, created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
      updated_at TIMESTAMPTZ NOT NULL DEFAULT now()
    )
    """)
    for statement in (
        "ALTER TABLE sources ADD COLUMN IF NOT EXISTS edition TEXT",
        "ALTER TABLE sources ADD COLUMN IF NOT EXISTS publisher TEXT",
        "ALTER TABLE sources ADD COLUMN IF NOT EXISTS publication_year TEXT",
        "ALTER TABLE sources ADD COLUMN IF NOT EXISTS review_status TEXT NOT NULL DEFAULT 'pending'",
        "ALTER TABLE sources ADD COLUMN IF NOT EXISTS authority_rank INTEGER NOT NULL DEFAULT 50",
        "ALTER TABLE sources ADD COLUMN IF NOT EXISTS checksum TEXT",
        "ALTER TABLE sources ADD COLUMN IF NOT EXISTS updated_at TIMESTAMPTZ NOT NULL DEFAULT now()",
    ):
        op.execute(statement)
    op.execute("""
    CREATE TABLE IF NOT EXISTS source_chunks (
      id BIGSERIAL PRIMARY KEY, source_id INTEGER NOT NULL REFERENCES sources(id) ON DELETE CASCADE,
      chunk_text TEXT NOT NULL, normalized_text TEXT, content_hash TEXT,
      page_number TEXT, volume TEXT, chapter TEXT, topic TEXT, verse_key TEXT,
      hadith_number TEXT, token_count INTEGER, embedding vector(1024),
      embedding_model TEXT, embedding_version TEXT,
      created_at TIMESTAMPTZ NOT NULL DEFAULT now()
    )
    """)
    for statement in (
        "ALTER TABLE source_chunks ADD COLUMN IF NOT EXISTS normalized_text TEXT",
        "ALTER TABLE source_chunks ADD COLUMN IF NOT EXISTS content_hash TEXT",
        "ALTER TABLE source_chunks ADD COLUMN IF NOT EXISTS verse_key TEXT",
        "ALTER TABLE source_chunks ADD COLUMN IF NOT EXISTS hadith_number TEXT",
        "ALTER TABLE source_chunks ADD COLUMN IF NOT EXISTS embedding_model TEXT",
        "ALTER TABLE source_chunks ADD COLUMN IF NOT EXISTS embedding_version TEXT",
    ):
        op.execute(statement)
    op.execute("""
    CREATE TABLE IF NOT EXISTS users (
      id SERIAL PRIMARY KEY, username TEXT NOT NULL UNIQUE, email TEXT NOT NULL UNIQUE,
      password_hash TEXT NOT NULL, role TEXT NOT NULL DEFAULT 'user',
      preferred_language TEXT NOT NULL DEFAULT 'fa', subscription_status TEXT NOT NULL DEFAULT 'free',
      is_active BOOLEAN NOT NULL DEFAULT TRUE, created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
      updated_at TIMESTAMPTZ NOT NULL DEFAULT now()
    )
    """)
    op.execute("ALTER TABLE users ADD COLUMN IF NOT EXISTS updated_at TIMESTAMPTZ NOT NULL DEFAULT now()")
    op.execute("""
    CREATE TABLE IF NOT EXISTS conversations (
      id SERIAL PRIMARY KEY, user_id INTEGER REFERENCES users(id) ON DELETE SET NULL,
      title TEXT, language TEXT NOT NULL DEFAULT 'fa', created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
      updated_at TIMESTAMPTZ NOT NULL DEFAULT now()
    )
    """)
    op.execute("""
    CREATE TABLE IF NOT EXISTS messages (
      id SERIAL PRIMARY KEY, conversation_id INTEGER NOT NULL REFERENCES conversations(id) ON DELETE CASCADE,
      sender TEXT NOT NULL, content TEXT NOT NULL, language TEXT NOT NULL DEFAULT 'fa',
      confidence TEXT, confidence_score DOUBLE PRECISION, metadata JSONB,
      created_at TIMESTAMPTZ NOT NULL DEFAULT now()
    )
    """)
    op.execute("ALTER TABLE messages ADD COLUMN IF NOT EXISTS confidence_score DOUBLE PRECISION")
    op.execute("""
    CREATE TABLE IF NOT EXISTS api_keys (
      id SERIAL PRIMARY KEY, user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
      name TEXT NOT NULL, key_hash TEXT NOT NULL UNIQUE, key_prefix TEXT NOT NULL,
      is_active BOOLEAN NOT NULL DEFAULT TRUE, created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
      last_used_at TIMESTAMPTZ
    )
    """)
    op.execute("""
    CREATE TABLE IF NOT EXISTS auth_sessions (
      id SERIAL PRIMARY KEY, user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
      jti_hash TEXT NOT NULL UNIQUE, user_agent TEXT, ip_hash TEXT,
      expires_at TIMESTAMPTZ NOT NULL, revoked_at TIMESTAMPTZ, last_used_at TIMESTAMPTZ,
      created_at TIMESTAMPTZ NOT NULL DEFAULT now()
    )
    """)
    op.execute("""
    CREATE TABLE IF NOT EXISTS usage_events (
      id SERIAL PRIMARY KEY, user_id INTEGER REFERENCES users(id) ON DELETE SET NULL,
      route TEXT NOT NULL, language TEXT, latency_ms INTEGER,
      cached BOOLEAN NOT NULL DEFAULT FALSE, confidence TEXT,
      created_at TIMESTAMPTZ NOT NULL DEFAULT now()
    )
    """)
    op.execute("""
    CREATE TABLE IF NOT EXISTS feedback (
      id SERIAL PRIMARY KEY, message_id INTEGER REFERENCES messages(id) ON DELETE SET NULL,
      rating INTEGER NOT NULL CHECK (rating BETWEEN 1 AND 5), note TEXT,
      created_at TIMESTAMPTZ NOT NULL DEFAULT now()
    )
    """)
    op.execute("""
    CREATE TABLE IF NOT EXISTS knowledge_state (
      id INTEGER PRIMARY KEY, revision INTEGER NOT NULL DEFAULT 1,
      updated_at TIMESTAMPTZ NOT NULL DEFAULT now()
    )
    """)
    op.execute("INSERT INTO knowledge_state (id, revision) VALUES (1, 1) ON CONFLICT (id) DO NOTHING")
    for statement in (
        "CREATE UNIQUE INDEX IF NOT EXISTS ux_sources_title_author_ci ON sources (lower(title), COALESCE(lower(author), ''))",
        "CREATE UNIQUE INDEX IF NOT EXISTS ux_users_username_ci ON users (lower(username))",
        "CREATE UNIQUE INDEX IF NOT EXISTS ux_users_email_ci ON users (lower(email))",
        "CREATE UNIQUE INDEX IF NOT EXISTS ux_chunk_source_hash ON source_chunks(source_id, content_hash) WHERE content_hash IS NOT NULL",
        "CREATE INDEX IF NOT EXISTS ix_source_chunks_source_id ON source_chunks(source_id)",
        "CREATE INDEX IF NOT EXISTS ix_source_chunks_topic ON source_chunks(topic)",
        "CREATE INDEX IF NOT EXISTS ix_source_chunks_text_trgm ON source_chunks USING gin (normalized_text gin_trgm_ops)",
        "CREATE INDEX IF NOT EXISTS ix_source_chunks_embedding ON source_chunks USING hnsw (embedding vector_cosine_ops)",
        "CREATE INDEX IF NOT EXISTS ix_conversations_user_id ON conversations(user_id)",
        "CREATE INDEX IF NOT EXISTS ix_messages_conversation_id ON messages(conversation_id)",
        "CREATE INDEX IF NOT EXISTS ix_auth_sessions_user_id ON auth_sessions(user_id)",
        "CREATE INDEX IF NOT EXISTS ix_usage_events_created_at ON usage_events(created_at)",
    ):
        op.execute(statement)


def downgrade() -> None:
    raise RuntimeError(
        "This baseline reconciles legacy and fresh installations and is intentionally forward-only; "
        "restore a tested database backup to roll back."
    )
