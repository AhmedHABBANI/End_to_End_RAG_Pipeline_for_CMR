from __future__ import annotations

from pathlib import Path

import torch

from services.embeddings.embed_visual_corpus import load_model
from services.indexing.qdrant_http import QdrantHttpClient

from .models import RetrievalCandidate, RetrievalFilters


class VisualRetriever:
    def __init__(
        self,
        model_path: Path,
        qdrant_url: str = "http://127.0.0.1:6333",
        collection: str = "cmr_visual_colsmol",
    ) -> None:
        self.model, self.processor = load_model(model_path)
        self.client = QdrantHttpClient(qdrant_url, timeout_seconds=120.0)
        self.collection = collection

    def retrieve(
        self,
        query: str,
        limit: int = 10,
        filters: RetrievalFilters | None = None,
    ) -> list[RetrievalCandidate]:
        batch = self.processor.process_queries([query]).to("cpu")
        with torch.no_grad():
            embedding = self.model(**batch).cpu()
        if embedding.ndim == 4 and embedding.shape[1] == 1:
            embedding = embedding[:, 0]
        if embedding.ndim != 3 or embedding.shape[0] != 1:
            raise ValueError(f"Sortie ColSmol inattendue: {embedding.shape}.")
        points = self.client.query_points(
            self.collection,
            embedding[0].float().tolist(),
            limit=limit,
            query_filter=(filters or RetrievalFilters()).to_qdrant("visual"),
        )
        return [
            RetrievalCandidate(
                modality="visual",
                source_id=point["payload"]["source_id"],
                document_id=point["payload"]["document_id"],
                page=int(point["payload"]["page_number"]),
                page_end=int(point["payload"]["page_number"]),
                section=point["payload"]["section"],
                score=float(point["score"]),
                rank=rank,
                payload=point["payload"],
            )
            for rank, point in enumerate(points, start=1)
        ]
