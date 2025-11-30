# O-GMIT PWA - Web Upload

## Description

Application web progressive (PWA) permettant l'upload de rushes vidéo vers O-GMIT **sans aucune installation** côté client.

## Caractéristiques

- **Zero Installation** : Fonctionne directement dans le navigateur
- **Multi-OS** : Compatible Windows, macOS, Linux, ChromeOS, Android, iOS
- **Upload Chunked** : Découpage en morceaux de 10MB pour fiabilité
- **Resume** : Reprise automatique en cas d'interruption
- **Vérification** : Hash xxhash64 pour garantir l'intégrité
- **Pause/Resume** : Contrôle manuel du transfert

## Navigateurs Supportés

| Navigateur | Version Min | Status |
|------------|-------------|--------|
| Chrome | 80+ | ✅ Complet |
| Firefox | 75+ | ✅ Complet |
| Safari | 14+ | ✅ Complet |
| Edge | 80+ | ✅ Complet |
| Opera | 67+ | ✅ Complet |
| iOS Safari | 14+ | 🟡 Fichiers uniquement (pas dossiers) |
| Android Chrome | 80+ | ✅ Complet |

## Accès

La PWA est accessible à l'adresse :
```
http://[VOTRE-NAS]:8080/
```

## Architecture

```
Navigateur (PWA)
    │
    ├── Sélection fichiers (File API / webkitdirectory)
    ├── Calcul hash (xxhash-wasm)
    ├── Découpage chunks (10MB)
    │
    └───► HTTP POST /api/uploads/...
              │
              ▼
         API FastAPI (Port 9000)
              │
              ├── /api/uploads/init
              ├── /api/uploads/{id}/chunk
              ├── /api/uploads/{id}/complete-file
              └── /api/uploads/{id}/complete
                    │
                    ▼
               NAS Storage
```

## Endpoints API

### POST /api/uploads/init
Initialise un nouvel upload.

### POST /api/uploads/{upload_id}/chunk
Reçoit un chunk de fichier (headers: X-File-Path, X-Chunk-Index, X-Total-Chunks).

### POST /api/uploads/{upload_id}/complete-file
Finalise un fichier (assemble chunks + vérifie hash).

### POST /api/uploads/{upload_id}/complete
Finalise l'upload complet et crée le job.

### GET /api/uploads/{upload_id}/status
Récupère le statut d'un upload en cours.

### POST /api/uploads/{upload_id}/missing-chunks
Liste les chunks manquants pour reprise.

## Coexistence avec l'Agent Python

Cette PWA fonctionne **en parallèle** de l'agent Python existant :

- Les beta testeurs macOS peuvent continuer à utiliser l'agent
- Les nouveaux utilisateurs (Windows, Linux, etc.) utilisent la PWA
- Les deux méthodes créent des jobs compatibles avec l'interface Streamlit
- Aucune modification nécessaire côté agent Python

## Limitations PWA vs Agent

| Fonctionnalité | Agent Python | PWA |
|----------------|--------------|-----|
| Détection auto carte SD | ✅ Automatique | 🟡 Sélection manuelle |
| Transfert rsync | ✅ Différentiel | 🟡 HTTP complet |
| Éjection auto | ✅ Automatique | ❌ Manuel |
| Arrière-plan | ✅ Daemon | 🟡 Tab ouverte |
| Multi-OS | ❌ macOS only | ✅ Tous |
| Installation | ❌ Requise | ✅ Aucune |
