# Changelog

## 7.1.1 — Portfolio snapshot

- Gemini 3.6 Flash primary reasoning with a configured fallback model.
- Offline Ollama translation using `qwen3:4b-instruct`.
- Hybrid dense and lexical retrieval with reciprocal-rank fusion.
- Exact Quran and hadith reference path.
- Citation integrity, evidence grounding, and response-quality guards.
- Source review workflow, authentication, admin tools, Redis cache, and Docker hardening.
- Database-safe legacy migration preserving existing embeddings.
- Exact-hadith ranking fix that prefers chunks beginning with the requested hadith number.

No official Recall@K, Precision@K, MRR, or latency benchmark is claimed in this release.
