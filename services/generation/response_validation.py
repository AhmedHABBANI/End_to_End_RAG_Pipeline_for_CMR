from __future__ import annotations

import json
import re
from dataclasses import dataclass
from typing import Any

from .context_builder import ContextEvidence
from services.retrieval.evidence_gate import meaningful_tokens


NUMBER_PATTERN = re.compile(r"\d+(?:[\s\u00a0.,]\d+)*")


@dataclass(frozen=True)
class ValidatedAnswer:
    answer: str
    citation_pages: list[int]


def parse_json_object(text: str) -> dict[str, Any] | None:
    cleaned = re.sub(r"^```(?:json)?\s*|\s*```$", "", text.strip())
    try:
        value = json.loads(cleaned)
    except json.JSONDecodeError:
        return None
    return value if isinstance(value, dict) else None


def normalized_number(value: str) -> str:
    return re.sub(r"[\s\u00a0]", "", value)


def validate_generated_answer(
    raw_text: str,
    evidence: list[ContextEvidence],
) -> tuple[ValidatedAnswer | None, str | None]:
    parsed = parse_json_object(raw_text)
    if parsed is not None:
        answer = parsed.get("answer")
    else:
        answer = re.sub(
            r"^\s*(?:answer|réponse)\s*:\s*",
            "",
            raw_text.strip(),
            flags=re.IGNORECASE,
        )
    if not isinstance(answer, str) or not answer.strip():
        return None, "missing_answer"
    if answer.strip()[-1] not in ".!?":
        return None, "incomplete_answer"
    evidence_numbers = {
        normalized_number(number)
        for item in evidence
        for number in NUMBER_PATTERN.findall(item.text)
    }
    answer_numbers = {
        normalized_number(number) for number in NUMBER_PATTERN.findall(answer)
    }
    if not answer_numbers.issubset(evidence_numbers):
        return None, "ungrounded_number"
    answer_terms = meaningful_tokens(answer)
    page_scores = []
    for item in evidence:
        item_numbers = {
            normalized_number(number) for number in NUMBER_PATTERN.findall(item.text)
        }
        matching_numbers = answer_numbers & item_numbers
        lexical_overlap = len(answer_terms & meaningful_tokens(item.text))
        page_scores.append((
            len(matching_numbers),
            lexical_overlap,
            item.page,
        ))
    non_year_numbers = {
        number
        for number in answer_numbers
        if not (len(number) == 4 and number.startswith("20"))
    }
    support_numbers = non_year_numbers or answer_numbers
    if support_numbers:
        cited_pages = [
            item.page
            for item in evidence
            if support_numbers & {
                normalized_number(number)
                for number in NUMBER_PATTERN.findall(item.text)
            }
        ]
    else:
        best = max(page_scores, default=(0, 0, 0))
        cited_pages = [best[2]] if best[2] and best[1] > 0 else []
    if not cited_pages:
        return None, "no_supporting_page"
    return ValidatedAnswer(
        answer=answer.strip(),
        citation_pages=list(dict.fromkeys(cited_pages)),
    ), None


def hydrate_citations(
    pages: list[int],
    evidence: list[ContextEvidence],
    *,
    report_year: int,
) -> list[dict[str, object]]:
    by_page = {item.page: item for item in evidence}
    return [
        {
            "document_id": by_page[page].document_id,
            "year": report_year,
            "page": page,
            "section": by_page[page].section,
            "source_id": by_page[page].source_id,
        }
        for page in pages
    ]
