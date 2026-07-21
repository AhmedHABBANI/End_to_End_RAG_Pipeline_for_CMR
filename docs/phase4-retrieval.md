# Phase 4 : retrieval hybride

## Objectif

Interroger séparément les collections BGE-M3 et ColSmol, puis produire une
liste unique de pages justificatives sans comparer directement leurs scores.

## Composants

- `text_retriever.py` : encodage BGE-M3 et recherche dans `cmr_text_bge_m3` ;
- `visual_retriever.py` : encodage ColSmol et recherche MaxSim dans
  `cmr_visual_colsmol` ;
- `routing.py` : choix déterministe de la modalité dominante ;
- `fusion.py` : Reciprocal Rank Fusion et déduplication par page ;
- `hybrid_retriever.py` : orchestration des deux branches ;
- `query_hybrid.py` : commande de recherche utilisable ;
- `evaluate_hybrid.py` : comparaison textuelle, visuelle et hybride.

## Utilisation

```powershell
.\.venv-embeddings\Scripts\python.exe -m services.retrieval.query_hybrid `
  "Quels sont les indicateurs du capital humain en 2024 ?"
```

Filtres disponibles :

- `--document-id` ;
- `--report-year` ;
- `--section` ;
- `--page`.

## Routage

Le système interroge toujours les deux collections, mais choisit une modalité
dominante à partir de marqueurs explicables dans la question.

| Intention | Poids texte | Poids visuel |
|---|---:|---:|
| Visuelle ou structurée | 0,01 | 1,00 |
| Factuelle ou textuelle | 1,00 | 0,01 |

Les marqueurs visuels initiaux couvrent notamment les organigrammes, cartes,
graphiques, schémas, membres titulaires ou suppléants, indicateurs clés et
capital humain.

Le signal secondaire reste présent pour départager des pages proches, mais il
ne peut plus renverser à lui seul le rang 1 de la modalité dominante.

## Fusion RRF

Pour chaque modalité et chaque page :

```text
contribution = poids / (k + rang)
```

avec `k = 60`.

Les contributions d'une même page sont additionnées. Plusieurs chunks textuels
de la même page ne comptent qu'une fois dans une modalité. Le résultat fusionné
conserve les rangs, scores, textes et chemins d'image comme preuves.

## Résultats initiaux

Évaluation sur les six questions textuelles et les six questions visuelles :

| Recherche | Recall@1 | Recall@5 | MRR |
|---|---:|---:|---:|
| Texte seul | 50,00 % | 75,00 % | 0,6000 |
| Visuel seul | 33,33 % | 41,67 % | 0,3750 |
| Hybride adaptatif | 66,67 % | 75,00 % | 0,6833 |

La fusion adaptative améliore le premier rang et le MRR sans dégrader le
Recall@5 du texte.

Les trois échecs hors top 5 sont :

- revenu du portefeuille RPC, page 54 ;
- organigramme, page 18 ;
- total de l'actif agrégé, page 70.

Les pages 18 et 70 n'ont pas de chunk textuel. La fusion ne peut donc pas
compenser les erreurs ColSmol avec BGE-M3 pour ces deux cas.

## Jeu d'évaluation étendu

Le jeu `benchmarks/phase4/evaluation_queries.jsonl` contient :

- 30 questions répondables ;
- 3 questions nécessitant toutes deux pages ;
- 6 questions sans réponse dans le rapport ;
- une réponse de référence courte pour chaque question répondable ;
- la modalité attendue et le type de difficulté.

Résultats sur les 30 questions répondables :

| Recherche | Recall@1 | Recall@5 | MRR | Toutes les pages@5 |
|---|---:|---:|---:|---:|
| Texte seul | 70,00 % | 90,00 % | 0,7800 | 90,00 % |
| Visuel seul | 40,00 % | 56,67 % | 0,4694 | 53,33 % |
| Hybride adaptatif | 73,33 % | 90,00 % | 0,7967 | 90,00 % |

Les trois questions multi-pages sont complètement couvertes dans le top 5 par
le texte et l'hybride.

Les trois échecs hybrides hors top 5 restent :

- direction selon l'organigramme, page 18 ;
- revenu généré par le portefeuille RPC, page 54 ;
- total général net de l'actif agrégé, page 70.

Les six questions sans réponse sont exclues du Recall et du MRR. Elles ne
pourront mesurer l'abstention qu'après l'ajout d'un seuil de preuve ou d'un
contrôleur de réponse.

## Limites

- le jeu étendu reste limité à un seul rapport et 36 questions ;
- les règles de routage sont une baseline déterministe ;
- les deux modèles chargés simultanément rendent la première requête coûteuse ;
- le temps moyen observé est de 3,67 secondes par question sur CPU ;
- aucun reranker n'est encore appliqué ;
- les pages sans chunk pourront nécessiter une description VLM ciblée ou une
  meilleure extraction structurée.

## Prochain incrément

L'enrichissement ciblé et la recherche lexicale ont été réalisés. Les pages 18
et 70 disposent d'une transcription liée à l'image originale par SHA-256, puis
encodée avec BGE-M3 dans une collection séparée. BM25 complète la recherche
dense pour les termes et chiffres exacts.

Résultat sur les 30 questions répondables :

| Recherche | Recall@1 | Recall@5 | MRR |
|---|---:|---:|---:|
| Texte dense enrichi | 76,67 % | 96,67 % | 0,8467 |
| Lexical BM25 | 76,67 % | 96,67 % | 0,8417 |
| Hybride à trois voies | 83,33 % | 100 % | 0,8967 |

Les pages 18, 54 et 70 sont désormais retrouvées dans le top 5. Le seuil de
preuve constitue le dernier incrément de cette phase ; le reranking ne sera
ajouté ultérieurement que s'il apporte un gain mesurable.

## Porte de preuve et abstention

La porte de preuve est implémentée dans
`services/retrieval/evidence_gate.py`. Elle ne repose pas sur un seuil de score
unique, car certaines bonnes réponses directes ont un score dense relativement
faible. Elle vérifie :

1. qu'une année différente de l'année du rapport apparaît réellement dans les
   meilleures preuves ;
2. que le score dense et la couverture des termes importants ne sont pas tous
   deux faibles.

Configuration calibrée :

```text
score dense minimal : 0,55
couverture lexicale minimale : 0,50
preuves inspectées : deux premières pages
```

Résultat sur le jeu actuel :

| Décision attendue | `answer` produit | `abstain` produit |
|---|---:|---:|
| `answer` | 30 | 0 |
| `abstain` | 0 | 6 |

Cela correspond à 100 % d'accuracy, 100 % de rappel d'abstention et aucun faux
refus sur ces 36 questions. Cette mesure est une calibration sur un seul rapport
et un petit jeu annoté : elle doit être confirmée sur de nouvelles questions et
sur d'autres années avant toute conclusion de production.

La commande `services.retrieval.query_hybrid` expose maintenant une décision
structurée avec `decision`, `confidence`, `reason` et les signaux utilisés.
Le rapport reproductible se trouve dans
`data/processed/rapport_activite_2024/retrieval/abstention/report.json`.

La phase 4 est ainsi clôturée pour le corpus 2024. La prochaine étape est la
génération sourcée, avec respect obligatoire de la décision d'abstention.
