from __future__ import annotations

import argparse
import json
from datetime import datetime, timezone
from pathlib import Path
from time import perf_counter
from typing import Any

import numpy as np

from .index_text import batched, read_jsonl
from .qdrant_http import QdrantHttpClient, stable_point_id


MODEL_NAME = "vidore/colSmol-500M"
VECTOR_DIMENSION = 128
DEFAULT_COLLECTION = "cmr_visual_colsmol"


def validate_and_build_points(
    pages: list[dict[str, Any]],
    manifest: list[dict[str, Any]],
    embeddings_dir: Path,
    report_year: int,
) -> list[dict[str, Any]]:
    multimodal_pages = {
        page["page_id"]: page for page in pages if page["route"] == "multimodal"
    }
    if len(manifest) != len(multimodal_pages):
        raise ValueError(
            f"Corpus visuel incomplet: {len(manifest)} embeddings pour "
            f"{len(multimodal_pages)} pages."
        )
    points = []
    seen = set()
    for entry in manifest:
        source_id = entry["source_id"]
        if source_id in seen:
            raise ValueError(f"Embedding visuel dupliqué: {source_id}.")
        seen.add(source_id)
        page = multimodal_pages.get(source_id)
        if page is None:
            raise ValueError(f"Page multimodale inconnue: {source_id}.")
        if entry["model"] != MODEL_NAME:
            raise ValueError(f"Modèle inattendu pour {source_id}.")
        vector_path = embeddings_dir / entry["vector_file"]
        vector = np.load(vector_path)
        if vector.ndim != 2 or vector.shape[1] != VECTOR_DIMENSION:
            raise ValueError(f"Multivecteur invalide {source_id}: {vector.shape}.")
        if not np.isfinite(vector).all():
            raise ValueError(f"Valeurs non finies dans {source_id}.")
        points.append(
            {
                "id": stable_point_id(source_id, MODEL_NAME),
                "vector": vector.astype(float).tolist(),
                "payload": {
                    "schema_version": "1.0.0",
                    "source_id": source_id,
                    "document_id": page["document_id"],
                    "report_year": report_year,
                    "page_number": int(page["page_number"]),
                    "section": page["section"],
                    "route": page["route"],
                    "image_path": page["image_path"],
                    "image_sha256": entry["image_sha256"],
                    "word_count": int(page["word_count"]),
                    "table_count": int(page["table_count"]),
                    "classification_confidence": float(
                        page["classification_confidence"]
                    ),
                    "classification_reasons": page["classification_reasons"],
                    "embedding_model": entry["model"],
                    "embedding_revision": entry["model_revision"],
                    "vector_count": int(vector.shape[0]),
                },
            }
        )
    return points


def ensure_collection(client: QdrantHttpClient, collection_name: str) -> bool:
    existing = client.get_collection(collection_name)
    expected = {
        "size": VECTOR_DIMENSION,
        "distance": "Cosine",
        "multivector_config": {"comparator": "max_sim"},
    }
    if existing is None:
        client.create_collection(collection_name, expected)
        return True
    vector_config = existing["result"]["config"]["params"]["vectors"]
    comparator = vector_config.get("multivector_config", {}).get("comparator", "")
    if (
        int(vector_config["size"]) != VECTOR_DIMENSION
        or vector_config["distance"].lower() != "cosine"
        or comparator.lower() != "max_sim"
    ):
        raise ValueError(
            f"La collection {collection_name} a un contrat incompatible: "
            f"{vector_config}."
        )
    return False


def run(args: argparse.Namespace) -> dict[str, Any]:
    started_at = datetime.now(timezone.utc)
    started = perf_counter()
    pages = read_jsonl(args.pages)
    manifest = read_jsonl(args.manifest)
    points = validate_and_build_points(
        pages,
        manifest,
        args.embeddings_dir,
        args.report_year,
    )
    client = QdrantHttpClient(args.qdrant_url, args.timeout_seconds)
    created = ensure_collection(client, args.collection)
    indexed = 0
    for batch in batched(points, args.batch_size):
        client.upsert_points(args.collection, batch)
        indexed += len(batch)
        print(f"Indexation visuelle: {indexed}/{len(points)} pages", flush=True)
    for field_name, field_schema in (
        ("source_id", "keyword"),
        ("document_id", "keyword"),
        ("report_year", "integer"),
        ("page_number", "integer"),
        ("section", "keyword"),
        ("route", "keyword"),
        ("embedding_model", "keyword"),
    ):
        client.create_payload_index(args.collection, field_name, field_schema)
    count = client.count(args.collection)
    if count != len(points):
        raise RuntimeError(
            f"Validation Qdrant échouée: {count} pages, {len(points)} attendues."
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
            f"Smoke test visuel échoué: {actual_source_id}, "
            f"{expected_source_id} attendu."
        )
    report = {
        "schema_version": "1.0.0",
        "created_at": started_at.isoformat(),
        "status": "validated",
        "collection": args.collection,
        "collection_created": created,
        "embedding_model": MODEL_NAME,
        "vector_dimension": VECTOR_DIMENSION,
        "distance": "Cosine",
        "comparator": "max_sim",
        "source_pages": len(points),
        "indexed_pages": count,
        "batch_size": args.batch_size,
        "smoke_query": {
            "expected_source_id": expected_source_id,
            "top_source_id": actual_source_id,
            "top_score": round(float(smoke_results[0]["score"]), 7),
            "status": "validated",
        },
        "duration_seconds": round(perf_counter() - started, 4),
    }
    args.report.parent.mkdir(parents=True, exist_ok=True)
    args.report.write_text(
        json.dumps(report, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    return report


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Indexe les multivecteurs ColSmol dans Qdrant."
    )
    parser.add_argument("--pages", type=Path, required=True)
    parser.add_argument("--manifest", type=Path, required=True)
    parser.add_argument("--embeddings-dir", type=Path, required=True)
    parser.add_argument("--report", type=Path, required=True)
    parser.add_argument("--qdrant-url", default="http://127.0.0.1:6333")
    parser.add_argument("--collection", default=DEFAULT_COLLECTION)
    parser.add_argument("--report-year", type=int, required=True)
    parser.add_argument("--batch-size", type=int, default=1)
    parser.add_argument("--timeout-seconds", type=float, default=120.0)
    return parser.parse_args()


def main() -> None:
    print(json.dumps(run(parse_args()), ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
