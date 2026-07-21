from __future__ import annotations

import argparse
import csv
import json
import math
from dataclasses import asdict, dataclass
from pathlib import Path
from statistics import median
from typing import Any

import fitz  # PyMuPDF
from PIL import Image, ImageDraw, ImageFont


@dataclass(frozen=True)
class Thresholds:
    blank_max_vector_items: int = 10
    low_content_max_words: int = 15
    complex_min_drawings: int = 55
    complex_min_vector_items: int = 180
    very_complex_min_drawings: int = 200
    very_complex_min_vector_items: int = 450
    large_image_ratio: float = 0.35
    large_image_max_words: int = 350
    short_line_ratio: float = 0.68
    short_line_min_lines: int = 15
    short_line_max_words: int = 250


@dataclass
class PageFeatures:
    page_number: int
    width_pt: float
    height_pt: float
    char_count: int
    word_count: int
    text_block_count: int
    line_count: int
    short_line_ratio: float
    text_area_ratio: float
    image_count: int
    image_area_ratio: float
    drawing_count: int
    vector_item_count: int
    table_count: int
    max_font_size: float
    median_font_size: float
    extracted_text_preview: str


@dataclass
class PageDecision:
    page_number: int
    route: str
    confidence: float
    reasons: list[str]
    features: PageFeatures


def _safe_ratio(numerator: float, denominator: float) -> float:
    return 0.0 if denominator <= 0 else numerator / denominator


def _rect_area(rect: fitz.Rect) -> float:
    return max(0.0, rect.width) * max(0.0, rect.height)


def _extract_layout_metrics(page: fitz.Page) -> tuple[int, int, float, float, float, float]:
    data = page.get_text("dict")
    page_area = _rect_area(page.rect)
    text_block_count = 0
    line_lengths: list[int] = []
    text_areas = 0.0
    font_sizes: list[float] = []

    for block in data.get("blocks", []):
        if block.get("type") != 0:
            continue
        text_block_count += 1
        block_rect = fitz.Rect(block.get("bbox", (0, 0, 0, 0))) & page.rect
        text_areas += _rect_area(block_rect)
        for line in block.get("lines", []):
            line_text_parts: list[str] = []
            for span in line.get("spans", []):
                text = str(span.get("text", "")).strip()
                if text:
                    line_text_parts.append(text)
                size = span.get("size")
                if isinstance(size, (int, float)) and size > 0:
                    font_sizes.append(float(size))
            line_text = " ".join(line_text_parts).strip()
            if line_text:
                line_lengths.append(len(line_text.split()))

    short_lines = sum(1 for length in line_lengths if length <= 5)
    short_line_ratio = _safe_ratio(short_lines, len(line_lengths))
    text_area_ratio = min(1.0, _safe_ratio(text_areas, page_area))
    max_font = max(font_sizes, default=0.0)
    median_font = median(font_sizes) if font_sizes else 0.0
    return (
        text_block_count,
        len(line_lengths),
        short_line_ratio,
        text_area_ratio,
        max_font,
        median_font,
    )


def _extract_image_metrics(page: fitz.Page) -> tuple[int, float]:
    page_area = _rect_area(page.rect)
    image_count = 0
    image_area = 0.0
    seen: set[tuple[int, float, float, float, float]] = set()

    for image in page.get_images(full=True):
        xref = int(image[0])
        try:
            rects = page.get_image_rects(xref)
        except Exception:
            rects = []
        for rect in rects:
            clipped = fitz.Rect(rect) & page.rect
            key = (
                xref,
                round(clipped.x0, 2),
                round(clipped.y0, 2),
                round(clipped.x1, 2),
                round(clipped.y1, 2),
            )
            if key in seen:
                continue
            seen.add(key)
            image_count += 1
            image_area += _rect_area(clipped)

    return image_count, min(1.0, _safe_ratio(image_area, page_area))


def _extract_table_count(page: fitz.Page) -> int:
    try:
        return len(page.find_tables().tables)
    except Exception:
        return 0


def extract_features(page: fitz.Page, page_number: int) -> PageFeatures:
    raw_text = page.get_text("text")
    normalized_text = " ".join(raw_text.split())
    words = page.get_text("words")

    (
        text_block_count,
        line_count,
        short_line_ratio,
        text_area_ratio,
        max_font_size,
        median_font_size,
    ) = _extract_layout_metrics(page)

    image_count, image_area_ratio = _extract_image_metrics(page)
    drawings = page.get_drawings()
    vector_item_count = sum(len(drawing.get("items", [])) for drawing in drawings)

    return PageFeatures(
        page_number=page_number,
        width_pt=round(page.rect.width, 2),
        height_pt=round(page.rect.height, 2),
        char_count=len(normalized_text),
        word_count=len(words),
        text_block_count=text_block_count,
        line_count=line_count,
        short_line_ratio=round(short_line_ratio, 4),
        text_area_ratio=round(text_area_ratio, 4),
        image_count=image_count,
        image_area_ratio=round(image_area_ratio, 4),
        drawing_count=len(drawings),
        vector_item_count=vector_item_count,
        table_count=_extract_table_count(page),
        max_font_size=round(max_font_size, 2),
        median_font_size=round(median_font_size, 2),
        extracted_text_preview=normalized_text[:180],
    )


