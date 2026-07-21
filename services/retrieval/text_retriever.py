from __future__ import annotations

from pathlib import Path

from sentence_transformers import SentenceTransformer

from services.indexing.qdrant_http import QdrantHttpClient

from .models import RetrievalCandidate, RetrievalFilters


class TextRetriever:
    def __init__(
        self,
        model_path: Path,
        qdrant_url: str = "http://127.0.0.1:6333",
        collections: tuple[str, ...] = (
            "cmr_text_bge_m3",
            "cmr_text_enriched_bge_m3",
        ),
    ) -> None:
        self.model = SentenceTransformer(str(model_path.resolve()), device="cpu")
        self.client = QdrantHttpClient(qdrant_url, timeout_seconds=60.0)
        self.collections = tuple(
            collection
            for collection in collections
            if self.client.get_collection(collection) is not None
        )

    def retrieve(
        self,
        query: str,
        limit: int = 10,
        filters: RetrievalFilters | None = None,
    ) -> list[RetrievalCandidate]:
        vector = self.model.encode(
            [query],
            normalize_embeddings=True,
            show_progress_bar=False,
            convert_to_numpy=True,
        )[0].astype(float).tolist()
        points = []
        for collection in self.collections:
            points.extend(
                self.client.query_points(
                    collection,
                    vector,
                    limit=limit,
                    query_filter=(filters or RetrievalFilters()).to_qdrant("text"),
                )
            )
        points.sort(key=lambda point: -float(point["score"]))
        points = points[:limit]
        return [
            RetrievalCandidate(
                modality="text",
                source_id=point["payload"]["source_id"],
                document_id=point["payload"]["document_id"],
                page=int(point["payload"]["page_start"]),
                page_end=int(point["payload"]["page_end"]),
                section=point["payload"]["section"],
                score=float(point["score"]),
                rank=rank,
                payload=point["payload"],
            )
            for rank, point in enumerate(points, start=1)
        ]
