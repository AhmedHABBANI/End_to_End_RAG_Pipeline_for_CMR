# Assistant conversationnel RAG pour les rapports d’activité de la CMR

## 1. Objet du document

Ce document décrit la conception globale d’un système conversationnel de type **Retrieval-Augmented Generation (RAG)** destiné à explorer et analyser les rapports d’activité de la **Caisse Marocaine des Retraites (CMR)**. Il formalise le périmètre fonctionnel, l’architecture technique, les choix technologiques actuels, le pipeline d’ingestion hors ligne, le futur pipeline de recherche, les règles de routage, les modèles de données, les exigences d’exploitation et les étapes de réalisation.

Le projet commence volontairement avec un seul document : le **Rapport d’activité CMR 2024**, composé de 73 pages. Cette première expérimentation doit permettre de valider la chaîne complète avant d’étendre le corpus aux autres années.

---

## 2. Résumé du projet

Le système permettra à un utilisateur d’interroger en langage naturel les rapports d’activité de la CMR et d’obtenir des réponses fiables, traçables et limitées aux informations présentes dans les documents. Les réponses devront citer le rapport, l’année, la section et la page source.

Le projet comporte deux grands modules :

1. **Module administrateur** : ajout et gestion des rapports, suivi des traitements, consultation des erreurs, contrôle du routage des pages, relance des traitements et supervision des index.
2. **Module utilisateur** : interface conversationnelle permettant d’interroger un ou plusieurs rapports, d’obtenir des réponses sourcées et, à terme, de comparer des informations entre plusieurs exercices.

Le système adopte une architecture hybride, car les rapports contiennent à la fois du texte continu, des tableaux, des graphiques, des organigrammes, des infographies et des mises en page complexes.

---

## 3. Périmètre

### 3.1 Périmètre retenu

Le corpus initial est limité aux **rapports d’activité PDF publiés par la CMR**.

Le système devra traiter :

- les paragraphes et sections textuelles ;
- les titres et sous-titres ;
- les tableaux ;
- les graphiques ;
- les schémas ;
- les organigrammes ;
- les infographies ;
- les indicateurs financiers, démographiques et opérationnels ;
- les métadonnées du rapport et des pages.

### 3.2 Hors périmètre initial

Les éléments suivants ne sont pas traités dans le premier MVP :

- les autres rubriques du site de la CMR ;
- les formulaires et textes réglementaires ;
- les données internes non publiques ;
- la personnalisation par affilié ;
- l’accès à des dossiers individuels ;
- la génération automatique de décisions administratives ;
- l’analyse de documents téléchargés par les utilisateurs finaux.

---

## 4. Objectifs

### 4.1 Objectifs fonctionnels

Le système devra permettre de :

- charger un nouveau rapport PDF ;
- analyser automatiquement sa structure ;
- classifier chaque page selon sa nature ;
- appliquer le pipeline d’embedding adapté à chaque page ;
- indexer le contenu textuel et visuel ;
- suivre l’état d’avancement du traitement ;
- interroger le corpus en langage naturel ;
- retrouver les passages et pages pertinents ;
- générer une réponse à partir des sources retrouvées ;
- afficher systématiquement les références documentaires ;
- signaler l’absence de preuve documentaire suffisante.

### 4.2 Objectifs techniques

- éviter l’utilisation d’un VLM génératif sur toutes les pages ;
- limiter le coût de calcul et de stockage ;
- préserver les informations visuelles importantes ;
- séparer les représentations textuelles et multimodales ;
- conserver une traçabilité complète de chaque traitement ;
- permettre la reprise après erreur sans retraiter tout le document ;
- préparer l’extension future à plusieurs rapports et plusieurs années.

---

## 5. Principes de conception

### 5.1 Routage conditionnel

Toutes les pages ne nécessitent pas un traitement multimodal coûteux.

- Une page textuelle simple est traitée par le pipeline textuel.
- Une page contenant un tableau, un graphique, un schéma ou une mise en page complexe est traitée par le pipeline textuel **et** par le pipeline multimodal.
- Une page vide, décorative ou utilisée uniquement comme séparateur de section n’est pas nécessairement vectorisée.

### 5.2 Double représentation des pages complexes

Une page complexe ne doit pas être envoyée uniquement vers le modèle visuel.

