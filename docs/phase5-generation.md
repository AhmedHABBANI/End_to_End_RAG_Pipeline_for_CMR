# Phase 5 — génération locale intégrée

## État

Un prototype bout en bout relie maintenant :

```text
question
→ retrieval dense + lexical (+ visuel à la demande)
→ porte de preuve
→ contexte compact
→ Qwen3-1.7B local
→ contrôle de fidélité
→ citations hydratées
```

## Composants

- `context_builder.py` : déduplique les pages, sélectionne les phrases proches
  de la question et limite le contexte à 700 caractères ;
- `local_client.py` : client streaming de l'API locale llama.cpp ;
- `response_validation.py` : vérifie les nombres et sélectionne les pages qui
  soutiennent réellement la phrase ;
- `rag_pipeline.py` : orchestre retrieval, abstention, génération et fallback ;
- `query_rag.py` : commande terminal du pipeline complet ;
- `evaluate_rag_pipeline.py` : évaluation bout en bout reproductible.

## Contrat

Le modèle ne produit plus le JSON final ni les métadonnées de citation. Il
produit uniquement une phrase courte. L'application :

1. refuse une phrase incomplète ;
2. refuse tout nombre absent des preuves ;
3. sélectionne les pages contenant les nombres métier générés ;
4. ignore les années comme seul signal de citation lorsqu'un autre nombre est
   disponible ;
5. hydrate document, année, section et `source_id` depuis les métadonnées.

Si un contrôle échoue, le statut est `generation_failed` et la réponse générée
n'est pas exposée.

Si la porte de preuve décide `abstain`, Qwen n'est jamais appelé.

## Optimisations

### Contexte ciblé

Le premier essai envoyait jusqu'à 6 000 caractères et nécessitait 59 à 71
secondes uniquement pour lire le prompt. Le contexte final est limité à 700
caractères, répartis sur deux preuves.

Les listes sont découpées sur la ponctuation et certains connecteurs. Des
synonymes simples rapprochent notamment `effectifs` et `affiliés`.

### ColSmol paresseux

Le modèle visuel n'est chargé que lorsque le routeur lui donne un poids d'au
moins 0,5. Les questions textuelles et lexicales évitent ainsi de conserver
ColSmol en mémoire pendant la génération Qwen.

Les évaluations historiques de phase 4 gardent le comportement complet par
défaut ; le chargement paresseux est activé par le pipeline de génération.

## Résultat bout en bout

Jeu : cinq questions répondables et deux questions sans réponse.

| Mesure | Résultat |
|---|---:|
| Cas entièrement valides | 7/7 |
| Statuts corrects | 100 % |
| Faits obligatoires présents | 100 % |
| Citations exactes | 100 % |
| Retrieval moyen | 0,86 s |
| Réponse complète moyenne, cas répondables | 21,53 s |
| Abstention moyenne | 0,53 s |
| Moyenne globale | 15,53 s |

Le cas multi-parties Attakmili reste le plus lent. Cette mesure est réalisée sur
CPU avec les modèles de retrieval et de génération présents simultanément.

## Limites

- sept cas ne suffisent pas pour conclure à une qualité de production ;
- la latence des réponses est encore supérieure à l'objectif UX initial ;
- le streaming transporte actuellement la phrase brute au client interne, mais
  l'interface utilisateur n'est pas encore développée ;
- les noms propres sans nombre utilisent un score lexical pour choisir leur
  page de soutien ;
- les pages structurées et les comparaisons multi-pages demandent encore une
  meilleure sélection des valeurs dans les preuves.

## Évaluation complète et essai Q4

Les 36 questions de phase 4 sont maintenant exécutables directement par
`evaluate_rag_pipeline.py`. L'évaluateur accepte le schéma officiel, sauvegarde
un checkpoint après chaque question et mesure séparément statut, faits,
citations et latence.

Baseline Q8 sur les 36 cas :

| Mesure | Résultat |
|---|---:|
| Statut réponse/abstention correct | 36/36 |
| Citations attendues | 34/36 |
| Retrieval moyen | 1,86 s |
| Réponse répondable moyenne | 20,59 s |
| Abstention moyenne | 1,21 s |

Le fichier Q4_K_M de 1 282 439 264 octets a été contrôlé avec le SHA-256
`d2387ca2dbfee2ffabce7120d3770dadca0b293052bc2f0e138fdc940d9bc7b5`.
Sur le benchmark compact, il conserve 100 % des contrôles et abaisse la
médiane de 8,07 s à 6,51 s. Sur les 36 questions réelles, il atteint une
moyenne globale de 7,96 s, mais seulement 25/36 cas passent tous les contrôles.
Q4 reste donc un profil expérimental de faible latence ; Q8 demeure le profil
de référence tant que les preuves structurées ne sont pas mieux extraites.

## Exécution

```powershell
scripts\run_phase5_e2e_evaluation_windows.bat
```

Le script lance un serveur Qwen temporaire sur `127.0.0.1:8080`, exécute les
sept cas puis arrête le conteneur.
