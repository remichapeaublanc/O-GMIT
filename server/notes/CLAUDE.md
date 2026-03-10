# B3 NOTES - Contexte Claude Code

**Version brique:** v1.0.0
**Version globale:** v14.0.0
**Statut:** PRODUCTION
**Date:** 2026-01-14

---

## IDENTITÉ

**Brique 3 - Notes** : PWA offline-first pour la prise de notes terrain par les cadreurs.

### Containers Docker

| Container | Image | Port | Description |
|-----------|-------|------|-------------|
| `ogmit-notes-api` | Python FastAPI | 9003 | Backend API + SQLite |
| `ogmit-notes-pwa` | nginx:alpine | 8030 | PWA Offline-First (cadreurs) |
| `ogmit-notes-dash` | React + nginx | 8503 | Dashboard admin |

### Architecture

```
┌─────────────────┐     ┌─────────────────────┐     ┌─────────────────────┐
│   notes-api     │     │     notes-pwa       │     │     notes-app       │
│   (FastAPI)     │     │   (nginx:alpine)    │     │    (Capacitor)      │
│   Port 9003     │     │   Port 8030         │     │   iOS/Android       │
├─────────────────┤     ├─────────────────────┤     ├─────────────────────┤
│ - REST API      │     │ - HTML/CSS/JS       │     │ - SQLite natif      │
│ - SQLite DB     │     │ - Service Worker    │     │ - GPS plugin natif  │
│ - Sync conflicts│     │ - IndexedDB/Dexie   │     │ - Pas d'éviction 7j │
│ - Auth tokens   │     │ - Offline-first     │     │ - App Store / APK   │
└─────────────────┘     └─────────────────────┘     └─────────────────────┘
        │                        │                          │
        └────────────────────────┴──────────────────────────┘
                        Sync bidirectionnel
```

---

## RÈGLE CRITIQUE : SOURCE DE VÉRITÉ

```
┌─────────────────────────────────────────────────────────────────────────┐
│                 B3 NOTES - OÙ ÉDITER LES FICHIERS                       │
├─────────────────────────────────────────────────────────────────────────┤
│                                                                         │
│  ✅ ÉDITER ICI : /Volumes/appdata/o-gmit/notes/                          │
│  ❌ NE JAMAIS ÉDITER : /Users/.../O-GMIT_Master/server/notes/           │
│                                                                         │
│  WORKFLOW :                                                             │
│  1. Éditer sur NAS : /Volumes/appdata/o-gmit/notes/                      │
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
/Volumes/appdata/o-gmit/notes/
├── api/src/                    # ✅ Backend FastAPI
├── pwa/                        # ✅ PWA HTML/JS/CSS
├── app/                        # ✅ Application Capacitor (iOS/Android)
├── docs/                       # ✅ Documentation B3
└── */Dockerfile                # ✅ Build containers
```

### Ce que cette brique NE PEUT PAS modifier

```
❌ /Volumes/appdata/o-gmit/backup/         # Brique 1
❌ /Volumes/appdata/o-gmit/prep/           # Brique 2
❌ /Volumes/appdata/o-gmit/edit/           # Brique 4
❌ /Volumes/appdata/o-gmit/hub/            # Brique 0
❌ /Volumes/appdata/o-gmit/shared/config/  # Config partagée (lecture seule)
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

### Structure App Capacitor (`notes/app/`) - v0.4.0

```
app/
├── src/                        # Code source web
│   ├── index.html              # Interface adaptée Capacitor
│   ├── css/main.css            # Styles (identique PWA)
│   └── js/
│       ├── app.js              # Logique principale (adaptée)
│       ├── db-sqlite.js        # SQLite natif / localStorage fallback
│       └── sync.js             # Synchronisation (adaptée)
├── ios/                        # Projet Xcode (généré)
├── android/                    # Projet Android Studio (généré)
├── capacitor.config.ts         # Configuration Capacitor
├── package.json                # Dépendances npm
├── scripts/build.sh            # Script de build
└── README.md                   # Documentation Capacitor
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

### 5. Mitigations iOS (v0.3.0)

Suite à l'audit PWA externe, des mitigations ont été ajoutées :

- **Bannière avertissement iOS** : Alerte sur le risque d'éviction 7 jours (réapparaît tous les 7j)
- **Export JSON/CSV** : Backup local des notes vers Fichiers/iCloud
- **Guide installation amélioré** : Instructions claires "Sur l'écran d'accueil"
- **Retry automatique sync** : 3 tentatives avec exponential backoff

### 6. GPS optimisé (v0.3.0)

- GPS activé uniquement sur le formulaire de note
- Arrêt automatique en sortie de formulaire ou page cachée
- Cleanup proper pour éviter fuites de ressources

### 7. Application Capacitor (v0.4.0)

App native iOS/Android avec:
- **SQLite natif** : Stockage persistant sans risque d'éviction
- **GPS plugin Capacitor** : Geolocation native
- **Network plugin** : Détection état réseau
- **Modal configuration** : URL serveur + token API au 1er lancement
- **Export JSON/CSV** : Backup des notes

---

## RISQUES CONNUS (iOS)

