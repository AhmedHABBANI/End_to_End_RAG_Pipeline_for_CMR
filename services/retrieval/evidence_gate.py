from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass
from typing import Iterable


YEAR_PATTERN = re.compile(r"\b20\d{2}\b")
TOKEN_PATTERN = re.compile(r"[a-z0-9]+")
STOPWORDS = {
    "a", "au", "aux", "ce", "ces", "cette", "combien", "dans", "de", "des",
    "du", "elle", "en", "est", "etait", "exact", "il", "la", "le", "les",
    "montant", "par", "plus", "pour", "quel", "quelle", "quelles", "quels",
    "que", "qui", "rapport", "sa", "sera", "ses", "selon", "son", "sur", "un",
    "une",
}


def normalize(text: str) -> str:
    decomposed = unicodedata.normalize("NFKD", text.casefold())
    return "".join(
        character
        for character in decomposed
        if not unicodedata.combining(character)
    )


def meaningful_tokens(text: str) -> set[str]:
    return set(TOKEN_PATTERN.findall(normalize(text))) - STOPWORDS


@dataclass(frozen=True)
class EvidenceDecision:
    decision: str
    confidence: float
    reason: str
    signals: dict[str, object]

    def to_dict(self) -> dict[str, object]:
        return {
            "decision": self.decision,
            "confidence": self.confidence,
            "reason": self.reason,
            "signals": self.signals,
        }


def assess_evidence(
    query: str,
    evidence_texts: Iterable[str],
    dense_top_score: float,
    *,
    report_year: int,
    minimum_dense_score: float = 0.55,
    minimum_term_coverage: float = 0.5,
) -> EvidenceDecision:
    evidence = "\n".join(text for text in evidence_texts if text)
    query_tokens = meaningful_tokens(query)
    evidence_tokens = meaningful_tokens(evidence)
    covered = query_tokens & evidence_tokens
    coverage = len(covered) / max(1, len(query_tokens))
    query_years = {int(year) for year in YEAR_PATTERN.findall(query)}
    evidence_years = {int(year) for year in YEAR_PATTERN.findall(evidence)}
    unsupported_years = sorted(
        year
        for year in query_years
        if year != report_year and year not in evidence_years
    )
    weak_combined_signal = (
        dense_top_score < minimum_dense_score
        and coverage <= minimum_term_coverage
    )
    decision = "abstain" if unsupported_years or weak_combined_signal else "answer"
    dense_component = max(0.0, min(1.0, (dense_top_score - 0.35) / 0.4))
    confidence = round(0.55 * dense_component + 0.45 * coverage, 4)
    if unsupported_years:
        confidence = min(confidence, 0.25)
        reason = (
            "année demandée absente des meilleures preuves : "
            + ", ".join(map(str, unsupported_years))
        )
    elif weak_combined_signal:
        reason = "score dense et couverture des termes simultanément insuffisants"
    else:
        reason = "preuve suffisante selon le score dense et la couverture des termes"
    return EvidenceDecision(
        decision=decision,
        confidence=confidence,
        reason=reason,
        signals={
            "dense_top_score": round(dense_top_score, 6),
            "term_coverage": round(coverage, 4),
            "covered_terms": sorted(covered),
            "query_years": sorted(query_years),
            "evidence_years": sorted(evidence_years),
            "unsupported_years": unsupported_years,
            "minimum_dense_score": minimum_dense_score,
            "minimum_term_coverage": minimum_term_coverage,
        },
    )
