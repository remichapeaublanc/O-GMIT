# O-GMIT - Orchestrator Global Media Ingest Tool

**Version:** 12.0.0
**Date:** 6 décembre 2025

---

## Description

O-GMIT est une suite d'outils professionnels pour la gestion de médias en production vidéo/cinéma. Conçu pour le terrain, il assure la sécurité et la traçabilité des rushes depuis l'ingest jusqu'à l'export vers le montage.

## Les 5 Briques

O-GMIT est composé de **5 briques indépendantes**, chacune avec un rôle spécifique :

| Brique | Nom | Description | Statut |
|--------|-----|-------------|--------|
| **B0** | Hub | Control Center - Monitoring unifié | Prototype |
| **B1** | Backup | Ingest sécurisé des cartes mémoire | Production |
| **B2** | Preparation | Filtrage rushes, organisation, proxies | Prototype |
| **B3** | Notes | PWA Offline-First pour notes terrain | Prototype |
| **B4** | Edit | Assistant monteur - XML FCP7/Premiere | Prototype |

## Architecture

```
                    ┌─────────────────────────────────────┐
                    │           O-GMIT HUB (B0)           │
                    │         Control Center              │
                    │            :8000                    │
                    └─────────────────────────────────────┘
                                     │
       ┌─────────────┬───────────────┼───────────────┬─────────────┐
       │             │               │               │             │
       ▼             ▼               ▼               ▼             ▼
┌─────────────┐ ┌─────────────┐ ┌─────────────┐ ┌─────────────┐
│   BACKUP    │ │    PREP     │ │    NOTES    │ │    EDIT     │
│    (B1)     │ │    (B2)     │ │    (B3)     │ │    (B4)     │
├─────────────┤ ├─────────────┤ ├─────────────┤ ├─────────────┤
│ backup-api  │ │  prep-api   │ │  notes-api  │ │  edit-api   │
│   :9001     │ │   :9002     │ │   :9003     │ │   :9004     │
├─────────────┤ ├─────────────┤ ├─────────────┤ ├─────────────┤
│ backup-dash │ │  prep-dash  │ │             │ │  edit-dash  │
│   :8501     │ │   :8502     │ │             │ │   :8504     │
├─────────────┤ └─────────────┘ ├─────────────┤ └─────────────┘
│ backup-pwa  │                 │  notes-pwa  │
│   :8010     │                 │   :8030     │
├─────────────┤                 └─────────────┘
│backup-agent │
│  (macOS)    │
└─────────────┘
```

## Brique 1 - Backup (Production)

La brique Backup est actuellement en production et offre :

- **Transfert sécurisé** : Copie via rsync avec vérification xxHash64
- **Détection de doublons** : Évite les copies redondantes automatiquement
- **Mode Delta** : Copie uniquement les nouveaux fichiers
- **Reprise après erreur** : Continue un transfert interrompu
- **Multi-agents** : Agent macOS natif + PWA pour téléphone/tablette
- **Dashboard React** : Interface moderne et réactive
- **Traçabilité** : Logs complets de toutes les opérations

## Structure du Projet

O-GMIT utilise **deux emplacements** avec des rôles distincts pour le développement :

### Mac local - Repository Git

```
/Users/.../O-GMIT_Master/       # Repository Git → Push vers GitHub
│
├── agent/                      # Code agent macOS
│   └── src/                    # ✏️ ÉDITER ICI (développement agent)
│       ├── main.py
│       └── modules/
│
├── server/                     # ⛔ NE PAS ÉDITER (copie du NAS)
│   └── ...                     # Synchronisé via: rsync NAS → Local
│
├── docs/                       # Documentation
└── CLAUDE.md                   # Guide Claude Code
```

### NAS Synology - Production Docker

```
/Volumes/O-GMIT_Server/         # Accessible via SMB depuis le Mac
│
├── backup/                     # Brique 1 - Backup
│   ├── api/                    # ✏️ ÉDITER ICI (Backend FastAPI)
│   ├── dash/                   # ✏️ ÉDITER ICI (Dashboard React)
│   ├── pwa/                    # ✏️ ÉDITER ICI (PWA Agent Web)
│   └── agent/                  # ⛔ NE PAS ÉDITER (copie du Mac)
├── hub/                        # ✏️ Brique 0 - Control Center
├── prep/                       # ✏️ Brique 2 - Preparation
├── notes/                      # ✏️ Brique 3 - Notes
├── edit/                       # ✏️ Brique 4 - Edit
├── shared/                     # Config et données partagées
└── docker-compose.yml
```

