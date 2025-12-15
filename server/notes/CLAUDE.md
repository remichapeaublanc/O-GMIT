# B3 NOTES - Contexte Claude Code

**Version brique:** v0.2.0
**Version globale:** v12.5.0
**Statut:** PROTOTYPE (fonctionnel)
**Date:** 2025-12-15

---

## IDENTITÉ

**Brique 3 - Notes** : PWA offline-first pour la prise de notes terrain par les cadreurs.

### Containers Docker

| Container | Image | Port | Description |
|-----------|-------|------|-------------|
| `ogmit-notes-api` | Python FastAPI | 9003 | Backend API + SQLite |
| `ogmit-notes-pwa` | nginx:alpine | 8030 | PWA Offline-First |

### Architecture

```
┌─────────────────┐     ┌─────────────────────┐
│   notes-api     │     │     notes-pwa       │
│   (FastAPI)     │     │   (nginx:alpine)    │
│   Port 9003     │     │   Port 8030         │
├─────────────────┤     ├─────────────────────┤
│ - REST API      │     │ - HTML/CSS/JS       │
│ - SQLite DB     │     │ - Service Worker    │
│ - Sync conflicts│     │ - IndexedDB/Dexie   │
│ - Auth tokens   │     │ - Offline-first     │
└─────────────────┘     └─────────────────────┘
        │                        │
        └────────────────────────┘
              Sync bidirectionnel
```

---

## RÈGLE CRITIQUE : SOURCE DE VÉRITÉ

```
┌─────────────────────────────────────────────────────────────────────────┐
│                 B3 NOTES - OÙ ÉDITER LES FICHIERS                       │
├─────────────────────────────────────────────────────────────────────────┤
│                                                                         │
│  ✅ ÉDITER ICI : /Volumes/O-GMIT_Server/notes/                          │
│  ❌ NE JAMAIS ÉDITER : /Users/.../O-GMIT_Master/server/notes/           │
│                                                                         │
│  WORKFLOW :                                                             │
│  1. Éditer sur NAS : /Volumes/O-GMIT_Server/notes/                      │
│  2. Tester : docker restart ogmit-notes-api                             │
│  3. Sync vers Mac : rsync NAS → Mac local                               │
│  4. Git push depuis Mac local                                           │
│                                                                         │
└─────────────────────────────────────────────────────────────────────────┘
```

---

## PÉRIMÈTRE STRICT

### Ce que cette brique PEUT modifier

```
/Volumes/O-GMIT_Server/notes/
├── api/src/                    # ✅ Backend FastAPI
├── pwa/                        # ✅ PWA HTML/JS/CSS
├── docs/                       # ✅ Documentation B3
└── */Dockerfile                # ✅ Build containers
```

### Ce que cette brique NE PEUT PAS modifier

```
❌ /Volumes/O-GMIT_Server/backup/         # Brique 1
❌ /Volumes/O-GMIT_Server/prep/           # Brique 2
❌ /Volumes/O-GMIT_Server/edit/           # Brique 4
❌ /Volumes/O-GMIT_Server/hub/            # Brique 0
❌ /Volumes/O-GMIT_Server/shared/config/  # Config partagée (lecture seule)
```

---

## ARCHITECTURE INTERNE

### Structure API (`notes/api/src/`)

```
src/
├── main.py                     # Point d'entrée FastAPI (~550 lignes)
├── auth.py                     # Authentification par token (partagé B1)
└── data/                       # Données runtime (operators_notes.db)
```

### Structure PWA (`notes/pwa/`)

```
pwa/
├── index.html                  # Interface principale (~200 lignes)
├── manifest.json               # Manifest PWA
├── sw.js                       # Service Worker (offline)
├── nginx.conf                  # Config serveur
├── js/
│   ├── app.js                  # Logique principale
│   ├── db.js                   # IndexedDB via Dexie.js
│   └── sync.js                 # Synchronisation serveur
├── css/
│   └── main.css                # Styles
└── assets/
    └── icons/                  # Icônes PWA
```

### Base de données

```
/shared/data/operators_notes.db

Tables:
├── notes           # Notes terrain (id, content, operator, scene, shot, camera, day, tags)
├── images          # Images attachées (id, note_id, filename, mime_type)
└── devices         # Devices sync (device_id, last_seen)
```

---

## AUTHENTIFICATION

### Système de tokens (partagé avec B1/B2)

```yaml
# Le même fichier tokens.yaml est utilisé par B1, B2 et B3
# Monté en lecture seule depuis B1:
# ./backup/api/tokens.yaml:/app/tokens.yaml:ro
```

### Rôles et permissions B3

| Rôle | Lire notes | Créer notes | Supprimer | Sync |
|------|------------|-------------|-----------|------|
| admin | ✅ | ✅ | ✅ | ✅ |
| team | ✅ | ✅ | ❌ | ✅ |
| operator | ✅ | ✅ | ❌ | ✅ |
| guest | ❌ | ❌ | ❌ | ❌ |

### Routes protégées

| Type | Description | Exemple |
|------|-------------|---------|
| PUBLIC | Health check | `/health` |
| PROTÉGÉ | Opérations notes | `/api/notes/*` |
| ADMIN | Suppression | `DELETE /api/notes/*` |

