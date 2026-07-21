# Phase 2 : ingestion normalisée

Cette phase transforme le PDF et les décisions de routage de phase 1 en
artefacts structurés, contrôlables et prêts pour une future indexation.

Elle ne produit aucun embedding.

## Exécution

Sous Windows :

```bat
scripts\run_phase2_windows.bat
```

Ou manuellement :

```powershell
python -m services.ingestion.normalize_document `
  data\raw\Rapport_activite_2024.pdf `
  --classification data\processed\rapport_activite_2024\classification\Rapport_activite_2024_page_classification.json `
  --output-dir data\processed\rapport_activite_2024\normalized `
  --title "Rapport d'activité 2024" `
  --institution CMR `
  --report-year 2024 `
  --render-dpi 144
```

## Sorties

Le répertoire `data/processed/rapport_activite_2024/normalized/` contient :

- `manifest.json` : identité, empreinte, version du pipeline et bilan ;
- `pages.jsonl` : un enregistrement structuré par page ;
- `chunks.jsonl` : chunks textuels avec provenance ;
- `pages/page_XXX.png` : les 73 images normalisées ;
- `validation_report.md` : contrôles automatiques et échantillon manuel.

## Règles importantes

- le texte brut est toujours conservé ;
- le nettoyage ne doit pas altérer les chiffres et unités ;
- une section détectée est propagée aux pages suivantes ;
- le titre des séparateurs est reconstruit à partir de ses lignes ;
- une page textuelle ou multimodale avec moins de dix mots nettoyés ne crée pas
  de chunk isolé ;
- le sommaire est conservé dans les pages mais exclu du chunking ;
- les numéros imprimés isolés dans la zone basse sont retirés du texte nettoyé ;
- le nombre de tokens est une estimation de suivi, pas la tokenisation finale
  de BGE-M3 ;
- les chemins des images dans `pages.jsonl` sont relatifs au dossier normalisé.

## Validation requise

Avant la phase 3, vérifier :

1. les titres et sections sur l'échantillon du rapport ;
2. quelques chiffres et unités entre le PDF, `raw_text` et `clean_text` ;
3. les 73 images ;
4. la cohérence des chunks ;
5. les éventuelles corrections manuelles de routage.

Le résultat de la revue courante est documenté dans
`data/processed/rapport_activite_2024/normalized/functional_validation_report.md`.