### Règle de synchronisation

| Composant | Où éditer | Sens du sync | Commande |
|-----------|-----------|--------------|----------|
| Code serveur (API, Dash, PWA) | NAS | NAS → Mac | `rsync /Volumes/O-GMIT_Server/ server/` |
| Code agent macOS | Mac | Mac → NAS | `rsync agent/ /Volumes/O-GMIT_Server/backup/agent/` |

> **Note importante :** "Source de vérité" ici désigne uniquement **où éditer le code**.
> Pour la logique métier, voir [CLAUDE.md](CLAUDE.md) : le **Serveur décide**, l'**Agent obéit**.

## Installation

### Serveur (NAS Synology)

```bash
# Cloner le repo sur le NAS
git clone https://github.com/remichapeaublanc/O-GMIT.git /volume1/O-GMIT_Server

# Configurer les variables
cp .env.template .env
nano .env

# Démarrer les services
docker-compose up -d
```

### Agent macOS

```bash
# Depuis le repo cloné
cd agent
python3 -m venv venv
source venv/bin/activate
pip install -r requirements.txt

# Configurer
cp .env.template .env
nano .env  # Renseigner API_URL et API_TOKEN

# Lancer
python3 src/main.py
```

## Utilisation (Brique 1 - Backup)

1. **Insérer une carte** mémoire dans le Mac
2. **L'agent détecte** automatiquement la carte
3. **Ouvrir le Dashboard** (http://NAS_IP:8501)
4. **Saisir les métadonnées** (projet, cadreur, caméra, date)
5. **Lancer le transfert**
6. **Attendre la vérification** (status VERIFIED_OK)
7. **Éjecter la carte** en toute sécurité

## URLs et Ports

### Accès direct (réseau local)

| Service | Port | URL |
|---------|------|-----|
| Hub | 8000 | http://192.168.1.200:8000 |
| Backup API | 9001 | http://192.168.1.200:9001/api |
| Backup Dashboard | 8501 | http://192.168.1.200:8501 |
| Backup PWA | 8010 | http://192.168.1.200:8010 |
| Prep | 9002/8502 | http://192.168.1.200:8502 |
| Notes PWA | 8030 | http://192.168.1.200:8030 |
| Edit | 9004/8504 | http://192.168.1.200:8504 |

### Accès via domaines (reverse proxy)

| Service | URL |
|---------|-----|
| Backup Dashboard | https://dashboard.example.com |
| Backup PWA | https://ingest.example.com |
| Backup API | https://api-ingest.example.com |

## Containers Docker

| Container | Service | Description |
|-----------|---------|-------------|
| `ogmit-hub` | Hub | Control Center |
| `ogmit-backup-api` | Backup API | Backend FastAPI |
| `ogmit-backup-dash` | Backup Dashboard | React |
| `ogmit-backup-pwa` | Backup PWA | Agent web (Nginx) |
| `ogmit-prep` | Prep | API + Dashboard |
| `ogmit-notes` | Notes | API + PWA |
| `ogmit-edit` | Edit | API + Dashboard |

## Documentation

- [CLAUDE.md](CLAUDE.md) - Guide pour Claude Code
- [docs/NOMENCLATURE.md](server/docs/NOMENCLATURE.md) - Nomenclature v12.0.0
- [docs/WORKFLOW_DEVELOPPEMENT.md](docs/WORKFLOW_DEVELOPPEMENT.md) - Workflow Mac/NAS
- [docs/architecture/](docs/architecture/) - Documentation technique
- [docs/guides/](docs/guides/) - Guides utilisateur

## Changelog v12.0.0

- **Architecture unifiée** : 5 briques avec nomenclature claire
- **Nouvelle structure** : backup/, prep/, notes/, edit/, hub/, shared/
- **Ports standardisés** : API 900X, Dashboard 850X, PWA 80X0
- **Hub Control Center** : Prototype pour monitoring centralisé
- **Documentation** : NOMENCLATURE.md et WORKFLOW_DEVELOPPEMENT.md

## Contribution

Ce projet est développé par Rémi Chapeaublanc pour un usage en production vidéo.

## Licence

Propriétaire - Tous droits réservés
