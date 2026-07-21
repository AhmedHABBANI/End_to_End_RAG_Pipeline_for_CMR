from __future__ import annotations

import argparse
import json
from datetime import datetime, timezone
from pathlib import Path
from time import perf_counter

import numpy as np
from sentence_transformers import SentenceTransformer

from .benchmark_common import read_jsonl, write_jsonl


MODEL_NAME = "BAAI/bge-m3"


def run(args: argparse.Namespace) -> dict[str, object]:
    started = perf_counter()
    chunks = read_jsonl(args.chunks)
    model = SentenceTransformer(str(args.model_path.resolve()), device="cpu")
    revision = getattr(model, "_model_card_vars", {}).get("model_revision", "main")
    vectors = model.encode(
        [chunk["text"] for chunk in chunks],
        batch_size=args.batch_size,
        normalize_embeddings=True,
        show_progress_bar=False,
        convert_to_numpy=True,
    )
    args.output_dir.mkdir(parents=True, exist_ok=True)
    vector_path = args.output_dir / "document_vectors.npy"
    np.save(vector_path, vectors)
    manifest = [
        {
            "embedding_id": f"{chunk['chunk_id']}_bge_m3",
            "source_id": chunk["chunk_id"],
            "document_id": chunk["document_id"],
            "page_start": chunk["page_start"],
            "page_end": chunk["page_end"],
            "section": chunk["section"],
            "model": MODEL_NAME,
            "model_revision": revision,
            "embedding_type": "dense",
            "dimension": int(vectors.shape[1]),
            "vector_file": vector_path.name,
            "vector_row": index,
        }
        for index, chunk in enumerate(chunks)
    ]
    write_jsonl(manifest, args.output_dir / "manifest.jsonl")
    report = {
        "schema_version": "1.0.0",
        "created_at": datetime.now(timezone.utc).isoformat(),
        "status": "validated",
        "model": MODEL_NAME,
        "model_revision": revision,
        "source_chunks": len(chunks),
        "dimension": int(vectors.shape[1]),
        "normalized": True,
        "duration_seconds": round(perf_counter() - started, 4),
    }
    (args.output_dir / "report.json").write_text(
        json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    return report


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Calcule les embeddings des transcriptions visuelles enrichies."
    )
    parser.add_argument("--chunks", type=Path, required=True)
    parser.add_argument("--model-path", type=Path, required=True)
    parser.add_argument("--output-dir", type=Path, required=True)
    parser.add_argument("--batch-size", type=int, default=2)
    return parser.parse_args()


if __name__ == "__main__":
    print(json.dumps(run(parse_args()), ensure_ascii=False, indent=2))
