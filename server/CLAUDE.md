# O-GMIT - Guide Claude Code (Global)

**Version globale:** v12.6.0
**Date de mise à jour:** 2025-12-28

---

## VISION O-GMIT

### Mission

O-GMIT (Outil de Gestion Média IT) est une solution intégrée pour les professionnels de la production audiovisuelle. Le système permet de **sécuriser, organiser et préparer les rushes** depuis le terrain jusqu'au montage.

### Les 5 Briques

| Brique | Nom | Statut | Port API | Fonction |
|--------|-----|--------|----------|----------|
| **B0** | Hub | Prototype | 8000 | Control Center - Vue unifiée |
| **B1** | Backup | **Production** | 9001 | Ingest sécurisé des cartes mémoire |
| **B2** | Prep | **Production** | 9002 | Génération de proxies et organisation |
| **B3** | Notes | **Production** | 9003 | PWA de prise de notes terrain |
| **B4** | Edit | Prototype | 9004 | Assistant monteur (XML FCP7/Premiere) |

### Public cible

- **DIT** : Sécurisation des rushes sur le terrain
- **Data Manager** : Organisation et archivage
- **Monteur** : Préparation des médias pour DaVinci/Premiere
- **Réalisateur/Producteur** : Suivi de la production

---

## RÈGLES OBLIGATOIRES

### RÈGLE #1 : SOURCE DE VÉRITÉ (CRITIQUE)

```
┌─────────────────────────────────────────────────────────────────────────┐
│                    SOURCE DE VÉRITÉ - OÙ ÉDITER                         │
├─────────────────────────────────────────────────────────────────────────┤
│                                                                         │
│  SERVEUR NAS (/Volumes/O-GMIT_Server/)                                  │
│  ═══════════════════════════════════                                    │
│  → ÉDITER ICI : backup/, prep/, notes/, edit/, hub/, shared/            │
│  → Les fichiers sont EN PRODUCTION sur le NAS                           │
│  → Chaque brique a son propre CLAUDE.md dans son dossier                │
│                                                                         │
│  MAC LOCAL (/Users/.../O-GMIT_Master/)                                  │
│  ════════════════════════════════════                                   │
│  → COPIE pour Git uniquement (sync NAS → Mac avant push)                │
│  → EXCEPTION UNIQUE : agent/ est édité ICI                              │
│                                                                         │
│  FLUX DE SYNCHRONISATION :                                              │
│  • Code serveur : NAS → Mac local → Git push                            │
│  • Agent macOS  : Mac local → NAS (copie) → Git push                    │
│                                                                         │
└─────────────────────────────────────────────────────────────────────────┘
```

### RÈGLE #2 : Ne jamais modifier sans permission

**JAMAIS de corrections automatiques.** Quand tu identifies un problème :

1. Signaler le problème avec le contexte
2. Proposer une solution
3. **Attendre ma validation explicite** ("oui", "vas-y", "ok")
4. Ne JAMAIS implémenter sans validation

**Exception** : Corrections demandées explicitement dans le message.

### RÈGLE #3 : Isolation stricte des briques

**Quand on travaille sur une brique, on NE TOUCHE PAS aux autres.**

Chaque brique a son propre fichier `CLAUDE.md` avec son contexte :
- `/Volumes/O-GMIT_Server/backup/CLAUDE.md` → B1 Backup
- `/Volumes/O-GMIT_Server/prep/CLAUDE.md` → B2 Prep
- `/Volumes/O-GMIT_Server/notes/CLAUDE.md` → B3 Notes
- `/Volumes/O-GMIT_Server/edit/CLAUDE.md` → B4 Edit
- `/Volumes/O-GMIT_Server/hub/CLAUDE.md` → B0 Hub
- `/Users/.../O-GMIT_Master/agent/CLAUDE.md` → Agent macOS (exception)

### RÈGLE #4 : Préfixe de contexte obligatoire

