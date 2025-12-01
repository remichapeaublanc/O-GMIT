# Architecture des Fichiers O-GMIT v10.17.12

**Date de mise à jour:** 1 décembre 2025

Ce document décrit l'organisation des fichiers de configuration et de données du système O-GMIT.

---

## Vue d'ensemble

```
/Volumes/O-GMIT_Server/          # Racine du serveur (NAS Synology)
├── config/                       # 📁 CONFIGURATION (éditable par admin)
│   ├── settings.yaml            # Config projet et validation dates
│   ├── constants.yaml           # Constantes centralisées (v10.17.12)
│   ├── operators.json           # Liste officielle des cadreurs
│   ├── cameras.json             # Liste officielle des caméras
│   ├── custom_entries.json      # Entrées ajoutées par utilisateurs
│   └── client_config.json       # Config PWA/Dashboard
│
├── data/                         # 📁 DONNÉES (généré automatiquement)
│   ├── tasks.json               # État des jobs (historique complet)
│   ├── tasks_wal.log            # Write-Ahead Log (récupération crash)
│   ├── files_index.db           # Index SQLite des fichiers (v10.15+)
│   ├── blocked_devices.json     # Devices bloqués + historique
│   ├── card_hashes.json         # Signatures cartes (anti-doublon)
│   ├── activity_log.json        # Log d'activité centralisé (v10.17+)
│   └── backups/                 # Sauvegardes automatiques
│       └── tasks.boot_last.json # Dernier état avant redémarrage
│
├── api/                          # 📁 CODE API
│   ├── tokens.yaml              # ⚠️ SENSIBLE: Tokens d'authentification
│   ├── src/                     # Code source Python
│   │   ├── main.py              # Point d'entrée FastAPI
│   │   ├── state.py             # Gestion état global
│   │   ├── auth.py              # Authentification
│   │   ├── upload.py            # Gestion uploads PWA
│   │   ├── card_identity.py     # Identification cartes (v10.15+)
│   │   ├── files_index.py       # Index SQLite (v10.15+)
│   │   ├── constants.py         # Chargement constantes
│   │   ├── models/              # Modèles Pydantic
│   │   │   └── requests.py
│   │   └── routes/              # Endpoints API (v10.17+)
│   │       ├── jobs.py
│   │       ├── cards.py
│   │       ├── uploads.py
│   │       └── ...
│   └── Dockerfile
│
├── ui/                           # 📁 INTERFACES
│   ├── src/main.py              # Dashboard Streamlit
│   ├── pwa/                     # Agent Web (PWA)
│   │   ├── index.html           # Page principale PWA
│   │   ├── js/app.js            # Logique JavaScript séparée (v10.17+)
│   │   ├── css/main.css         # Styles séparés (v10.17+)
│   │   ├── manifest.json
│   │   └── nginx.conf
│   └── Dockerfile
│
└── docker-compose.yml            # Orchestration des services
```

---

## 📁 Dossier `/config/` - Configuration

### `settings.yaml`
**Rôle**: Configuration métier du projet
**Édité par**: Admin uniquement
**Rechargé**: Au redémarrage ou via API `/api/admin/reload-tokens`

```yaml
project:
  name: "DEMO-PROJECT"    # Nom du projet affiché partout
  location: "Maroc"                 # Lieu (informatif)

date_validation:
  max_shoot_date_days_past: 20      # Jours max dans le passé pour date tournage
```

---

### `operators.json`
**Rôle**: Liste officielle des cadreurs/opérateurs
**Édité par**: Admin manuellement
**Utilisé par**: PWA (dropdown), Dashboard (filtres)

```json
{
  "_comment": "Liste officielle des cadreurs - Editable manuellement",
  "operators": ["REMI", "SANDRO", "JULES", "ETIENNE", ...]
}
```

---

### `cameras.json`
**Rôle**: Liste officielle des caméras
**Édité par**: Admin manuellement
**Utilisé par**: PWA (dropdown), Dashboard (filtres)

