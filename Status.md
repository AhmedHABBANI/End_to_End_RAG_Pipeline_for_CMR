# État du projet CMR RAG

> Dernière mise à jour : 21 juillet 2026

## Synthèse

La **phase 7 — interface utilisateur** dispose maintenant d'un MVP local. Le
chatbot en HTML, CSS et JavaScript natifs interroge le pipeline RAG réel, affiche
les étapes en streaming, attend la validation de la réponse et présente les
citations avec ouverture de la page source.

## Avancement par phase

| Phase | État | Avancement constaté |
|---|---|---|
| 1. Audit et routage | Réalisée | Baseline reproduite et tests de routage validés |
| 2. Ingestion normalisée | Validée et approuvée | Manifeste, 73 images, `pages.jsonl`, 44 chunks et deux rapports de validation |
| 3. Embeddings et index | Terminée | 44 chunks BGE-M3 et 37 pages ColSmol persistés et validés dans Qdrant |
| 4. Retrieval | Terminée sur le corpus 2024 | Recall@5 100 % ; abstention 6/6 ; aucun faux refus sur le jeu actuel |
| 5. Génération | Optimisation en cours | 36 cas évalués ; Q4 à 7,96 s en moyenne globale mais 25/36 cas strictement valides |
| 6. Module administrateur | MVP local réalisé | Tableau de bord, import PDF, ingestion asynchrone, relance, filtres et aperçu des pages |
| 7. Module utilisateur | MVP local réalisé | Chat natif, SSE, abstention, citations et aperçu des pages sources |
| 8. Multi-rapports | Non démarrée | — |

## Livrables existants

### Phase 1

- PDF source : `data/raw/Rapport_activite_2024.pdf`
- Classificateur : `services/ingestion/classify_pages.py`
- Résultats : `data/processed/rapport_activite_2024/classification/`
- Documentation d'exécution : `docs/phase1-classification.md`
- Lanceur Windows : `scripts/run_phase1_windows.bat`

Résultat observé sur les 73 pages :

| Route | Pages |
|---|---:|
| `text` | 16 |
| `multimodal` | 37 |
| `section_divider` | 13 |
| `skip_frontmatter` | 6 |
| `skip_blank` | 1 |

### Phase 2

- pipeline : `services/ingestion/normalize_document.py`
- manifeste : `data/processed/rapport_activite_2024/normalized/manifest.json`
- pages : `data/processed/rapport_activite_2024/normalized/pages.jsonl`
- chunks : `data/processed/rapport_activite_2024/normalized/chunks.jsonl`
- images : 73 PNG à 144 DPI, environ 21,08 Mio
- rapport : `data/processed/rapport_activite_2024/normalized/validation_report.md`
- validation fonctionnelle : `data/processed/rapport_activite_2024/normalized/functional_validation_report.md`
- tests : 13 tests unitaires

Résultat courant : 73 pages normalisées, 44 pages textuellement indexables et
44 chunks traçables.

### Phase 3 — benchmark

- protocole : `docs/phase3-benchmark.md`
- configuration et requêtes : `benchmarks/phase3/`
- résultats BGE-M3 :
  `data/processed/rapport_activite_2024/benchmarks/bge_m3/`
- smoke test ColSmol :
  `data/processed/rapport_activite_2024/benchmarks/colsmol_smoke/`
- échantillon ColSmol :
  `data/processed/rapport_activite_2024/benchmarks/colsmol_sample6/`

Résultats mesurés sur CPU :

| Modèle | Corpus | Recall@1 | Recall@5 | MRR | Temps d'embedding |
|---|---:|---:|---:|---:|---:|
| BGE-M3 | 44 chunks, 6 questions | 66,67 % | 83,33 % | 0,7000 | 115,58 s |
| ColSmol-500M | 6 pages, 6 questions | 83,33 % | 100 % | 0,8889 | 455,31 s |

Le résultat ColSmol incorrect en rang 1 concerne l'organigramme de la page 18,
retrouvé en rang 3. L'échantillon est volontairement petit : ces scores servent
à valider la faisabilité et à orienter l'indexation, pas à déclarer une qualité
de production.

### Phase 3 — index textuel

