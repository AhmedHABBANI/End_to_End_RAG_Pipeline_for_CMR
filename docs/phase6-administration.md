# Phase 6 — module administrateur léger

## Périmètre de la première tranche

Le module fournit une administration locale sur les artefacts déjà produits.
Il permet de :

- consulter les rapports normalisés disponibles ;
- visualiser les totaux de pages, chunks et routes ;
- suivre l'état synthétique du pipeline ;
- filtrer les pages par route ou contenu ;
- ouvrir l'image et le texte nettoyé d'une page ;
- consulter les raisons de classification.
- importer un nouveau PDF de 100 Mio au maximum ;
- détecter un PDF déjà présent par SHA-256 ;
- lancer la classification puis la normalisation en arrière-plan ;
- relancer un job ayant échoué ;
- reprendre directement à la normalisation lorsque la classification existe.

L'interface utilise uniquement HTML, CSS et JavaScript natifs. Le serveur HTTP
repose sur la bibliothèque standard Python : aucune dépendance web ou chaîne
Node.js n'est ajoutée.

## API disponible

```text
GET /api/admin/health
GET /api/admin/documents
GET /api/admin/documents/{document_id}
GET /api/admin/documents/{document_id}/pages?route=&q=&offset=&limit=
GET /api/admin/documents/{document_id}/pages/{page_number}
GET /api/admin/documents/{document_id}/pages/{page_number}/image
GET /api/admin/jobs
POST /api/admin/documents?title=&report_year=
POST /api/admin/documents/{document_id}/ingest?from_step=classification
POST /api/admin/jobs/{job_id}/retry
```

L'import utilise directement le corps HTTP `application/pdf`, ce qui évite une
dépendance multipart. Le nom original est encodé dans la query string afin de
supporter les accents, puis le serveur produit lui-même un nom sûr. La signature `%PDF-`, la taille, l'année
et l'empreinte SHA-256 sont contrôlées avant écriture.

Les données viennent de `manifest.json`, `pages.jsonl` et des PNG normalisés.
Les identifiants de documents sont contrôlés afin d'empêcher la traversée de
chemins.

## Exécution

```powershell
scripts\run_admin_windows.bat
```

Puis ouvrir :

```text
http://127.0.0.1:8090/admin
```

## Limites de cette tranche

- aucune authentification ; le serveur doit rester lié à `127.0.0.1` ;
- aucune correction manuelle de route page par page dans cette tranche ;
- les jobs actifs sont conservés en mémoire et les traitements terminés sont
  reconstruits depuis les manifestes au redémarrage ;
- un seul corpus est actuellement présent, mais l'API accepte plusieurs
  répertoires de documents normalisés.

La prochaine tranche peut maintenant se concentrer sur l'interface utilisateur
du chatbot. La correction manuelle des routes reste dans le backlog admin.
