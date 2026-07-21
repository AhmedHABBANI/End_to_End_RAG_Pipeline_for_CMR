from __future__ import annotations

import argparse
import json
from pathlib import Path

from .hybrid_retriever import HybridRetriever
from .evidence_gate import assess_evidence
from .models import RetrievalFilters


def main() -> None:
    args = parse_args()
    retriever = HybridRetriever(
        args.text_model_path,
        args.visual_model_path,
        args.qdrant_url,
        args.rrf_k,
        adaptive_routing=True,
    )
    filters = RetrievalFilters(
        document_id=args.document_id,
        report_year=args.report_year,
        section=args.section,
        page=args.page,
    )
    results = retriever.retrieve(
        args.query,
        candidate_limit=args.candidate_limit,
        limit=args.limit,
        filters=filters,
    )
    decision = assess_evidence(
        args.query,
        [
            candidate.payload.get("text", "")
            + "\n"
            + candidate.payload.get("section", "")
            for candidate in results["hybrid"][:2]
        ],
        results["text"][0].score if results["text"] else 0.0,
        report_year=args.report_year,
    )
    output = {
        "query": args.query,
        "filters": {
            "document_id": args.document_id,
            "report_year": args.report_year,
            "section": args.section,
            "page": args.page,
        },
        "routing_weights": retriever.weights_for(args.query),
        "evidence_decision": decision.to_dict(),
        "candidates": [
            candidate.to_dict() for candidate in results["hybrid"]
        ],
    }
    print(json.dumps(output, ensure_ascii=False, indent=2))


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Interroge les index CMR avec routage adaptatif et RRF."
    )
    parser.add_argument("query")
    parser.add_argument(
        "--text-model-path",
        type=Path,
        default=Path(".model-cache/BAAI--bge-m3"),
    )
    parser.add_argument(
        "--visual-model-path",
        type=Path,
        default=Path(".model-cache/colsmol-500m/adapter"),
    )
    parser.add_argument("--qdrant-url", default="http://127.0.0.1:6333")
    parser.add_argument("--document-id", default="rapport_activite_2024")
    parser.add_argument("--report-year", type=int, default=2024)
    parser.add_argument("--section")
    parser.add_argument("--page", type=int)
    parser.add_argument("--candidate-limit", type=int, default=10)
    parser.add_argument("--limit", type=int, default=5)
    parser.add_argument("--rrf-k", type=int, default=60)
    return parser.parse_args()


if __name__ == "__main__":
    main()
