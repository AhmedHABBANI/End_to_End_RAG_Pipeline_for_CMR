from __future__ import annotations

import math
import re
import unicodedata
from collections import Counter
from pathlib import Path

from services.embeddings.benchmark_common import read_jsonl

from .models import RetrievalCandidate, RetrievalFilters


TOKEN_PATTERN = re.compile(r"[a-z0-9]+")


def tokenize(text: str) -> list[str]:
    decomposed = unicodedata.normalize("NFKD", text.casefold())
    normalized = "".join(
        character for character in decomposed
        if not unicodedata.combining(character)
    )
    return TOKEN_PATTERN.findall(normalized)


class LexicalRetriever:
    def __init__(
        self,
        chunks_path: Path,
        enrichment_path: Path | None = None,
        *,
        k1: float = 1.5,
        b: float = 0.75,
    ) -> None:
        self.documents = read_jsonl(chunks_path)
        if enrichment_path is not None and enrichment_path.exists():
            self.documents.extend(read_jsonl(enrichment_path))
        self.k1 = k1
        self.b = b
        self.tokens = [tokenize(document["text"]) for document in self.documents]
        self.term_frequencies = [Counter(tokens) for tokens in self.tokens]
        self.average_length = (
            sum(map(len, self.tokens)) / len(self.tokens) if self.tokens else 0.0
        )
        document_frequency = Counter(
            term for terms in self.tokens for term in set(terms)
        )
        count = len(self.documents)
        self.idf = {
            term: math.log(1.0 + (count - frequency + 0.5) / (frequency + 0.5))
            for term, frequency in document_frequency.items()
        }

    def retrieve(
        self,
        query: str,
        limit: int = 10,
        filters: RetrievalFilters | None = None,
    ) -> list[RetrievalCandidate]:
        query_terms = tokenize(query)
        selected: list[tuple[float, dict]] = []
        filters = filters or RetrievalFilters()
        for document, frequencies, tokens in zip(
            self.documents, self.term_frequencies, self.tokens
        ):
            if filters.document_id and document["document_id"] != filters.document_id:
                continue
            page_start = int(document["page_start"])
            page_end = int(document["page_end"])
            if filters.page and not page_start <= filters.page <= page_end:
                continue
            if filters.section and document["section"] != filters.section:
                continue
            score = 0.0
            length_ratio = len(tokens) / max(self.average_length, 1.0)
            section_terms = Counter(tokenize(document["section"]))
            for term in query_terms:
                frequency = frequencies.get(term, 0)
                if not frequency:
                    continue
                denominator = frequency + self.k1 * (
                    1.0 - self.b + self.b * length_ratio
                )
                score += self.idf.get(term, 0.0) * (
                    frequency * (self.k1 + 1.0) / denominator
                )
                # Un titre de section est un signal documentaire plus fort
                # qu'une occurrence noyée dans le corps d'un long chunk.
                if section_terms.get(term, 0):
                    score += 3.0 * self.idf.get(term, 0.0)
            if score > 0:
                selected.append((score, document))
        selected.sort(key=lambda item: (-item[0], int(item[1]["page_start"])))
        return [
            RetrievalCandidate(
                modality="lexical",
                source_id=document["chunk_id"],
                document_id=document["document_id"],
                page=int(document["page_start"]),
                page_end=int(document["page_end"]),
                section=document["section"],
                score=score,
                rank=rank,
                payload={
                    **document,
                    "source_id": document["chunk_id"],
                    "retrieval_method": "bm25",
                },
            )
            for rank, (score, document) in enumerate(selected[:limit], start=1)
        ]
