from __future__ import annotations

from dataclasses import dataclass
import re

from services.retrieval.models import RetrievalCandidate
from services.retrieval.evidence_gate import meaningful_tokens


@dataclass(frozen=True)
class ContextEvidence:
    document_id: str
    page: int
    page_end: int
    section: str
    text: str
    source_id: str

    def to_dict(self) -> dict[str, object]:
        return {
            "document_id": self.document_id,
            "page": self.page,
            "page_end": self.page_end,
            "section": self.section,
            "text": self.text,
            "source_id": self.source_id,
        }


def candidate_text(candidate: RetrievalCandidate) -> str:
    direct = candidate.payload.get("text")
    if isinstance(direct, str) and direct.strip():
        return direct.strip()
    evidence = candidate.payload.get("evidence", {})
    for modality in ("text", "lexical", "visual"):
        value = evidence.get(modality, {}).get("text")
        if isinstance(value, str) and value.strip():
            return value.strip()
    return ""


def build_context(
    candidates: list[RetrievalCandidate],
    *,
    query: str | None = None,
    evidence_limit: int = 3,
    max_characters: int = 1200,
) -> list[ContextEvidence]:
    selected: list[ContextEvidence] = []
    seen_pages: set[tuple[str, int]] = set()
    remaining = max_characters
    ordered_candidates = candidates
    if query and {"age", "moyen", "personnel"} <= meaningful_tokens(query):
        query_terms = expanded_query_terms(query)
        ordered_candidates = sorted(
            candidates,
            key=lambda candidate: (
                -len(
                    meaningful_tokens(
                        f"{candidate.section} {candidate_text(candidate)}"
                    )
                    & query_terms
                ),
                candidate.rank,
            ),
        )
    for candidate in ordered_candidates:
        key = (candidate.document_id, candidate.page)
        if key in seen_pages:
            continue
        text = candidate_text(candidate)
        if not text or remaining <= 0:
            continue
        per_evidence_limit = min(
            remaining,
            max(300, max_characters // max(1, evidence_limit)),
        )
        clipped = compact_excerpt(text, query, per_evidence_limit)
        if not clipped:
            continue
        selected.append(
            ContextEvidence(
                document_id=candidate.document_id,
                page=candidate.page,
                page_end=candidate.page_end,
                section=candidate.section,
                text=clipped,
                source_id=candidate.source_id,
            )
        )
        seen_pages.add(key)
        remaining -= len(clipped)
        if len(selected) >= evidence_limit:
            break
    return selected


def compact_excerpt(text: str, query: str | None, limit: int) -> str:
    if len(text) <= limit:
        return text
    sentences = [
        sentence.strip()
        for sentence in re.split(
            r"(?<=[.!?;])\s+|[►•]\s*|\n+|\s+(?=contre\b|soit\b|alors que\b)",
            text,
            flags=re.IGNORECASE,
        )
        if sentence.strip()
    ]
    if not query or not sentences:
        return text[:limit].rstrip()
    query_terms = expanded_query_terms(query)
    ranked = sorted(
        enumerate(sentences),
        key=lambda item: (
            -len(meaningful_tokens(item[1]) & query_terms),
            -int(bool(re.search(r"\d", item[1]))),
            item[0],
        ),
    )
    selected_indexes = []
    used = 0
    for index, sentence in ranked:
        extra = len(sentence) + (1 if selected_indexes else 0)
        if extra > limit - used:
            if not selected_indexes:
                return sentence[:limit].rstrip()
            continue
        selected_indexes.append(index)
        used += extra
        if used >= limit * 0.8:
            break
    if not selected_indexes:
        return text[:limit].rstrip()
    return " ".join(sentences[index] for index in sorted(selected_indexes))


def expanded_query_terms(query: str) -> set[str]:
    query_terms = meaningful_tokens(query)
    synonym_groups = (
        {"effectif", "effectifs", "affilie", "affilies", "nombre"},
        {"performance", "rendement"},
        {"personnel", "capital", "humain", "effectif", "effectifs"},
    )
    for group in synonym_groups:
        if query_terms & group:
            query_terms |= group
    return query_terms
