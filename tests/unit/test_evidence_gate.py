import unittest

from services.retrieval.evidence_gate import assess_evidence


class EvidenceGateTests(unittest.TestCase):
    def test_unsupported_year_causes_abstention(self):
        result = assess_evidence(
            "Quel était le rendement en 2020 ?",
            ["Le rendement comptable 2024 est de 5,82 %."],
            0.72,
            report_year=2024,
        )
        self.assertEqual(result.decision, "abstain")
        self.assertEqual(result.signals["unsupported_years"], [2020])

    def test_supported_non_report_year_can_be_answered(self):
        result = assess_evidence(
            "Quel résultat en 2023 ?",
            ["Le résultat 2023 est de 12 millions de dirhams."],
            0.62,
            report_year=2024,
        )
        self.assertEqual(result.decision, "answer")

    def test_two_weak_signals_cause_abstention(self):
        result = assess_evidence(
            "Quelle est la date de naissance du directeur ?",
            ["M. Lotfi Boujendar assure la direction."],
            0.54,
            report_year=2024,
        )
        self.assertEqual(result.decision, "abstain")

    def test_boundary_coverage_is_not_sufficient_with_weak_dense_score(self):
        result = assess_evidence(
            "Quelle est la date de naissance du directeur de la CMR ?",
            ["Le directeur de la CMR est présenté."],
            0.54,
            report_year=2024,
        )
        self.assertEqual(result.signals["term_coverage"], 0.5)
        self.assertEqual(result.decision, "abstain")

    def test_strong_lexical_coverage_compensates_low_dense_score(self):
        result = assess_evidence(
            "Quelle norme de sécurité de l'information est mentionnée ?",
            ["La norme de sécurité de l'information ISO 27001 est obtenue."],
            0.48,
            report_year=2024,
        )
        self.assertEqual(result.decision, "answer")


if __name__ == "__main__":
    unittest.main()
