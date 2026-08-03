# Evaluation plan

## Current evidence

The v7.1.1 deployment passed health and smoke checks, preserved 18,712 existing embeddings during migration, returned the corrected Sahih al-Bukhari hadith 1 and hadith 16 exact-reference records, and preserved citation markers during offline translation.

These are regression checks, not formal retrieval metrics.

## Evaluation harness

`backend/evals/evaluate_rag.py` accepts JSONL records with:

```json
{"id":"case-001","question":"...","language":"fa","expected_source_ids":[1]}
```

It reports final-K source hit rate and mean reciprocal rank. With `--with-generation`, it also validates that inline citation indexes are members of the returned source list.

## Recommended benchmark

Use at least 150–300 human-reviewed cases covering exact Quran references, exact hadith references, conceptual retrieval, multi-source synthesis, no-evidence cases, adversarial wording, Persian, Arabic, Kurdish, and English.

Publish dataset version, corpus revision, top-K settings, model versions, hardware, warm/cold cache state, median latency, p95 latency, and confidence intervals. Never compare model changes on different corpora without reporting the corpus difference.
