from __future__ import annotations

import argparse
import json
import threading
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any
from urllib.parse import unquote, urlparse

from apps.admin_api.server import AdminRepository
from services.generation.local_client import LlamaCppClient
from services.generation.rag_pipeline import RagPipeline
from services.retrieval.hybrid_retriever import HybridRetriever
from services.retrieval.models import RetrievalFilters


PROJECT_ROOT = Path(__file__).resolve().parents[2]
WEB_ROOT = PROJECT_ROOT / "apps" / "chat_web"
DATA_ROOT = PROJECT_ROOT / "data" / "processed"
MAX_REQUEST_SIZE = 16 * 1024


class PipelineProvider:
    def __init__(
        self,
        text_model_path: Path,
        visual_model_path: Path,
        qdrant_url: str,
        llm_host: str,
        llm_port: int,
    ) -> None:
        self.text_model_path = text_model_path
        self.visual_model_path = visual_model_path
        self.qdrant_url = qdrant_url
        self.llm_host = llm_host
        self.llm_port = llm_port
        self._pipeline: RagPipeline | None = None
        self._lock = threading.Lock()

    def get(self, report_year: int) -> RagPipeline:
        if self._pipeline is None:
            with self._lock:
                if self._pipeline is None:
                    self._pipeline = RagPipeline(
                        HybridRetriever(
                            self.text_model_path,
                            self.visual_model_path,
                            self.qdrant_url,
                            adaptive_routing=True,
                            lazy_visual=True,
                        ),
                        LlamaCppClient(self.llm_host, self.llm_port),
                        report_year=report_year,
                    )
        self._pipeline.report_year = report_year
        return self._pipeline


class ChatRequestHandler(BaseHTTPRequestHandler):
    repository = AdminRepository(DATA_ROOT)
    pipeline_provider: PipelineProvider
    web_root = WEB_ROOT

    def do_GET(self) -> None:  # noqa: N802
        parsed = urlparse(self.path)
        try:
            if parsed.path == "/api/chat/health":
                self.send_json({"status": "ok"})
                return
            if parsed.path == "/api/documents":
                documents = [
                    document for document in self.repository.documents()
                    if document.get("page_count", 0) > 0
                ]
                self.send_json({"items": documents})
                return
            parts = [unquote(part) for part in parsed.path.strip("/").split("/")]
            if len(parts) == 6 and parts[:2] == ["api", "documents"] \
                    and parts[3] == "pages" and parts[5] == "image":
                self.send_file(self.repository.page_image(parts[2], int(parts[4])))
                return
            self.handle_static(parsed.path)
        except KeyError:
            self.send_json({"error": "Ressource introuvable."}, HTTPStatus.NOT_FOUND)
        except (ValueError, TypeError):
            self.send_json({"error": "Paramètres invalides."}, HTTPStatus.BAD_REQUEST)

    def do_POST(self) -> None:  # noqa: N802
        if urlparse(self.path).path != "/api/chat/query":
            self.send_json({"error": "Ressource introuvable."}, HTTPStatus.NOT_FOUND)
            return
        try:
            content_length = int(self.headers.get("Content-Length", "0"))
            if content_length <= 0 or content_length > MAX_REQUEST_SIZE:
                raise ValueError("Taille de requête invalide.")
            payload = json.loads(self.rfile.read(content_length).decode("utf-8"))
            question = str(payload.get("question", "")).strip()
            document_id = str(payload.get("document_id", "")).strip()
            if not 3 <= len(question) <= 1000:
                raise ValueError("Question invalide.")
            document = self.repository.document(document_id)
        except (json.JSONDecodeError, UnicodeDecodeError, ValueError, KeyError):
            self.send_json({"error": "Question ou document invalide."}, HTTPStatus.BAD_REQUEST)
            return

        self.send_response(HTTPStatus.OK)
        self.send_header("Content-Type", "text/event-stream; charset=utf-8")
        self.send_header("Cache-Control", "no-store")
        self.send_header("Connection", "close")
        self.end_headers()
        try:
            self.send_event("progress", {"stage": "initialization", "label": "Préparation des modèles"})
            pipeline = self.pipeline_provider.get(document["report_year"])
            self.send_event("progress", {"stage": "retrieval", "label": "Recherche dans le rapport"})
            generation_started = False

            def on_token(_: str) -> None:
                nonlocal generation_started
                if not generation_started:
                    generation_started = True
                    self.send_event("progress", {
                        "stage": "generation",
                        "label": "Rédaction et contrôle de la réponse",
                    })

            result = pipeline.answer(
                question,
                filters=RetrievalFilters(
                    document_id=document_id,
                    report_year=document["report_year"],
                ),
                on_token=on_token,
            )
            self.send_event("result", result)
            self.send_event("done", {"status": result["status"]})
        except (BrokenPipeError, ConnectionResetError):
            pass
        except Exception as error:
            self.send_event("error", {
                "message": "Le service RAG est temporairement indisponible.",
                "detail": type(error).__name__,
            })

    def send_event(self, event: str, payload: Any) -> None:
        body = (
            f"event: {event}\n"
            f"data: {json.dumps(payload, ensure_ascii=False)}\n\n"
        ).encode("utf-8")
        self.wfile.write(body)
        self.wfile.flush()

    def handle_static(self, path: str) -> None:
        relative = "index.html" if path in ("/", "/chat", "/chat/") else path.removeprefix("/chat/")
        target = (self.web_root / relative).resolve()
        if self.web_root.resolve() not in target.parents or not target.is_file():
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
        import mimetypes
        body = path.read_bytes()
        self.send_response(HTTPStatus.OK)
        self.send_header("Content-Type", mimetypes.guess_type(path.name)[0] or "application/octet-stream")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, format: str, *args: object) -> None:
        print(f"[user-api] {self.address_string()} - {format % args}")


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Serveur utilisateur CMR RAG.")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8091)
    parser.add_argument("--qdrant-url", default="http://127.0.0.1:6333")
    parser.add_argument("--llm-host", default="127.0.0.1")
    parser.add_argument("--llm-port", type=int, default=8080)
    parser.add_argument("--text-model-path", type=Path, default=PROJECT_ROOT / ".model-cache/BAAI--bge-m3")
    parser.add_argument("--visual-model-path", type=Path, default=PROJECT_ROOT / ".model-cache/colsmol-500m/adapter")
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    ChatRequestHandler.pipeline_provider = PipelineProvider(
        args.text_model_path.resolve(), args.visual_model_path.resolve(),
        args.qdrant_url, args.llm_host, args.llm_port,
    )
    server = ThreadingHTTPServer((args.host, args.port), ChatRequestHandler)
    print(f"Chat CMR disponible sur http://{args.host}:{args.port}/chat")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()


if __name__ == "__main__":
    main()
