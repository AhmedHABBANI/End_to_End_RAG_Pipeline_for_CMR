# Phase 3 : indexation persistante

## Objectif

Persister les embeddings validés dans deux collections Qdrant séparées :

- `cmr_text_bge_m3` pour les chunks textuels ;
- `cmr_visual_colsmol` pour les pages multimodales.

Les deux collections sont maintenant construites et validées.

## Exécution locale

```powershell
docker compose up -d qdrant
scripts\run_phase3_text_index_windows.bat
scripts\run_phase3_visual_embeddings_windows.bat
scripts\run_phase3_visual_index_windows.bat
```

Qdrant écoute uniquement sur la machine locale :

- REST et interface : `http://127.0.0.1:6333`
- gRPC : `127.0.0.1:6334`

Les données sont conservées dans le volume Docker `cmr_qdrant_storage`.

## Contrat textuel

| Élément | Valeur |
|---|---|
| Collection | `cmr_text_bge_m3` |
| Modèle | `BAAI/bge-m3` |
| Dimension | 1 024 |
| Distance | Cosine |
| Identifiant Qdrant | UUID v5 stable dérivé du modèle et du `chunk_id` |

Chaque payload conserve :

- `source_id`, `document_id` et `report_year` ;
- `page_start`, `page_end` et `section` ;
- `route` et texte intégral du chunk ;
- nombres de mots et de tokens estimés ;
- modèle et révision d'embedding ;
- version du schéma.

## Idempotence et reprise

L'identifiant Qdrant est déterministe. Relancer l'indexeur remplace les mêmes
points au lieu de créer des doublons. Les upserts sont effectués par lots et
attendent la confirmation du serveur.

Avant tout envoi, l'indexeur valide :

- l'unicité des chunks ;
- l'alignement du manifeste et de la matrice NumPy ;
- les 1 024 dimensions attendues ;
- le modèle et la ligne vectorielle de chaque entrée.

Après indexation, le nombre exact de points est contrôlé et un rapport JSON est
écrit sous `data/processed/rapport_activite_2024/indexes/`.

## Contrat visuel

| Élément | Valeur |
|---|---|
| Collection | `cmr_visual_colsmol` |
| Modèle | `vidore/colSmol-500M` |
| Pages | 37 pages de route `multimodal` |
| Dimension unitaire | 128 |
| Vecteurs par page | 875 |
| Distance | Cosine |
| Comparateur | `max_sim` |
| Identifiant Qdrant | UUID v5 stable dérivé du modèle et du `page_id` |

Le calcul ColSmol est reprenable :

- un manifeste atomique est écrit après chaque page ;
- le SHA-256 de l'image lie le cache à sa source ;
- les formes et valeurs numériques sont validées ;
- six vecteurs issus du benchmark ont été réutilisés ;
- 31 pages ont été nouvellement calculées ;
- la relance ignore les pages valides déjà présentes.

Le corpus complet a demandé 972,24 secondes sur CPU, soit environ 16 minutes.
Les 37 pages ont ensuite été indexées en lots unitaires.

## Validation de retrieval visuel

Les six questions visuelles de référence ont été exécutées directement contre
les 37 pages persistées dans Qdrant :

| Métrique | Résultat |
|---|---:|
| Recall@1 | 66,67 % |
| Recall@5 | 66,67 % |
| MRR | 0,6667 |

Quatre pages attendues sont retrouvées au premier rang. L'organigramme de la
page 18 et le tableau financier de la page 70 ne sont pas présents dans le top
5. Le score obtenu sur le corpus complet est inférieur au benchmark à six pages,
ce qui confirme que l'échantillon initial était trop simple.

Ces résultats ne remettent pas en cause la validité technique de l'index. Ils
montrent que la phase 4 devra combiner recherche textuelle, recherche visuelle
et fusion de rangs, au lieu d'utiliser ColSmol seul.

## Sécurité locale

Le prototype n'expose pas Qdrant sur le réseau : les ports Docker sont liés à
`127.0.0.1`. Une authentification et TLS seront requis avant tout déploiement
sur une infrastructure partagée.