def classify_page(features: PageFeatures, thresholds: Thresholds) -> PageDecision:
    reasons: list[str] = []

    # Completely empty pages.
    if (
        features.word_count == 0
        and features.image_area_ratio < 0.01
        and features.vector_item_count <= thresholds.blank_max_vector_items
    ):
        return PageDecision(
            page_number=features.page_number,
            route="skip_blank",
            confidence=0.99,
            reasons=["aucun texte, aucune image significative et presque aucun objet vectoriel"],
            features=features,
        )

    # Front matter and separators are retained as metadata but not embedded.
    # Table detectors can produce false positives on decorative title pages,
    # therefore low-content pages are handled before table-based routing.
    if (
        features.word_count <= thresholds.low_content_max_words
        and features.drawing_count < thresholds.very_complex_min_drawings
        and features.vector_item_count < thresholds.very_complex_min_vector_items
    ):
        route = "skip_frontmatter" if features.page_number <= 8 else "section_divider"
        reasons.append("contenu textuel très faible")
        reasons.append("page utile comme repère documentaire, pas comme chunk de connaissance")
        return PageDecision(
            page_number=features.page_number,
            route=route,
            confidence=0.9,
            reasons=reasons,
            features=features,
        )

    multimodal_score = 0.0

    if features.table_count >= 1:
        multimodal_score += 2.5
        reasons.append(f"{features.table_count} tableau(x) détecté(s)")

    # A very large number of independent drawings almost always indicates
    # an organigram, a chart, a map or a financial table rendered as vectors.
    if features.drawing_count >= thresholds.very_complex_min_drawings:
        multimodal_score += 3.5
        reasons.append("forte densité d'objets vectoriels")

    # Moderate vector complexity matters mainly when the page is not already
    # dominated by continuous prose. This avoids routing decorative backgrounds
    # through the visual model.
    elif features.drawing_count >= thresholds.complex_min_drawings and features.word_count <= 300:
        multimodal_score += 2.0
        reasons.append("mise en page vectorielle complexe")

    elif (
        features.vector_item_count >= 500
        and features.drawing_count >= 40
        and features.word_count <= 250
    ):
        multimodal_score += 2.0
        reasons.append("structure graphique significative")

    # A large raster image is considered semantic only when little text was
    # extracted. Full-page decorative photos with rich text remain text pages.
    if features.image_area_ratio >= thresholds.large_image_ratio and features.word_count <= 100:
        multimodal_score += 1.5
        reasons.append("image occupant une part importante de la page")

    if (
        features.short_line_ratio >= thresholds.short_line_ratio
        and features.line_count >= thresholds.short_line_min_lines
        and features.word_count <= thresholds.short_line_max_words
    ):
        multimodal_score += 1.0
        reasons.append("nombreuses lignes courtes, typiques d'une infographie ou d'un schéma")

    if features.word_count < 40 and (features.drawing_count > 40 or features.image_area_ratio > 0.2):
        multimodal_score += 1.5
        reasons.append("peu de texte extrait malgré un contenu visuel dense")

    if multimodal_score >= 2.0:
        confidence = min(0.99, 0.7 + 0.06 * multimodal_score)
        return PageDecision(
            page_number=features.page_number,
            route="multimodal",
            confidence=round(confidence, 2),
            reasons=reasons,
            features=features,
        )

    return PageDecision(
        page_number=features.page_number,
        route="text",
        confidence=0.86,
        reasons=["texte extractible et absence de structure visuelle suffisamment complexe"],
        features=features,
    )


def analyze_pdf(pdf_path: Path, thresholds: Thresholds) -> list[PageDecision]:
    decisions: list[PageDecision] = []
    with fitz.open(pdf_path) as document:
        for index, page in enumerate(document):
            features = extract_features(page, index + 1)
            decisions.append(classify_page(features, thresholds))
    return decisions


def write_json(decisions: list[PageDecision], output_path: Path) -> None:
    output_path.write_text(
        json.dumps([asdict(decision) for decision in decisions], ensure_ascii=False, indent=2),
        encoding="utf-8",
    )