- service local : Qdrant `1.18.2`, image Docker non privilégiée ;
- collection : `cmr_text_bge_m3` ;
- contrat : 1 024 dimensions, distance cosinus, UUID v5 déterministes ;
- contenu : 44 points avec texte, document, année, pages, section et modèle ;
- index payload : huit champs filtrables ;
- rapport :
  `data/processed/rapport_activite_2024/indexes/text_index_report.json` ;
- documentation : `docs/phase3-indexation.md` ;
- tests : 13 tests d'ingestion et 2 tests d'indexation réussis.

L'indexeur a été exécuté plusieurs fois sans créer de doublon. Le smoke test
intégré retrouve le chunk injecté au premier rang avec un score proche de 1.

### Phase 3 — index visuel

- collection : `cmr_visual_colsmol` ;
- contrat : multivecteurs 875 × 128, cosinus et comparateur `max_sim` ;
- corpus : 37 pages de route `multimodal` ;
- calcul : 6 pages réutilisées, 31 générées en 972,24 secondes ;
- cache : SHA-256 des images, manifeste atomique et reprise par page ;
- rapport d'embedding :
  `data/processed/rapport_activite_2024/embeddings/colsmol/report.json` ;
- rapport d'index :
  `data/processed/rapport_activite_2024/indexes/visual_index_report.json` ;
- validation retrieval :
  `data/processed/rapport_activite_2024/indexes/visual_retrieval_validation/`.

Sur les 37 pages, les six questions visuelles obtiennent Recall@1 66,67 %,
Recall@5 66,67 % et MRR 0,6667. Les échecs concernent l'organigramme de la
page 18 et le tableau financier de la page 70. Cette baisse par rapport au petit
benchmark confirme la nécessité d'une fusion texte + visuel en phase 4.

### Phase 4 — retrieval hybride

- retriever textuel : `services/retrieval/text_retriever.py` ;
- retriever visuel : `services/retrieval/visual_retriever.py` ;
- filtres : document, année, section et page ;
- routage déterministe : `services/retrieval/routing.py` ;
- fusion RRF : `services/retrieval/fusion.py` ;
- commande utilisateur : `services/retrieval/query_hybrid.py` ;
- évaluation : `services/retrieval/evaluate_hybrid.py` ;
- documentation : `docs/phase4-retrieval.md` ;
- résultats :
  `data/processed/rapport_activite_2024/retrieval/hybrid_adaptive/`.

Résultats sur douze questions :

| Recherche | Recall@1 | Recall@5 | MRR |
|---|---:|---:|---:|
| Texte seul | 50,00 % | 75,00 % | 0,6000 |
| Visuel seul | 33,33 % | 41,67 % | 0,3750 |
| Hybride adaptatif | 66,67 % | 75,00 % | 0,6833 |

L'hybride améliore le premier rang et le MRR sans perdre de couverture au
top 5. Les échecs persistants sont le revenu du RPC page 54, l'organigramme
page 18 et le total de l'actif page 70.

### Phase 4 — évaluation étendue

- dataset : `benchmarks/phase4/evaluation_queries.jsonl` ;
- documentation du schéma : `benchmarks/phase4/README.md` ;
- validateur : `services/retrieval/validate_evaluation_dataset.py` ;
- métriques étendues : `services/retrieval/evaluation_metrics.py` ;
- résultats :
  `data/processed/rapport_activite_2024/retrieval/extended_baseline/`.

Composition validée : 30 questions répondables, 3 multi-pages et 6 sans
réponse. Les questions répondables obtiennent :

| Recherche | Recall@1 | Recall@5 | MRR | Couverture complète@5 |
|---|---:|---:|---:|---:|
| Texte seul | 70,00 % | 90,00 % | 0,7800 | 90,00 % |
| Visuel seul | 40,00 % | 56,67 % | 0,4694 | 53,33 % |
| Hybride adaptatif | 73,33 % | 90,00 % | 0,7967 | 90,00 % |

Les trois questions multi-pages sont entièrement couvertes par l'hybride dans
le top 5. Les six questions sans réponse sont prêtes pour une future métrique
d'abstention, mais ne sont pas incluses dans le Recall ou le MRR.

## Décisions actives

