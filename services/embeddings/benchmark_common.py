from __future__ import annotations

import json
import platform
import time
from pathlib import Path
from typing import Any, Iterable

import psutil


def read_jsonl(path: Path) -> list[dict[str, Any]]:
    return [
        json.loads(line)
        for line in path.read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]


def write_jsonl(records: Iterable[dict[str, Any]], path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="\n") as file:
        for record in records:
            file.write(json.dumps(record, ensure_ascii=False) + "\n")


def load_config(path: Path) -> dict[str, Any]:
    return json.loads(path.read_text(encoding="utf-8"))


def process_rss_mb() -> float:
    return round(psutil.Process().memory_info().rss / 1024**2, 2)


def environment_metadata() -> dict[str, Any]:
    import torch

    return {
        "python": platform.python_version(),
        "platform": platform.platform(),
        "torch": torch.__version__,
        "device": "cuda" if torch.cuda.is_available() else "cpu",
        "cuda_available": torch.cuda.is_available(),
        "logical_cpu_count": psutil.cpu_count(),
        "ram_total_mb": round(psutil.virtual_memory().total / 1024**2, 2),
    }


def retrieval_metrics(
    rankings: list[dict[str, Any]], top_k: int
) -> dict[str, float]:
    reciprocal_ranks: list[float] = []
    hits_at_1 = 0
    hits_at_k = 0
    for result in rankings:
        relevant = set(result["relevant_pages"])
        pages = [candidate["page"] for candidate in result["candidates"]]
        rank = next((index + 1 for index, page in enumerate(pages) if page in relevant), None)
        reciprocal_ranks.append(0.0 if rank is None else 1.0 / rank)
        hits_at_1 += int(bool(pages and pages[0] in relevant))
        hits_at_k += int(any(page in relevant for page in pages[:top_k]))
    count = max(1, len(rankings))
    return {
        "recall_at_1": round(hits_at_1 / count, 4),
        f"recall_at_{top_k}": round(hits_at_k / count, 4),
        "mrr": round(sum(reciprocal_ranks) / count, 4),
    }


class Timer:
    def __enter__(self) -> "Timer":
        self.started = time.perf_counter()
        return self

    def __exit__(self, *_: object) -> None:
        self.elapsed_seconds = round(time.perf_counter() - self.started, 4)
