from __future__ import annotations

import argparse
import hashlib
import json
import mimetypes
import re
import subprocess
import sys
import threading
import traceback
import unicodedata
import uuid
from dataclasses import dataclass
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any
from urllib.parse import parse_qs, unquote, urlparse


PROJECT_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_DATA_ROOT = PROJECT_ROOT / "data" / "processed"
DEFAULT_WEB_ROOT = PROJECT_ROOT / "apps" / "admin_web"
MAX_PDF_SIZE = 100 * 1024 * 1024


def read_json(path: Path) -> dict[str, Any]:
    return json.loads(path.read_text(encoding="utf-8"))


def read_jsonl(path: Path) -> list[dict[str, Any]]:
    if not path.exists():
        return []
    return [
        json.loads(line)
        for line in path.read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]


@dataclass(frozen=True)
class AdminRepository:
    data_root: Path = DEFAULT_DATA_ROOT

    @property
    def admin_root(self) -> Path:
        return self.data_root.parent / "admin"

    @property
    def raw_root(self) -> Path:
        return self.data_root.parent / "raw"

    @property
    def registry_path(self) -> Path:
        return self.admin_root / "documents.json"

    def uploaded_documents(self) -> list[dict[str, Any]]:
        if not self.registry_path.exists():
            return []
        return read_json(self.registry_path).get("items", [])

    def save_uploaded_documents(self, documents: list[dict[str, Any]]) -> None:
        self.admin_root.mkdir(parents=True, exist_ok=True)
        self.registry_path.write_text(
            json.dumps({"items": documents}, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )

    def document_directories(self) -> list[Path]:
        if not self.data_root.exists():
            return []
        return sorted(
            path
            for path in self.data_root.iterdir()
            if path.is_dir() and (path / "normalized" / "manifest.json").exists()
        )

    def document_directory(self, document_id: str) -> Path:
        if not document_id or any(part in document_id for part in ("/", "\\", "..")):
            raise KeyError(document_id)
        path = self.data_root / document_id
        if not (path / "normalized" / "manifest.json").exists():
            raise KeyError(document_id)
        return path

    def document_summary(self, directory: Path) -> dict[str, Any]:
        manifest = read_json(directory / "normalized" / "manifest.json")
        routes = manifest.get("route_counts", {})
        return {
            "document_id": manifest["document_id"],
            "title": manifest.get("title"),
            "institution": manifest.get("institution"),
            "report_year": manifest.get("report_year"),
            "status": manifest.get("status"),
            "page_count": manifest.get("page_count", 0),
            "chunk_count": manifest.get("chunk_count", 0),
            "route_counts": routes,
            "text_indexable_page_count": manifest.get(
                "text_indexable_page_count", 0
            ),
            "updated_at": manifest.get("created_at"),
            "sha256": manifest.get("sha256"),
        }

    def documents(self) -> list[dict[str, Any]]:
        normalized = {
            item["document_id"]: item
            for item in (self.document_summary(path) for path in self.document_directories())
        }
        for uploaded in self.uploaded_documents():
            normalized.setdefault(uploaded["document_id"], uploaded)
        return sorted(normalized.values(), key=lambda item: item.get("report_year", 0), reverse=True)

    def document(self, document_id: str) -> dict[str, Any]:
        directory = self.document_directory(document_id)
        manifest = read_json(directory / "normalized" / "manifest.json")
        summary = self.document_summary(directory)
        summary["source_file"] = manifest.get("source_file")
        summary["sha256"] = manifest.get("sha256")
        summary["render"] = manifest.get("render", {})
        summary["artifacts"] = {
            "pages": "normalized/pages.jsonl",
            "chunks": "normalized/chunks.jsonl",
            "images": "normalized/pages/",
        }
        return summary

    def pages(
        self,
        document_id: str,
        *,
        route: str | None = None,
        query: str | None = None,
        offset: int = 0,
        limit: int = 24,
    ) -> dict[str, Any]:
        directory = self.document_directory(document_id)
        pages = read_jsonl(directory / "normalized" / "pages.jsonl")
        if route:
            pages = [page for page in pages if page.get("route") == route]
        if query:
            needle = query.casefold()
            pages = [
                page
                for page in pages
                if needle in " ".join(
                    str(page.get(field) or "")
                    for field in ("section", "detected_title", "clean_text")
                ).casefold()
            ]
        total = len(pages)
        items = [self.page_summary(page) for page in pages[offset : offset + limit]]
        return {"items": items, "total": total, "offset": offset, "limit": limit}

    @staticmethod
    def page_summary(page: dict[str, Any]) -> dict[str, Any]:
        document_id = page["document_id"]
        page_number = page["page_number"]
        return {
            "page_id": page["page_id"],
            "document_id": document_id,
            "page_number": page_number,
            "section": page.get("section"),
            "title": page.get("detected_title"),
            "route": page.get("route"),
            "classification_confidence": page.get("classification_confidence"),
            "classification_reasons": page.get("classification_reasons", []),
            "word_count": page.get("word_count", 0),
            "table_count": page.get("table_count", 0),
            "text_indexable": page.get("text_indexable", False),
            "text_preview": str(page.get("clean_text") or "")[:320],
            "image_url": (
                f"/api/admin/documents/{document_id}/pages/{page_number}/image"
            ),
        }

    def page(self, document_id: str, page_number: int) -> dict[str, Any]:
        directory = self.document_directory(document_id)
        for page in read_jsonl(directory / "normalized" / "pages.jsonl"):
            if page.get("page_number") == page_number:
                return {**self.page_summary(page), "raw_text": page.get("raw_text", ""),
                        "clean_text": page.get("clean_text", ""),
                        "features": page.get("features", {})}
        raise KeyError(page_number)

    def page_image(self, document_id: str, page_number: int) -> Path:
        directory = self.document_directory(document_id)
        image = directory / "normalized" / "pages" / f"page_{page_number:03d}.png"
        if not image.exists():
            raise KeyError(page_number)
        return image

    def jobs(self) -> list[dict[str, Any]]:
        jobs = JOBS.items() if "JOBS" in globals() else []
        active_documents = {job["document_id"] for job in jobs}
        for directory in self.document_directories():
            document = self.document_summary(directory)
            if document["document_id"] in active_documents:
                continue
            jobs.append({
                "job_id": f"normalize_{document['document_id']}",
                "document_id": document["document_id"],
                "step": "normalized_ingestion",
                "status": "completed",
                "progress": 1.0,
                "details": (
                    f"{document['page_count']} pages, {document['chunk_count']} chunks"
                ),
                "updated_at": document["updated_at"],
            })
        return jobs

    def upload_pdf(
        self, body: bytes, *, filename: str, title: str, report_year: int
    ) -> dict[str, Any]:
        if not body.startswith(b"%PDF-"):
            raise ValueError("Le fichier n'est pas un PDF valide.")
        if len(body) > MAX_PDF_SIZE:
            raise ValueError("Le PDF dépasse la limite de 50 Mio.")
        if not 1900 <= report_year <= 2100:
            raise ValueError("Année de rapport invalide.")
        digest = hashlib.sha256(body).hexdigest()
        for document in self.documents():
            if document.get("sha256") == digest:
                raise FileExistsError(document["document_id"])
        document_id = slugify(title) or f"rapport_activite_{report_year}"
        existing_ids = {document["document_id"] for document in self.documents()}
        if document_id in existing_ids:
            document_id = f"{document_id}_{digest[:8]}"
        safe_filename = f"{document_id}.pdf"
        self.raw_root.mkdir(parents=True, exist_ok=True)
        source = self.raw_root / safe_filename
        source.write_bytes(body)
        record = {
            "document_id": document_id,
            "title": title,
            "institution": "CMR",
            "report_year": report_year,
            "status": "uploaded",
            "page_count": 0,
            "chunk_count": 0,
            "route_counts": {},
            "text_indexable_page_count": 0,
            "source_file": safe_filename,
            "source_path": str(source.resolve()),
            "sha256": digest,
            "file_size_bytes": len(body),
        }
        uploaded = [
            item for item in self.uploaded_documents()
            if item["document_id"] != document_id
        ]
        self.save_uploaded_documents([*uploaded, record])
        return record

    def ingestion_source(self, document_id: str) -> dict[str, Any]:
        for document in self.uploaded_documents():
            if document["document_id"] == document_id:
                return document
        directory = self.document_directory(document_id)
        manifest = read_json(directory / "normalized" / "manifest.json")
        return {
            **self.document_summary(directory),
            "source_path": manifest["source_path"],
            "source_file": manifest["source_file"],
        }


def slugify(value: str) -> str:
    normalized = unicodedata.normalize("NFKD", value.casefold())
    ascii_value = "".join(
        character for character in normalized if not unicodedata.combining(character)
    )
    return re.sub(r"[^a-z0-9]+", "_", ascii_value).strip("_")[:80]


class JobStore:
    def __init__(self) -> None:
        self._items: dict[str, dict[str, Any]] = {}
        self._lock = threading.Lock()

    def items(self) -> list[dict[str, Any]]:
        with self._lock:
            return sorted(
                (dict(item) for item in self._items.values()),
                key=lambda item: item["started_at"], reverse=True,
            )

    def get(self, job_id: str) -> dict[str, Any]:
        with self._lock:
            if job_id not in self._items:
                raise KeyError(job_id)
            return dict(self._items[job_id])

    def create(self, document_id: str, from_step: str) -> dict[str, Any]:
        job_id = f"job_{uuid.uuid4().hex[:12]}"
        item = {
            "job_id": job_id,
            "document_id": document_id,
            "step": from_step,
            "from_step": from_step,
            "status": "queued",
            "progress": 0.0,
            "details": "En attente d'exécution",
            "error": None,
            "started_at": datetime_now(),
            "updated_at": datetime_now(),
        }
        with self._lock:
            self._items[job_id] = item
        return dict(item)

    def update(self, job_id: str, **changes: Any) -> None:
        with self._lock:
            self._items[job_id].update(changes, updated_at=datetime_now())


def datetime_now() -> str:
    from datetime import datetime, timezone
    return datetime.now(timezone.utc).isoformat()


JOBS = JobStore()


def run_ingestion(repository: AdminRepository, job_id: str) -> None:
    job = JOBS.get(job_id)
    document = repository.ingestion_source(job["document_id"])
    source = Path(document["source_path"])
    output_root = repository.data_root / document["document_id"]
    classification_dir = output_root / "classification"
    normalized_dir = output_root / "normalized"
    classification_file = classification_dir / f"{source.stem}_page_classification.json"
    try:
        if job["from_step"] == "classification":
            JOBS.update(job_id, status="running", step="classification", progress=0.1,
                        details="Classification des pages")
            subprocess.run(
                [sys.executable, "-m", "services.ingestion.classify_pages", str(source),
                 "--output-dir", str(classification_dir), "--no-preview"],
                cwd=PROJECT_ROOT, check=True, capture_output=True, text=True,
            )
        if not classification_file.exists():
            raise RuntimeError("Le résultat de classification est absent.")
        JOBS.update(job_id, status="running", step="normalization", progress=0.55,
                    details="Normalisation, rendu des pages et chunking")
        subprocess.run(
            [sys.executable, "-m", "services.ingestion.normalize_document", str(source),
             "--classification", str(classification_file), "--output-dir", str(normalized_dir),
             "--title", document["title"], "--institution", "CMR",
             "--report-year", str(document["report_year"]), "--render-dpi", "144"],
            cwd=PROJECT_ROOT, check=True, capture_output=True, text=True,
        )
        JOBS.update(job_id, status="completed", step="ready_for_review", progress=1.0,
                    details="Ingestion normalisée terminée")
    except Exception as error:
        JOBS.update(job_id, status="failed", progress=0.0,
                    details="Échec du traitement", error=str(error))


class AdminRequestHandler(BaseHTTPRequestHandler):
    repository = AdminRepository()
    web_root = DEFAULT_WEB_ROOT

    def do_GET(self) -> None:  # noqa: N802
        parsed = urlparse(self.path)
        try:
            if parsed.path.startswith("/api/admin/"):
                self.handle_api(parsed.path, parse_qs(parsed.query))
            else:
                self.handle_static(parsed.path)
        except KeyError:
            self.send_json({"error": "Ressource introuvable."}, HTTPStatus.NOT_FOUND)
        except (ValueError, TypeError):
            self.send_json({"error": "Paramètres invalides."}, HTTPStatus.BAD_REQUEST)

    def do_POST(self) -> None:  # noqa: N802
        parsed = urlparse(self.path)
        query = parse_qs(parsed.query)
        try:
            parts = [unquote(part) for part in parsed.path.strip("/").split("/")]
            if parts == ["api", "admin", "documents"]:
                content_length = int(self.headers.get("Content-Length", "0"))
                if content_length <= 0 or content_length > MAX_PDF_SIZE:
                    raise ValueError("Taille de fichier invalide.")
                filename = self.query_value(query, "filename") or "rapport.pdf"
                title = self.query_value(query, "title") or Path(filename).stem
                report_year = int(self.query_value(query, "report_year") or 0)
                document = self.repository.upload_pdf(
                    self.rfile.read(content_length), filename=filename,
                    title=title, report_year=report_year,
                )
                self.send_json(document, HTTPStatus.CREATED)
                return
            if len(parts) == 5 and parts[:3] == ["api", "admin", "documents"] \
                    and parts[4] == "ingest":
                document_id = parts[3]
                self.repository.ingestion_source(document_id)
                from_step = self.query_value(query, "from_step") or "classification"
                if from_step not in {"classification", "normalization"}:
                    raise ValueError(from_step)
                job = JOBS.create(document_id, from_step)
                threading.Thread(
                    target=run_ingestion,
                    args=(self.repository, job["job_id"]),
                    daemon=True,
                ).start()
                self.send_json(job, HTTPStatus.ACCEPTED)
                return
            if len(parts) == 5 and parts[:3] == ["api", "admin", "jobs"] \
                    and parts[4] == "retry":
                previous = JOBS.get(parts[3])
                job = JOBS.create(previous["document_id"], previous["from_step"])
                threading.Thread(
                    target=run_ingestion,
                    args=(self.repository, job["job_id"]),
                    daemon=True,
                ).start()
                self.send_json(job, HTTPStatus.ACCEPTED)
                return
            raise KeyError(parsed.path)
        except FileExistsError as error:
            self.send_json(
                {"error": "Ce PDF existe déjà.", "document_id": str(error)},
                HTTPStatus.CONFLICT,
            )
        except KeyError:
            self.send_json({"error": "Ressource introuvable."}, HTTPStatus.NOT_FOUND)
        except (ValueError, TypeError):
            self.send_json({"error": "Paramètres ou PDF invalides."}, HTTPStatus.BAD_REQUEST)
        except Exception as error:
            traceback.print_exc()
            try:
                self.send_json(
                    {
                        "error": "Erreur interne pendant l'import du PDF.",
                        "detail": type(error).__name__,
                    },
                    HTTPStatus.INTERNAL_SERVER_ERROR,
                )
            except (BrokenPipeError, ConnectionResetError):
                pass

    def handle_api(self, path: str, query: dict[str, list[str]]) -> None:
        parts = [unquote(part) for part in path.strip("/").split("/")]
        if parts == ["api", "admin", "health"]:
            self.send_json({"status": "ok"})
            return
        if parts == ["api", "admin", "documents"]:
            self.send_json({"items": self.repository.documents()})
            return
        if parts == ["api", "admin", "jobs"]:
            self.send_json({"items": self.repository.jobs()})
            return
        if len(parts) >= 4 and parts[:3] == ["api", "admin", "documents"]:
            document_id = parts[3]
            if len(parts) == 4:
                self.send_json(self.repository.document(document_id))
                return
            if len(parts) == 5 and parts[4] == "pages":
                self.send_json(self.repository.pages(
                    document_id,
                    route=self.query_value(query, "route"),
                    query=self.query_value(query, "q"),
                    offset=max(0, int(self.query_value(query, "offset") or 0)),
                    limit=min(100, max(1, int(self.query_value(query, "limit") or 24))),
                ))
                return
            if len(parts) in (6, 7) and parts[4] == "pages":
                page_number = int(parts[5])
                if len(parts) == 7 and parts[6] == "image":
                    self.send_file(self.repository.page_image(document_id, page_number))
                else:
                    self.send_json(self.repository.page(document_id, page_number))
                return
        raise KeyError(path)

    @staticmethod
    def query_value(query: dict[str, list[str]], name: str) -> str | None:
        values = query.get(name)
        return values[0].strip() if values and values[0].strip() else None

    def handle_static(self, path: str) -> None:
        relative = "index.html" if path in ("/", "/admin", "/admin/") else path.removeprefix("/admin/")
        target = (self.web_root / relative).resolve()
        if self.web_root.resolve() not in target.parents and target != self.web_root.resolve():
            raise KeyError(path)
        if not target.is_file():
            raise KeyError(path)
        self.send_file(target)

    def send_json(self, payload: Any, status: HTTPStatus = HTTPStatus.OK) -> None:
        body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def send_file(self, path: Path) -> None:
        body = path.read_bytes()
        mime_type = mimetypes.guess_type(path.name)[0] or "application/octet-stream"
        self.send_response(HTTPStatus.OK)
        self.send_header("Content-Type", mime_type)
        self.send_header("Content-Length", str(len(body)))
        self.send_header(
            "Cache-Control",
            "public, max-age=300" if path.suffix.lower() == ".png" else "no-cache",
        )
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, format: str, *args: object) -> None:
        print(f"[admin-api] {self.address_string()} - {format % args}")


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Serveur administrateur CMR RAG.")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8090)
    parser.add_argument("--data-root", type=Path, default=DEFAULT_DATA_ROOT)
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    AdminRequestHandler.repository = AdminRepository(args.data_root.resolve())
    server = ThreadingHTTPServer((args.host, args.port), AdminRequestHandler)
    print(f"Administration CMR disponible sur http://{args.host}:{args.port}/admin")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()


if __name__ == "__main__":
    main()
