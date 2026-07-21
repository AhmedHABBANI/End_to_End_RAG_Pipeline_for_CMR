from __future__ import annotations

from pathlib import Path

from .fusion import reciprocal_rank_fusion
from .lexical_retriever import LexicalRetriever
from .models import RetrievalCandidate, RetrievalFilters
from .routing import modality_weights
from .text_retriever import TextRetriever
from .visual_retriever import VisualRetriever


class HybridRetriever:
    def __init__(
        self,
        text_model_path: Path,
        visual_model_path: Path,
        qdrant_url: str = "http://127.0.0.1:6333",
        rrf_k: int = 60,
        text_weight: float = 1.0,
        visual_weight: float = 1.0,
        adaptive_routing: bool = False,
        chunks_path: Path = Path(
            "data/processed/rapport_activite_2024/normalized/chunks.jsonl"
        ),
        enrichment_path: Path = Path(
            "data/processed/rapport_activite_2024/enrichment/enriched_chunks.jsonl"
        ),
        lazy_visual: bool = False,
    ) -> None:
        self.text = TextRetriever(text_model_path, qdrant_url)
        self.visual = None if lazy_visual else VisualRetriever(
            visual_model_path, qdrant_url
        )
        self.visual_model_path = visual_model_path
        self.qdrant_url = qdrant_url
        self.lazy_visual = lazy_visual
        self.lexical = LexicalRetriever(chunks_path, enrichment_path)
        self.rrf_k = rrf_k
        self.weights = {"text": text_weight, "visual": visual_weight, "lexical": 1.0}
        self.adaptive_routing = adaptive_routing

    def weights_for(self, query: str) -> dict[str, float]:
        if self.adaptive_routing:
            return modality_weights(query)
        return self.weights

    def retrieve(
        self,
        query: str,
        *,
        candidate_limit: int = 10,
        limit: int = 5,
        filters: RetrievalFilters | None = None,
    ) -> dict[str, list[RetrievalCandidate]]:
        text_results = self.text.retrieve(query, candidate_limit, filters)
        weights = self.weights_for(query)
        if self.visual is None and weights["visual"] >= 0.5:
            self.visual = VisualRetriever(self.visual_model_path, self.qdrant_url)
        visual_results = (
            self.visual.retrieve(query, candidate_limit, filters)
            if self.visual is not None
            else []
        )
        lexical_results = self.lexical.retrieve(query, candidate_limit, filters)
        hybrid_results = reciprocal_rank_fusion(
            {
                "text": text_results,
                "visual": visual_results,
                "lexical": lexical_results,
            },
            rrf_k=self.rrf_k,
            weights=weights,
            limit=limit,
        )
        return {
            "text": text_results,
            "visual": visual_results,
            "lexical": lexical_results,
            "hybrid": hybrid_results,
        }
