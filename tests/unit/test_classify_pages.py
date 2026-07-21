import unittest

from services.ingestion.classify_pages import PageFeatures, Thresholds, classify_page


def make_features(**overrides: object) -> PageFeatures:
    values = {
        "page_number": 10,
        "width_pt": 600.0,
        "height_pt": 800.0,
        "char_count": 500,
        "word_count": 100,
        "text_block_count": 4,
        "line_count": 20,
        "short_line_ratio": 0.2,
        "text_area_ratio": 0.5,
        "image_count": 0,
        "image_area_ratio": 0.0,
        "drawing_count": 0,
        "vector_item_count": 0,
        "table_count": 0,
        "max_font_size": 20.0,
        "median_font_size": 10.0,
        "extracted_text_preview": "Texte de test",
    }
    values.update(overrides)
    return PageFeatures(**values)


class ClassifyPageTests(unittest.TestCase):
    def test_blank_page_is_skipped(self) -> None:
        decision = classify_page(
            make_features(word_count=0, char_count=0, text_block_count=0, line_count=0),
            Thresholds(),
        )
        self.assertEqual(decision.route, "skip_blank")

    def test_low_content_page_after_frontmatter_is_section_divider(self) -> None:
        decision = classify_page(make_features(word_count=10), Thresholds())
        self.assertEqual(decision.route, "section_divider")

    def test_table_page_is_multimodal(self) -> None:
        decision = classify_page(make_features(table_count=1), Thresholds())
        self.assertEqual(decision.route, "multimodal")

    def test_plain_page_is_text(self) -> None:
        decision = classify_page(make_features(), Thresholds())
        self.assertEqual(decision.route, "text")


if __name__ == "__main__":
    unittest.main()
