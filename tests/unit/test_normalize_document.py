import tempfile
import unittest
from pathlib import Path

from services.ingestion.normalize_document import (
    build_chunks,
    choose_page_title,
    clean_page_text,
    normalize_identifier,
    sha256_file,
)


class NormalizeDocumentTests(unittest.TestCase):
    def test_identifier_is_stable_ascii(self) -> None:
        self.assertEqual(normalize_identifier("Rapport d’activité 2024"), "rapport_d_activite_2024")

    def test_sha256_file_is_deterministic(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "sample.bin"
            path.write_bytes(b"CMR")
            self.assertEqual(
                sha256_file(path),
                "51d431785c8b33e5670d122d59fd796db8360cc352e528c5ef19a7550be2f0aa",
            )

    def test_cleaning_keeps_numbers_and_removes_margins(self) -> None:
        raw = "EN-TÊTE CMR\nMontant : 1 250,50 MDH\n25\n"
        cleaned = clean_page_text(raw, {"EN-TÊTE CMR"}, 25)
        self.assertEqual(cleaned, "Montant : 1 250,50 MDH")

    def test_cleaning_removes_only_identified_footer_number(self) -> None:
        raw = "Nombre de bénéficiaires : 70\n67\n"
        cleaned = clean_page_text(raw, set(), 70, {"67"})
        self.assertEqual(cleaned, "Nombre de bénéficiaires : 70")

    def test_chunks_keep_page_and_section_traceability(self) -> None:
        pages = [
            {
                "page_number": 12,
                "section": "Gouvernance",
                "route": "text",
                "clean_text": (
                    "La CMR présente sa gouvernance, ses instances, leurs missions "
                    "et les principales responsabilités institutionnelles associées."
                ),
            }
        ]
        chunks = build_chunks(pages, "rapport_activite_2024")
        self.assertEqual(len(chunks), 1)
        self.assertEqual(chunks[0]["page_start"], 12)
        self.assertEqual(chunks[0]["section"], "Gouvernance")

    def test_very_short_visual_text_does_not_create_a_chunk(self) -> None:
        pages = [
            {
                "page_number": 73,
                "section": "Résultats financiers",
                "route": "multimodal",
                "clean_text": "70",
            }
        ]
        self.assertEqual(build_chunks(pages, "rapport_activite_2024"), [])

    def test_explicit_text_exclusion_prevents_chunking(self) -> None:
        pages = [
            {
                "page_number": 7,
                "section": "Sommaire",
                "route": "text",
                "clean_text": "Sommaire avec suffisamment de mots pour devenir un chunk textuel normal.",
                "text_indexable": False,
            }
        ]
        self.assertEqual(build_chunks(pages, "rapport_activite_2024"), [])

    def test_section_divider_title_joins_its_lines(self) -> None:
        title = choose_page_title([], "section_divider", "GESTION\nADMINISTRATIVE\nDES RÉGIMES")
        self.assertEqual(title, "GESTION ADMINISTRATIVE DES RÉGIMES")

    def test_multiline_title_candidates_are_joined(self) -> None:
        from services.ingestion.normalize_document import TitleCandidate

        candidates = [
            TitleCandidate("Mot", 41.0, 0.1457, 3.5),
            TitleCandidate("du directeur", 41.0, 0.1935, 3.5),
        ]
        self.assertEqual(choose_page_title(candidates, "text", ""), "Mot du directeur")
