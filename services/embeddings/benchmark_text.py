from __future__ import annotations

import argparse
import json
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
from sentence_transformers import SentenceTransformer

from .benchmark_common import (
    Timer,
    environment_metadata,
    load_config,
    process_rss_mb,
    read_jsonl,
    retrieval_metrics,
    write_jsonl,
)


def run(
    chunks_path: Path,
    queries_path: Path,
    config_path: Path,
    output_dir: Path,
    model_path: Path | None = None,
) -> dict[str, object]:
    config = load_config(config_path)["text"]
    chunks = read_jsonl(chunks_path)
    queries = read_jsonl(queries_path)
    output_dir.mkdir(parents=True, exist_ok=True)
    rss_start = process_rss_mb()

    with Timer() as load_timer:
        model_source = str(model_path.resolve()) if model_path else config["model"]
        model = SentenceTransformer(model_source, device="cpu")
    revision = getattr(model, "_model_card_vars", {}).get("model_revision", "main")

    with Timer() as document_timer:
        document_vectors = model.encode(
            [chunk["text"] for chunk in chunks],
            batch_size=config["batch_size"],
            normalize_embeddings=config["normalize_embeddings"],
            show_progress_bar=True,
            convert_to_numpy=True,
        )
    with Timer() as query_timer:
        query_vectors = model.encode(
            [query["query"] for query in queries],
            batch_size=config["batch_size"],
            normalize_embeddings=config["normalize_embeddings"],
            show_progress_bar=False,
            convert_to_numpy=True,
        )

    scores = query_vectors @ document_vectors.T
    rankings = []
    top_k = int(config["top_k"])
    for query_index, query in enumerate(queries):
        ranked_indexes = np.argsort(-scores[query_index])[:top_k]
        candidates = [
            {
                "rank": rank,
                "chunk_id": chunks[index]["chunk_id"],
                "page": chunks[index]["page_start"],
                "section": chunks[index]["section"],
                "score": round(float(scores[query_index, index]), 6),
            }
            for rank, index in enumerate(ranked_indexes, start=1)
        ]
        rankings.append({**query, "candidates": candidates})

    vector_path = output_dir / "document_vectors.npy"
    np.save(vector_path, document_vectors)
    write_jsonl(rankings, output_dir / "rankings.jsonl")
    manifest = [
        {
            "embedding_id": f"{chunk['chunk_id']}_bge_m3",
            "source_id": chunk["chunk_id"],
            "document_id": chunk["document_id"],
            "page_start": chunk["page_start"],
            "page_end": chunk["page_end"],
            "section": chunk["section"],
            "model": config["model"],
            "model_revision": revision,
            "embedding_type": "dense",
            "dimension": int(document_vectors.shape[1]),
            "vector_file": vector_path.name,
            "vector_row": index,
        }
        for index, chunk in enumerate(chunks)
    ]
    write_jsonl(manifest, output_dir / "manifest.jsonl")
    report = {
        "benchmark": "text_dense",
        "created_at": datetime.now(timezone.utc).isoformat(),
        "model": config["model"],
        "model_revision": revision,
        "documents": len(chunks),
        "queries": len(queries),
        "dimension": int(document_vectors.shape[1]),
        "batch_size": config["batch_size"],
        "timings_seconds": {
            "model_load": load_timer.elapsed_seconds,
            "document_embedding": document_timer.elapsed_seconds,
            "query_embedding": query_timer.elapsed_seconds,
        },
        "throughput_documents_per_second": round(
            len(chunks) / max(document_timer.elapsed_seconds, 0.0001), 4
        ),
        "rss_mb": {"start": rss_start, "end": process_rss_mb()},
        "retrieval": retrieval_metrics(rankings, top_k),
        "environment": environment_metadata(),
    }
    (output_dir / "report.json").write_text(
        json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    return report


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Benchmark dense BGE-M3 sur les chunks CMR.")
    parser.add_argument("--chunks", type=Path, required=True)
    parser.add_argument("--queries", type=Path, required=True)
    parser.add_argument("--config", type=Path, required=True)
    parser.add_argument("--output-dir", type=Path, required=True)
    parser.add_argument("--model-path", type=Path)
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    print(
        json.dumps(
            run(args.chunks, args.queries, args.config, args.output_dir, args.model_path),
            ensure_ascii=False,
            indent=2,
        )
    )


if __name__ == "__main__":
    main()
