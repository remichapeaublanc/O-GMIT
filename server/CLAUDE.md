# O-GMIT - Guide Claude Code (Global)

**Version globale:** v13.0.0
**Date de mise à jour:** 2026-01-07
**Serveur:** Unraid Orico CF56 Pro (migration depuis Synology DS920+)

---

## VISION O-GMIT

### Mission

O-GMIT (Outil de Gestion Média IT) est une solution intégrée pour les professionnels de la production audiovisuelle. Le système permet de **sécuriser, organiser et préparer les rushes** depuis le terrain jusqu'au montage.

### Les 5 Briques

| Brique | Nom | Statut | Port API | Fonction |
|--------|-----|--------|----------|----------|
| **B0** | Hub | Prototype | 8090 | Control Center - Vue unifiée |
| **B1** | Backup | **Production** | 9001 | Ingest sécurisé des cartes mémoire |
| **B2** | Prep | Développement | 9002 | Génération de proxies et organisation |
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
│  SERVEUR UNRAID (/Volumes/appdata/o-gmit/)                              │
│  ═════════════════════════════════════════                              │
│  → ÉDITER ICI : backup/, prep/, notes/, edit/, hub/, shared/            │
│  → Les fichiers sont EN PRODUCTION sur Unraid                           │
│  → Chaque brique a son propre CLAUDE.md dans son dossier                │
│  → Chemin Unraid: /mnt/system/appdata/o-gmit/                           │
│                                                                         │
│  MAC LOCAL (/Users/.../O-GMIT_Master/)                                  │
│  ════════════════════════════════════                                   │
│  → COPIE pour Git uniquement (sync Unraid → Mac avant push)             │
│  → EXCEPTION UNIQUE : agent/ est édité ICI                              │
│                                                                         │
│  FLUX DE SYNCHRONISATION :                                              │
│  • Code serveur : Unraid → Mac local → Git push                         │
│  • Agent macOS  : Mac local → Git push                                  │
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
- `/Volumes/appdata/o-gmit/backup/CLAUDE.md` → B1 Backup
- `/Volumes/appdata/o-gmit/prep/CLAUDE.md` → B2 Prep
- `/Volumes/appdata/o-gmit/notes/CLAUDE.md` → B3 Notes
- `/Volumes/appdata/o-gmit/edit/CLAUDE.md` → B4 Edit
- `/Volumes/appdata/o-gmit/hub/CLAUDE.md` → B0 Hub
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
# TOUJOURS vérifier les logs en premier (via Dockge ou SSH)
ssh unraid "docker logs ogmit-backup-api --tail 100"
# Ou via l'interface Dockge: http://10.10.1.1:5001
```

**Méthodologie obligatoire :**
1. Lire les logs pour **comprendre** le problème
2. Identifier la cause racine
3. Proposer une correction qui ne casse pas le code existant
4. Si risque d'impact sur autre brique → **demander avis**

### RÈGLE #6 : Rebuild Docker automatique AUTORISÉ

**Permission accordée** : Claude peut rebuilder les containers Docker automatiquement après modification du code frontend (dashboards React).

**Contexte** : Les dashboards React nécessitent un rebuild Docker après chaque modification pour que les changements soient visibles dans le navigateur.

**Méthode 1 - Via Dockge (recommandé)** :
```
http://192.168.0.1:5001 (WiFi) ou http://10.10.1.1:5001 (Thunderbolt)
→ Sélectionner le stack → Cliquer "Update" ou "Restart"
```

**Méthode 2 - Via SSH avec docker compose** :
```bash
# IMPORTANT: Toujours utiliser docker compose pour rester compatible avec Dockge
# Ne JAMAIS utiliser "docker run" directement (crée des containers orphelins)

# Rebuild un service spécifique d'un stack
ssh unraid "cd /mnt/user/appdata/dockge/stacks/ogmit-<stack> && docker compose up -d --build <service>"

