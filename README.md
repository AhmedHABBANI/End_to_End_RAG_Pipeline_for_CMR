# End-to-End RAG Pipeline for CMR Activity Reports

Assistant conversationnel RAG local pour explorer les rapports d'activité de
la **Caisse Marocaine des Retraites (CMR)** avec réponses traçables à la page.

Le projet couvre toute la chaîne : ingestion PDF, routage texte/visuel,
embeddings, indexation, retrieval hybride, génération locale, contrôle des
citations et interfaces administrateur/utilisateur légères.

## Fonctionnalités

- ingestion et rendu page par page avec PyMuPDF ;
- classification déterministe des pages ;
- chunking conservant document, année, section et page ;
- embeddings textuels avec `BAAI/bge-m3` ;
- embeddings multivecteurs avec `vidore/colSmol-500M` ;
- index séparés dans Qdrant ;
- recherche hybride dense, BM25 et multimodale avec fusion RRF ;
- porte de preuve et abstention pour les questions hors corpus ;
- génération locale avec Qwen3-1.7B et llama.cpp ;
- validation des nombres et hydratation déterministe des citations ;
- interfaces en HTML, CSS et JavaScript natifs, sans framework frontend.

## Architecture

```text
PDF
 └─► validation → extraction → routage → sections → nettoyage → chunks
                                                      │
                     ┌────────────────────────────────┴─────────────┐
                     ▼                                              ▼
             BGE-M3 + BM25                                ColSmol-500M
                     │                                              │
                     └──────────────► fusion RRF ◄──────────────────┘
                                            │
                                     porte de preuve
                                            │
                                   Qwen local + citations
                                            │
                              administration / chatbot web
```

## Structure

```text
apps/
├── admin_api/       # import, jobs, documents et pages
├── admin_web/       # interface administrateur native
├── user_api/        # API RAG et streaming SSE
└── chat_web/        # interface utilisateur native
services/
├── ingestion/
├── embeddings/
├── indexing/
├── retrieval/
└── generation/
benchmarks/          # jeux de questions et protocoles reproductibles
docs/                # documentation détaillée par phase
scripts/             # lanceurs Windows
tests/               # tests unitaires
```

Les PDF, images rendues, modèles et vecteurs sont volontairement exclus de Git.
Voir [data/README.md](data/README.md).

## Prérequis

- Windows avec Python 3.13 ;
- Docker Desktop ;
- au moins 8 Go de RAM, 16 Go recommandés ;
- token Hugging Face uniquement pour télécharger initialement certains modèles.

## Installation

Environnement d'ingestion :

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
```

Environnement des modèles :

```powershell
python -m venv .venv-embeddings
.\.venv-embeddings\Scripts\Activate.ps1
python -m pip install -r requirements-embeddings.txt
```

Copiez `.env.example` vers `.env` uniquement si un téléchargement Hugging Face
le nécessite. Ne versionnez jamais ce fichier.

## Utilisation

Administration et ingestion d'un rapport :

```powershell
scripts\run_admin_windows.bat
```

Ouvrir `http://127.0.0.1:8090/admin`.

Chatbot local :

```powershell
scripts\run_chat_windows.bat
```

Ouvrir `http://127.0.0.1:8091/chat`.

Les commandes détaillées d'ingestion, d'indexation et de benchmark sont
documentées dans [docs/](docs/).

## Résultats du corpus CMR 2024

- 73 pages normalisées ;
- 44 chunks textuels BGE-M3 ;
- 37 pages complexes ColSmol ;
- retrieval hybride : Recall@5 de 100 % sur 30 questions répondables ;
- calibration de l'abstention : 6/6 questions hors corpus refusées ;
- génération locale Q8 retenue comme profil de référence.

Ces chiffres décrivent le jeu d'évaluation du prototype et ne constituent pas
une garantie de qualité générale sur d'autres rapports.

## Documentation

- [Architecture et spécification](Agents.md)
- [État d'avancement](Status.md)
- [Ingestion normalisée](docs/phase2-ingestion-normalisee.md)
- [Embeddings et indexation](docs/phase3-indexation.md)
- [Retrieval hybride](docs/phase4-retrieval.md)
- [Génération locale](docs/phase5-generation.md)
- [Administration](docs/phase6-administration.md)
- [Chatbot utilisateur](docs/phase7-chatbot.md)

## Sécurité

Le projet est actuellement prévu pour une exécution locale. Les services sont
liés à `127.0.0.1` et ne doivent pas être exposés publiquement sans
authentification et durcissement supplémentaires. Consultez [SECURITY.md](SECURITY.md).