Pour clarifier sur quelle brique on travaille :
- `[B0 HUB]` : Control Center
- `[B1 BACKUP]` : Ingest cartes mémoire
- `[B2 PREP]` : Préparation rushes
- `[B3 NOTES]` : Notes terrain PWA
- `[B4 EDIT]` : Assistant monteur
- `[AGENT]` : Agent macOS

### RÈGLE #5 : Logs Docker AVANT toute correction

```bash
# TOUJOURS vérifier les logs en premier
ssh nas-ogmit "sudo /usr/local/bin/docker logs ogmit-backup-api --tail 100"
```

**Méthodologie obligatoire :**
1. Lire les logs pour **comprendre** le problème
2. Identifier la cause racine
3. Proposer une correction qui ne casse pas le code existant
4. Si risque d'impact sur autre brique → **demander avis**

---

## ARCHITECTURE GLOBALE

### Vue d'ensemble

```
                    ┌─────────────────────────────────────┐
                    │           O-GMIT HUB (B0)           │
                    │         Control Center :8000        │
                    └─────────────────────────────────────┘
                                     │
       ┌─────────────┬───────────────┼───────────────┬─────────────┐
       │             │               │               │             │
       ▼             ▼               ▼               ▼             ▼
┌─────────────┐ ┌─────────────┐ ┌─────────────┐ ┌─────────────┐
│   BACKUP    │ │    PREP     │ │    NOTES    │ │    EDIT     │
│    (B1)     │ │    (B2)     │ │    (B3)     │ │    (B4)     │
│   :9001     │ │   :9002     │ │   :9003     │ │   :9004     │
│   :8501     │ │   :8502     │ │   :8030     │ │   :8504     │
│   :8010     │ │             │ │             │ │             │
│  + Agent    │ │  + Worker   │ │             │ │             │
└─────────────┘ └─────────────┘ └─────────────┘ └─────────────┘
```

### Convention des ports

| Type | Pattern | Exemple |
|------|---------|---------|
| Hub | 8000 | Control Center unique |
| API | 900X | 9001, 9002, 9003, 9004 |
| Dashboard | 850X | 8501, 8502, 8504 |
| PWA | 80X0 | 8010, 8030 |

### URLs Publiques (Reverse Proxy Synology)

Toutes les briques sont accessibles en HTTPS via le reverse proxy Synology :

| Brique | Service | URL HTTPS | Port local |
|--------|---------|-----------|------------|
| **B0 Hub** | Dashboard | `dashboard.example.com` | 8000 |
| **B1 Backup** | PWA | `upload.example.com` | 8010 |
| | Dashboard | `dashboard-backup.example.com` | 8501 |
| | API | `api-backup.example.com` | 9001 |
| | API (alias) | `api-ingest.example.com` | 9001 |
| **B2 Prep** | Dashboard | `dashboard-prep.example.com` | 8502 |
| | API | `api-prep.example.com` | 9002 |
| **B3 Notes** | PWA | `notes.example.com` | 8030 |
| | Dashboard | `dashboard-notes.example.com` | 8503 |
| | API | `api-notes.example.com` | 9003 |
| **B4 Edit** | Dashboard | `dashboard-edit.example.com` | 8504 |
| | API | `api-edit.example.com` | 9004 |

> **Note PWA** : Les PWA (B1 et B3) nécessitent HTTPS pour être installables sur mobile.
> Utiliser les URLs publiques ci-dessus, pas les IPs locales.

### Containers Docker

| Container | Brique | Ports | Statut |
|-----------|--------|-------|--------|
| `ogmit-hub` | B0 | 8000 | Prototype |
| `ogmit-backup-api` | B1 | 9001 | Production |
| `ogmit-backup-dash` | B1 | 8501 | Production |
| `ogmit-backup-pwa` | B1 | 8010 | Production |
| `ogmit-prep-api` | B2 | 9002 | Dev |
| `ogmit-prep-dash` | B2 | 8502 | Dev |
| `ogmit-prep-worker` | B2 | - | Dev |
| `ogmit-notes-api` | B3 | 9003 | Prototype |
| `ogmit-notes-pwa` | B3 | 8030 | Prototype |
| `ogmit-edit-api` | B4 | 9004 | Prototype |
| `ogmit-edit-dash` | B4 | 8504 | Prototype |

