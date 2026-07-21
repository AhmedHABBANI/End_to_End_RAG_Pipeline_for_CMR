from __future__ import annotations

import argparse
import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from services.embeddings.benchmark_common import read_jsonl, write_jsonl

from .evidence_gate import assess_evidence


def load_evidence(paths: list[Path]) -> dict[str, str]:
    evidence = {}
    for path in paths:
        for item in read_jsonl(path):
            evidence[item["chunk_id"]] = f"{item['section']}\n{item['text']}"
    return evidence


def safe_divide(numerator: int, denominator: int) -> float:
    return round(numerator / denominator, 4) if denominator else 0.0


def run(args: argparse.Namespace) -> dict[str, Any]:
    hybrid = read_jsonl(args.hybrid_rankings)
    text = {item["query_id"]: item for item in read_jsonl(args.text_rankings)}
    evidence = load_evidence(args.evidence)
    decisions = []
    confusion = {"answer_answer": 0, "answer_abstain": 0,
                 "abstain_answer": 0, "abstain_abstain": 0}
    for item in hybrid:
        top_text_score = float(text[item["query_id"]]["candidates"][0]["score"])
        evidence_texts = [
            evidence.get(candidate["source_id"], "")
            for candidate in item["candidates"][: args.evidence_limit]
        ]
        decision = assess_evidence(
            item["query"],
            evidence_texts,
            top_text_score,
            report_year=args.report_year,
            minimum_dense_score=args.minimum_dense_score,
            minimum_term_coverage=args.minimum_term_coverage,
        )
        expected = item["expected_behavior"]
        confusion[f"{expected}_{decision.decision}"] += 1
        decisions.append({
            "query_id": item["query_id"],
            "query": item["query"],
            "expected": expected,
            "correct": expected == decision.decision,
            "evidence_pages": [
                candidate["page"] for candidate in item["candidates"][:args.evidence_limit]
            ] if decision.decision == "answer" else [],
            **decision.to_dict(),
        })
    total = len(decisions)
    answer_total = confusion["answer_answer"] + confusion["answer_abstain"]
    abstain_total = confusion["abstain_answer"] + confusion["abstain_abstain"]
    report = {
        "schema_version": "1.0.0",
        "created_at": datetime.now(timezone.utc).isoformat(),
        "status": "validated",
        "questions": total,
        "configuration": {
            "report_year": args.report_year,
            "evidence_limit": args.evidence_limit,
            "minimum_dense_score": args.minimum_dense_score,
            "minimum_term_coverage": args.minimum_term_coverage,
        },
        "confusion_matrix": confusion,
        "metrics": {
            "accuracy": safe_divide(
                confusion["answer_answer"] + confusion["abstain_abstain"], total
            ),
            "answer_recall": safe_divide(confusion["answer_answer"], answer_total),
            "abstention_recall": safe_divide(
                confusion["abstain_abstain"], abstain_total
            ),
            "false_answer_rate": safe_divide(
                confusion["abstain_answer"], abstain_total
            ),
            "false_abstention_rate": safe_divide(
                confusion["answer_abstain"], answer_total
            ),
        },
    }
    args.output_dir.mkdir(parents=True, exist_ok=True)
    write_jsonl(decisions, args.output_dir / "decisions.jsonl")
    (args.output_dir / "report.json").write_text(
        json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    return report


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Évalue la décision answer/abstain sur les classements hybrides."
    )
    parser.add_argument("--hybrid-rankings", type=Path, required=True)
    parser.add_argument("--text-rankings", type=Path, required=True)
    parser.add_argument("--evidence", type=Path, action="append", required=True)
    parser.add_argument("--output-dir", type=Path, required=True)
    parser.add_argument("--report-year", type=int, default=2024)
    parser.add_argument("--evidence-limit", type=int, default=2)
    parser.add_argument("--minimum-dense-score", type=float, default=0.55)
    parser.add_argument("--minimum-term-coverage", type=float, default=0.5)
    return parser.parse_args()


if __name__ == "__main__":
    print(json.dumps(run(parse_args()), ensure_ascii=False, indent=2))