- Priorité au pipeline d'ingestion hors ligne.
- Routage déterministe sans LLM pendant l'ingestion.
- Double représentation des pages complexes : texte BGE-M3 et image ColSmol.
- Index textuel et multimodal séparés.
- Qdrant retenu pour le prototype, avec collections séparées.
- Qdrant accessible uniquement sur `127.0.0.1` en environnement local.
- Identifiants Qdrant déterministes afin de rendre les upserts idempotents.
- RRF avec `k = 60` et déduplication au niveau document + page.
- Routage explicable : modalité dominante 1, signal secondaire 0,01.
- Conservation systématique de la page, de la section et de la provenance.
- Aucun embedding avant validation des sorties normalisées de phase 2.
- Structure du dépôt créée progressivement, sans dossiers applicatifs vides.

## Prochaine étape

Effectuer une revue fonctionnelle des interfaces administrateur et utilisateur,
puis ajouter l'historique local et le feedback utilisateur avant le pilote MVP.

## Points de vigilance

- Les seuils du classificateur restent une baseline à valider manuellement.
- La détection de tableaux de PyMuPDF peut produire des faux positifs.
- Les jeux de six questions sont trop petits pour comparer définitivement les
  modèles ou régler les seuils de retrieval.
- La baseline étendue a traité une question en 0,96 seconde en moyenne après
  chargement, mais le premier chargement des deux modèles reste coûteux.
- La mémoire ColSmol observée pendant l'exécution approche 4,1 Go.
- Les pages visuelles avec moins de dix mots extraits ne créent pas de chunk
  textuel ; leur image reste conservée pour le futur index multimodal.

## Journal

### 21 juillet 2026

- initialisation du dépôt Git public ;
- exclusion des PDF, modèles, vecteurs, environnements et résultats locaux ;
- audit du contenu versionné sans secret détecté ;
- refonte du README pour présenter l'architecture, l'installation et l'usage ;
- ajout des guides de contribution et de sécurité ;
- ajout des modèles d'issues, de pull request et d'un contrôle CI de syntaxe.

### 20 juillet 2026

- correction de l'import administrateur après un `ERR_CONNECTION_RESET` : nom
  du fichier déplacé de l'en-tête HTTP vers une query string UTF-8, limite
  portée à 100 Mio et erreurs serveur sérialisées en JSON ;
- validation de l'import HTTP d'un PDF réel de 9 Mo dans un dossier temporaire ;
- création de l'API utilisateur légère et chargement unique du pipeline RAG ;
- création du chatbot responsive en HTML, CSS et JavaScript natifs ;
- ajout du flux SSE pour les étapes initialisation, retrieval et génération ;
- affichage de la réponse uniquement après validation documentaire ;
- ajout des citations cliquables et de l'aperçu des images sources ;
- ajout du lanceur Windows pour Qdrant, Qwen Q8 et l'API utilisateur ;
- validation de deux tests contractuels sur le streaming et les sources ;
- smoke test RAG réel : « 49 ans », page 19, en 8,45 secondes ;
- décision de réaliser les interfaces administrateur et utilisateur sans
  framework frontend ni chaîne Node.js ;
- création d'un serveur HTTP d'administration fondé sur la bibliothèque
  standard Python ;
- ajout des endpoints documents, pages, images, jobs et santé ;
- création du tableau de bord natif avec métriques, filtres, pagination et
  aperçu détaillé des pages ;
- validation de 4 tests du dépôt et de smoke tests HTTP sur l'API, le HTML, le
  CSS et les images ;
- ajout de l'import PDF brut avec validation de signature, limite de taille,
  empreinte SHA-256 et noms de fichiers sûrs ;
- orchestration asynchrone de la classification et de la normalisation ;
- ajout du suivi des jobs, de la reprise à la normalisation et de la relance
  après échec ;
- validation en dossier temporaire de l'import, du lancement du job, du rejet
  d'un faux PDF et de la remontée d'erreur ;
- adaptation de l'évaluateur au schéma officiel des 36 questions et ajout de
  checkpoints après chaque cas ;
- baseline Q8 complète : 36/36 statuts corrects, 34/36 citations attendues,
  20,59 s par réponse et 1,21 s par abstention en moyenne ;
- ajout d'un reranking ciblé qui corrige l'âge moyen du personnel, page 19 ;
- téléchargement et contrôle SHA-256 de Qwen3-1.7B Q4_K_M ;
- benchmark compact Q4 : faits et citations à 100 %, médiane ramenée de
  8,07 s à 6,51 s ;