Elle conserve deux représentations :

1. son texte extrait, utile pour les noms, dates, mots exacts et chiffres ;
2. son image, utile pour la disposition, les graphiques, les tableaux et les éléments visuels.

### 5.3 Deux espaces d’embedding distincts

`BGE-M3` et `ColSmol-500M` ne produisent pas des vecteurs directement comparables. Le système maintient donc :

- un index textuel ;
- un index multimodal.

Les résultats des deux index seront fusionnés au niveau du moteur de recherche, et non au niveau des vecteurs eux-mêmes.

### 5.4 Traçabilité obligatoire

Chaque chunk ou page indexée doit rester relié à :

- son document d’origine ;
- son année ;
- son numéro de page ;
- sa section ;
- sa route d’ingestion ;
- son modèle d’embedding ;
- sa version de traitement.

---

## 6. Architecture fonctionnelle

```text
                              ┌─────────────────────────┐
                              │     Module Admin        │
                              │ ajout, suivi, contrôle  │
                              └────────────┬────────────┘
                                           │
                                           ▼
┌──────────────┐     ┌─────────────────────────────────────────────┐
│ Rapport PDF  │ ──► │          Pipeline d’ingestion offline       │
└──────────────┘     │ validation, extraction, routage, embeddings │
                     └──────────────────────┬──────────────────────┘
                                            │
                         ┌──────────────────┴─────────────────┐
                         ▼                                    ▼
              ┌───────────────────┐                ┌────────────────────┐
              │ Index textuel     │                │ Index multimodal   │
              │ BGE-M3 + lexical  │                │ ColSmol-500M       │
              └─────────┬─────────┘                └──────────┬─────────┘
                        └──────────────────┬───────────────────┘
                                           ▼
                             ┌─────────────────────────┐
                             │ Moteur de retrieval     │
                             │ fusion + reranking      │
                             └────────────┬────────────┘
                                           ▼
                             ┌─────────────────────────┐
                             │ Génération de réponse   │
                             │ avec citations          │
                             └────────────┬────────────┘
                                           ▼
                             ┌─────────────────────────┐
                             │    Module utilisateur   │
                             │     chatbot RAG         │
                             └─────────────────────────┘
```

---

## 7. Module administrateur

### 7.1 Fonctions principales

L’administrateur pourra :

- ajouter un rapport PDF ;
- renseigner ou corriger l’année du rapport ;
- consulter les métadonnées détectées ;
- suivre les étapes de traitement ;
- voir le nombre de pages par route ;
- consulter les pages classées comme textuelles, multimodales ou ignorées ;
- visualiser les images des pages ;
- corriger manuellement une mauvaise classification ;
- relancer une page ou une étape précise ;
- consulter les erreurs techniques ;
- activer ou désactiver un rapport dans le corpus utilisateur ;
- supprimer ou réindexer un rapport ;
- vérifier les versions des modèles utilisés.

### 7.2 États d’un document

Un rapport pourra avoir les états suivants :

```text
uploaded
validated
extracting
classifying
chunking
embedding_text
embedding_multimodal
indexing
ready
failed
archived
```

### 7.3 Informations de suivi

Pour chaque rapport, le tableau de bord affichera notamment :

- nombre total de pages ;
- pages textuelles ;
- pages multimodales ;
- pages ignorées ;
- nombre de chunks ;
- durée de chaque étape ;
- erreurs rencontrées ;
- taille des artefacts ;
- modèle textuel utilisé ;
- modèle multimodal utilisé ;
- date du dernier traitement.

---

## 8. Module utilisateur

### 8.1 Fonctions principales

L’utilisateur pourra :

- poser une question en langage naturel ;
- sélectionner un rapport ou une période ;
- obtenir une réponse synthétique ;
- consulter les extraits justificatifs ;
- ouvrir les pages sources ;
- connaître l’année, la section et la page utilisées ;
- demander une reformulation ou un résumé ;
- comparer ultérieurement plusieurs exercices ;
- signaler une réponse incorrecte ou insuffisamment sourcée.

### 8.2 Types de questions visés

