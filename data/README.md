# Données locales

Ce répertoire reçoit les données d'exécution, mais son contenu n'est pas
versionné :

```text
data/
├── raw/          # rapports PDF sources
├── processed/    # pages, chunks, embeddings, index et évaluations
├── admin/        # registre local des imports
└── tmp/          # fichiers temporaires
```

Les rapports de la CMR sont publics, mais ils restent hors du dépôt afin de
garder un historique Git léger et de séparer clairement code et corpus.

Après clonage, placez un rapport dans `data/raw/` ou importez-le depuis le
module administrateur.