---

## COMMUNICATION INTER-BRIQUES

### Dépendances autorisées

```
B0 Hub
  └─ Health checks → B1, B2, B3, B4 (monitoring)

B2 Prep
  └─ Appelle → B1 API (récupération état jobs, sync transferts)
     URL: http://ogmit-backup-api:9001

B4 Edit
  └─ Lit → shared/data/files_index.db (index fichiers B1)
```

### Ressources partagées (lecture/écriture)

```
/Volumes/O-GMIT_Server/shared/
├── config/                    # Configuration YAML (tous les containers)
│   ├── settings.yaml          # URLs, chemins, paramètres métier
│   ├── constants.yaml         # Timeouts, polling, limites
│   ├── network.yaml           # IPs, ports, hostnames
│   ├── cameras.json           # Liste caméras
│   └── operators.json         # Liste opérateurs
│
└── data/                      # Données runtime (tous les containers)
    ├── tasks.json             # État des jobs (B1 écrit, autres lisent)
    ├── files_index.db         # Index SQLite fichiers transférés
    ├── activity_log.json      # Journal d'activité
    └── blocked_devices.json   # Devices bloqués
```

### Contrat inter-briques

| Brique | Produit | Consomme |
|--------|---------|----------|
| B1 Backup | tasks.json, files_index.db | - |
| B2 Prep | proxies, structure rushes | files_index.db, chemins B1 |
| B3 Notes | notes.db | - |
| B4 Edit | XML FCP7/Premiere | files_index.db, notes.db |
| B0 Hub | - | État de toutes les briques |

---

## VERSIONING

### Version globale vs versions briques

```
VERSION GLOBALE : v12.6.0 (tag release GitHub)
  │
  ├── B0 Hub    : v0.3.0 (prototype)
  ├── B1 Backup : v1.9.2 (production)
  ├── B2 Prep   : v3.2.2 (production)
  ├── B3 Notes  : v0.4.1 (production)
  ├── B4 Edit   : v0.2.0 (prototype)
  └── Agent     : v1.2.0 (production)
```

La version globale s'incrémente lors de :
- Changements d'architecture (MAJOR)
- Nouvelles fonctionnalités cross-briques (MINOR)
- Corrections globales (PATCH)

---

## MÉTHODOLOGIE DE DEBUGGING

### Règle : DATA-FIRST, jamais UI-FIRST

```bash
# ÉTAPE 1 : Logs Docker (immédiatement)
ssh nas-ogmit "sudo /usr/local/bin/docker logs ogmit-backup-api --tail 100"

# ÉTAPE 2 : Vérifier les données backend
cat /Volumes/O-GMIT_Server/shared/data/tasks.json | python3 -m json.tool | head -50

# ÉTAPE 3 : Vérifier ce que l'API renvoie
curl -s -H "X-API-Token: demo_admin_xxxxxxxxxxxxxxxx" \
  http://192.168.1.200:9001/api/jobs | python3 -m json.tool
```

**Si les données sont NULL → Le problème est BACKEND, pas UI !**

---

## COMMANDES UTILES

### Connexion et vérification

```bash
# Vérifier NAS monté
ls /Volumes/O-GMIT_Server/

# SSH vers NAS
ssh nas-ogmit

# Containers Docker
ssh nas-ogmit "sudo /usr/local/bin/docker ps"
```

### Gestion des services

```bash
# Logs d'une brique
ssh nas-ogmit "sudo /usr/local/bin/docker logs ogmit-backup-api --tail 100"
ssh nas-ogmit "sudo /usr/local/bin/docker logs ogmit-prep-api --tail 100"

# Redémarrer une brique
ssh nas-ogmit "sudo /usr/local/bin/docker restart ogmit-backup-api"

# Rebuild complet B1
ssh nas-ogmit "cd /volume1/O-GMIT_Server && sudo /usr/local/bin/docker-compose build backup-api backup-dash backup-pwa"
ssh nas-ogmit "cd /volume1/O-GMIT_Server && sudo /usr/local/bin/docker-compose up -d backup-api backup-dash backup-pwa"
```