# Exemples concrets :
ssh unraid "cd /mnt/user/appdata/dockge/stacks/ogmit-backup && docker compose up -d --build backup-dash"
ssh unraid "cd /mnt/user/appdata/dockge/stacks/ogmit-prep && docker compose up -d --build prep-dash"
ssh unraid "cd /mnt/user/appdata/dockge/stacks/ogmit-notes && docker compose up -d --build notes-dash"
ssh unraid "cd /mnt/user/appdata/dockge/stacks/ogmit-edit && docker compose up -d --build edit-dash"
```

**Containers concernés** :
| Stack | Service | Container | Port |
|-------|---------|-----------|------|
| ogmit-backup | backup-dash | ogmit-backup-dash | 8501 |
| ogmit-prep | prep-dash | ogmit-prep-dash | 8502 |
| ogmit-notes | notes-dash | ogmit-notes-dash | 8503 |
| ogmit-edit | edit-dash | ogmit-edit-dash | 8504 |

---

## ARCHITECTURE GLOBALE

### Vue d'ensemble

```
                    ┌─────────────────────────────────────┐
                    │           O-GMIT HUB (B0)           │
                    │         Control Center :8090        │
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
| Hub | 8090 | Control Center unique |
| API | 900X | 9001, 9002, 9003, 9004 |
| Dashboard | 850X | 8501, 8502, 8503, 8504 |
| PWA | 80X0 | 8010, 8030 |
| Dockge | 5001 | Interface gestion stacks |

### Containers Docker (Dockge Stacks)

| Stack | Container | Ports | Statut |
|-------|-----------|-------|--------|
| b0-hub | `b0-hub-api` | 8090 | Prototype |
| b1-backup | `ogmit-backup-api` | 9001 | Production |
| b1-backup | `ogmit-backup-dash` | 8501 | Production |
| b1-backup | `b1-backup-pwa` | 8010 | Production |
| b2-prep | `ogmit-prep-api` | 9002 | Dev |
| b2-prep | `ogmit-prep-dash` | 8502 | Dev |
| b2-prep | `b2-prep-worker-*` | - | Dev |
| b3-notes | `b3-notes-api` | 9003 | Production |
| b3-notes | `b3-notes-pwa` | 8030 | Production |
| b3-notes | `b3-notes-dash` | 8503 | Production |
| b4-edit | `b4-edit-api` | 9004 | Prototype |
| b4-edit | `b4-edit-dash` | 8504 | Prototype |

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
/Volumes/appdata/o-gmit/shared/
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
VERSION GLOBALE : v13.0.0 (tag release GitHub)
  │
  ├── B0 Hub    : v0.3.0 (prototype)
  ├── B1 Backup : v1.9.2 (production)
  ├── B2 Prep   : v3.3.0 (production)
  ├── B3 Notes  : v1.0.0 (production)
  ├── B4 Edit   : v0.4.0 (prototype)
  └── Agent     : v1.3.0 (production)
```

La version globale s'incrémente lors de :
- Changements d'architecture (MAJOR) - ex: migration Unraid
- Nouvelles fonctionnalités cross-briques (MINOR)
- Corrections globales (PATCH)

---

## MÉTHODOLOGIE DE DEBUGGING

### Règle : DATA-FIRST, jamais UI-FIRST

```bash
# ÉTAPE 1 : Logs Docker (via interface réseau locale)
ssh unraid "docker logs ogmit-backup-api --tail 100"
# Ou via Dockge: http://10.10.1.1:5001 (Thunderbolt) / http://192.168.0.1:5001 (WiFi)

# ÉTAPE 2 : Vérifier les données backend
cat /Volumes/appdata/o-gmit/shared/data/tasks.json | python3 -m json.tool | head -50

# ÉTAPE 3 : Vérifier ce que l'API renvoie (via interface disponible)
curl -s -H "X-API-Token: demo_admin_xxx" http://10.10.1.1:9001/api/jobs | python3 -m json.tool
# Alternative WiFi: http://192.168.0.1:9001
# Alternative Ethernet: http://192.168.1.100:9001
```

**Si les données sont NULL → Le problème est BACKEND, pas UI !**

---

## COMMANDES UTILES

### Interfaces réseau Unraid (choisir selon connexion)

| Interface | IP | Usage |
|-----------|-----|-------|
| Thunderbolt | `10.10.1.1` | Mac direct (~200 Mo/s) |
| Thunderbolt 2 | `10.10.2.1` | Mac secondaire |
| WiFi plateau | `192.168.0.1` | iPads, clients terrain |
| Ethernet | `192.168.1.100` | Internet, accès externe |

### Connexion et vérification

```bash
# Vérifier montages SMB
ls /Volumes/appdata/o-gmit/    # Code serveur
ls /Volumes/DATA/               # Données (rushes)