- questions factuelles ;
- questions sur les réalisations de la CMR ;
- questions sur la gouvernance ;
- questions sur les régimes gérés ;
- questions sur les indicateurs financiers ;
- questions portant sur une page ou une section ;
- questions concernant un graphique ou une infographie ;
- synthèse d’une section ;
- comparaison entre plusieurs années, lorsque plusieurs rapports seront intégrés.

### 8.3 Comportement attendu

Le chatbot doit :

- répondre uniquement à partir du corpus ;
- distinguer les faits du résumé généré ;
- citer ses sources ;
- ne pas inventer de chiffre ;
- préciser lorsqu’une information n’est pas trouvée ;
- éviter de présenter une interprétation comme une donnée officielle ;
- privilégier les pages les plus directement pertinentes.

---

## 9. Pipeline offline d’ingestion

Le pipeline offline est la première partie à développer et valider.

### 9.1 Étape 1 — Réception du rapport

Entrée : un fichier PDF ajouté par l’administrateur.

Contrôles :

- extension et type MIME ;
- ouverture correcte du PDF ;
- nombre de pages ;
- taille du fichier ;
- présence éventuelle d’un mot de passe ;
- calcul d’une empreinte SHA-256 ;
- détection des doublons ;
- génération d’un `document_id` stable.

Exemple :

```text
document_id = rapport_activite_2024
```

### 9.2 Étape 2 — Extraction page par page

Pour chaque page, le système extrait avec PyMuPDF :

- le texte brut ;
- les mots ;
- les blocs de texte ;
- les lignes ;
- les positions ;
- les tailles de police ;
- les images ;
- les objets vectoriels ;
- les tableaux détectables ;
- les dimensions de la page.

Chaque page est également rendue en image PNG pour :

- le pipeline ColSmol ;
- la vérification visuelle dans le module administrateur ;
- la consultation future des sources.

### 9.3 Étape 3 — Classification et routage

Le classificateur est volontairement **déterministe et léger**. Il n’utilise ni agent ni LLM.

Routes possibles :

| Route | Signification | Traitement prévu |
|---|---|---|
| `text` | Page principalement textuelle | Extraction, chunking et BGE-M3 |
| `multimodal` | Tableau, graphique, schéma ou disposition complexe | BGE-M3 sur le texte + ColSmol sur l’image |
| `section_divider` | Page séparatrice de chapitre | Métadonnée, sans embedding par défaut |
| `skip_frontmatter` | Page liminaire sans contenu métier significatif | Ignorée pour la recherche |
| `skip_blank` | Page vide | Ignorée |

### 9.4 Étape 4 — Détection des titres et sections

Le système identifie les titres à partir de :

- leur position dans la partie supérieure de la page ;
- leur taille de police ;
- leur longueur ;
- leur utilisation des majuscules ;
- leur différence typographique avec le corps du texte ;
- la structure du sommaire.

Une page hérite de la dernière section détectée jusqu’à l’apparition d’un nouveau titre de même niveau.

### 9.5 Étape 5 — Nettoyage du texte

Le nettoyage doit rester conservateur afin de ne pas altérer les chiffres ou les termes institutionnels.

Traitements autorisés :

- normalisation des espaces ;
- suppression des numéros de page isolés ;
- correction des coupures de mots en fin de ligne lorsque la correction est certaine ;
- suppression des en-têtes et pieds de page répétitifs ;
- conservation des listes ;
- conservation des unités ;
- conservation des titres.

Le texte brut doit toujours être conservé en parallèle du texte nettoyé.

### 9.6 Étape 6 — Chunking textuel

Le découpage suit la structure du rapport plutôt qu’une simple longueur fixe.

Ordre de priorité :

1. section ;
2. sous-section ;
3. paragraphe ;
4. liste ;
5. longueur maximale.

Cible initiale :

- environ 500 à 800 tokens par chunk ;
- chevauchement modéré uniquement en cas de coupure nécessaire ;
- pas de mélange entre deux sections ;
- conservation du numéro de page ;
- possibilité pour un chunk de couvrir plusieurs pages uniquement si la section est continue et clairement identifiée.

### 9.7 Étape 7 — Embeddings textuels

Modèle retenu :

```text
BAAI/bge-m3
```

Il est utilisé pour :

- toutes les pages de route `text` ;
- le texte extrait des pages de route `multimodal`.

