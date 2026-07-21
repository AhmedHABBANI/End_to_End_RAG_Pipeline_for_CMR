from __future__ import annotations

import argparse
import json
from datetime import datetime, timezone
from pathlib import Path
from time import perf_counter

import torch

from services.embeddings.benchmark_common import read_jsonl, retrieval_metrics, write_jsonl
from services.embeddings.embed_visual_corpus import MODEL_NAME, load_model

from .qdrant_http import QdrantHttpClient


def run(args: argparse.Namespace) -> dict[str, object]:
    started = perf_counter()
    queries = read_jsonl(args.queries)
    model, processor = load_model(args.model_path)
    query_batch = processor.process_queries([item["query"] for item in queries]).to("cpu")
    with torch.no_grad():
        embeddings = model(**query_batch).cpu()
    if embeddings.ndim == 4 and embeddings.shape[1] == 1:
        embeddings = embeddings[:, 0]
    if embeddings.ndim != 3 or embeddings.shape[0] != len(queries):
        raise ValueError(f"Sortie requêtes ColSmol inattendue: {embeddings.shape}.")
    client = QdrantHttpClient(args.qdrant_url, args.timeout_seconds)
    rankings = []
    for index, query in enumerate(queries):
        results = client.query_points(
            args.collection,
            embeddings[index].float().tolist(),
            limit=args.top_k,
        )
        rankings.append(
            {
                **query,
                "candidates": [
                    {
                        "rank": rank,
                        "page": int(point["payload"]["page_number"]),
                        "page_id": point["payload"]["source_id"],
                        "section": point["payload"]["section"],
                        "score": round(float(point["score"]), 6),
                    }
                    for rank, point in enumerate(results, start=1)
                ],
            }
        )
    metrics = retrieval_metrics(rankings, args.top_k)
    report = {
        "schema_version": "1.0.0",
        "created_at": datetime.now(timezone.utc).isoformat(),
        "status": "validated",
        "collection": args.collection,
        "model": MODEL_NAME,
        "queries": len(queries),
        "top_k": args.top_k,
        "retrieval": metrics,
        "duration_seconds": round(perf_counter() - started, 4),
    }
    args.output_dir.mkdir(parents=True, exist_ok=True)
    write_jsonl(rankings, args.output_dir / "rankings.jsonl")
    (args.output_dir / "report.json").write_text(
        json.dumps(report, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    return report


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Valide le retrieval ColSmol directement dans Qdrant."
    )
    parser.add_argument("--queries", type=Path, required=True)
    parser.add_argument("--model-path", type=Path, required=True)
    parser.add_argument("--output-dir", type=Path, required=True)
    parser.add_argument("--qdrant-url", default="http://127.0.0.1:6333")
    parser.add_argument("--collection", default="cmr_visual_colsmol")
    parser.add_argument("--top-k", type=int, default=5)
    parser.add_argument("--timeout-seconds", type=float, default=120.0)
    return parser.parse_args()


def main() -> None:
    print(json.dumps(run(parse_args()), ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