### Synchronisation Git

```bash
# Sync NAS → Mac (pour push)
rsync -av --exclude 'node_modules' --exclude '__pycache__' --exclude 'venv' \
  /Volumes/O-GMIT_Server/ /Users/example/Documents/O-GMIT_Master/server/

# Sync Agent Mac → NAS (copie de sauvegarde)
rsync -av /Users/example/Documents/O-GMIT_Master/agent/ \
  /Volumes/O-GMIT_Server/backup/agent/
```

---

## STRUCTURE DES FICHIERS

### NAS (Source de vérité)

```
/Volumes/O-GMIT_Server/
├── backup/                     # B1 - PRODUCTION
│   ├── api/src/                # FastAPI backend
│   ├── dash/src/               # React dashboard
│   ├── pwa/js/                 # PWA vanilla JS
│   ├── agent/                  # Copie agent (NE PAS ÉDITER)
│   └── CLAUDE.md               # Contexte B1
├── prep/                       # B2 - Développement
│   ├── api/src/                # FastAPI + pipeline
│   ├── dash/                   # Streamlit dashboard
│   ├── worker/                 # Worker FFmpeg
│   └── CLAUDE.md               # Contexte B2
├── notes/                      # B3 - Prototype
│   ├── api/src/                # FastAPI backend
│   ├── pwa/                    # PWA offline-first
│   └── CLAUDE.md               # Contexte B3
├── edit/                       # B4 - Prototype
│   ├── api/src/                # FastAPI + XML generator
│   ├── dash/                   # Dashboard
│   └── CLAUDE.md               # Contexte B4
├── hub/                        # B0 - Prototype
│   └── CLAUDE.md               # Contexte B0
├── shared/                     # Ressources partagées
│   ├── config/                 # YAML de configuration
│   └── data/                   # Données runtime
├── docs/                       # Documentation
├── docker-compose.yml          # Orchestration
├── .env                        # Variables d'environnement
└── CLAUDE.md                   # CE FICHIER (global)
```

### Mac Local

```
/Users/.../O-GMIT_Master/
├── agent/                      # ÉDITER ICI (exception)
│   ├── src/                    # Code Python agent
│   └── CLAUDE.md               # Contexte Agent
├── server/                     # COPIE (NE PAS ÉDITER)
├── docs/                       # Documentation
├── .git/                       # Repository Git
├── CLAUDE.md                   # Copie locale
└── README.md
```

---

## DOCUMENTS DE RÉFÉRENCE

| Document | Description |
|----------|-------------|
| `backup/CLAUDE.md` | Contexte complet Brique 1 |
| `prep/CLAUDE.md` | Contexte complet Brique 2 |
| `notes/CLAUDE.md` | Contexte complet Brique 3 |
| `edit/CLAUDE.md` | Contexte complet Brique 4 |
| `hub/CLAUDE.md` | Contexte complet Hub |
| `agent/CLAUDE.md` | Contexte Agent macOS |
| `docs/NOMENCLATURE.md` | Nomenclature v12 |
| `docs/architecture/` | Architecture technique |

---

## HISTORIQUE DES VERSIONS

| Date | Version | Changements |
|------|---------|-------------|
| 2025-12-28 | **v12.6.0** | **DEEP ANALYSIS** - Securite (CORS, path traversal), error handling, code legacy archive, memory leaks fixes sur toutes les briques |
| 2025-12-09 | v12.5.0 | Architecture multi-CLAUDE.md, isolation briques, versioning dual |
| 2025-12-08 | v12.2.0 | Nomenclature complète, convention ports |
| 2025-12-06 | v12.0.0 | Architecture unifiée |
| 2025-12-03 | v11.0.0 | Dashboard React remplace Streamlit |

---

## CONTACTS

- **Développeur:** Rémi Chapeaublanc
- **Repository:** https://github.com/remichapeaublanc/O-GMIT
