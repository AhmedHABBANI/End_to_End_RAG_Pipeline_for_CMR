from __future__ import annotations

import unicodedata


VISUAL_MARKERS = (
    "carte",
    "geograph",
    "infographie",
    "graphique",
    "schema",
    "membres titulaires",
    "membres suppleants",
    "indicateurs cles",
    "capital humain",
)

LEXICAL_MARKERS = (
    "organigramme",
    "qui dirige",
    "revenu",
    "actif agrege",
    "total general",
)


def normalize_query(query: str) -> str:
    decomposed = unicodedata.normalize("NFKD", query.casefold())
    return "".join(character for character in decomposed if not unicodedata.combining(character))


def modality_weights(query: str) -> dict[str, float]:
    normalized = normalize_query(query)
    if any(marker in normalized for marker in LEXICAL_MARKERS):
        return {"text": 0.01, "visual": 0.01, "lexical": 1.0}
    if any(marker in normalized for marker in VISUAL_MARKERS):
        return {"text": 0.01, "visual": 1.0, "lexical": 0.01}
    return {"text": 1.0, "visual": 0.01, "lexical": 0.01}
