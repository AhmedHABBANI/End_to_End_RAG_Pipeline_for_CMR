from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from services.retrieval.hybrid_retriever import HybridRetriever
from services.retrieval.models import RetrievalFilters

from .local_client import LlamaCppClient
from .rag_pipeline import RagPipeline


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Interroge le pipeline RAG CMR complet avec génération locale."
    )
    parser.add_argument("question")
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
    parser.add_argument("--llm-host", default="127.0.0.1")
    parser.add_argument("--llm-port", type=int, default=8080)
    parser.add_argument("--document-id", default="rapport_activite_2024")
    parser.add_argument("--report-year", type=int, default=2024)
    parser.add_argument("--section")
    parser.add_argument("--page", type=int)
    parser.add_argument("--show-raw-stream", action="store_true")
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    retriever = HybridRetriever(
        args.text_model_path,
        args.visual_model_path,
        args.qdrant_url,
        adaptive_routing=True,
        lazy_visual=True,
    )
    pipeline = RagPipeline(
        retriever,
        LlamaCppClient(args.llm_host, args.llm_port),
        report_year=args.report_year,
    )
    on_token = None
    if args.show_raw_stream:
        def emit(fragment: str) -> None:
            print(fragment, end="", flush=True, file=sys.stderr)
        on_token = emit
    result = pipeline.answer(
        args.question,
        filters=RetrievalFilters(
            document_id=args.document_id,
            report_year=args.report_year,
            section=args.section,
            page=args.page,
        ),
        on_token=on_token,
    )
    if args.show_raw_stream:
        print(file=sys.stderr)
    print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