Le stockage textuel doit conserver :

- le texte ;
- le vecteur ;
- les métadonnées ;
- le modèle et sa version ;
- l’identifiant du chunk.

### 9.8 Étape 8 — Embeddings multimodaux

Modèle initial retenu :

```text
vidore/colSmol-500M
```

Il est utilisé uniquement pour les pages de route `multimodal`.

Entrée : image entière de la page.

Sortie : représentation multi-vectorielle adaptée à la recherche visuelle par late interaction.

Le texte extrait de la page reste indexé séparément avec BGE-M3.

### 9.9 Étape 9 — Indexation

Le système maintient au minimum :

- un index dense textuel ;
- un index lexical ou sparse ;
- un index multimodal ;
- une base de métadonnées.

Les technologies finales de stockage doivent être validées après le benchmark. L’architecture doit cependant rester compatible avec :

- PostgreSQL pour les métadonnées et le suivi ;
- Qdrant pour les vecteurs et multivecteurs ;

### 9.10 Étape 10 — Publication du rapport

Un rapport n’est visible dans le chatbot que lorsque :

- toutes les pages attendues ont été traitées ;
- les erreurs bloquantes ont été résolues ;
- les index ont été construits ;
- un contrôle de cohérence a été effectué ;
- l’administrateur l’a activé.

---

## 10. Règles actuelles de routage

Les règles ci-dessous correspondent au classificateur de la phase 1.

### 10.1 Page vide

Route `skip_blank` lorsque :

- aucun mot extrait ;
- moins de 1 % de la page occupée par des images ;
- au maximum 10 objets vectoriels.

### 10.2 Page à très faible contenu

Lorsque la page contient au maximum 15 mots et n’est pas extrêmement complexe :

- page 1 à 8 : `skip_frontmatter` ;
- après la page 8 : `section_divider`.

### 10.3 Score multimodal

| Critère | Score |
|---|---:|
| Au moins un tableau détecté | +2,5 |
| Au moins 200 objets graphiques indépendants | +3,5 |
| Au moins 55 objets graphiques et au maximum 300 mots | +2,0 |
| Au moins 500 éléments vectoriels, 40 dessins et au maximum 250 mots | +2,0 |
| Image couvrant au moins 35 % de la page et au maximum 100 mots | +1,5 |
| Au moins 68 % de lignes courtes, 15 lignes et au maximum 250 mots | +1,0 |
| Moins de 40 mots avec un contenu visuel dense | +1,5 |

Décision :

```text
score multimodal >= 2.0  → multimodal
score multimodal < 2.0   → text
```

Ces seuils sont configurables et devront être réévalués après validation sur plusieurs rapports.

---

## 11. Observation du premier rapport

Le Rapport d’activité CMR 2024 confirme la nécessité d’un routage hybride. Il contient notamment :

- des pages de texte continu, comme le mot du directeur ;
- des listes institutionnelles et tableaux de gouvernance ;
- un organigramme visuel ;
- une infographie sur le capital humain ;
- un schéma de stratégie 2025-2027 ;
- des indicateurs financiers et démographiques ;
- des tableaux comptables complexes en fin de document.

Résultat de la première classification :

| Route | Nombre de pages |
|---|---:|
| `text` | 16 |
| `multimodal` | 37 |
| `section_divider` | 13 |
| `skip_frontmatter` | 6 |
| `skip_blank` | 1 |
| **Total** | **73** |

Ce résultat doit être considéré comme une première estimation et non comme une vérité définitive. Le module administrateur devra permettre de contrôler et corriger ces décisions.

---

## 12. Modèle de données

### 12.1 Document

```json
{
  "document_id": "rapport_activite_2024",
  "title": "Rapport d’activité 2024",
  "institution": "CMR",
  "report_year": 2024,
  "source_file": "Rapport_activite_2024.pdf",
  "sha256": "...",
  "page_count": 73,
  "status": "ready",
  "created_at": "...",
  "updated_at": "..."
}
```

### 12.2 Page

```json
{
  "page_id": "rapport_activite_2024_p025",
  "document_id": "rapport_activite_2024",
  "page_number": 25,
  "section": "Indicateurs clés 2024",
  "route": "multimodal",
  "raw_text": "...",
  "clean_text": "...",
  "image_path": "pages/page_025.png",
  "word_count": 128,
  "table_count": 0,
  "classification_confidence": 0.91,
  "classification_reasons": ["mise en page vectorielle complexe"]
}
```

