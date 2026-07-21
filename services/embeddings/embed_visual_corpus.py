from __future__ import annotations

import argparse
import hashlib
import json
import shutil
from datetime import datetime, timezone
from pathlib import Path
from time import perf_counter
from typing import Any

import numpy as np
import torch
from PIL import Image
from colpali_engine.models import ColIdefics3, ColIdefics3Processor


MODEL_NAME = "vidore/colSmol-500M"
VECTOR_DIMENSION = 128


def read_jsonl(path: Path) -> list[dict[str, Any]]:
    with path.open("r", encoding="utf-8") as stream:
        return [json.loads(line) for line in stream if line.strip()]


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def atomic_write_jsonl(items: list[dict[str, Any]], path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(path.suffix + ".tmp")
    with temporary.open("w", encoding="utf-8", newline="\n") as stream:
        for item in items:
            stream.write(json.dumps(item, ensure_ascii=False) + "\n")
    temporary.replace(path)


def atomic_write_json(item: dict[str, Any], path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(path.suffix + ".tmp")
    temporary.write_text(
        json.dumps(item, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    temporary.replace(path)


def validate_vector(path: Path) -> tuple[int, int]:
    vector = np.load(path, mmap_mode="r")
    if vector.ndim != 2 or vector.shape[1] != VECTOR_DIMENSION:
        raise ValueError(f"Multivecteur invalide {path}: forme {vector.shape}.")
    if not np.isfinite(vector).all():
        raise ValueError(f"Multivecteur non fini: {path}.")
    return int(vector.shape[0]), int(vector.shape[1])


def load_model(model_path: Path) -> tuple[Any, Any]:
    model_source = str(model_path.resolve())
    adapter_config = json.loads(
        (model_path / "adapter_config.json").read_text(encoding="utf-8")
    )
    model = ColIdefics3.from_pretrained(
        adapter_config["base_model_name_or_path"],
        torch_dtype=torch.float32,
        device_map="cpu",
        attn_implementation="eager",
    )
    model.load_adapter(model_source)
    model = model.eval()
    processor = ColIdefics3Processor.from_pretrained(model_source)
    return model, processor


def manifest_entry(
    page: dict[str, Any],
    vector_path: Path,
    output_dir: Path,
    image_sha256: str,
    source: str,
    duration_seconds: float,
) -> dict[str, Any]:
    vector_count, vector_dimension = validate_vector(vector_path)
    return {
        "schema_version": "1.0.0",
        "embedding_id": f"{page['page_id']}_colsmol",
        "source_id": page["page_id"],
        "document_id": page["document_id"],
        "page_number": page["page_number"],
        "section": page["section"],
        "route": page["route"],
        "image_path": page["image_path"],
        "image_sha256": image_sha256,
        "model": MODEL_NAME,
        "model_revision": "main",
        "embedding_type": "multi_vector",
        "vector_count": vector_count,
        "vector_dimension": vector_dimension,
        "vector_file": str(vector_path.relative_to(output_dir)),
        "source": source,
        "duration_seconds": round(duration_seconds, 4),
    }


def load_valid_cache(
    manifest_path: Path,
    output_dir: Path,
    pages_by_id: dict[str, dict[str, Any]],
    normalized_dir: Path,
) -> dict[str, dict[str, Any]]:
    if not manifest_path.exists():
        return {}
    valid = {}
    for entry in read_jsonl(manifest_path):
        page = pages_by_id.get(entry.get("source_id"))
        if page is None or entry.get("model") != MODEL_NAME:
            continue
        image_path = normalized_dir / page["image_path"]
        vector_path = output_dir / entry["vector_file"]
        if (
            vector_path.exists()
            and entry.get("image_sha256") == sha256_file(image_path)
        ):
            validate_vector(vector_path)
            valid[page["page_id"]] = entry
    return valid


def run(args: argparse.Namespace) -> dict[str, Any]:
    started_at = datetime.now(timezone.utc)
    started = perf_counter()
    all_pages = read_jsonl(args.pages)
    pages = [page for page in all_pages if page["route"] == "multimodal"]
    if args.limit is not None:
        pages = pages[: args.limit]
    if not pages:
        raise ValueError("Aucune page multimodale à traiter.")
    pages_by_id = {page["page_id"]: page for page in pages}
    args.output_dir.mkdir(parents=True, exist_ok=True)
    vectors_dir = args.output_dir / "vectors"
    vectors_dir.mkdir(parents=True, exist_ok=True)
    manifest_path = args.output_dir / "manifest.jsonl"
    report_path = args.output_dir / "report.json"
    entries = load_valid_cache(
        manifest_path,
        args.output_dir,
        pages_by_id,
        args.normalized_dir,
    )
    reused_existing = len(entries)
    reused_seed = 0

    for page in pages:
        if page["page_id"] in entries or args.seed_dir is None:
            continue
        seed_path = args.seed_dir / f"{page['page_id']}.npy"
        if not seed_path.exists():
            continue
        validate_vector(seed_path)
        destination = vectors_dir / seed_path.name
        shutil.copy2(seed_path, destination)
        image_sha256 = sha256_file(args.normalized_dir / page["image_path"])
        entries[page["page_id"]] = manifest_entry(
            page,
            destination,
            args.output_dir,
            image_sha256,
            "benchmark_seed",
            0.0,
        )
        reused_seed += 1

    ordered_entries = [entries[p["page_id"]] for p in pages if p["page_id"] in entries]
    atomic_write_jsonl(ordered_entries, manifest_path)
    remaining = [page for page in pages if page["page_id"] not in entries]
    generated = 0
    model_load_seconds = 0.0
    if remaining:
        load_started = perf_counter()
        model, processor = load_model(args.model_path)
        model_load_seconds = perf_counter() - load_started
        for page in remaining:
            page_started = perf_counter()
            image_path = args.normalized_dir / page["image_path"]
            image_sha256 = sha256_file(image_path)
            with Image.open(image_path) as source_image:
                image = source_image.convert("RGB")
                batch = processor.process_images([image]).to("cpu")
            with torch.no_grad():
                embedding = model(**batch).cpu()
            if embedding.ndim == 4 and embedding.shape[1] == 1:
                embedding = embedding[:, 0]
            if embedding.ndim != 3 or embedding.shape[0] != 1:
                raise ValueError(
                    f"Sortie ColSmol inattendue pour {page['page_id']}: "
                    f"{tuple(embedding.shape)}."
                )
            vector = embedding[0].float().numpy()
            destination = vectors_dir / f"{page['page_id']}.npy"
            temporary = destination.with_suffix(".npy.tmp")
            with temporary.open("wb") as stream:
                np.save(stream, vector)
            temporary.replace(destination)
            entries[page["page_id"]] = manifest_entry(
                page,
                destination,
                args.output_dir,
                image_sha256,
                "generated",
                perf_counter() - page_started,
            )
            generated += 1
            ordered_entries = [
                entries[item["page_id"]]
                for item in pages
                if item["page_id"] in entries
            ]
            atomic_write_jsonl(ordered_entries, manifest_path)
            progress = {
                "status": "running",
                "total_pages": len(pages),
                "completed_pages": len(ordered_entries),
                "remaining_pages": len(pages) - len(ordered_entries),
                "last_page": page["page_number"],
                "updated_at": datetime.now(timezone.utc).isoformat(),
            }
            atomic_write_json(progress, report_path)
            print(
                f"ColSmol: {len(ordered_entries)}/{len(pages)} pages "
                f"(page {page['page_number']})",
                flush=True,
            )

    final_entries = [entries[page["page_id"]] for page in pages]
    atomic_write_jsonl(final_entries, manifest_path)
    duration = perf_counter() - started
    report = {
        "schema_version": "1.0.0",
        "created_at": started_at.isoformat(),
        "status": "validated",
        "model": MODEL_NAME,
        "route": "multimodal",
        "total_pages": len(pages),
        "completed_pages": len(final_entries),
        "reused_existing": reused_existing,
        "reused_seed": reused_seed,
        "generated": generated,
        "vector_dimension": VECTOR_DIMENSION,
        "model_load_seconds": round(model_load_seconds, 4),
        "duration_seconds": round(duration, 4),
    }
    atomic_write_json(report, report_path)
    return report


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Calcule les embeddings ColSmol du corpus avec reprise."
    )
    parser.add_argument("--pages", type=Path, required=True)
    parser.add_argument("--normalized-dir", type=Path, required=True)
    parser.add_argument("--model-path", type=Path, required=True)
    parser.add_argument("--output-dir", type=Path, required=True)
    parser.add_argument("--seed-dir", type=Path)
    parser.add_argument("--limit", type=int)
    return parser.parse_args()


def main() -> None:
    print(json.dumps(run(parse_args()), ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
