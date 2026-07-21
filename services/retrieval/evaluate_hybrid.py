from __future__ import annotations

import argparse
import json
from datetime import datetime, timezone
from pathlib import Path
from time import perf_counter
from typing import Any

from services.embeddings.benchmark_common import (
    read_jsonl,
    write_jsonl,
)

from .hybrid_retriever import HybridRetriever
from .evaluation_metrics import extended_retrieval_metrics
from .models import RetrievalCandidate, RetrievalFilters


def ranking_record(
    query: dict[str, Any],
    candidates: list[RetrievalCandidate],
    top_k: int,
) -> dict[str, Any]:
    return {
        **query,
        "candidates": [
            {
                "rank": rank,
                "page": candidate.page,
                "page_end": candidate.page_end,
                "section": candidate.section,
                "source_id": candidate.source_id,
                "score": round(candidate.score, 6),
                "fused_score": candidate.fused_score,
                "modality_ranks": candidate.modality_ranks,
            }
            for rank, candidate in enumerate(candidates[:top_k], start=1)
        ],
    }


def run(args: argparse.Namespace) -> dict[str, Any]:
    started = perf_counter()
    if args.queries is not None:
        queries = read_jsonl(args.queries)
    else:
        queries = read_jsonl(args.text_queries) + read_jsonl(args.visual_queries)
    retriever = HybridRetriever(
        args.text_model_path,
        args.visual_model_path,
        args.qdrant_url,
        args.rrf_k,
        args.text_weight,
        args.visual_weight,
        args.adaptive_routing,
    )
    rankings: dict[str, list[dict[str, Any]]] = {
        "text": [],
        "visual": [],
        "lexical": [],
        "hybrid": [],
    }
    filters = RetrievalFilters(
        document_id=args.document_id,
        report_year=args.report_year,
    )
    query_timings = []
    for index, query in enumerate(queries, start=1):
        query_started = perf_counter()
        results = retriever.retrieve(
            query["query"],
            candidate_limit=args.candidate_limit,
            limit=args.top_k,
            filters=filters,
        )
        routing_weights = retriever.weights_for(query["query"])
        query_timings.append(perf_counter() - query_started)
        for modality in rankings:
            record = ranking_record(query, results[modality], args.top_k)
            if modality == "hybrid":
                record["routing_weights"] = routing_weights
            rankings[modality].append(record)
        print(f"Retrieval hybride: {index}/{len(queries)} questions", flush=True)

    args.output_dir.mkdir(parents=True, exist_ok=True)
    metrics = {}
    for modality, records in rankings.items():
        write_jsonl(records, args.output_dir / f"{modality}_rankings.jsonl")
        metrics[modality] = extended_retrieval_metrics(records, args.top_k)
    report = {
        "schema_version": "1.0.0",
        "created_at": datetime.now(timezone.utc).isoformat(),
        "status": "validated",
        "queries": len(queries),
        "top_k": args.top_k,
        "candidate_limit": args.candidate_limit,
        "rrf": {
            "k": args.rrf_k,
            "text_weight": args.text_weight,
            "visual_weight": args.visual_weight,
            "adaptive_routing": args.adaptive_routing,
        },
        "filters": {
            "document_id": args.document_id,
            "report_year": args.report_year,
        },
        "metrics": metrics,
        "timings_seconds": {
            "total": round(perf_counter() - started, 4),
            "average_query": round(sum(query_timings) / len(query_timings), 4),
        },
    }
    (args.output_dir / "report.json").write_text(
        json.dumps(report, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    return report


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Évalue la recherche textuelle, visuelle et RRF."
    )
    parser.add_argument("--queries", type=Path)
    parser.add_argument("--text-queries", type=Path)
    parser.add_argument("--visual-queries", type=Path)
    parser.add_argument("--text-model-path", type=Path, required=True)
    parser.add_argument("--visual-model-path", type=Path, required=True)
    parser.add_argument("--output-dir", type=Path, required=True)
    parser.add_argument("--qdrant-url", default="http://127.0.0.1:6333")
    parser.add_argument("--document-id", default="rapport_activite_2024")
    parser.add_argument("--report-year", type=int, default=2024)
    parser.add_argument("--candidate-limit", type=int, default=10)
    parser.add_argument("--top-k", type=int, default=5)
    parser.add_argument("--rrf-k", type=int, default=60)
    parser.add_argument("--text-weight", type=float, default=1.0)
    parser.add_argument("--visual-weight", type=float, default=1.0)
    parser.add_argument("--adaptive-routing", action="store_true")
    args = parser.parse_args()
    if args.queries is None and (
        args.text_queries is None or args.visual_queries is None
    ):
        parser.error(
            "Utiliser --queries ou fournir --text-queries et --visual-queries."
        )
    return args


def main() -> None:
    print(json.dumps(run(parse_args()), ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
