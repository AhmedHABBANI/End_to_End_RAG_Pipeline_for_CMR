# Jeu d'évaluation étendu

Le fichier `evaluation_queries.jsonl` contient 36 questions :

- 27 questions à preuve directe ou structurée ;
- 3 questions nécessitant toutes plusieurs pages ;
- 6 questions sans réponse dans le rapport.

## Schéma

| Champ | Rôle |
|---|---|
| `query_id` | identifiant stable |
| `query` | formulation utilisateur |
| `answerable` | présence d'une réponse dans le corpus |
| `relevant_pages` | pages nécessaires |
| `relevance_mode` | `all` ou `none` |
| `category` | famille fonctionnelle |
| `expected_modality` | texte, visuel, hybride ou aucune |
| `difficulty` | difficulté de la preuve |
| `reference_answer` | réponse courte vérifiée |
| `expected_behavior` | `answer` ou `abstain` |

Pour une question `multi_page`, toutes les pages de `relevant_pages` sont
nécessaires. Une simple présence de l'une des pages ne suffit donc pas à valider
la couverture complète.

Les questions sans réponse ne doivent pas être incluses dans le Recall ou le
MRR du retrieval. Elles préparent l'évaluation future de l'abstention, qui sera
mesurable lorsque le système disposera d'un seuil de preuve ou d'un contrôleur
de réponse.
