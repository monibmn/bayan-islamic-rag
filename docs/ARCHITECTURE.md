# Architecture

Bayan separates ingestion, retrieval, generation, verification, and presentation so that source provenance is never reduced to an opaque prompt string.

## Request path

1. Security middleware assigns a request ID, enforces request-size and browser security controls, and records response time.
2. The chat router validates language, answer mode, authentication, and rate limit.
3. Exact-reference detection checks for Quran and hadith locators before semantic retrieval.
4. General queries may be expanded and categorized by the configured Gemini planner.
5. Dense BGE-M3 retrieval and normalized lexical retrieval run against approved active sources.
6. Reciprocal Rank Fusion merges the independent rankings; source authority and optional reranking refine them.
7. Diversity selection prevents a single source from filling every evidence slot.
8. The context builder enforces a bounded evidence budget.
9. Gemini produces a grounded answer using citation markers.
10. Response-quality and citation-integrity guards reject or constrain unsupported claims.
11. Redis caches the evidence-aware result under a knowledge-revision namespace.

## Persistence

PostgreSQL stores users, sessions, API keys, sources, chunks, vectors, conversations, messages, feedback, usage events, and knowledge revision. Embeddings use 1,024 dimensions and therefore require a schema migration before changing embedding models or dimensions.

## Trust model

Retrieval is restricted by source status and review status. `authority_rank` influences ordering but does not convert a source into a verified source. Exact-reference paths return stored source text and avoid paraphrasing the quoted passage.

## Deployment boundaries

The default Compose stack exposes only Nginx on port 8080. PostgreSQL and Redis remain on an internal network. The backend joins the edge network only to receive proxy traffic. Containers drop Linux capabilities and run with read-only filesystems where practical.