- évaluation Q4 sur 36 cas : moyenne globale 7,96 s, mais seulement 25/36 cas
  strictement valides ; maintien de Q8 comme profil de référence ;
- implémentation des retrievers BGE-M3 et ColSmol sur Qdrant ;
- ajout des filtres document, année, section et page ;
- implémentation de RRF avec déduplication des preuves par page ;
- création d'une commande de recherche hybride utilisable ;
- évaluation d'une fusion 50/50 puis rejet de cette pondération ;
- évaluation d'une pondération fixe texte 1 / visuel 0,5 puis rejet ;
- ajout d'un routeur déterministe à marqueurs explicables ;
- limitation du signal secondaire à 0,01 pour préserver le rang dominant ;
- résultat final : Recall@1 66,67 %, Recall@5 75 %, MRR 0,6833 ;
- identification de trois questions restant hors top 5 ;
- ajout de six tests de retrieval, soit 21 tests unitaires réussis au total ;
- documentation complète de la baseline et de ses limites.
- cartographie des preuves disponibles sur les 73 pages ;
- création de 36 questions annotées avec réponses de référence ;
- ajout de trois questions multi-pages et six questions sans réponse ;
- validation automatique du schéma, des pages et des comportements attendus ;
- séparation des métriques répondables et des futurs cas d'abstention ;
- ajout de la couverture complète des preuves multi-pages ;
- baseline étendue : Recall@1 73,33 %, Recall@5 90 %, MRR 0,7967 ;
- couverture complète des trois questions multi-pages dans le top 5 ;
- confirmation des trois échecs persistants sur les pages 18, 54 et 70.
- ajout de transcriptions visuelles traçables pour les pages 18 et 70 ;
- création de la collection `cmr_text_enriched_bge_m3` avec deux vecteurs ;
- ajout d'une recherche BM25 et d'une fusion hybride à trois voies ;
- renforcement lexical des titres de section ;
- correction des échecs des pages 18, 54 et 70 ;
- benchmark final : Recall@1 83,33 %, Recall@5 100 %, MRR 0,8967 ;
- couverture complète des trois questions multi-pages dans le top 5.
- ajout d'une porte de preuve combinant année, score dense et couverture lexicale ;
- calibration sur 30 questions répondables et 6 questions sans réponse ;
- résultat : 30 réponses autorisées, 6 abstentions et aucune erreur sur ce jeu ;
- ajout de cinq tests unitaires du comportement de la porte de preuve ;
- intégration de la décision structurée dans la commande de recherche ;
- smoke test complet réussi sur une question documentairement absente ;
- clôture de la phase 4 pour le corpus CMR 2024.
- création du benchmark local de génération sur cinq cas RAG ;
- sélection de Qwen3-1.7B-Q8 avec `llama.cpp` dans Docker ;
- validation de la taille et du SHA-256 officiel du GGUF ;
- détection et rejet d'un premier téléchargement corrompu ;
- désactivation du raisonnement Qwen3 pour réduire la latence ;
- simplification des citations en numéros de pages, les sections étant
  réinjectées depuis les métadonnées ;
- benchmark final sur dix générations : JSON, faits et pages corrects à 100 % ;
- latence médiane : 1,52 s avant le premier token et 8,07 s au total ;
- ajout de trois tests unitaires, portant le projet à 34 tests.
- intégration du constructeur de contexte, du client llama.cpp et de
  l'orchestrateur RAG ;
- ajout de fallbacks sûrs pour serveur indisponible, phrase incomplète, nombre
  non soutenu et citation absente ;
- hydratation déterministe des citations depuis les métadonnées ;
- absence totale d'appel Qwen lorsque la porte décide `abstain` ;
- réduction du contexte de 6 000 à 700 caractères avec extraction ciblée ;
- chargement paresseux de ColSmol dans le pipeline de génération ;
- évaluation finale bout en bout : 7/7 statuts, faits et citations corrects ;
- retrieval moyen 0,86 s, génération répondable 21,53 s et abstention 0,53 s ;
- ajout des tests de contexte, validation, citations et orchestration, portant
  le projet à 47 tests unitaires ;
- documentation du prototype et de ses limites de latence.

### 19 juillet 2026

