import json
import threading
from http.server import ThreadingHTTPServer
from urllib.request import Request, urlopen

from apps.admin_api.server import AdminRepository
from apps.user_api.server import ChatRequestHandler


class FakePipeline:
    def answer(self, question, *, filters, on_token):
        on_token("Réponse")
        return {
            "question": question,
            "status": "answered",
            "answer": "La CMR assure trois missions principales.",
            "citations": [{
                "document_id": filters.document_id,
                "year": filters.report_year,
                "page": 10,
                "section": "PRÉSENTATION DE LA CMR",
                "source_id": "rapport_activite_2024_p010_c0002",
            }],
            "timings": {"total_seconds": 1.2},
        }


class FakeProvider:
    def get(self, report_year):
        return FakePipeline()


def test_chat_api_streams_progress_result_and_done() -> None:
    ChatRequestHandler.repository = AdminRepository()
    ChatRequestHandler.pipeline_provider = FakeProvider()
    server = ThreadingHTTPServer(("127.0.0.1", 0), ChatRequestHandler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    try:
        body = json.dumps({
            "question": "Quelles sont les missions de la CMR ?",
            "document_id": "rapport_activite_2024",
        }).encode("utf-8")
        request = Request(
            f"http://127.0.0.1:{server.server_port}/api/chat/query",
            data=body,
            method="POST",
            headers={"Content-Type": "application/json"},
        )
        with urlopen(request) as response:
            stream = response.read().decode("utf-8")
        assert response.headers["Content-Type"].startswith("text/event-stream")
        assert "event: progress" in stream
        assert "event: result" in stream
        assert "event: done" in stream
        assert "Page" not in json.loads(
            next(line[6:] for line in stream.splitlines() if line.startswith("data: ") and 'missions principales' in line)
        )["answer"]
    finally:
        server.shutdown()
        server.server_close()


def test_chat_api_serves_documents_and_source_image() -> None:
    ChatRequestHandler.repository = AdminRepository()
    ChatRequestHandler.pipeline_provider = FakeProvider()
    server = ThreadingHTTPServer(("127.0.0.1", 0), ChatRequestHandler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    try:
        base = f"http://127.0.0.1:{server.server_port}"
        with urlopen(base + "/api/documents") as response:
            documents = json.load(response)
        with urlopen(base + "/api/documents/rapport_activite_2024/pages/10/image") as response:
            image_signature = response.read(8)
        assert documents["items"][0]["page_count"] == 73
        assert image_signature == b"\x89PNG\r\n\x1a\n"
    finally:
        server.shutdown()
        server.server_close()