```json
{
  "_comment": "Liste officielle des cameras - Editable manuellement",
  "cameras": ["FX3", "FX6", "A7S3", "Ronin4D", "OsmoAction3", ...]
}
```

---

### `custom_entries.json`
**Rôle**: Entrées ajoutées à la volée par les utilisateurs
**Édité par**: Système (via API quand utilisateur ajoute une entrée custom)
**Comportement**: Les entrées custom sont séparées des officielles

```json
{
  "custom_operators": ["HERVÉ", "Elwood"],
  "custom_cameras": ["IPHONE17", "GoPro_pourrie"]
}
```

**Note**: Si un admin veut "officialiser" une entrée custom, il doit:
1. L'ajouter manuellement dans `operators.json` ou `cameras.json`
2. Elle sera automatiquement retirée de `custom_entries.json`

---

### `client_config.json`
**Rôle**: Configuration des clients (PWA, Dashboard)
**Édité par**: Admin uniquement
**Utilisé par**: PWA au démarrage

```json
{
  "project_name": "DEMO-PROJECT",
  "server_urls": [
    "http://192.168.1.200:9000",       # IP locale NAS
    "http://nas-wwp:9000",              # Nom DNS local
    "https://api-ingest.example.com"    # URL publique (Tailscale)
  ],
  "pwa_settings": {
    "allow_project_edit": false,        # Verrouille le champ projet
    "allow_server_edit": false,         # Verrouille l'URL serveur
    "auto_detect_server": true          # Teste les URLs automatiquement
  }
}
```

---

## 📁 Dossier `/data/` - Données runtime

### `tasks.json`
**Rôle**: État complet de tous les jobs (en cours + historique)
**Généré par**: API (state.py)
**Taille typique**: ~15-50 KB (dépend du nombre de jobs)

```json
{
  "jobs": [
    {
      "id": "job_1764297348_5cfc7a6c",
      "upload_id": "upl_1764297348_2dbb636c",
      "project_name": "DEMO-PROJECT",
      "cadreur": "REMI",
      "camera": "OsmoAction3",
      "shoot_date": "2025-11-28",
      "status": "VERIFIED_OK",          # Statut final
      "progress": 100,
      "source": "Agent Web",
      "agent_id": "Beta Remi",           # Nom utilisateur
      "device_id": "fp_uin2t1",          # Fingerprint device
      "total_files": 14,
      "total_size": 72765661997,
      "final_path": "/nas/.../...",
      "created_at": 1764297348.749,
      "archived": false                  # Si true, masqué du dashboard
    }
  ],
  "drives": {                            # Disques détectés par agents macOS
    "MacBook-Pro-Demo": [...]
  },
  "heartbeats": {                        # Dernière activité des agents
    "MacBook-Pro-Demo": 1764299253.456
  }
}
```

**Statuts possibles**:
| Statut | Description |
|--------|-------------|
| `PENDING` | Job créé, en attente de traitement |
| `RUNNING` | Transfert en cours |
| `PAUSED` | Mis en pause par utilisateur/admin |
| `PAUSING` | Ordre de pause envoyé |
| `RESUMING` | Ordre de reprise envoyé |
| `TRANSFER_COMPLETE` | Copie terminée, vérification en cours |
| `VERIFYING_SERVER` | Vérification des hash côté serveur |
| `VERIFIED_OK` | ✅ Transfert validé |
| `CANCELLED` | Annulé par utilisateur ou admin |
| `CANCELLING` | Ordre d'annulation envoyé |
| `BLOCKED` | Device bloqué par admin |
| `DISCONNECTED` | Client déconnecté pendant transfert |
| `TRANSFER_ERROR` | Erreur pendant le transfert |
| `CORRUPTED` | Hash ne correspond pas |
| `FAILED` | Erreur générale |

---