---

## ENDPOINTS API

### Health & Info
| Endpoint | Méthode | Auth | Description |
|----------|---------|------|-------------|
| `/health` | GET | - | Health check |
| `/api/info` | GET | - | Infos service |

### Notes
| Endpoint | Méthode | Auth | Description |
|----------|---------|------|-------------|
| `/api/notes` | GET | Token | Liste toutes les notes |
| `/api/notes/{id}` | GET | Token | Détails d'une note |
| `/api/notes` | POST | Token | Créer une note |
| `/api/notes/{id}` | PUT | Token | Modifier une note |
| `/api/notes/{id}` | DELETE | **Admin** | Supprimer une note |
| `/api/notes/sync` | POST | Token | Sync bidirectionnelle |

### Images
| Endpoint | Méthode | Auth | Description |
|----------|---------|------|-------------|
| `/api/images/upload` | POST | Token | Upload image |
| `/api/images/{id}` | GET | Token | Télécharger image |

### Auth
| Endpoint | Méthode | Auth | Description |
|----------|---------|------|-------------|
| `/api/auth/validate` | GET | Token | Valide token |

---

## FONCTIONNALITÉS

### 1. Offline-First

- **Service Worker** pour cache et fonctionnement hors-ligne
- **IndexedDB** (via Dexie.js) pour stockage local
- **Sync automatique** quand réseau disponible

### 2. Prise de notes terrain

Interface optimisée pour :
- Utilisation avec des gants
- Lecture en plein soleil
- Saisie rapide (grands boutons)

### 3. Gestion des conflits

Sync basée sur versions :
- Version serveur > client → conflit signalé
- Résolution manuelle possible

### 4. Matching note → fichier (futur)

Lier une note à un rush vidéo via :
- Timecode
- Numéro de clip
- Heure approximative

---

## CAS D'USAGE TYPE

> "J'ai filmé une moto qui doublait une autre moto, devant un magnifique coucher de soleil aujourd'hui vers 19h30 et il y avait aussi Sandro qui a filmé cette scène sous un autre angle"

La note doit :
1. S'enregistrer même sans réseau (IndexedDB)
2. Se synchroniser quand réseau disponible
3. Être liée aux fichiers vidéo correspondants (REMI + SANDRO)
4. Être accessible dans B4 Edit pour le monteur

---

## COMMUNICATION AVEC AUTRES BRIQUES

### Ce que B3 fournit

| Ressource | Consommateur | Description |
|-----------|--------------|-------------|
| `operators_notes.db` | B4 Edit | Notes pour le monteur |

### Ce que B3 consomme

| Ressource | Source | Description |
|-----------|--------|-------------|
| `tokens.yaml` | B1 Backup | Authentification partagée |
| `operators.json` | shared/config/ | Liste des opérateurs |
| `cameras.json` | shared/config/ | Liste des caméras |

---

## COMMANDES DE DEBUG

```bash
# Logs API Notes
ssh nas-ogmit "sudo /usr/local/bin/docker logs ogmit-notes-api --tail 100"

# Logs PWA (Nginx)
ssh nas-ogmit "sudo /usr/local/bin/docker logs ogmit-notes-pwa --tail 100"

# Redémarrer B3
ssh nas-ogmit "sudo /usr/local/bin/docker restart ogmit-notes-api ogmit-notes-pwa"

# Test API avec token
curl -s -H "X-API-Token: YOUR_TOKEN" http://192.168.1.200:9003/api/notes | python3 -m json.tool

# Health check (public)
curl -s http://192.168.1.200:9003/health | python3 -m json.tool

# Accès PWA
open http://192.168.1.200:8030
```

---

## HISTORIQUE BRIQUE

| Date | Version | Changements |
|------|---------|-------------|
| 2025-12-15 | **v0.2.0** | Ajout authentification token (identique B1/B2) |
| 2025-12-06 | v0.1.0 | Structure initiale, prototype API + PWA |

---

## DOCUMENTS DE RÉFÉRENCE

| Document | Description |
|----------|-------------|
| `docs/SPECS_PWA_OFFLINE_FIRST.md` | Spécifications PWA offline-first |
| `docs/ARCHITECTURE_BRIQUE_3_OPERATORS_NOTES.md` | Architecture complète |
| `docs/BRIQUE_3_QUESTIONS_ARCHITECTURE.md` | Questions d'architecture |

---

## TODO DÉVELOPPEMENT

### Implémenté
- [x] API sync avec gestion conflits
- [x] PWA avec Dexie.js (IndexedDB)
- [x] Service Worker basique
- [x] Authentification par token

### À faire
- [ ] Améliorer Service Worker (Workbox)
- [ ] Interface terrain optimisée (gros boutons, contraste)
- [ ] Matching note → fichier vidéo
- [ ] Support multi-cadreurs
- [ ] Export vers B4 Edit

---

## CONTACT

Pour les questions spécifiques à B3 Notes :
- Ce fichier pour le contexte
- `/Volumes/O-GMIT_Server/CLAUDE.md` pour les règles globales