def write_csv(decisions: list[PageDecision], output_path: Path) -> None:
    rows: list[dict[str, Any]] = []
    for decision in decisions:
        row = asdict(decision.features)
        row.update(
            {
                "route": decision.route,
                "confidence": decision.confidence,
                "reasons": " | ".join(decision.reasons),
            }
        )
        rows.append(row)

    if not rows:
        return

    with output_path.open("w", encoding="utf-8-sig", newline="") as file:
        writer = csv.DictWriter(file, fieldnames=list(rows[0].keys()))
        writer.writeheader()
        writer.writerows(rows)


def _label_color(route: str) -> tuple[int, int, int]:
    return {
        "text": (49, 130, 189),
        "multimodal": (224, 112, 32),
        "section_divider": (112, 173, 71),
        "skip_frontmatter": (128, 128, 128),
        "skip_blank": (180, 180, 180),
    }.get(route, (80, 80, 80))


def render_contact_sheets(
    pdf_path: Path,
    decisions: list[PageDecision],
    output_dir: Path,
    dpi: int = 72,
    columns: int = 5,
    rows: int = 5,
) -> None:
    output_dir.mkdir(parents=True, exist_ok=True)
    scale = dpi / 72.0
    matrix = fitz.Matrix(scale, scale)
    thumb_width = 180
    margin = 10
    label_height = 34

    with fitz.open(pdf_path) as document:
        cards: list[Image.Image] = []
        for page, decision in zip(document, decisions, strict=True):
            pix = page.get_pixmap(matrix=matrix, alpha=False)
            image = Image.frombytes("RGB", (pix.width, pix.height), pix.samples)
            target_height = max(1, round(image.height * thumb_width / image.width))
            image = image.resize((thumb_width, target_height))

            card = Image.new("RGB", (thumb_width, target_height + label_height), "white")
            card.paste(image, (0, label_height))
            draw = ImageDraw.Draw(card)
            color = _label_color(decision.route)
            draw.rectangle((0, 0, thumb_width, label_height), fill=color)
            draw.text((5, 4), f"Page {decision.page_number}", fill="white")
            draw.text((5, 18), decision.route, fill="white")
            cards.append(card)

    page_capacity = columns * rows
    for sheet_index in range(math.ceil(len(cards) / page_capacity)):
        batch = cards[sheet_index * page_capacity : (sheet_index + 1) * page_capacity]
        cell_height = max(card.height for card in batch)
        sheet = Image.new(
            "RGB",
            (
                columns * thumb_width + (columns + 1) * margin,
                rows * cell_height + (rows + 1) * margin,
            ),
            (235, 235, 235),
        )
        for index, card in enumerate(batch):
            x = margin + (index % columns) * (thumb_width + margin)
            y = margin + (index // columns) * (cell_height + margin)
            sheet.paste(card, (x, y))
        sheet.save(output_dir / f"classification_contact_sheet_{sheet_index + 1}.jpg", quality=88)


def write_summary(decisions: list[PageDecision], output_path: Path) -> None:
    counts: dict[str, int] = {}
    pages_by_route: dict[str, list[int]] = {}
    for decision in decisions:
        counts[decision.route] = counts.get(decision.route, 0) + 1
        pages_by_route.setdefault(decision.route, []).append(decision.page_number)

    lines = ["# Résumé de classification", ""]
    for route in sorted(counts):
        pages = ", ".join(str(page) for page in pages_by_route[route])
        lines.append(f"- **{route}** : {counts[route]} page(s) - {pages}")
    output_path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Classifie les pages PDF avant routage vers embeddings texte ou multimodaux."
    )
    parser.add_argument("pdf", type=Path, help="Chemin du rapport PDF")
    parser.add_argument("--output-dir", type=Path, default=Path("outputs"))
    parser.add_argument("--preview-dpi", type=int, default=72)
    parser.add_argument("--no-preview", action="store_true")
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    pdf_path = args.pdf.resolve()
    output_dir = args.output_dir.resolve()
    output_dir.mkdir(parents=True, exist_ok=True)

    thresholds = Thresholds()
    decisions = analyze_pdf(pdf_path, thresholds)

    stem = pdf_path.stem
    write_json(decisions, output_dir / f"{stem}_page_classification.json")
    write_csv(decisions, output_dir / f"{stem}_page_classification.csv")
    write_summary(decisions, output_dir / f"{stem}_classification_summary.md")

    if not args.no_preview:
        render_contact_sheets(
            pdf_path,
            decisions,
            output_dir / "contact_sheets",
            dpi=args.preview_dpi,
        )

    counts: dict[str, int] = {}
    for decision in decisions:
        counts[decision.route] = counts.get(decision.route, 0) + 1
    print(json.dumps(counts, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
