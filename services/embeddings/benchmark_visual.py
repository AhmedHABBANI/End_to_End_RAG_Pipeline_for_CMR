from __future__ import annotations

import argparse
import json
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
import torch
from PIL import Image
from colpali_engine.models import ColIdefics3, ColIdefics3Processor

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
    pages_path: Path,
    normalized_dir: Path,
    queries_path: Path,
    config_path: Path,
    output_dir: Path,
    page_limit: int | None,
    model_path: Path | None = None,
) -> dict[str, object]:
    config = load_config(config_path)["visual"]
    all_pages = read_jsonl(pages_path)
    selected_numbers = config["sample_pages"]
    if page_limit is not None:
        selected_numbers = selected_numbers[:page_limit]
    pages = [page for page in all_pages if page["page_number"] in selected_numbers]
    queries = [
        query
        for query in read_jsonl(queries_path)
        if any(page in selected_numbers for page in query["relevant_pages"])
    ]
    output_dir.mkdir(parents=True, exist_ok=True)
    vectors_dir = output_dir / "vectors"
    vectors_dir.mkdir(parents=True, exist_ok=True)
    rss_start = process_rss_mb()

    with Timer() as load_timer:
        model_source = str(model_path.resolve()) if model_path else config["model"]
        if model_path:
            adapter_config = json.loads(
                (model_path / "adapter_config.json").read_text(encoding="utf-8")
            )
            base_source = adapter_config["base_model_name_or_path"]
            model = ColIdefics3.from_pretrained(
                base_source,
                torch_dtype=torch.float32,
                device_map="cpu",
                attn_implementation="eager",
            )
            model.load_adapter(model_source)
            model = model.eval()
        else:
            model = ColIdefics3.from_pretrained(
                model_source,
                torch_dtype=torch.float32,
                device_map="cpu",
                attn_implementation="eager",
            ).eval()
        processor = ColIdefics3Processor.from_pretrained(model_source)

    image_embeddings: list[torch.Tensor] = []
    manifest = []
    with Timer() as image_timer:
        for page in pages:
            image = Image.open(normalized_dir / page["image_path"]).convert("RGB")
            batch = processor.process_images([image]).to("cpu")
            with torch.no_grad():
                embedding = model(**batch).cpu()
            if embedding.ndim == 4 and embedding.shape[1] == 1:
                embedding = embedding[:, 0]
            vector = embedding[0].float().numpy()
            image_embeddings.append(embedding[0])
            vector_path = vectors_dir / f"{page['page_id']}.npy"
            np.save(vector_path, vector)
            manifest.append(
                {
                    "embedding_id": f"{page['page_id']}_colsmol",
                    "source_id": page["page_id"],
                    "document_id": page["document_id"],
                    "page_number": page["page_number"],
                    "section": page["section"],
                    "model": config["model"],
                    "model_revision": "main",
                    "embedding_type": "multi_vector",
                    "vector_count": int(vector.shape[0]),
                    "vector_dimension": int(vector.shape[1]),
                    "vector_file": str(vector_path.relative_to(output_dir)),
                }
            )

    with Timer() as query_timer:
        query_batch = processor.process_queries([query["query"] for query in queries]).to("cpu")
        with torch.no_grad():
            query_embeddings = model(**query_batch).cpu()
        if query_embeddings.ndim == 4 and query_embeddings.shape[1] == 1:
            query_embeddings = query_embeddings[:, 0]
    scores = processor.score_multi_vector(query_embeddings, image_embeddings).cpu().numpy()
    top_k = min(int(config["top_k"]), len(pages))
    rankings = []
    for query_index, query in enumerate(queries):
        ranked_indexes = np.argsort(-scores[query_index])[:top_k]
        rankings.append(
            {
                **query,
                "candidates": [
                    {
                        "rank": rank,
                        "page": pages[index]["page_number"],
                        "page_id": pages[index]["page_id"],
                        "section": pages[index]["section"],
                        "score": round(float(scores[query_index, index]), 6),
                    }
                    for rank, index in enumerate(ranked_indexes, start=1)
                ],
            }
        )
    write_jsonl(manifest, output_dir / "manifest.jsonl")
    write_jsonl(rankings, output_dir / "rankings.jsonl")
    report = {
        "benchmark": "visual_multi_vector",
        "created_at": datetime.now(timezone.utc).isoformat(),
        "model": config["model"],
        "pages": len(pages),
        "queries": len(queries),
        "timings_seconds": {
            "model_load": load_timer.elapsed_seconds,
            "page_embedding": image_timer.elapsed_seconds,
            "query_embedding": query_timer.elapsed_seconds,
        },
        "throughput_pages_per_second": round(
            len(pages) / max(image_timer.elapsed_seconds, 0.0001), 4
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
    parser = argparse.ArgumentParser(description="Benchmark ColSmol sur un échantillon CMR.")
    parser.add_argument("--pages", type=Path, required=True)
    parser.add_argument("--normalized-dir", type=Path, required=True)
    parser.add_argument("--queries", type=Path, required=True)
    parser.add_argument("--config", type=Path, required=True)
    parser.add_argument("--output-dir", type=Path, required=True)
    parser.add_argument("--page-limit", type=int)
    parser.add_argument("--model-path", type=Path)
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    print(
        json.dumps(
            run(
                args.pages,
                args.normalized_dir,
                args.queries,
                args.config,
                args.output_dir,
                args.page_limit,
                args.model_path,
            ),
            ensure_ascii=False,
            indent=2,
        )
    )


if __name__ == "__main__":
    main()
