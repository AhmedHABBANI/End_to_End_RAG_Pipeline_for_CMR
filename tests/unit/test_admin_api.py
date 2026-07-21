from pathlib import Path

from apps.admin_api.server import AdminRepository


DATA_ROOT = Path("data/processed")
DOCUMENT_ID = "rapport_activite_2024"


def test_repository_lists_normalized_document() -> None:
    documents = AdminRepository(DATA_ROOT).documents()

    assert len(documents) == 1
    assert documents[0]["document_id"] == DOCUMENT_ID
    assert documents[0]["page_count"] == 73
    assert documents[0]["chunk_count"] == 44


def test_repository_filters_multimodal_pages() -> None:
    result = AdminRepository(DATA_ROOT).pages(
        DOCUMENT_ID, route="multimodal", offset=0, limit=100
    )

    assert result["total"] == 37
    assert all(page["route"] == "multimodal" for page in result["items"])


def test_repository_returns_page_and_safe_image() -> None:
    repository = AdminRepository(DATA_ROOT)
    page = repository.page(DOCUMENT_ID, 19)
    image = repository.page_image(DOCUMENT_ID, 19)

    assert page["section"] == "CAPITAL HUMAIN 2024"
    assert "49 ans" in page["clean_text"]
    assert image.name == "page_019.png"
    assert image.is_file()


def test_repository_rejects_path_traversal() -> None:
    try:
        AdminRepository(DATA_ROOT).document("../rapport_activite_2024")
    except KeyError:
        pass
    else:
        raise AssertionError("La traversée de chemin doit être rejetée.")


def test_repository_uploads_pdf_to_registry(tmp_path: Path) -> None:
    repository = AdminRepository(tmp_path / "processed")
    document = repository.upload_pdf(
        b"%PDF-1.7\nmock content",
        filename="Rapport 2025.pdf",
        title="Rapport d'activité 2025",
        report_year=2025,
    )

    assert document["status"] == "uploaded"
    assert Path(document["source_path"]).is_file()
    assert repository.documents()[0]["document_id"] == document["document_id"]


def test_repository_rejects_non_pdf(tmp_path: Path) -> None:
    repository = AdminRepository(tmp_path / "processed")

    try:
        repository.upload_pdf(
            b"not a pdf", filename="fake.pdf", title="Fake", report_year=2025
        )
    except ValueError:
        pass
    else:
        raise AssertionError("Un contenu non PDF doit être rejeté.")
