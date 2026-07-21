from __future__ import annotations

import argparse
import json
import re
from datetime import datetime, timezone
from pathlib import Path

from services.embeddings.benchmark_common import read_jsonl, write_jsonl
from services.retrieval.evidence_gate import meaningful_tokens
from services.retrieval.hybrid_retriever import HybridRetriever
from services.retrieval.models import RetrievalFilters

from .benchmark_local import normalize
from .local_client import LlamaCppClient
from .rag_pipeline import RagPipeline
from .response_validation import NUMBER_PATTERN, normalized_number


def normalize_case(case: dict[str, object]) -> dict[str, object]:
    expected_behavior = case.get("expected_behavior")
    return {
        **case,
        "case_id": case.get("case_id", case.get("query_id")),
        "question": case.get("question", case.get("query")),
        "expected_status": case.get(
            "expected_status",
            "answered" if expected_behavior == "answer" else "abstained",
        ),
        "expected_pages": case.get("expected_pages", case.get("relevant_pages", [])),
        "required_facts": case.get("required_facts", []),
    }


def canonical_number(value: str) -> str:
    return normalized_number(value).replace(".", ",")


def reference_checks(
    case: dict[str, object],
    answer: str,
    cited_pages: set[int],
) -> dict[str, object]:
    reference = str(case.get("reference_answer") or "")
    reference_without_page_labels = re.sub(
        r"\bpages?\s+\d+\b", "", reference, flags=re.IGNORECASE
    )
    reference_numbers = {
        canonical_number(match.group())
        for match in NUMBER_PATTERN.finditer(reference_without_page_labels)
    }
    answer_numbers = {
        canonical_number(match.group())
        for match in NUMBER_PATTERN.finditer(answer)
    }
    reference_terms = {
        token for token in meaningful_tokens(reference)
        if not re.fullmatch(r"\d+", token)
    }
    answer_terms = meaningful_tokens(answer)
    term_coverage = len(reference_terms & answer_terms) / max(1, len(reference_terms))
    required_facts = [
        normalize(str(fact)) in normalize(answer)
        for fact in case["required_facts"]
    ]
    numbers_valid = reference_numbers <= answer_numbers
    terms_valid = not reference_terms or term_coverage >= 0.4
    expected_pages = set(case["expected_pages"])
    if case["expected_status"] == "abstained":
        citations_valid = not cited_pages
    elif case.get("relevance_mode") == "all":
        citations_valid = expected_pages <= cited_pages
    else:
        citations_valid = bool(expected_pages & cited_pages)
    return {
        "reference_numbers": sorted(reference_numbers),
        "answer_numbers": sorted(answer_numbers),
        "reference_number_recall": round(
            len(reference_numbers & answer_numbers) / max(1, len(reference_numbers)), 4
        ),
        "reference_term_coverage": round(term_coverage, 4),
        "numbers_valid": numbers_valid,
        "terms_valid": terms_valid,
        "facts_valid": (
            all(required_facts)
            and numbers_valid
            and (terms_valid or bool(reference_numbers))
        ),
        "citations_valid": citations_valid,
    }


def run(args: argparse.Namespace) -> dict[str, object]:
    cases = [normalize_case(case) for case in read_jsonl(args.cases)]
    if args.case_ids:
        selected_ids = set(args.case_ids)
        cases = [case for case in cases if case["case_id"] in selected_ids]
    args.output_dir.mkdir(parents=True, exist_ok=True)
    pipeline = RagPipeline(
        HybridRetriever(
            args.text_model_path,
            args.visual_model_path,
            args.qdrant_url,
            adaptive_routing=True,
            lazy_visual=True,
        ),
        LlamaCppClient(args.llm_host, args.llm_port),
        report_year=args.report_year,
    )
    records = []
    for index, case in enumerate(cases, start=1):
        result = pipeline.answer(
            case["question"],
            filters=RetrievalFilters(
                document_id=args.document_id,
                report_year=args.report_year,
            ),
        )
        cited_pages = {item["page"] for item in result["citations"]}
        reference = reference_checks(case, result["answer"], cited_pages)
        checks = {
            "status_valid": result["status"] == case["expected_status"],
            "facts_valid": reference["facts_valid"],
            "citations_valid": reference["citations_valid"],
        }
        records.append({
            **case,
            "result": result,
            "reference_evaluation": reference,
            **checks,
            "valid": all(checks.values()),
        })
        write_jsonl(records, args.output_dir / "results.jsonl")
        (args.output_dir / "progress.json").write_text(
            json.dumps({
                "completed": index,
                "total": len(cases),
                "last_case_id": case["case_id"],
                "valid_so_far": sum(item["valid"] for item in records),
                "updated_at": datetime.now(timezone.utc).isoformat(),
            }, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )
        print(
            f"Pipeline RAG: {index}/{len(cases)} {case['case_id']} "
            f"status={result['status']} valid={all(checks.values())}",
            flush=True,
        )
    total = len(records)
    report = {
        "schema_version": "1.0.0",
        "created_at": datetime.now(timezone.utc).isoformat(),
        "status": "validated",
        "cases": total,
        "valid_cases": sum(item["valid"] for item in records),
        "quality": {
            field: round(sum(item[field] for item in records) / total, 4)
            for field in ("status_valid", "facts_valid", "citations_valid")
        },
        "latency_seconds": {
            "retrieval_average": round(sum(
                item["result"]["timings"]["retrieval_seconds"] for item in records
            ) / total, 4),
            "total_average": round(sum(
                item["result"]["timings"]["total_seconds"] for item in records
            ) / total, 4),
            "answered_total_average": round(sum(
                item["result"]["timings"]["total_seconds"]
                for item in records
                if item["result"]["status"] == "answered"
            ) / max(1, sum(
                item["result"]["status"] == "answered" for item in records
            )), 4),
            "abstained_total_average": round(sum(
                item["result"]["timings"]["total_seconds"]
                for item in records
                if item["result"]["status"] == "abstained"
            ) / max(1, sum(
                item["result"]["status"] == "abstained" for item in records
            )), 4),
        },
    }
    write_jsonl(records, args.output_dir / "results.jsonl")
    (args.output_dir / "report.json").write_text(
        json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    return report


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Évalue le pipeline RAG bout en bout.")
    parser.add_argument("--cases", type=Path, required=True)
    parser.add_argument("--output-dir", type=Path, required=True)
    parser.add_argument(
        "--text-model-path", type=Path,
        default=Path(".model-cache/BAAI--bge-m3"),
    )
    parser.add_argument(
        "--visual-model-path", type=Path,
        default=Path(".model-cache/colsmol-500m/adapter"),
    )
    parser.add_argument("--qdrant-url", default="http://127.0.0.1:6333")
    parser.add_argument("--llm-host", default="127.0.0.1")
    parser.add_argument("--llm-port", type=int, default=8080)
    parser.add_argument("--document-id", default="rapport_activite_2024")
    parser.add_argument("--report-year", type=int, default=2024)
    parser.add_argument("--case-ids", nargs="*", default=[])
    return parser.parse_args()


if __name__ == "__main__":
    print(json.dumps(run(parse_args()), ensure_ascii=False, indent=2))
