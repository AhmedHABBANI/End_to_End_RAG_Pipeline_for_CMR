import unittest

from services.generation.benchmark_local import parse_json_object, validate_output


class GenerationBenchmarkTests(unittest.TestCase):
    def setUp(self):
        self.case = {
            "required_facts": ["3,64 MMDH"],
            "expected_pages": [54],
        }

    def test_json_fence_is_accepted(self):
        self.assertEqual(
            parse_json_object(
                '```json\n{"answer":"ok","citation_pages":[]}\n```'
            )["answer"],
            "ok",
        )

    def test_exact_fact_and_page_are_validated(self):
        result = validate_output(
            self.case,
            {
                "answer": "Le revenu atteint 3,64 MMDH.",
                "citation_pages": [54],
            },
        )
        self.assertTrue(all(result.values()))

    def test_wrong_page_is_rejected(self):
        result = validate_output(
            self.case,
            {
                "answer": "Le revenu atteint 3,64 MMDH.",
                "citation_pages": [55],
            },
        )
        self.assertFalse(result["citations_valid"])


if __name__ == "__main__":
    unittest.main()