### `tasks_wal.log`
**Rôle**: Write-Ahead Log pour récupération après crash
**Généré par**: progress_cache.py
**Comportement**:
- Écrit les opérations importantes avant `tasks.json`
- Permet de reconstruire l'état si crash pendant écriture
- Compacté périodiquement (toutes les 100 entrées)

---

### `blocked_devices.json`
**Rôle**: Liste des devices bloqués + historique des blocages/déblocages
**Généré par**: blocked_devices.py (via API admin)

```json
{
  "blocked": [
    {
      "device_id": "fp_abc123",
      "local_ip": null,
      "token_name": "Beta User",
      "blocked_at": 1764295620.079,
      "blocked_by": "admin Remi"
    }
  ],
  "history": [
    { "action": "BLOCK", ... },
    { "action": "UNBLOCK", "unblocked_at": ..., "unblocked_by": ... }
  ]
}
```

---

### `card_hashes.json`
**Rôle**: Signatures des cartes déjà uploadées (détection doublons)
**Généré par**: card_registry.py
**Nettoyé**: Automatiquement après 30 jours

```json
{
  "version": "1.0",
  "last_cleanup": "2025-11-28T02:58:36",
  "retention_days": 30,
  "cards": [
    {
      "signature": "8c4004196b0faf3a",
      "project_name": "DEMO-PROJECT",
      "cadreur": "REMI",
      "camera": "A7S3",
      "total_size": 72765661997,
      "files_count": 14,
      "files": [...]                     # Liste des fichiers avec hash
    }
  ]
}
```

---

### `backups/tasks.boot_last.json`
**Rôle**: Sauvegarde automatique de `tasks.json` au démarrage
**Généré par**: state.py au boot de l'API
**Utile pour**: Récupération manuelle si corruption

---

## 📁 Dossier `/api/` - Code et authentification

### `tokens.yaml`
**Rôle**: ⚠️ FICHIER SENSIBLE - Tokens d'authentification et permissions
**Édité par**: Admin uniquement
**Rechargé**: Via API `/api/admin/reload-tokens`

Structure:
```yaml
settings:
  guest_enabled: false              # Accès invité public
  log_user_actions: true            # Logger les noms utilisateurs
  dashboard_cookie_hours: 6         # Durée session dashboard

roles:
  guest:    { can_upload: true, can_access_dashboard: false, ... }
  team:     { can_upload: true, can_access_dashboard: true, ... }
  admin:    { can_upload: true, can_access_dashboard: true, can_block_devices: true, ... }

tokens:
  - token: "beta_admin_xxxxxxxx"
    name: "Admin Remi"
    role: "admin"
    active: true
```

**Sécurité**:
- Ce fichier ne doit JAMAIS être commité dans Git
- Les tokens sont en clair (pas de hash) pour simplicité
- Seul l'admin a accès au serveur

---

## Résumé: Où modifier quoi?

| Besoin | Fichier à modifier |
|--------|-------------------|
| Changer le nom du projet | `config/settings.yaml` |
| Ajouter un cadreur officiel | `config/operators.json` |
| Ajouter une caméra officielle | `config/cameras.json` |
| Changer les URLs serveur | `config/client_config.json` |
| Ajouter un utilisateur | `api/tokens.yaml` |
| Changer les permissions d'un rôle | `api/tokens.yaml` |
| Débloquer un device manuellement | `data/blocked_devices.json` (retirer de "blocked") |
| Voir l'historique des transferts | `data/tasks.json` |

---

## Bonnes pratiques

1. **Toujours sauvegarder** avant de modifier manuellement un fichier JSON/YAML
2. **Ne jamais modifier** `tasks.json` pendant que le serveur tourne (utiliser l'API)
3. **Redémarrer les containers** après modification de `tokens.yaml` ou `settings.yaml`
4. **Vérifier la syntaxe** JSON/YAML avant de sauvegarder (un outil comme jsonlint.com)

---

*Document mis à jour le 01/12/2025 - O-GMIT v10.17.12*
