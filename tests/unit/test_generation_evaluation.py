from services.generation.evaluate_rag_pipeline import (
    normalize_case,
    reference_checks,
)


def test_normalize_phase4_case() -> None:
    case = normalize_case({
        "query_id": "e001",
        "query": "Question ?",
        "expected_behavior": "answer",
        "relevant_pages": [10],
    })

    assert case["case_id"] == "e001"
    assert case["question"] == "Question ?"
    assert case["expected_status"] == "answered"
    assert case["expected_pages"] == [10]


def test_reference_checks_accepts_locale_number_and_expected_page() -> None:
    case = normalize_case({
        "query_id": "e001",
        "query": "Question ?",
        "expected_behavior": "answer",
        "relevant_pages": [25],
        "relevance_mode": "all",
        "reference_answer": "Le taux est de 3,64 %.",
    })

    checks = reference_checks(case, "Le taux atteint 3.64 %.", {25})

    assert checks["numbers_valid"] is True
    assert checks["citations_valid"] is True


def test_reference_checks_requires_empty_citations_for_abstention() -> None:
    case = normalize_case({
        "query_id": "u001",
        "query": "Question hors corpus ?",
        "expected_behavior": "abstain",
        "relevant_pages": [],
        "reference_answer": "",
    })

    checks = reference_checks(case, "Information absente.", set())

    assert checks["facts_valid"] is True
    assert checks["citations_valid"] is True