> **PWA uniquement** : Sur iOS Safari, les données IndexedDB peuvent être supprimées après 7 jours d'inactivité (Storage Eviction Policy Apple).

### Mitigations PWA en place
- Avertissement visuel pour iOS non-installé
- Bouton export pour backup manuel
- Guide d'installation sur l'écran d'accueil

### Solution définitive : App Capacitor (v0.4.0)

L'application Capacitor (`notes/app/`) utilise **SQLite natif** et n'est **pas soumise** à la politique d'éviction iOS.

| Client | Risque iOS 7j | Recommandation |
|--------|---------------|----------------|
| PWA (navigateur) | ⚠️ OUI | Usage occasionnel |
| App Capacitor | ✅ NON | Usage quotidien recommandé |

Voir : `/docs/audits/2025-12-15_Synthese-Audit-B3-Notes.md`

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
ssh unraid "docker logs ogmit-notes-api --tail 100"

# Logs PWA (Nginx)
ssh unraid "docker logs ogmit-notes-pwa --tail 100"

# Redémarrer B3
ssh unraid "docker restart ogmit-notes-api ogmit-notes-pwa"

# ⚠️ IMPORTANT: Tous les endpoints /api/* nécessitent un token !
# Lire le token depuis: /Volumes/appdata/o-gmit/shared/config/tokens.yaml

# Health check (public, sans auth)
# Local: 192.168.1.100 | Terrain: 192.168.1.100
curl -s http://192.168.1.100:9003/health | python3 -m json.tool

# Test API avec token (OBLIGATOIRE pour /api/*)
curl -s -H "X-API-Token: demo_admin_xxx" http://192.168.1.100:9003/api/notes | python3 -m json.tool

# Accès PWA
open http://192.168.1.100:8030
```

---

## HISTORIQUE BRIQUE

| Date | Version | Changements |
|------|---------|-------------|
| 2025-12-28 | **v0.4.1** | **DEEP ANALYSIS** - NAS_IP externalisee (env var), sync.js error handling (try/catch init), interval externalise (SERVER_CONFIG) |
| 2025-12-15 | v0.4.0 | Application Capacitor (SQLite natif, GPS plugin, élimination risque iOS 7j) |
| 2025-12-15 | v0.3.0 | Mitigations iOS (warning, export), GPS cleanup, retry sync, dashboard React |
| 2025-12-15 | v0.2.0 | Ajout authentification token (identique B1/B2) |
| 2025-12-06 | v0.1.0 | Structure initiale, prototype API + PWA |

---

## DOCUMENTS DE RÉFÉRENCE

| Document | Description |
|----------|-------------|
| `docs/SPECS_PWA_OFFLINE_FIRST.md` | Spécifications PWA offline-first |
| `docs/ARCHITECTURE_BRIQUE_3_OPERATORS_NOTES.md` | Architecture complète |
| `docs/BRIQUE_3_QUESTIONS_ARCHITECTURE.md` | Questions d'architecture |
| `docs/audits/2025-12-15_Synthese-Audit-B3-Notes.md` | Synthèse audit iOS + recommandations |
| `docs/audits/2025-12-15_Audit-PWA-Offline-First-Externe.md` | Rapport audit externe complet |
| `app/README.md` | Documentation application Capacitor |

---

## TODO DÉVELOPPEMENT

### Implémenté
- [x] API sync avec gestion conflits
- [x] PWA avec Dexie.js (IndexedDB)
- [x] Service Worker basique
- [x] Authentification par token
- [x] Interface terrain optimisée (gros boutons, contraste, étoiles, tags)
- [x] GPS capture avec cleanup proper
- [x] Mitigations iOS PWA (warning, export, guide)
- [x] Retry automatique sync (3 tentatives, exponential backoff)
- [x] Dashboard admin React (8503)
- [x] **Application Capacitor** (v0.4.0)
- [x] **SQLite natif** pour stockage persistant
- [x] **GPS plugin Capacitor** natif

### À faire (Phase 3)
- [ ] Build App Store / Play Store - Capacitor setup OK, mais zéro signing/fastlane/release config
- [ ] Background Sync automatique - Service Worker basique, pas d'event 'sync'
- [ ] Notifications push natives - Aucune implémentation Push API, FCM, @capacitor/push-notifications

### Partiellement fait
- [~] Matching note → fichier vidéo (60%) - Backend: tables `notes_task_links`, `notes_file_links`, `auto_match_note()`. Frontend PWA: zéro UI
- [~] Export vers B4 Edit (40%) - API `/api/notes` accessible. Pas d'endpoint dédié, B4 doit lire via API

### Quick wins prioritaires
| Item | Effort | Fichier |
|------|--------|---------|
| UI matching notes | ~3h | pwa/js/app.js → afficher linked_tasks existants |
| Background Sync | ~6h | pwa/sw.js → ajouter event 'sync' + queue |
| Endpoint export B4 | ~2h | api/src/main.py → GET /api/export/notes |

---

## CONTACT

Pour les questions spécifiques à B3 Notes :
- Ce fichier pour le contexte
- `/Volumes/appdata/o-gmit/CLAUDE.md` pour les règles globales
