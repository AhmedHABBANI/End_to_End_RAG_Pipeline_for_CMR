from __future__ import annotations

import argparse
import json
from collections import Counter
from pathlib import Path
from typing import Any

from services.embeddings.benchmark_common import read_jsonl


REQUIRED_FIELDS = {
    "schema_version",
    "query_id",
    "query",
    "answerable",
    "relevant_pages",
    "relevance_mode",
    "category",
    "expected_modality",
    "difficulty",
    "reference_answer",
    "expected_behavior",
}


def validate(records: list[dict[str, Any]], page_count: int = 73) -> dict[str, Any]:
    errors = []
    ids = [item.get("query_id") for item in records]
    if len(set(ids)) != len(ids):
        errors.append("Les query_id ne sont pas uniques.")
    for index, item in enumerate(records, start=1):
        missing = REQUIRED_FIELDS - item.keys()
        if missing:
            errors.append(f"Ligne {index}: champs absents {sorted(missing)}.")
            continue
        relevant = item["relevant_pages"]
        if item["answerable"]:
            if not relevant or item["reference_answer"] in (None, ""):
                errors.append(f"{item['query_id']}: preuve ou réponse absente.")
            if item["expected_behavior"] != "answer":
                errors.append(f"{item['query_id']}: comportement incohérent.")
        else:
            if relevant or item["reference_answer"] is not None:
                errors.append(f"{item['query_id']}: question sans réponse invalide.")
            if item["expected_behavior"] != "abstain":
                errors.append(f"{item['query_id']}: abstention attendue.")
        if any(not isinstance(page, int) or not 1 <= page <= page_count for page in relevant):
            errors.append(f"{item['query_id']}: page hors limites.")
        if item["relevance_mode"] == "all" and not item["answerable"]:
            errors.append(f"{item['query_id']}: relevance_mode incohérent.")
    if errors:
        raise ValueError("\n".join(errors))
    return {
        "status": "validated",
        "questions": len(records),
        "answerable": sum(bool(item["answerable"]) for item in records),
        "unanswerable": sum(not item["answerable"] for item in records),
        "multi_page": sum(len(item["relevant_pages"]) > 1 for item in records),
        "categories": dict(sorted(Counter(item["category"] for item in records).items())),
        "modalities": dict(
            sorted(Counter(item["expected_modality"] for item in records).items())
        ),
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="Valide le jeu d'évaluation CMR.")
    parser.add_argument("dataset", type=Path)
    args = parser.parse_args()
    print(
        json.dumps(
            validate(read_jsonl(args.dataset)),
            ensure_ascii=False,
            indent=2,
        )
    )


if __name__ == "__main__":
    main()
