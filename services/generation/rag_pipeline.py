from __future__ import annotations

import json
import time
from typing import Any

from services.retrieval.evidence_gate import assess_evidence
from services.retrieval.models import RetrievalFilters

from .context_builder import build_context
from .local_client import LlamaCppClient, TokenCallback
from .response_validation import hydrate_citations, validate_generated_answer


SYSTEM_PROMPT = """Réponds uniquement avec une phrase factuelle en français.
Utilise exclusivement les preuves fournies.
N'invente aucun nom, chiffre ou unité.
Réponds à chaque élément demandé dans la question et n'ajoute aucun autre fait.
N'ajoute aucune comparaison qui n'est pas explicitement demandée.
La réponse contient 30 mots maximum. N'ajoute ni préambule, ni citation, ni JSON."""


def build_generation_prompt(question: str, evidence: list) -> str:
    blocks = "\n\n".join(
        f"[Preuve {index} — page {item.page} — {item.section}]\n{item.text}"
        for index, item in enumerate(evidence, start=1)
    )
    return f"Question: {question}\n\nPreuves:\n{blocks}"


class RagPipeline:
    def __init__(
        self,
        retriever: Any,
        generator: LlamaCppClient,
        *,
        report_year: int = 2024,
        evidence_limit: int = 2,
        max_context_characters: int = 700,
    ) -> None:
        self.retriever = retriever
        self.generator = generator
        self.report_year = report_year
        self.evidence_limit = evidence_limit
        self.max_context_characters = max_context_characters

    def answer(
        self,
        question: str,
        *,
        filters: RetrievalFilters | None = None,
        on_token: TokenCallback | None = None,
    ) -> dict[str, Any]:
        total_started = time.perf_counter()
        retrieval_started = time.perf_counter()
        results = self.retriever.retrieve(
            question,
            candidate_limit=10,
            limit=max(5, self.evidence_limit),
            filters=filters,
        )
        retrieval_seconds = time.perf_counter() - retrieval_started
        evidence = build_context(
            results["hybrid"],
            query=question,
            evidence_limit=self.evidence_limit,
            max_characters=self.max_context_characters,
        )
        gate_started = time.perf_counter()
        decision = assess_evidence(
            question,
            [
                (
                    candidate.payload.get("text", "")
                    + "\n"
                    + candidate.section
                )
                for candidate in results["hybrid"][:2]
            ],
            results["text"][0].score if results["text"] else 0.0,
            report_year=self.report_year,
        )
        gate_seconds = time.perf_counter() - gate_started
        base = {
            "question": question,
            "evidence_decision": decision.to_dict(),
            "timings": {
                "retrieval_seconds": round(retrieval_seconds, 4),
                "gate_seconds": round(gate_seconds, 4),
            },
        }
        if decision.decision == "abstain":
            base.update({
                "status": "abstained",
                "answer": (
                    f"Cette information n'est pas suffisamment documentée "
                    f"dans le rapport CMR {self.report_year}."
                ),
                "citations": [],
            })
            base["timings"]["total_seconds"] = round(
                time.perf_counter() - total_started, 4
            )
            return base
        if not evidence:
            base.update({
                "status": "generation_failed",
                "answer": "Aucune preuve textuelle exploitable n'a été trouvée.",
                "citations": [],
                "generation_error": "empty_context",
            })
            base["timings"]["total_seconds"] = round(
                time.perf_counter() - total_started, 4
            )
            return base
        try:
            generation = self.generator.generate(
                SYSTEM_PROMPT,
                build_generation_prompt(question, evidence),
                on_token,
            )
        except (OSError, RuntimeError, json.JSONDecodeError) as error:
            base.update({
                "status": "generation_failed",
                "answer": "Le générateur local est temporairement indisponible.",
                "citations": [],
                "generation_error": type(error).__name__,
            })
            base["timings"]["total_seconds"] = round(
                time.perf_counter() - total_started, 4
            )
            return base
        validated, validation_error = validate_generated_answer(
            generation.text, evidence
        )
        base["timings"].update({
            "first_token_seconds": generation.first_token_seconds,
            "generation_seconds": generation.total_seconds,
        })
        if validated is None:
            base.update({
                "status": "generation_failed",
                "answer": (
                    "La réponse générée n'a pas satisfait les contrôles "
                    "de fidélité documentaire."
                ),
                "citations": [],
                "generation_error": validation_error,
            })
        else:
            base.update({
                "status": "answered",
                "answer": validated.answer,
                "citations": hydrate_citations(
                    validated.citation_pages,
                    evidence,
                    report_year=self.report_year,
                ),
            })
        base["timings"]["total_seconds"] = round(
            time.perf_counter() - total_started, 4
        )
        return base
