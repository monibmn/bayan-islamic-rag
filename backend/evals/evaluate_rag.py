"""Offline retrieval and citation evaluation for a human-curated JSONL set."""

from __future__ import annotations

import argparse
import json
import re
from dataclasses import asdict, dataclass
from pathlib import Path

from app.config import get_settings
from app.database.session import db_session
from app.retrieval.hybrid_search import diversify, lexical_search, reciprocal_rank_fusion
from app.retrieval.reranker import rerank
from app.retrieval.vector_search import vector_search
from app.services.chat_service import answer_question


@dataclass(slots=True)
class CaseResult:
    case_id: str
    hit: bool
    reciprocal_rank: float
    retrieved_source_ids: list[int]
    citation_integrity: bool | None = None
    confidence: str | None = None


def load_cases(path: Path) -> list[dict]:
    cases: list[dict] = []
    for line_number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), start=1):
        if not line.strip():
            continue
        case = json.loads(line)
        required = {"id", "question", "language", "expected_source_ids"}
        missing = required - set(case)
        if missing or not case["expected_source_ids"]:
            raise ValueError(
                f"Invalid case at line {line_number}; missing {sorted(missing)} or empty expected sources"
            )
        cases.append(case)
    if not cases:
        raise ValueError("Evaluation set is empty")
    return cases


def evaluate_case(db, case: dict, with_generation: bool) -> CaseResult:
    settings = get_settings()
    question = str(case["question"])
    expected = {int(value) for value in case["expected_source_ids"]}
    dense = vector_search(db, question, settings.top_k_vector)
    lexical = lexical_search(db, question, settings.top_k_lexical)
    fused = reciprocal_rank_fusion(dense, lexical, settings.top_k_rerank)
    ranked = diversify(rerank(question, fused, settings.top_k_rerank), settings.top_k_final)
    source_ids = [item.source_id for item in ranked if item.source_id is not None]
    first_rank = next((index for index, source_id in enumerate(source_ids, 1) if source_id in expected), None)
    result = CaseResult(
        case_id=str(case["id"]),
        hit=first_rank is not None,
        reciprocal_rank=0.0 if first_rank is None else 1.0 / first_rank,
        retrieved_source_ids=source_ids,
    )
    if with_generation:
        response = answer_question(db, question, language=str(case["language"]))
        inline = {int(value) for value in re.findall(r"\[(\d+)]", response.answer)}
        allowed = {citation["index"] for citation in response.sources}
        result.citation_integrity = (not inline and response.confidence == "none") or bool(
            inline and inline <= allowed
        )
        result.confidence = response.confidence
    return result


def main() -> None:
    parser = argparse.ArgumentParser(description="Evaluate Bayan retrieval and citation integrity")
    parser.add_argument("dataset", type=Path, help="Human-curated JSONL evaluation set")
    parser.add_argument("--with-generation", action="store_true", help="Also call the configured LLM")
    parser.add_argument("--minimum-hit-rate", type=float, default=0.8)
    args = parser.parse_args()
    if not 0 <= args.minimum_hit_rate <= 1:
        raise SystemExit("--minimum-hit-rate must be between 0 and 1")

    cases = load_cases(args.dataset)
    with db_session() as db:
        results = [evaluate_case(db, case, args.with_generation) for case in cases]
    hit_rate = sum(item.hit for item in results) / len(results)
    mrr = sum(item.reciprocal_rank for item in results) / len(results)
    citation_rate = None
    if args.with_generation:
        citation_rate = sum(item.citation_integrity is True for item in results) / len(results)
    report = {
        "cases": len(results),
        "hit_rate_at_final_k": round(hit_rate, 4),
        "mean_reciprocal_rank": round(mrr, 4),
        "citation_integrity_rate": None if citation_rate is None else round(citation_rate, 4),
        "results": [asdict(item) for item in results],
    }
    print(json.dumps(report, ensure_ascii=False, indent=2))
    if hit_rate < args.minimum_hit_rate or (citation_rate is not None and citation_rate < 1):
        raise SystemExit(1)


if __name__ == "__main__":
    main()
