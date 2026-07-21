import json
import tempfile
import unittest
from pathlib import Path

from services.retrieval.lexical_retriever import LexicalRetriever, tokenize


class LexicalRetrieverTests(unittest.TestCase):
    def test_tokenize_normalizes_accents_and_punctuation(self):
        self.assertEqual(
            tokenize("Trésorerie-actif : 4 986 DH"),
            ["tresorerie", "actif", "4", "986", "dh"],
        )

    def test_bm25_prioritizes_exact_financial_terms(self):
        rows = [
            {
                "chunk_id": "p54",
                "document_id": "doc",
                "page_start": 54,
                "page_end": 54,
                "section": "Portefeuille",
                "text": "Le revenu du portefeuille RPC atteint 3,64 MMDH.",
            },
            {
                "chunk_id": "p55",
                "document_id": "doc",
                "page_start": 55,
                "page_end": 55,
                "section": "Performance",
                "text": "La performance comptable est présentée.",
            },
        ]
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "chunks.jsonl"
            path.write_text(
                "\n".join(json.dumps(row, ensure_ascii=False) for row in rows),
                encoding="utf-8",
            )
            results = LexicalRetriever(path).retrieve(
                "Quel est le revenu du portefeuille RPC ?"
            )
        self.assertEqual(results[0].page, 54)
        self.assertEqual(results[0].modality, "lexical")


if __name__ == "__main__":
    unittest.main()