### 12.3 Chunk textuel

```json
{
  "chunk_id": "rapport_activite_2024_p025_c001",
  "document_id": "rapport_activite_2024",
  "page_start": 25,
  "page_end": 25,
  "section": "Indicateurs clés 2024",
  "text": "...",
  "embedding_model": "BAAI/bge-m3",
  "embedding_version": "...",
  "token_count": 610
}
```

### 12.4 Représentation multimodale

```json
{
  "visual_id": "rapport_activite_2024_p025_visual",
  "document_id": "rapport_activite_2024",
  "page_number": 25,
  "section": "Indicateurs clés 2024",
  "image_path": "pages/page_025.png",
  "embedding_model": "vidore/colSmol-500M",
  "embedding_version": "...",
  "vector_type": "multi_vector"
}
```

### 12.5 Job d’ingestion

```json
{
  "job_id": "job_2024_001",
  "document_id": "rapport_activite_2024",
  "step": "embedding_multimodal",
  "status": "running",
  "progress": 0.68,
  "started_at": "...",
  "finished_at": null,
  "error": null
}
```

---

## 13. Pipeline de recherche et de génération

Cette partie sera développée après validation de l’ingestion.

### 13.1 Traitement d’une question

```text
Question
   ↓
Normalisation et détection des filtres
   ↓
Recherche textuelle + recherche multimodale
   ↓
Fusion des résultats
   ↓
Reranking
   ↓
Sélection des preuves
   ↓
Génération de la réponse
   ↓
Contrôle des citations
```

### 13.2 Recherche textuelle

Elle combinera :

- recherche lexicale pour les termes exacts ;
- recherche dense avec BGE-M3 ;
- filtres par année, rapport, section et page.

### 13.3 Recherche multimodale

Elle interrogera uniquement les pages indexées avec ColSmol.

Elle est particulièrement utile pour :

- les graphiques ;
- les organigrammes ;
- les infographies ;
- les tableaux difficiles à extraire ;
- les questions dépendant de la disposition de la page.

### 13.4 Fusion

Les scores textuels et visuels ne seront pas comparés directement. Une méthode de fusion de rangs sera utilisée, par exemple :

- Reciprocal Rank Fusion ;
- fusion pondérée après normalisation ;
- reranking commun sur les meilleurs candidats.

La méthode définitive sera choisie par benchmark.

### 13.5 Génération

Le générateur reçoit uniquement les passages et pages les plus pertinents.

Il doit produire :

- une réponse concise ;
- les chiffres avec leurs unités ;
- les éventuelles limites ;
- les citations vers les pages utilisées.

Un VLM génératif ne sera sollicité qu’à la demande sur un petit nombre de pages visuelles retrouvées, et non pendant l’ingestion de toutes les pages.

---

## 14. Ressources et optimisation

### 14.1 Principe retenu

```text
Toutes les pages avec texte
→ BGE-M3

Pages complexes uniquement
→ BGE-M3 + ColSmol-500M
```

### 14.2 Raisons

- les embeddings textuels sont plus légers ;
- les pages textuelles ne tirent pas suffisamment de valeur d’un index visuel coûteux ;
- ColSmol produit plusieurs vecteurs par page ;
- limiter ColSmol aux pages complexes réduit la durée d’ingestion ;
- le stockage et la recherche multimodale restent maîtrisables ;
- les informations visuelles importantes sont conservées.

### 14.3 Optimisations prévues

- traitement par lots ;
- cache des images rendues ;
- cache des embeddings ;
- reprise à partir de la dernière étape réussie ;
- empreinte par page pour éviter les recalculs ;
- quantification éventuelle après validation de la qualité ;
- exécution asynchrone des jobs ;
- limitation du nombre de workers selon la mémoire disponible ;
- suppression des artefacts temporaires après validation.

---

## 15. Évaluation

Le choix définitif des modèles et des seuils devra être guidé par un jeu de questions de référence.

### 15.1 Catégories de questions

