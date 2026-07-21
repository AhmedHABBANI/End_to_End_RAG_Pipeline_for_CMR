# Contribuer

## Installation

1. Créer un environnement Python local.
2. Installer `requirements.txt` pour l'ingestion.
3. Utiliser `requirements-embeddings.txt` dans un environnement séparé pour
   les modèles de retrieval et de génération.
4. Ne jamais versionner de PDF, poids de modèles, vecteurs, tokens ou fichiers
   `.env`.

## Qualité

Avant une proposition de modification :

```powershell
python -m compileall apps services tests
node --check apps/admin_web/app.js
node --check apps/chat_web/app.js
```

Les changements de retrieval ou de génération doivent également indiquer le
jeu d'évaluation et les métriques avant/après.

## Commits

- limiter un commit à une intention cohérente ;
- documenter les décisions importantes dans `Status.md` ;
- ajouter ou adapter les tests associés ;
- préserver la traçabilité document, section et page.
