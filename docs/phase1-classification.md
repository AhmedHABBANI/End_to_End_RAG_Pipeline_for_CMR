# CMR RAG - Phase 1 : classification des pages

Cette première étape analyse chaque page d'un rapport PDF et choisit une route d'ingestion :

- `text` : extraction et embedding textuel avec BGE-M3 ;
- `multimodal` : extraction textuelle + embedding visuel avec ColSmol-500M ;
- `section_divider` : page de séparation conservée uniquement comme métadonnée ;
- `skip_frontmatter` : page liminaire décorative ou peu informative ;
- `skip_blank` : page vide.

Le classificateur est volontairement déterministe et léger. Il utilise les propriétés natives du PDF : quantité de texte, images, objets vectoriels, tableaux détectés et structure des lignes.

## Installation

```bash
python -m venv .venv
source .venv/bin/activate       # Windows : .venv\\Scripts\\activate
pip install -r requirements.txt
```

## Exécution

```bash
python -m services.ingestion.classify_pages \
  data/raw/Rapport_activite_2024.pdf \
  --output-dir data/processed/rapport_activite_2024/classification
```

## Sorties

- `*_page_classification.csv` : tableau exploitable par le pipeline admin ;
- `*_page_classification.json` : version détaillée avec les raisons de routage ;
- `*_classification_summary.md` : liste des pages par route ;
- `contact_sheets/` : aperçu visuel annoté pour contrôler rapidement les décisions.

Les sorties de référence sont conservées dans
`data/processed/rapport_activite_2024/classification/`.

## Important

Cette classification constitue une baseline. Les seuils devront être validés sur plusieurs rapports avant d'être figés.