- texte direct ;
- liste ou gouvernance ;
- tableau ;
- chiffre précis ;
- graphique ;
- organigramme ;
- infographie ;
- question multi-section ;
- comparaison entre années ;
- question sans réponse dans le corpus.

### 15.2 Métriques de retrieval

- Recall@1 ;
- Recall@5 ;
- MRR ;
- présence de la page correcte ;
- exactitude de la section retrouvée ;
- temps de recherche.

### 15.3 Métriques de réponse

- exactitude factuelle ;
- exactitude des chiffres ;
- présence de citations ;
- citation de la bonne page ;
- absence d’hallucination ;
- capacité à refuser une réponse non documentée ;
- qualité du résumé ;
- fidélité aux sources.

### 15.4 Métriques d’ingestion

- durée totale ;
- durée par page ;
- mémoire maximale ;
- espace de stockage ;
- nombre d’erreurs ;
- taux de pages correctement routées ;
- nombre de corrections manuelles.

---

## 16. Sécurité et gouvernance

Même si les rapports sont publics, le système devra respecter plusieurs principes :

- conservation de la source originale ;
- absence de modification du sens ;
- contrôle des accès au module administrateur ;
- journalisation des ajouts, suppressions et réindexations ;
- séparation entre données publiques et futures données internes ;
- protection contre l’import de fichiers malveillants ;
- limitation de la taille et du type des fichiers ;
- validation des réponses avant exposition en contexte institutionnel sensible ;
- conservation des versions des modèles et des pipelines ;
- possibilité de retirer rapidement un document du corpus actif.

---

## 17. Observabilité et gestion des erreurs

Chaque étape doit produire des logs structurés contenant :

- `job_id` ;
- `document_id` ;
- numéro de page ;
- étape ;
- statut ;
- durée ;
- mémoire consommée si disponible ;
- message d’erreur ;
- nombre de tentatives.

Exemples d’erreurs à gérer :

- PDF corrompu ;
- page non extractible ;
- erreur de rendu d’image ;
- mémoire insuffisante ;
- échec d’un batch d’embedding ;
- index indisponible ;
- métadonnées incohérentes ;
- traitement interrompu.

Une erreur sur une page ne doit pas nécessairement invalider tout le document. Le système doit permettre la reprise ciblée.

---

## 18. Architecture logicielle proposée

```text
cmr-rag/
├── apps/
│   ├── admin-api/
│   ├── user-api/
│   ├── admin-web/
│   └── chat-web/
│
├── services/
│   ├── ingestion/
│   │   ├── validate_pdf.py
│   │   ├── extract_pages.py
│   │   ├── classify_pages.py
│   │   ├── detect_sections.py
│   │   ├── clean_text.py
│   │   ├── chunk_text.py
│   │   ├── embed_text.py
│   │   ├── embed_visual.py
│   │   └── build_manifest.py
│   │
│   ├── retrieval/
│   │   ├── text_retriever.py
│   │   ├── visual_retriever.py
│   │   ├── fusion.py
│   │   └── reranker.py
│   │
│   └── generation/
│       ├── prompts.py
│       ├── answer.py
│       └── citations.py
│
├── domain/
│   ├── documents.py
│   ├── pages.py
│   ├── chunks.py
│   └── jobs.py
│
├── infrastructure/
│   ├── database/
│   ├── vector_store/
│   ├── object_storage/
│   └── queue/
│
├── data/
│   ├── raw/
│   ├── pages/
│   ├── processed/
│   └── manifests/
│
├── tests/
│   ├── unit/
│   ├── integration/
│   └── evaluation/
│
├── scripts/
├── docs/
├── docker-compose.yml
├── pyproject.toml
└── README.md
```

---

## 19. API fonctionnelle envisagée

### 19.1 Administration

```text
POST   /admin/documents
GET    /admin/documents
GET    /admin/documents/{document_id}
POST   /admin/documents/{document_id}/ingest
POST   /admin/documents/{document_id}/reindex
PATCH  /admin/documents/{document_id}/status
DELETE /admin/documents/{document_id}
GET    /admin/documents/{document_id}/pages
PATCH  /admin/pages/{page_id}/route
GET    /admin/jobs/{job_id}
GET    /admin/jobs/{job_id}/logs
```

### 19.2 Chat

