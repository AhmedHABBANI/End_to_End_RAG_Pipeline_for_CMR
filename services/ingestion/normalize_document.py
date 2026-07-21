from __future__ import annotations

import argparse
import hashlib
import json
import re
import unicodedata
from collections import Counter
from dataclasses import asdict, dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterable

import fitz


PIPELINE_VERSION = "2.0.0"
PAGE_SCHEMA_VERSION = "1.0.0"
CHUNK_SCHEMA_VERSION = "1.0.0"
DEFAULT_RENDER_DPI = 144
TARGET_CHUNK_WORDS = 460
MAX_CHUNK_WORDS = 620
MIN_CHUNK_WORDS = 80


@dataclass(frozen=True)
class TitleCandidate:
    text: str
    font_size: float
    y_ratio: float
    score: float


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as file:
        for block in iter(lambda: file.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def normalize_identifier(value: str) -> str:
    value = value.replace("’", " ").replace("'", " ")
    ascii_value = unicodedata.normalize("NFKD", value).encode("ascii", "ignore").decode()
    return re.sub(r"[^a-z0-9]+", "_", ascii_value.lower()).strip("_")


def normalize_line(value: str) -> str:
    return re.sub(r"\s+", " ", value).strip()


def extract_lines(page: fitz.Page) -> list[dict[str, Any]]:
    lines: list[dict[str, Any]] = []
    data = page.get_text("dict")
    for block in data.get("blocks", []):
        if block.get("type") != 0:
            continue
        for line in block.get("lines", []):
            spans = line.get("spans", [])
            text = normalize_line(" ".join(str(span.get("text", "")) for span in spans))
            if not text:
                continue
            sizes = [
                float(span["size"])
                for span in spans
                if isinstance(span.get("size"), (int, float)) and span["size"] > 0
            ]
            bbox = fitz.Rect(line.get("bbox", (0, 0, 0, 0)))
            lines.append(
                {
                    "text": text,
                    "bbox": [round(value, 2) for value in bbox],
                    "font_size": round(max(sizes, default=0.0), 2),
                }
            )
    return lines


def recurring_margin_lines(
    document: fitz.Document, min_ratio: float = 0.3
) -> set[str]:
    counter: Counter[str] = Counter()
    for page in document:
        seen_on_page: set[str] = set()
        for line in extract_lines(page):
            y0 = line["bbox"][1]
            y1 = line["bbox"][3]
            if y0 <= page.rect.height * 0.09 or y1 >= page.rect.height * 0.91:
                normalized = normalize_line(line["text"])
                if 3 <= len(normalized) <= 120:
                    seen_on_page.add(normalized)
        counter.update(seen_on_page)
    minimum = max(3, round(document.page_count * min_ratio))
    return {line for line, count in counter.items() if count >= minimum}


def clean_page_text(
    raw_text: str,
    recurring_lines: set[str],
    page_number: int,
    page_noise_lines: set[str] | None = None,
) -> str:
    page_noise_lines = page_noise_lines or set()
    source_lines = raw_text.replace("\r\n", "\n").replace("\r", "\n").split("\n")
    cleaned: list[str] = []
    for source_line in source_lines:
        line = normalize_line(source_line)
        if not line:
            if cleaned and cleaned[-1] != "":
                cleaned.append("")
            continue
        if line in recurring_lines or line in page_noise_lines:
            continue
        if line in {str(page_number), f"- {page_number} -"}:
            continue
        if cleaned and cleaned[-1].endswith("-") and line[:1].islower():
            cleaned[-1] = cleaned[-1][:-1] + line
        else:
            cleaned.append(line)
    while cleaned and cleaned[-1] == "":
        cleaned.pop()
    return "\n".join(cleaned)


def isolated_footer_numbers(page: fitz.Page, lines: list[dict[str, Any]]) -> set[str]:
    return {
        line["text"]
        for line in lines
        if line["bbox"][1] >= page.rect.height * 0.91
        and re.fullmatch(r"\d{1,3}", line["text"])
    }


def title_candidates(page: fitz.Page, lines: list[dict[str, Any]]) -> list[TitleCandidate]:
    candidates: list[TitleCandidate] = []
    body_sizes = [line["font_size"] for line in lines if line["font_size"] > 0]
    body_size = sorted(body_sizes)[len(body_sizes) // 2] if body_sizes else 0.0
    for line in lines:
        text = line["text"]
        font_size = line["font_size"]
        y_ratio = line["bbox"][1] / max(page.rect.height, 1)
        word_count = len(text.split())
        if y_ratio > 0.48 or not 2 <= len(text) <= 140 or word_count > 16:
            continue
        if re.fullmatch(r"[\d\s.,/%+-]+", text):
            continue
        score = 0.0
        if font_size >= max(14.0, body_size * 1.25):
            score += 2.0
        if y_ratio <= 0.25:
            score += 1.0
        if word_count <= 10:
            score += 0.5
        if text.isupper() and len(text) >= 4:
            score += 0.5
        if score >= 2.0:
            candidates.append(
                TitleCandidate(text, round(font_size, 2), round(y_ratio, 4), round(score, 2))
            )
    return sorted(candidates, key=lambda candidate: (-candidate.score, candidate.y_ratio))


def choose_page_title(
    candidates: list[TitleCandidate], route: str, clean_text: str
) -> str | None:
    if route == "section_divider" and clean_text:
        return normalize_line(clean_text)
    if candidates:
        primary = candidates[0]
        title_lines = [primary]
        nearby = sorted(
            (
                candidate
                for candidate in candidates[1:]
                if abs(candidate.font_size - primary.font_size) <= 0.5
                and candidate.score >= primary.score - 0.5
            ),
            key=lambda candidate: candidate.y_ratio,
        )
        for candidate in nearby:
            previous = title_lines[-1]
            if 0 < candidate.y_ratio - previous.y_ratio <= 0.065:
                combined = " ".join(item.text for item in [*title_lines, candidate])
                if len(combined) <= 140:
                    title_lines.append(candidate)
        return " ".join(candidate.text for candidate in title_lines)
    return None


def should_start_section(route: str, title: str | None, candidates: list[TitleCandidate]) -> bool:
    if not title:
        return False
    if route == "section_divider":
        return True
    return bool(candidates and candidates[0].score >= 3.0 and candidates[0].font_size >= 16)


def load_classification(path: Path) -> dict[int, dict[str, Any]]:
    records = json.loads(path.read_text(encoding="utf-8"))
    return {int(record["page_number"]): record for record in records}


def render_page(page: fitz.Page, output_path: Path, dpi: int) -> tuple[int, int]:
    scale = dpi / 72.0
    pixmap = page.get_pixmap(matrix=fitz.Matrix(scale, scale), alpha=False, colorspace=fitz.csRGB)
    pixmap.save(output_path)
    return pixmap.width, pixmap.height


def write_jsonl(records: Iterable[dict[str, Any]], path: Path) -> None:
    with path.open("w", encoding="utf-8", newline="\n") as file:
        for record in records:
            file.write(json.dumps(record, ensure_ascii=False) + "\n")


def split_paragraphs(text: str) -> list[str]:
    paragraphs = [normalize_line(part) for part in re.split(r"\n\s*\n", text)]
    return [paragraph for paragraph in paragraphs if paragraph]


def split_long_paragraph(paragraph: str, max_words: int) -> list[str]:
    words = paragraph.split()
    if len(words) <= max_words:
        return [paragraph]
    segments: list[str] = []
    start = 0
    while start < len(words):
        end = min(len(words), start + max_words)
        if end < len(words):
            sentence_floor = start + max_words // 2
            for index in range(end - 1, sentence_floor, -1):
                if words[index - 1].endswith((".", "!", "?", ";", ":")):
                    end = index
                    break
        segments.append(" ".join(words[start:end]))
        start = end
    return segments


def build_chunks(pages: list[dict[str, Any]], document_id: str) -> list[dict[str, Any]]:
    chunks: list[dict[str, Any]] = []
    serial = 1
    for page in pages:
        if (
            not page.get(
                "text_indexable",
                page["route"] in {"text", "multimodal"}
                and len(page["clean_text"].split()) >= 10,
            )
        ):
            continue
        paragraphs: list[str] = []
        for paragraph in split_paragraphs(page["clean_text"]):
            paragraphs.extend(split_long_paragraph(paragraph, MAX_CHUNK_WORDS))
        current: list[str] = []
        current_words = 0
        for paragraph in paragraphs:
            paragraph_words = len(paragraph.split())
            if current and current_words + paragraph_words > TARGET_CHUNK_WORDS:
                text = "\n\n".join(current)
                chunks.append(
                    make_chunk(document_id, serial, page, text)
                )
                serial += 1
                current = []
                current_words = 0
            current.append(paragraph)
            current_words += paragraph_words
            if current_words >= MAX_CHUNK_WORDS:
                text = "\n\n".join(current)
                chunks.append(make_chunk(document_id, serial, page, text))
                serial += 1
                current = []
                current_words = 0
        if current:
            text = "\n\n".join(current)
            if chunks and len(text.split()) < MIN_CHUNK_WORDS:
                previous = chunks[-1]
                if (
                    previous["page_end"] == page["page_number"]
                    and previous["section"] == page["section"]
                    and previous["word_count"] + len(text.split()) <= MAX_CHUNK_WORDS
                ):
                    previous["text"] += "\n\n" + text
                    previous["word_count"] = len(previous["text"].split())
                    previous["estimated_token_count"] = round(previous["word_count"] * 1.33)
                    continue
            chunks.append(make_chunk(document_id, serial, page, text))
            serial += 1
    return chunks


def make_chunk(
    document_id: str, serial: int, page: dict[str, Any], text: str
) -> dict[str, Any]:
    word_count = len(text.split())
    return {
        "schema_version": CHUNK_SCHEMA_VERSION,
        "chunk_id": f"{document_id}_p{page['page_number']:03d}_c{serial:04d}",
        "document_id": document_id,
        "page_start": page["page_number"],
        "page_end": page["page_number"],
        "section": page["section"],
        "route": page["route"],
        "text": text,
        "word_count": word_count,
        "estimated_token_count": round(word_count * 1.33),
    }


def build_validation_report(
    manifest: dict[str, Any],
    pages: list[dict[str, Any]],
    chunks: list[dict[str, Any]],
    output_dir: Path,
) -> str:
    route_counts = Counter(page["route"] for page in pages)
    samples: dict[str, list[dict[str, Any]]] = {}
    for route in ("text", "multimodal", "section_divider", "skip_frontmatter", "skip_blank"):
        route_pages = [page for page in pages if page["route"] == route]
        if route_pages:
            indexes = sorted({0, len(route_pages) // 2, len(route_pages) - 1})
            samples[route] = [route_pages[index] for index in indexes]
    lines = [
        "# Rapport de validation — ingestion normalisée",
        "",
        f"- Document : **{manifest['title']}**",
        f"- Identifiant : `{manifest['document_id']}`",
        f"- Empreinte SHA-256 : `{manifest['sha256']}`",
        f"- Pages : **{manifest['page_count']}**",
        f"- Images rendues : **{len(pages)}** à {manifest['render']['dpi']} DPI",
        f"- Chunks : **{len(chunks)}**",
        f"- Pages textuellement indexables : **{sum(1 for page in pages if page['text_indexable'])}**",
        "",
        "## Contrôles automatiques",
        "",
        f"- pages uniques et continues : {'OK' if [p['page_number'] for p in pages] == list(range(1, len(pages) + 1)) else 'ÉCHEC'} ;",
        f"- image présente pour chaque page : {'OK' if all((output_dir / p['image_path']).exists() for p in pages) else 'ÉCHEC'} ;",
        f"- texte brut conservé : {'OK' if all('raw_text' in p for p in pages) else 'ÉCHEC'} ;",
        f"- route conservée : {'OK' if all(p['route'] for p in pages) else 'ÉCHEC'} ;",
        f"- traçabilité des chunks : {'OK' if all(c['document_id'] == manifest['document_id'] for c in chunks) else 'ÉCHEC'} ;",
        f"- numéros de page isolés retirés : **{manifest['isolated_footer_numbers_removed']}** ;",
        f"- sommaire exclu du chunking : {'OK' if all(not p['text_indexable'] for p in pages if normalize_identifier(p['section'] or '') == 'sommaire') else 'ÉCHEC'} ;",
        "",
        "## Répartition des routes",
        "",
        "| Route | Pages |",
        "|---|---:|",
    ]
    for route in sorted(route_counts):
        lines.append(f"| `{route}` | {route_counts[route]} |")
    lines.extend(["", "## Échantillon à contrôler manuellement", ""])
    for route, route_samples in samples.items():
        lines.extend([f"### `{route}`", "", "| Page | Section | Titre détecté | Aperçu |", "|---:|---|---|---|"])
        for page in route_samples:
            preview = normalize_line(page["clean_text"])[:120].replace("|", "\\|")
            section = (page["section"] or "—").replace("|", "\\|")
            title = (page["detected_title"] or "—").replace("|", "\\|")
            lines.append(f"| {page['page_number']} | {section} | {title} | {preview or '—'} |")
        lines.append("")
    lines.extend(
        [
            "## Points nécessitant une validation humaine",
            "",
            "- pertinence des titres et sections détectés ;",
            "- absence de chiffres ou unités altérés par le nettoyage ;",
            "- pertinence du routage sur les pages de l'échantillon ;",
            "- lisibilité des images normalisées ;",
            "- cohérence et autonomie sémantique des chunks.",
            "",
            "> Aucun embedding n'a été produit pendant cette phase.",
        ]
    )
    return "\n".join(lines) + "\n"


def normalize_document(
    pdf_path: Path,
    classification_path: Path,
    output_dir: Path,
    title: str,
    institution: str,
    report_year: int,
    render_dpi: int = DEFAULT_RENDER_DPI,
) -> dict[str, int]:
    pdf_path = pdf_path.resolve()
    classification = load_classification(classification_path.resolve())
    document_id = normalize_identifier(f"rapport_activite_{report_year}")
    output_dir = output_dir.resolve()
    pages_dir = output_dir / "pages"
    pages_dir.mkdir(parents=True, exist_ok=True)

    with fitz.open(pdf_path) as document:
        if document.needs_pass:
            raise ValueError("Le PDF est protégé par mot de passe.")
        if document.page_count != len(classification):
            raise ValueError("Le nombre de classifications ne correspond pas au PDF.")
        recurring_lines = recurring_margin_lines(document)
        pages: list[dict[str, Any]] = []
        current_section: str | None = None
        encountered_section_divider = False
        for index, page in enumerate(document):
            page_number = index + 1
            decision = classification[page_number]
            raw_text = page.get_text("text")
            lines = extract_lines(page)
            footer_numbers = isolated_footer_numbers(page, lines)
            clean_text = clean_page_text(
                raw_text, recurring_lines, page_number, footer_numbers
            )
            candidates = title_candidates(page, lines)
            detected_title = choose_page_title(candidates, decision["route"], clean_text)
            if decision["route"] == "section_divider" and detected_title:
                current_section = detected_title
                encountered_section_divider = True
            elif (
                not encountered_section_divider
                and should_start_section(decision["route"], detected_title, candidates)
            ):
                current_section = detected_title
            image_path = pages_dir / f"page_{page_number:03d}.png"
            pixel_width, pixel_height = render_page(page, image_path, render_dpi)
            pages.append(
                {
                    "schema_version": PAGE_SCHEMA_VERSION,
                    "page_id": f"{document_id}_p{page_number:03d}",
                    "document_id": document_id,
                    "page_number": page_number,
                    "section": current_section,
                    "detected_title": detected_title,
                    "title_candidates": [asdict(candidate) for candidate in candidates[:5]],
                    "route": decision["route"],
                    "classification_confidence": decision["confidence"],
                    "classification_reasons": decision["reasons"],
                    "removed_footer_numbers": sorted(footer_numbers),
                    "raw_text": raw_text,
                    "clean_text": clean_text,
                    "text_indexable": (
                        decision["route"] in {"text", "multimodal"}
                        and len(clean_text.split()) >= 10
                        and normalize_identifier(current_section or "") != "sommaire"
                    ),
                    "text_exclusion_reason": (
                        "table_des_matieres"
                        if normalize_identifier(current_section or "") == "sommaire"
                        else (
                            "texte_insuffisant"
                            if decision["route"] in {"text", "multimodal"}
                            and len(clean_text.split()) < 10
                            else (
                                "route_non_textuelle"
                                if decision["route"] not in {"text", "multimodal"}
                                else None
                            )
                        )
                    ),
                    "image_path": f"pages/page_{page_number:03d}.png",
                    "image_width_px": pixel_width,
                    "image_height_px": pixel_height,
                    "word_count": len(page.get_text("words")),
                    "table_count": decision["features"]["table_count"],
                    "features": decision["features"],
                }
            )

        manifest = {
            "schema_version": "1.0.0",
            "pipeline_version": PIPELINE_VERSION,
            "document_id": document_id,
            "title": title,
            "institution": institution,
            "report_year": report_year,
            "source_file": pdf_path.name,
            "source_path": str(pdf_path),
            "sha256": sha256_file(pdf_path),
            "file_size_bytes": pdf_path.stat().st_size,
            "page_count": document.page_count,
            "status": "normalized_pending_review",
            "created_at": utc_now(),
            "render": {"format": "png", "dpi": render_dpi, "color_space": "RGB"},
            "classification_source": str(classification_path.resolve()),
            "recurring_margin_lines_removed": sorted(recurring_lines),
        }

    chunks = build_chunks(pages, document_id)
    manifest["normalized_page_count"] = len(pages)
    manifest["chunk_count"] = len(chunks)
    manifest["isolated_footer_numbers_removed"] = sum(
        len(page["removed_footer_numbers"]) for page in pages
    )
    manifest["route_counts"] = dict(sorted(Counter(page["route"] for page in pages).items()))
    manifest["text_indexable_page_count"] = sum(
        1 for page in pages if page["text_indexable"]
    )
    (output_dir / "manifest.json").write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    write_jsonl(pages, output_dir / "pages.jsonl")
    write_jsonl(chunks, output_dir / "chunks.jsonl")
    (output_dir / "validation_report.md").write_text(
        build_validation_report(manifest, pages, chunks, output_dir), encoding="utf-8"
    )
    return {"pages": len(pages), "chunks": len(chunks)}


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Produit les sorties normalisées d'un rapport CMR.")
    parser.add_argument("pdf", type=Path)
    parser.add_argument("--classification", type=Path, required=True)
    parser.add_argument("--output-dir", type=Path, required=True)
    parser.add_argument("--title", default="Rapport d'activité 2024")
    parser.add_argument("--institution", default="CMR")
    parser.add_argument("--report-year", type=int, default=2024)
    parser.add_argument("--render-dpi", type=int, default=DEFAULT_RENDER_DPI)
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    result = normalize_document(
        args.pdf,
        args.classification,
        args.output_dir,
        args.title,
        args.institution,
        args.report_year,
        args.render_dpi,
    )
    print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
