import unittest

from services.retrieval.fusion import reciprocal_rank_fusion
from services.retrieval.evaluation_metrics import extended_retrieval_metrics
from services.retrieval.models import RetrievalCandidate, RetrievalFilters
from services.retrieval.routing import modality_weights
from services.retrieval.validate_evaluation_dataset import validate


def candidate(modality, page, rank, score=1.0):
    return RetrievalCandidate(
        modality=modality,
        source_id=f"{modality}_{page}",
        document_id="doc",
        page=page,
        page_end=page,
        section="section",
        score=score,
        rank=rank,
        payload={},
    )


class RetrievalFusionTests(unittest.TestCase):
    def test_page_present_in_both_modalities_is_promoted(self):
        fused = reciprocal_rank_fusion(
            {
                "text": [candidate("text", 10, 1), candidate("text", 20, 2)],
                "visual": [candidate("visual", 20, 1), candidate("visual", 30, 2)],
            },
            rrf_k=60,
            limit=3,
        )
        self.assertEqual(fused[0].page, 20)
        self.assertEqual(fused[0].modality_ranks, {"text": 2, "visual": 1})

    def test_duplicate_chunks_from_same_page_count_once_per_modality(self):
        fused = reciprocal_rank_fusion(
            {
                "text": [
                    candidate("text", 10, 1),
                    candidate("text", 10, 2),
                    candidate("text", 20, 3),
                ]
            },
            rrf_k=0,
            limit=2,
        )
        self.assertAlmostEqual(fused[0].fused_score, 1.0)

    def test_filters_build_page_ranges_for_text(self):
        result = RetrievalFilters(page=12).to_qdrant("text")
        self.assertEqual(len(result["must"]), 2)
        self.assertEqual(result["must"][0]["range"], {"lte": 12})
        self.assertEqual(result["must"][1]["range"], {"gte": 12})

    def test_filters_use_exact_page_for_visual(self):
        result = RetrievalFilters(page=12).to_qdrant("visual")
        self.assertEqual(
            result,
            {"must": [{"key": "page_number", "match": {"value": 12}}]},
        )

    def test_router_prioritizes_lexical_for_organigramme(self):
        self.assertEqual(
            modality_weights("Présente l'organigramme de la CMR."),
            {"text": 0.01, "visual": 0.01, "lexical": 1.0},
        )

    def test_router_prioritizes_text_for_direct_fact(self):
        self.assertEqual(
            modality_weights("Quelles sont les missions de la CMR ?"),
            {"text": 1.0, "visual": 0.01, "lexical": 0.01},
        )

    def test_extended_metrics_require_all_pages_for_multi_page_question(self):
        rankings = [
            {
                "answerable": True,
                "relevant_pages": [10, 11],
                "candidates": [{"page": 10}],
            }
        ]
        metrics = extended_retrieval_metrics(rankings, 5)
        self.assertEqual(metrics["recall_at_5"], 1.0)
        self.assertEqual(metrics["all_relevant_pages_at_5"], 0.0)
        self.assertEqual(metrics["multi_page_complete_at_5"], 0.0)

    def test_unanswerable_questions_are_excluded_from_recall(self):
        rankings = [
            {
                "answerable": True,
                "relevant_pages": [10],
                "candidates": [{"page": 10}],
            },
            {
                "answerable": False,
                "relevant_pages": [],
                "candidates": [{"page": 20}],
            },
        ]
        metrics = extended_retrieval_metrics(rankings, 5)
        self.assertEqual(metrics["recall_at_1"], 1.0)
        self.assertEqual(metrics["unanswerable_questions"], 1)
        self.assertFalse(metrics["abstention_evaluated"])

    def test_dataset_validator_accepts_answerable_and_abstention(self):
        base = {
            "schema_version": "1.0.0",
            "category": "test",
            "expected_modality": "text",
            "difficulty": "direct",
        }
        records = [
            {
                **base,
                "query_id": "a",
                "query": "Question documentée ?",
                "answerable": True,
                "relevant_pages": [10],
                "relevance_mode": "all",
                "reference_answer": "Réponse.",
                "expected_behavior": "answer",
            },
            {
                **base,
                "query_id": "b",
                "query": "Question absente ?",
                "answerable": False,
                "relevant_pages": [],
                "relevance_mode": "none",
                "reference_answer": None,
                "expected_behavior": "abstain",
            },
        ]
        result = validate(records)
        self.assertEqual(result["questions"], 2)


if __name__ == "__main__":
    unittest.main()