```text
POST /chat/query
GET  /chat/conversations/{conversation_id}
POST /chat/feedback
GET  /documents
```

---

## 20. Phases de réalisation

### Phase 1 — Audit et routage des pages

État : première version réalisée.

Livrables :

- extraction de caractéristiques ;
- classification déterministe ;
- CSV et JSON de résultat ;
- aperçu visuel des pages ;
- bilan par route.

### Phase 2 — Ingestion normalisée

Prochaine étape.

Livrables :

- rendu de toutes les pages ;
- `pages.jsonl` ;
- détection des sections ;
- texte brut et nettoyé ;
- `chunks.jsonl` ;
- validation manuelle d’un échantillon.

### Phase 3 — Embeddings et index

Livrables :

- embeddings BGE-M3 ;
- embeddings ColSmol ;
- index textuel ;
- index multimodal ;
- métriques de ressources.

### Phase 4 — Retrieval

Livrables :

- recherche textuelle ;
- recherche visuelle ;
- fusion ;
- reranking ;
- jeu de questions de test.

### Phase 5 — Génération de réponses

Livrables :

- prompt RAG ;
- génération sourcée ;
- contrôle des citations ;
- gestion des absences de réponse.

### Phase 6 — Module administrateur

Livrables :

- ajout d’un rapport ;
- suivi des jobs ;
- visualisation des pages ;
- correction du routage ;
- relance ciblée.

### Phase 7 — Module utilisateur

Livrables :

- chatbot ;
- sélection des rapports ;
- affichage des sources ;
- historique de conversation ;
- feedback utilisateur.

### Phase 8 — Extension multi-rapports

Livrables :

- ajout des rapports des autres années ;
- filtres temporels ;
- comparaisons interannuelles ;
- tableaux consolidés ;
- optimisation de l’index.

---

## 21. Critères d’acceptation du premier MVP

Le MVP sera considéré comme valide si :

- un administrateur peut ajouter un rapport ;
- le rapport est traité sans intervention manuelle obligatoire ;
- chaque page reçoit une route explicable ;
- les pages textuelles et complexes suivent les bons pipelines ;
- les métadonnées et numéros de page sont conservés ;
- le système retrouve la bonne page pour la majorité des questions de test ;
- les réponses contiennent des citations vérifiables ;
- les chiffres cités correspondent aux documents ;
- le chatbot refuse les questions non couvertes ;
- les erreurs d’ingestion sont visibles et relançables ;
- le traitement d’un nouveau rapport ne nécessite pas de modifier le code.

---

## 22. Décisions actées

- Corpus limité aux rapports d’activité PDF de la CMR.
- Démarrage avec le Rapport d’activité 2024.
- Deux modules : administrateur et utilisateur.
- Développement prioritaire de la partie offline.
- Classification légère et déterministe à l’ingestion.
- BGE-M3 pour le texte.
- ColSmol-500M pour les pages complexes.
- BGE-M3 appliqué également au texte des pages multimodales.
- Pas de VLM génératif sur toutes les pages.
- Deux index séparés : textuel et multimodal.
- Conservation obligatoire des pages, sections et sources.
- Pages de séparation et pages vides non vectorisées par défaut.
- Choix final de la base vectorielle et de la fusion après benchmark.

---

## 23. Points restant à valider

- qualité de la détection automatique des sections ;
- taille optimale des chunks ;
- performance de ColSmol sur le français et le contenu CMR ;
- précision de l’extraction des tableaux ;
- résolution optimale des images de pages ;
- backend vectoriel définitif ;
- méthode de fusion des résultats ;
- éventuel reranker ;
- LLM ou VLM utilisé pour la génération finale ;
- infrastructure cible et ressources matérielles ;
- règles de conservation des artefacts ;
- méthode d’authentification et gestion des rôles.

---

## 24. Prochaine étape immédiate

Produire, pour le Rapport d’activité 2024 :

1. les images normalisées des 73 pages ;
2. un fichier `pages.jsonl` ;
3. la détection des titres et sections ;
4. le texte brut et nettoyé ;
5. un fichier `chunks.jsonl` ;
6. un rapport de validation présentant un échantillon de pages textuelles, multimodales et ignorées.

Aucun embedding supplémentaire ne doit être lancé avant la validation de cette sortie normalisée.
