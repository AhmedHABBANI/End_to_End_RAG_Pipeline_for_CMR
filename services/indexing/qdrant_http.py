from __future__ import annotations

import json
import uuid
from dataclasses import dataclass
from typing import Any
from urllib.error import HTTPError, URLError
from urllib.parse import quote
from urllib.request import Request, urlopen


POINT_NAMESPACE = uuid.UUID("a4e34f20-8649-5b8d-a831-3a350c1857d5")


class QdrantError(RuntimeError):
    """Erreur explicite retournée par Qdrant ou par la connexion HTTP."""


def stable_point_id(source_id: str, embedding_model: str) -> str:
    """Produit un UUID déterministe pour rendre les upserts idempotents."""

    return str(uuid.uuid5(POINT_NAMESPACE, f"{embedding_model}:{source_id}"))


@dataclass(frozen=True)
class QdrantHttpClient:
    base_url: str = "http://127.0.0.1:6333"
    timeout_seconds: float = 30.0

    def request(
        self,
        method: str,
        path: str,
        body: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        payload = None
        headers = {"Accept": "application/json"}
        if body is not None:
            payload = json.dumps(body, ensure_ascii=False).encode("utf-8")
            headers["Content-Type"] = "application/json"
        request = Request(
            f"{self.base_url.rstrip('/')}{path}",
            data=payload,
            headers=headers,
            method=method,
        )
        try:
            with urlopen(request, timeout=self.timeout_seconds) as response:
                content = response.read()
        except HTTPError as error:
            detail = error.read().decode("utf-8", errors="replace")
            raise QdrantError(
                f"Qdrant HTTP {error.code} pour {method} {path}: {detail}"
            ) from error
        except URLError as error:
            raise QdrantError(
                f"Qdrant est inaccessible à {self.base_url}: {error.reason}"
            ) from error
        if not content:
            return {}
        result = json.loads(content.decode("utf-8"))
        if result.get("status") not in (None, "ok"):
            raise QdrantError(f"Réponse Qdrant inattendue: {result}")
        return result

    def collection_path(self, collection_name: str, suffix: str = "") -> str:
        return f"/collections/{quote(collection_name, safe='')}{suffix}"

    def get_collection(self, collection_name: str) -> dict[str, Any] | None:
        try:
            return self.request("GET", self.collection_path(collection_name))
        except QdrantError as error:
            if "HTTP 404" in str(error):
                return None
            raise

    def create_collection(
        self,
        collection_name: str,
        vector_config: dict[str, Any],
    ) -> None:
        self.request(
            "PUT",
            self.collection_path(collection_name),
            {"vectors": vector_config},
        )

    def upsert_points(
        self,
        collection_name: str,
        points: list[dict[str, Any]],
    ) -> None:
        self.request(
            "PUT",
            self.collection_path(collection_name, "/points?wait=true"),
            {"points": points},
        )

    def create_payload_index(
        self,
        collection_name: str,
        field_name: str,
        field_schema: str,
    ) -> None:
        self.request(
            "PUT",
            self.collection_path(collection_name, "/index?wait=true"),
            {"field_name": field_name, "field_schema": field_schema},
        )

    def count(self, collection_name: str, exact: bool = True) -> int:
        response = self.request(
            "POST",
            self.collection_path(collection_name, "/points/count"),
            {"exact": exact},
        )
        return int(response["result"]["count"])

    def query_points(
        self,
        collection_name: str,
        vector: Any,
        limit: int = 3,
        query_filter: dict[str, Any] | None = None,
    ) -> list[dict[str, Any]]:
        body: dict[str, Any] = {
            "query": vector,
            "limit": limit,
            "with_payload": True,
        }
        if query_filter:
            body["filter"] = query_filter
        response = self.request(
            "POST",
            self.collection_path(collection_name, "/points/query"),
            body,
        )
        return response["result"]["points"]
