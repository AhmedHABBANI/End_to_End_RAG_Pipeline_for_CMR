from __future__ import annotations

import argparse
import json
from datetime import datetime, timezone
from pathlib import Path
from time import perf_counter
from typing import Any, Iterator

import numpy as np

from .qdrant_http import QdrantHttpClient, stable_point_id


EXPECTED_MODEL = "BAAI/bge-m3"
EXPECTED_DIMENSION = 1024
DEFAULT_COLLECTION = "cmr_text_bge_m3"


def read_jsonl(path: Path) -> list[dict[str, Any]]:
    with path.open("r", encoding="utf-8") as stream:
        return [json.loads(line) for line in stream if line.strip()]


def batched(items: list[dict[str, Any]], size: int) -> Iterator[list[dict[str, Any]]]:
    for start in range(0, len(items), size):
        yield items[start : start + size]


def validate_inputs(
    chunks: list[dict[str, Any]],
    manifest: list[dict[str, Any]],
    vectors: np.ndarray,
) -> dict[str, dict[str, Any]]:
    chunks_by_id = {chunk["chunk_id"]: chunk for chunk in chunks}
    if len(chunks_by_id) != len(chunks):
        raise ValueError("Les chunk_id ne sont pas uniques.")
    if len(manifest) != len(vectors):
        raise ValueError(
            f"Manifeste/vecteurs incohérents: {len(manifest)} != {len(vectors)}."
        )
    if vectors.ndim != 2 or vectors.shape[1] != EXPECTED_DIMENSION:
        raise ValueError(
            f"Dimension BGE-M3 attendue: (*, {EXPECTED_DIMENSION}), reçue: "
            f"{vectors.shape}."
        )
    rows = set()
    for item in manifest:
        source_id = item["source_id"]
        if source_id not in chunks_by_id:
            raise ValueError(f"Chunk absent du JSONL normalisé: {source_id}.")
        if item["model"] != EXPECTED_MODEL:
            raise ValueError(f"Modèle inattendu pour {source_id}: {item['model']}.")
        if int(item["dimension"]) != EXPECTED_DIMENSION:
            raise ValueError(f"Dimension inattendue pour {source_id}.")
        row = int(item["vector_row"])
        if not 0 <= row < len(vectors):
            raise ValueError(f"Ligne vectorielle invalide pour {source_id}: {row}.")
        rows.add(row)
    if len(rows) != len(manifest):
        raise ValueError("Les lignes vectorielles du manifeste ne sont pas uniques.")
    return chunks_by_id


def build_points(
    chunks_by_id: dict[str, dict[str, Any]],
    manifest: list[dict[str, Any]],
    vectors: np.ndarray,
    report_year: int,
) -> list[dict[str, Any]]:
    points = []
    for item in manifest:
        chunk = chunks_by_id[item["source_id"]]
        row = int(item["vector_row"])
        points.append(
            {
                "id": stable_point_id(chunk["chunk_id"], EXPECTED_MODEL),
                "vector": vectors[row].astype(float).tolist(),
                "payload": {
                    "schema_version": "1.0.0",
                    "source_id": chunk["chunk_id"],
                    "document_id": chunk["document_id"],
                    "report_year": report_year,
                    "page_start": int(chunk["page_start"]),
                    "page_end": int(chunk["page_end"]),
                    "section": chunk["section"],
                    "route": chunk["route"],
                    "text": chunk["text"],
                    "word_count": int(chunk["word_count"]),
                    "estimated_token_count": int(chunk["estimated_token_count"]),
                    "embedding_model": item["model"],
                    "embedding_revision": item["model_revision"],
                },
            }
        )
    return points


def ensure_collection(
    client: QdrantHttpClient,
    collection_name: str,
) -> bool:
    existing = client.get_collection(collection_name)
    if existing is None:
        client.create_collection(
            collection_name,
            {"size": EXPECTED_DIMENSION, "distance": "Cosine"},
        )
        return True
    vector_config = existing["result"]["config"]["params"]["vectors"]
    if (
        int(vector_config["size"]) != EXPECTED_DIMENSION
        or vector_config["distance"].lower() != "cosine"
    ):
        raise ValueError(
            f"La collection {collection_name} existe avec un contrat incompatible: "
            f"{vector_config}."
        )
    return False


def run(args: argparse.Namespace) -> dict[str, Any]:
    started_at = datetime.now(timezone.utc)
    started = perf_counter()
    chunks = read_jsonl(args.chunks)
    manifest = read_jsonl(args.manifest)
    vectors = np.load(args.vectors, mmap_mode="r")
    chunks_by_id = validate_inputs(chunks, manifest, vectors)
    points = build_points(chunks_by_id, manifest, vectors, args.report_year)
    client = QdrantHttpClient(args.qdrant_url, args.timeout_seconds)
    created = ensure_collection(client, args.collection)
    indexed = 0
    for batch in batched(points, args.batch_size):
        client.upsert_points(args.collection, batch)
        indexed += len(batch)
        print(f"Indexation textuelle: {indexed}/{len(points)} points")
    for field_name, field_schema in (
        ("source_id", "keyword"),
        ("document_id", "keyword"),
        ("report_year", "integer"),
        ("page_start", "integer"),
        ("page_end", "integer"),
        ("section", "keyword"),
        ("route", "keyword"),
        ("embedding_model", "keyword"),
    ):
        client.create_payload_index(args.collection, field_name, field_schema)
    count = client.count(args.collection)
    if count != len(points):
        raise RuntimeError(
            f"Validation Qdrant échouée: {count} points, {len(points)} attendus."
        )
    smoke_results = client.query_points(
        args.collection,
        points[0]["vector"],
        limit=min(3, len(points)),
    )
    expected_source_id = points[0]["payload"]["source_id"]
    actual_source_id = smoke_results[0]["payload"]["source_id"]
    if actual_source_id != expected_source_id:
        raise RuntimeError(
            "Smoke test Qdrant échoué: "
            f"{actual_source_id} reçu, {expected_source_id} attendu."
        )
    report = {
        "schema_version": "1.0.0",
        "created_at": started_at.isoformat(),
        "collection": args.collection,
        "collection_created": created,
        "qdrant_url": args.qdrant_url,
        "embedding_model": EXPECTED_MODEL,
        "vector_dimension": EXPECTED_DIMENSION,
        "distance": "Cosine",
        "source_points": len(points),
        "indexed_points": count,
        "batch_size": args.batch_size,
        "smoke_query": {
            "expected_source_id": expected_source_id,
            "top_source_id": actual_source_id,
            "top_score": round(float(smoke_results[0]["score"]), 7),
            "status": "validated",
        },
        "duration_seconds": round(perf_counter() - started, 4),
        "status": "validated",
    }
    args.report.parent.mkdir(parents=True, exist_ok=True)
    args.report.write_text(
        json.dumps(report, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    return report


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Indexe les embeddings textuels BGE-M3 dans Qdrant."
    )
    parser.add_argument("--chunks", type=Path, required=True)
    parser.add_argument("--manifest", type=Path, required=True)
    parser.add_argument("--vectors", type=Path, required=True)
    parser.add_argument("--report", type=Path, required=True)
    parser.add_argument("--qdrant-url", default="http://127.0.0.1:6333")
    parser.add_argument("--collection", default=DEFAULT_COLLECTION)
    parser.add_argument("--report-year", type=int, required=True)
    parser.add_argument("--batch-size", type=int, default=16)
    parser.add_argument("--timeout-seconds", type=float, default=30.0)
    return parser.parse_args()


def main() -> None:
    print(json.dumps(run(parse_args()), ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
