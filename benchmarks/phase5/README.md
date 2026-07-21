# Phase 5 — benchmark du générateur local

## Objectif

Choisir un modèle local capable de produire rapidement une réponse RAG courte,
fidèle aux preuves et accompagnée de pages sources.

Le benchmark couvre cinq cas :

- chiffre financier ;
- nom extrait d'un organigramme ;
- total comptable ;
- certification ;
- réponse nécessitant deux pages.

Chaque cas est exécuté deux fois après une requête d'échauffement. Les contrôles
automatiques portent sur :

- la validité du JSON ;
- la présence de tous les faits attendus ;
- l'égalité exacte entre pages attendues et pages citées ;
- le délai avant le premier token ;
- la durée totale.

## Modèle retenu

`Qwen/Qwen3-1.7B-GGUF`, quantification `Q8_0`, exécuté avec l'image CPU
officielle `ghcr.io/ggml-org/llama.cpp:server`.

Le mode de réflexion est désactivé. La sortie est limitée à 64 tokens et ne
contient que :

```json
{
  "answer": "Réponse factuelle courte.",
  "citation_pages": [54]
}
```

Les sections ne sont pas générées par le modèle. Elles doivent être réinjectées
depuis les métadonnées des preuves, ce qui réduit la latence et évite les
citations inventées.

## Résultats

| Mesure | Résultat |
|---|---:|
| Requêtes | 10 |
| Premier token médian | 1,52 s |
| Premier token p95 | 2,19 s |
| Durée totale médiane | 8,07 s |
| Durée totale p95 | 11,48 s |
| JSON valide | 100 % |
| Faits attendus présents | 100 % |
| Pages citées exactes | 100 % |

Le résultat concerne cinq cas ciblés sur une seule machine. Il valide le choix
pour le prototype, pas une qualité générale de production.

## Intégrité

```text
fichier : Qwen3-1.7B-Q8_0.gguf
taille  : 1 834 426 016 octets
sha256  : 061b54daade076b5d3362dac252678d17da8c68f07560be70818cace6590cb1a
source  : https://huggingface.co/Qwen/Qwen3-1.7B-GGUF
```

Un téléchargement corrompu a été détecté et rejeté avant le benchmark final
grâce à la comparaison de la taille et du SHA-256 officiels.
