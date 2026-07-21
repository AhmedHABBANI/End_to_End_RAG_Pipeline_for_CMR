# Phase 7 — interface utilisateur du chatbot

## Architecture

Le chatbot conserve la même approche légère que l'administration :

- serveur HTTP Python standard sur `127.0.0.1:8091` ;
- interface HTML, CSS et JavaScript natifs ;
- aucun framework frontend ni chaîne Node.js ;
- pipeline RAG chargé une seule fois et réutilisé entre les questions ;
- Qdrant et Qwen exposés uniquement en local.

## Parcours d'une question

```text
Question → recherche hybride → porte de preuve → génération locale
         → validation des nombres → hydratation des citations → affichage
```

La connexion HTTP reste ouverte avec Server-Sent Events. L'interface reçoit les
étapes `initialization`, `retrieval` et `generation`, puis un résultat final.
Les tokens bruts ne sont pas exposés : la phrase apparaît après les contrôles
de fidélité, avec ses citations vérifiées.

## API

```text
GET  /api/chat/health
GET  /api/documents
GET  /api/documents/{document_id}/pages/{page}/image
POST /api/chat/query
```

Corps de la question :

```json
{
  "question": "Quelles sont les missions de la CMR ?",
  "document_id": "rapport_activite_2024"
}
```

## Fonctions de l'interface

- sélection du rapport ;
- suggestions de questions ;
- progression en streaming ;
- réponse ou abstention explicite ;
- temps total de traitement ;
- citations avec année, section et page ;
- ouverture de l'image de la page source ;
- mise en page responsive.

## Exécution

```powershell
scripts\run_chat_windows.bat
```

Puis ouvrir `http://127.0.0.1:8091/chat`.

Le script démarre Qdrant, lance temporairement Qwen3-1.7B Q8 dans Docker, puis
exécute l'API avec l'environnement des embeddings. Le conteneur Qwen est arrêté
à la fermeture du serveur.
