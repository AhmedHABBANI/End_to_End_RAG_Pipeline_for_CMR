from __future__ import annotations

from typing import Any

from services.embeddings.benchmark_common import retrieval_metrics


def extended_retrieval_metrics(
    rankings: list[dict[str, Any]],
    top_k: int,
) -> dict[str, Any]:
    answerable = [item for item in rankings if item.get("answerable", True)]
    unanswerable = [item for item in rankings if not item.get("answerable", True)]
    base = retrieval_metrics(answerable, top_k)
    all_pages_hits = 0
    multi_page_count = 0
    multi_page_hits = 0
    for item in answerable:
        relevant = set(item["relevant_pages"])
        retrieved = {
            candidate["page"] for candidate in item["candidates"][:top_k]
        }
        complete = relevant.issubset(retrieved)
        all_pages_hits += int(complete)
        if len(relevant) > 1:
            multi_page_count += 1
            multi_page_hits += int(complete)
    answerable_count = max(1, len(answerable))
    return {
        **base,
        f"all_relevant_pages_at_{top_k}": round(
            all_pages_hits / answerable_count, 4
        ),
        f"multi_page_complete_at_{top_k}": (
            round(multi_page_hits / multi_page_count, 4)
            if multi_page_count
            else None
        ),
        "answerable_questions": len(answerable),
        "unanswerable_questions": len(unanswerable),
        "abstention_evaluated": False,
    }