# SSH vers Unraid (2 alias disponibles)
ssh unraid      # Via Ethernet (192.168.1.100)
ssh unraidwifi  # Via WiFi plateau (192.168.0.1) - recommandé
ssh unraid

ssh unraid "docker ps"
# Interface Dockge: http://10.10.1.1:5001
```

### Gestion des services

```bash
# Logs d'une brique
ssh unraid "docker logs ogmit-backup-api --tail 100"
ssh unraid "docker logs ogmit-prep-api --tail 100"

# Redémarrer une brique (via Dockge recommandé)
ssh unraid "docker restart ogmit-backup-api"

# Rebuild via Dockge:
# 1. Aller sur http://10.10.1.1:5001
# 2. Sélectionner le stack (ex: b1-backup)
# 3. Cliquer "Update" ou "Restart"
```

### Synchronisation Git

```bash
# Sync Unraid → Mac (pour push)
rsync -av --exclude 'node_modules' --exclude '__pycache__' --exclude 'venv' \
  /Volumes/appdata/o-gmit/ /Users/example/Documents/O-GMIT_Master/server/

# L'agent est directement sur Mac (pas de sync nécessaire)
```

---

## STRUCTURE DES FICHIERS

### Unraid - Code Serveur (Source de vérité)

```
/Volumes/appdata/o-gmit/        # Mount SMB: smb://10.10.1.1/appdata/o-gmit
├── backup/                     # B1 - PRODUCTION
│   ├── api/src/                # FastAPI backend
│   ├── dash/src/               # React dashboard
│   ├── pwa/js/                 # PWA vanilla JS
│   └── CLAUDE.md               # Contexte B1
├── prep/                       # B2 - Production
│   ├── api/src/                # FastAPI + pipeline
│   ├── dash/                   # React dashboard
│   ├── worker/                 # Worker FFmpeg
│   └── CLAUDE.md               # Contexte B2
├── notes/                      # B3 - Production
│   ├── api/src/                # FastAPI backend
│   ├── pwa/                    # PWA offline-first
│   ├── dash/                   # Dashboard React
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
└── docs/                       # Documentation
```

### Unraid - Données (Rushes)

```
/Volumes/DATA/                  # Mount SMB: smb://10.10.1.1/DATA
├── PROJET/                     # Dossier projet
│   └── RUSHES/                 # Rushes transférés par B1
│       └── 2026-01-07/
│           └── CADREUR/
│               └── CARTE/
└── PROXIES/                    # Proxies générés par B2
```

### Mac Local

```
/Users/.../O-GMIT_Master/
├── agent/                      # ÉDITER ICI (exception unique)
│   ├── src/                    # Code Python agent
│   └── CLAUDE.md               # Contexte Agent
├── server/                     # COPIE pour Git (sync depuis Unraid)
├── docs/                       # Documentation
├── .git/                       # Repository Git
├── CLAUDE.md                   # CE FICHIER (copie locale)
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
| 2026-01-07 | **v13.0.0** | **Migration Unraid** - Orico CF56 Pro, multi-interface réseau, Dockge |
| 2025-12-09 | v12.5.0 | Architecture multi-CLAUDE.md, isolation briques, versioning dual |
| 2025-12-08 | v12.2.0 | Nomenclature complète, convention ports |
| 2025-12-06 | v12.0.0 | Architecture unifiée |
| 2025-12-03 | v11.0.0 | Dashboard React remplace Streamlit |

---

## CONTACTS

- **Développeur:** Rémi Chapeaublanc
- **Repository:** https://github.com/remichapeaublanc/O-GMIT
