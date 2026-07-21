import unittest

from services.generation.context_builder import build_context
from services.generation.local_client import LocalGeneration
from services.generation.rag_pipeline import RagPipeline
from services.generation.response_validation import (
    hydrate_citations,
    validate_generated_answer,
)
from services.retrieval.models import RetrievalCandidate


def candidate(page=54, text="Le revenu est de 3,64 MMDH."):
    return RetrievalCandidate(
        modality="text",
        source_id=f"p{page}",
        document_id="rapport_activite_2024",
        page=page,
        page_end=page,
        section="Finance",
        score=0.72,
        rank=1,
        payload={"text": text},
    )


class FakeRetriever:
    def __init__(self, query_results):
        self.query_results = query_results

    def retrieve(self, *args, **kwargs):
        return self.query_results


class FakeGenerator:
    def __init__(self, text):
        self.text = text
        self.calls = 0

    def generate(self, *args, **kwargs):
        self.calls += 1
        return LocalGeneration(self.text, 0.1, 0.5)


class GenerationPipelineTests(unittest.TestCase):
    def test_context_is_deduplicated_by_page(self):
        evidence = build_context([candidate(), candidate()], evidence_limit=3)
        self.assertEqual(len(evidence), 1)

    def test_context_prefers_sentence_matching_query(self):
        text = (
            "Introduction générale sans valeur. " * 30
            + "Le revenu RPC atteint exactement 3,64 MMDH en 2024."
        )
        evidence = build_context(
            [candidate(text=text)],
            query="Quel est le revenu RPC en 2024 ?",
            evidence_limit=1,
            max_characters=300,
        )
        self.assertIn("3,64 MMDH", evidence[0].text)

    def test_context_splits_semicolon_lists(self):
        text = (
            "Déploiement général du système ; "
            "Certification de la sécurité selon ISO 27001 ; "
            "Définition d'une stratégie RSE."
        )
        evidence = build_context(
            [candidate(page=23, text=text)],
            query="Quelle norme de sécurité est mentionnée ?",
            evidence_limit=1,
            max_characters=80,
        )
        self.assertIn("ISO 27001", evidence[0].text)

    def test_long_indicator_line_is_clipped_instead_of_discarded(self):
        text = (
            "Indicateurs 2024 Affiliés Attakmili 9 008 "
            + "données complémentaires " * 50
            + ". Le régime est encadré par un arrêté."
        )
        evidence = build_context(
            [candidate(page=46, text=text)],
            query="Quels sont les effectifs Attakmili en 2024 ?",
            evidence_limit=1,
            max_characters=120,
        )
        self.assertIn("9 008", evidence[0].text)

    def test_unknown_citation_is_rejected(self):
        evidence = build_context([candidate()])
        validated, error = validate_generated_answer(
            '{"answer":"3,64 MMDH.","citation_pages":[55]}',
            evidence,
        )
        self.assertIsNotNone(validated)
        self.assertEqual(validated.citation_pages, [54])

    def test_ungrounded_number_is_rejected(self):
        evidence = build_context([candidate()])
        validated, error = validate_generated_answer(
            '{"answer":"4,99 MMDH.","citation_pages":[54]}',
            evidence,
        )
        self.assertIsNone(validated)
        self.assertEqual(error, "ungrounded_number")

    def test_citations_are_hydrated_from_evidence(self):
        evidence = build_context([candidate()])
        citation = hydrate_citations([54], evidence, report_year=2024)[0]
        self.assertEqual(citation["section"], "Finance")
        self.assertEqual(citation["document_id"], "rapport_activite_2024")

    def test_abstention_does_not_call_generator(self):
        low = candidate(text="Le directeur est présenté.")
        low.score = 0.4
        generator = FakeGenerator("{}")
        pipeline = RagPipeline(
            FakeRetriever({
                "hybrid": [low],
                "text": [low],
                "visual": [],
                "lexical": [],
            }),
            generator,
        )
        result = pipeline.answer("Quelle est sa date de naissance ?")
        self.assertEqual(result["status"], "abstained")
        self.assertEqual(generator.calls, 0)

    def test_valid_generation_is_hydrated(self):
        item = candidate()
        generator = FakeGenerator(
            '{"answer":"Le revenu est de 3,64 MMDH.","citation_pages":[54]}'
        )
        pipeline = RagPipeline(
            FakeRetriever({
                "hybrid": [item],
                "text": [item],
                "visual": [],
                "lexical": [item],
            }),
            generator,
        )
        result = pipeline.answer("Quel est le revenu de 3,64 MMDH ?")
        self.assertEqual(result["status"], "answered")
        self.assertEqual(result["citations"][0]["page"], 54)

    def test_generation_prompt_limits_answer_length(self):
        from services.generation.rag_pipeline import SYSTEM_PROMPT
        self.assertIn("30 mots maximum", SYSTEM_PROMPT)

    def test_plain_answer_prefix_is_accepted_and_cited(self):
        evidence = build_context([candidate()])
        validated, error = validate_generated_answer(
            "answer: Le revenu est de 3,64 MMDH.",
            evidence,
        )
        self.assertIsNone(error)
        self.assertEqual(validated.citation_pages, [54])

    def test_year_alone_does_not_make_a_page_support_a_business_number(self):
        evidence = build_context([
            candidate(page=54, text="En 2024, le revenu est de 3,64 MMDH."),
            candidate(page=55, text="En 2024, le rendement est présenté."),
        ])
        validated, error = validate_generated_answer(
            "Le revenu 2024 est de 3,64 MMDH.",
            evidence,
        )
        self.assertIsNone(error)
        self.assertEqual(validated.citation_pages, [54])

    def test_incomplete_answer_is_rejected(self):
        evidence = build_context([candidate()])
        validated, error = validate_generated_answer(
            "Le revenu est", evidence
        )
        self.assertIsNone(validated)
        self.assertEqual(error, "incomplete_answer")


if __name__ == "__main__":
    unittest.main()
