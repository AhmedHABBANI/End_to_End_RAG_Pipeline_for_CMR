from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Literal


Modality = Literal["text", "visual", "lexical"]


@dataclass(frozen=True)
class RetrievalFilters:
    document_id: str | None = None
    report_year: int | None = None
    section: str | None = None
    page: int | None = None

    def to_qdrant(self, modality: Modality) -> dict[str, Any] | None:
        must: list[dict[str, Any]] = []
        if self.document_id is not None:
            must.append(
                {"key": "document_id", "match": {"value": self.document_id}}
            )
        if self.report_year is not None:
            must.append({"key": "report_year", "match": {"value": self.report_year}})
        if self.section is not None:
            must.append({"key": "section", "match": {"value": self.section}})
        if self.page is not None:
            if modality == "visual":
                must.append({"key": "page_number", "match": {"value": self.page}})
            else:
                must.extend(
                    [
                        {"key": "page_start", "range": {"lte": self.page}},
                        {"key": "page_end", "range": {"gte": self.page}},
                    ]
                )
        return {"must": must} if must else None


@dataclass
class RetrievalCandidate:
    modality: Modality
    source_id: str
    document_id: str
    page: int
    page_end: int
    section: str
    score: float
    rank: int
    payload: dict[str, Any]
    fused_score: float | None = None
    modality_ranks: dict[str, int] = field(default_factory=dict)
    modality_scores: dict[str, float] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        result = {
            "modality": self.modality,
            "source_id": self.source_id,
            "document_id": self.document_id,
            "page": self.page,
            "page_end": self.page_end,
            "section": self.section,
            "score": self.score,
            "rank": self.rank,
            "payload": self.payload,
        }
        if self.fused_score is not None:
            result["fused_score"] = self.fused_score
            result["modality_ranks"] = self.modality_ranks
            result["modality_scores"] = self.modality_scores
        return result