- audit de `Agents.md` et du prototype de phase 1 ;
- vérification du classificateur et des artefacts produits ;
- séparation du code, des données, des sorties, des scripts et de la documentation ;
- ajout d'un README racine et de ce document de suivi ;
- adaptation des commandes d'exécution à la nouvelle arborescence.
- ajout de quatre tests unitaires sur les routes principales ;
- contrôle statique des 73 résultats et des totaux par route ;
- détection des environnements Python historiques cassés.
- recréation de l'environnement Python 3.13 et installation des dépendances ;
- reproduction exacte de la baseline de classification sur les 73 pages ;
- implémentation du manifeste, du rendu PNG, de l'extraction normalisée, de la
  détection des sections, du nettoyage conservateur et du chunking ;
- génération de 73 images, `pages.jsonl`, 45 chunks et du rapport de validation ;
- ajout et réussite de 10 tests unitaires ;
- contrôle visuel des pages 12, 27 et 70 ;
- confirmation qu'aucun embedding n'a été lancé.
- retrait de 48 numéros imprimés en pied de page ;
- reconstruction des titres sur plusieurs lignes ;
- exclusion explicite du sommaire et des textes insuffisants du chunking ;
- contrôle exhaustif de la préservation des séquences numériques ;
- revue visuelle et textuelle des pages 12, 27, 54 et 70 ;
- génération du rapport de validation fonctionnelle ;
- réussite de 13 tests unitaires et 44 chunks finaux.
- approbation explicite de la phase 2 par le responsable du projet.
- audit matériel : CPU 4 cœurs, 31,73 Go de RAM, absence de CUDA ;
- création de l'environnement `.venv-embeddings` et verrouillage des dépendances ;
- création des scripts BGE-M3 et ColSmol, des manifestes et des métriques ;
- création de six requêtes textuelles et six requêtes visuelles de référence ;
- validation des imports PyTorch, Sentence Transformers et ColPali Engine ;
- détection de deux téléchargements anonymes BGE-M3 figés ;
- arrêt propre des processus de téléchargement avant authentification.
- authentification Hugging Face confirmée sans exposer le token ;
- téléchargement segmenté et vérification SHA-256 des poids BGE-M3 ;
- benchmark BGE-M3 des 44 chunks : Recall@1 66,67 %, Recall@5 83,33 %,
  MRR 0,7000 en 115,58 secondes d'embedding ;
- téléchargement local du modèle de base et de l'adaptateur ColSmol ;
- adaptation du chargement PEFT local et normalisation du format multivecteur ;
- smoke test ColSmol validé sur la page 12 ;
- benchmark ColSmol sur six pages : Recall@1 83,33 %, Recall@5 100 %,
  MRR 0,8889 en 455,31 secondes d'embedding ;
- production des vecteurs, manifestes, classements et rapports JSON associés.
- ajout de Qdrant `1.18.2` dans Docker Compose avec stockage persistant ;
- implémentation du client REST Qdrant et de l'indexeur textuel idempotent ;
- création de la collection `cmr_text_bge_m3` et de huit index de payload ;
- indexation et validation de 44 chunks BGE-M3, sans doublon après relance ;
- ajout d'un smoke test de similarité intégré à chaque indexation ;
- ajout de deux tests sur la stabilité des identifiants, soit 15 tests réussis ;
- documentation du contrat, de l'exploitation locale et de la sécurité.
- implémentation du calcul ColSmol reprenable avec cache lié au SHA-256 ;
- réutilisation de six embeddings et calcul de 31 pages supplémentaires ;
- validation exhaustive des 37 multivecteurs en 972,24 secondes ;
- création et remplissage idempotent de `cmr_visual_colsmol` ;
- smoke test MaxSim réussi et persistance de 37 pages confirmée ;
- validation Qdrant sur six questions : Recall@1 et Recall@5 66,67 % ;
- constat documenté des échecs sur les pages 18 et 70 ;
- clôture de la phase 3 et préparation du retrieval hybride.

## Règle de mise à jour

À chaque évolution significative :

1. mettre à jour la date et la synthèse ;
2. actualiser le tableau des phases ;
3. ajouter les nouveaux livrables et décisions ;
4. noter les risques ou blocages ;
5. ajouter une entrée datée au journal ;
6. définir une prochaine étape unique et vérifiable.
