# Phase 3 : benchmark des embeddings

## Objectif

Comparer la faisabilité, le coût et la qualité de deux représentations sans
lancer immédiatement l'indexation complète :

- `BAAI/bge-m3` sur les 44 chunks textuels ;
- `vidore/colSmol-500M` sur un petit échantillon de pages multimodales.

## Environnement observé

- CPU : Intel Core i7-1165G7, 4 cœurs et 8 threads ;
- RAM : 31,73 Go ;
- GPU : Intel Iris Xe, sans CUDA ;
- disque libre au démarrage : environ 74 Go ;
- environnement ML séparé : `.venv-embeddings`.

ColSmol a d'abord été validé sur une page, puis mesuré sur six pages en
`float32` sur CPU.

## Protocole

### Texte

- corpus : 44 chunks validés ;
- questions : `benchmarks/phase3/text_queries.jsonl` ;
- métriques : Recall@1, Recall@5, MRR, temps de chargement, débit et mémoire ;
- sortie : vecteurs NumPy, manifeste, classement et rapport JSON.

### Visuel

- échantillon prévu : pages 12, 18, 19, 25, 30 et 70 ;
- premier smoke test : page 12 uniquement ;
- questions : `benchmarks/phase3/visual_queries.jsonl` ;
- métriques : Recall@1, Recall@K, MRR, nombre et dimension des multivecteurs,
  temps par page et mémoire.

## Dépendances

Les dépendances sont déclarées dans `requirements-embeddings.txt` et résolues
dans `requirements-embeddings.lock`. L'environnement d'ingestion reste séparé.

## Authentification Hugging Face

Les modèles sont publics, mais le téléchargement anonyme de BGE-M3 s'est figé
à deux reprises. Utiliser un token personnel avec la permission `Read` :

```powershell
$env:HF_TOKEN = "hf_..."
```

ou authentifier la machine :

```powershell
hf auth login
```

Le token ne doit jamais être écrit dans le dépôt ou envoyé dans une
conversation.

## Résultats

### BGE-M3

| Mesure | Valeur |
|---|---:|
| Chunks | 44 |
| Questions | 6 |
| Dimension | 1 024 |
| Chargement du modèle | 4,35 s |
| Embedding du corpus | 115,58 s |
| Débit | 0,3807 chunk/s |
| Recall@1 | 66,67 % |
| Recall@5 | 83,33 % |
| MRR | 0,7000 |
| RSS en fin de mesure | 2 005 Mo |

Quatre questions retrouvent la bonne page au premier rang. La question sur les
décisions du Conseil d'administration place la page 12 au rang 5. La question
sur les revenus du portefeuille RPC ne place pas la page attendue dans le top 5.

### ColSmol-500M

| Mesure | Valeur |
|---|---:|
| Pages | 6 |
| Questions | 6 |
| Multivecteurs par page | 875 |
| Dimension d'un vecteur | 128 |
| Chargement du modèle | 6,70 s |
| Embedding des pages | 455,31 s |
| Débit | 0,0132 page/s |
| Recall@1 | 83,33 % |
| Recall@5 | 100 % |
| MRR | 0,8889 |
| RSS en fin de mesure | 4 070 Mo |

Cinq questions sur six retrouvent la page attendue au premier rang.
L'organigramme de la page 18 est retrouvé au rang 3.

## Interprétation

- BGE-M3 est suffisamment rapide pour l'index textuel initial sur CPU.
- ColSmol est fonctionnel et utile sur les contenus visuels, mais son coût CPU
  justifie de le limiter aux pages `multimodal` et de conserver le cache.
- À débit constant, les 37 pages multimodales demanderaient environ 47 minutes
  d'embedding sur cette machine ; cette valeur reste une extrapolation.
- Les métriques portent sur seulement six questions par modalité. Elles valident
  le pipeline et donnent une baseline, mais ne remplacent pas un jeu
  d'évaluation plus large.

## Décision proposée

Conserver l'architecture à deux espaces :

1. index dense textuel BGE-M3 pour les 44 chunks ;
2. index multivecteur ColSmol pour les 37 pages `multimodal` ;
3. métadonnées et provenance persistées séparément ;
4. fusion des rangs seulement pendant la phase 4.

Avant l'indexation complète, le prochain incrément doit définir le schéma des
points, les identifiants stables, la reprise sur erreur et le backend du
prototype.
