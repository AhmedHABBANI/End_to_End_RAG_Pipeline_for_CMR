from __future__ import annotations

from collections import defaultdict

from .models import RetrievalCandidate


def reciprocal_rank_fusion(
    rankings: dict[str, list[RetrievalCandidate]],
    *,
    rrf_k: int = 60,
    weights: dict[str, float] | None = None,
    limit: int = 10,
) -> list[RetrievalCandidate]:
    if rrf_k < 0:
        raise ValueError("rrf_k doit être positif ou nul.")
    weights = weights or {}
    page_scores: dict[tuple[str, int], float] = defaultdict(float)
    page_candidates: dict[tuple[str, int], list[RetrievalCandidate]] = defaultdict(list)
    modality_ranks: dict[tuple[str, int], dict[str, int]] = defaultdict(dict)
    modality_scores: dict[tuple[str, int], dict[str, float]] = defaultdict(dict)

    for modality, candidates in rankings.items():
        weight = float(weights.get(modality, 1.0))
        seen_pages: set[tuple[str, int]] = set()
        for candidate in candidates:
            key = (candidate.document_id, candidate.page)
            if key in seen_pages:
                continue
            seen_pages.add(key)
            page_scores[key] += weight / (rrf_k + candidate.rank)
            page_candidates[key].append(candidate)
            modality_ranks[key][modality] = candidate.rank
            modality_scores[key][modality] = candidate.score

    ordered_keys = sorted(
        page_scores,
        key=lambda key: (
            -page_scores[key],
            min(item.rank for item in page_candidates[key]),
            key[1],
        ),
    )[:limit]
    fused: list[RetrievalCandidate] = []
    for fused_rank, key in enumerate(ordered_keys, start=1):
        sources = page_candidates[key]
        representative = min(
            sources,
            key=lambda item: (item.rank, 0 if item.modality == "text" else 1),
        )
        payload = dict(representative.payload)
        payload["evidence"] = {
            item.modality: {
                "source_id": item.source_id,
                "score": item.score,
                "rank": item.rank,
                "text": item.payload.get("text"),
                "image_path": item.payload.get("image_path"),
            }
            for item in sources
        }
        fused.append(
            RetrievalCandidate(
                modality=representative.modality,
                source_id=representative.source_id,
                document_id=representative.document_id,
                page=representative.page,
                page_end=max(item.page_end for item in sources),
                section=representative.section,
                score=representative.score,
                rank=fused_rank,
                payload=payload,
                fused_score=round(page_scores[key], 10),
                modality_ranks=modality_ranks[key],
                modality_scores=modality_scores[key],
            )
        )
    return fused
