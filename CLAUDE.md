# O-GMIT - Guide Claude Code (Global)

**Version globale:** v14.1.0
**Date de mise à jour:** 2026-03-10
**Serveur:** Unraid Orico CF56 Pro (migration depuis Synology DS920+)
**Projet terminé:** DEMO PROJECT (jan-fév 2026)

---

## VISION O-GMIT

### Mission

O-GMIT (Outil de Gestion Média IT) est une solution intégrée pour les professionnels de la production audiovisuelle. Le système permet de **sécuriser, organiser et préparer les rushes** depuis le terrain jusqu'au montage.

### Les 5 Briques

| Brique | Nom | Statut | Port API | Fonction |
|--------|-----|--------|----------|----------|
| **B0** | Hub | **Production** | 8090 | Control Center - Vue unifiée |
| **B1** | Backup | **Production** | 9001 | Ingest sécurisé des cartes mémoire |
| **B2** | Prep | **Production** | 9002 | Génération de proxies et organisation |
| **B3** | Notes | **Production** | 9003 | PWA de prise de notes terrain |
| **B4** | Edit | **Production** | 9004 | Assistant monteur (XML FCP7/Premiere) |

### Public cible

- **DIT** : Sécurisation des rushes sur le terrain
- **Data Manager** : Organisation et archivage
- **Monteur** : Préparation des médias pour DaVinci/Premiere
- **Réalisateur/Producteur** : Suivi de la production

### Statistiques du projet (janvier 2026)

| Métrique | Valeur |
|----------|--------|
| **Fichiers de code** | 255 |
| **Lignes de code** | ~90 000 |
| **Fichiers config/docs** | 139 |
| **Total** | ~394 fichiers / ~170 000 lignes |

**Répartition par brique :**

| Brique | Fichiers | Lignes | % |
|--------|----------|--------|---|
| B1 Backup | 100 | 35 292 | 39% |
| B2 Prep | 58 | 24 845 | 28% |
| B3 Notes | 51 | 13 918 | 15% |
| B4 Edit | 33 | 12 131 | 13% |
| B0 Hub | 3 | 2 088 | 2% |
| Shared | 10 | 2 014 | 2% |

**Stack technique :** Python/FastAPI (60%), React/TypeScript (23%), Vanilla JS PWA (13%)

---

## ENVIRONNEMENTS DE DÉVELOPPEMENT

```
┌─────────────────────────────────────────────────────────────────────────┐
│              DEUX ENVIRONNEMENTS CLAUDE - MÊME FICHIERS                 │
├─────────────────────────────────────────────────────────────────────────┤
│                                                                         │
│  Les fichiers O-GMIT sont accessibles depuis deux environnements :      │
│                                                                         │
│  ┌─────────────────────────┐      ┌─────────────────────────┐          │
│  │   MAC (VS Code)         │      │   UNRAID (Container)    │          │
│  │   Claude Code extension │      │   Claude CLI terminal   │          │
│  │   /Volumes/appdata/...  │      │   /workspace/o-gmit/    │          │
│  │   + Accès Git           │      │   + Accès direct rapide │          │
│  └─────────────────────────┘      └─────────────────────────┘          │
│              │                              │                           │
│              └──────────────────────────────┘                           │
│                    MÊMES FICHIERS (Unraid)                              │
│                                                                         │
└─────────────────────────────────────────────────────────────────────────┘
```

### Détection de l'environnement

Pour savoir dans quel environnement tu es, vérifie :
- **Mac** : Le chemin commence par `/Volumes/appdata/` ou `/Users/`
- **Unraid** : Le chemin commence par `/workspace/`

### Règles selon l'environnement

| Action | Mac (VS Code) | Unraid (CLI) |
|--------|---------------|--------------|
| Éditer fichiers | ✅ Via SMB | ✅ Direct |
| Git commit/push | ✅ Direct | ❌ Demander à l'utilisateur de revenir sur Mac |
| SSH vers Unraid | ✅ `ssh unraid "..."` | ❌ Inutile (déjà sur le serveur) |
| Docker commands | Via SSH | Direct: `docker ...` |
| Rebuild containers | Via SSH | Direct dans terminal |

### Workflow Git (pour les deux environnements)

1. **Édition** : Sur Mac OU Unraid (mêmes fichiers)
2. **Commit** : UNIQUEMENT depuis Mac
   - Si sur Unraid : informer l'utilisateur de revenir sur Mac pour `/commit`
   - Si sur Mac : utiliser `/commit` ou `git` directement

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
# Ou via l'interface Dockge: http://192.168.1.100:5001
```

**Méthodologie obligatoire :**
1. Lire les logs pour **comprendre** le problème
2. Identifier la cause racine
3. Proposer une correction qui ne casse pas le code existant
4. Si risque d'impact sur autre brique → **demander avis**

### RÈGLE #6 : SSH ROOT - ATTENTION EXTRÊME (CRITIQUE)

```
┌─────────────────────────────────────────────────────────────────────────┐
│                    ⚠️  DANGER - ACCÈS ROOT  ⚠️                           │
├─────────────────────────────────────────────────────────────────────────┤
│                                                                         │
│  L'accès SSH au serveur Unraid utilise l'utilisateur ROOT.              │
│  Toute commande exécutée a des privilèges administrateur complets.      │
│                                                                         │
│  RÈGLES ABSOLUES :                                                      │
│  • JAMAIS de rm -rf sans vérification triple du chemin                  │
│  • JAMAIS de commandes destructives sans validation utilisateur         │
│  • TOUJOURS vérifier le chemin courant avant toute opération            │
│  • PRIVILÉGIER les commandes en lecture seule (ls, cat, docker logs)    │
│  • En cas de doute → NE PAS EXÉCUTER, demander confirmation             │
│                                                                         │
│  SERVEURS :                                                             │
│  • ssh unraid     → Nouveau serveur Unraid (ROOT - DANGER)              │
│  • ssh nas-ogmit  → Ancien serveur Synology (référence uniquement)      │
│                                                                         │
└─────────────────────────────────────────────────────────────────────────┘
```

### RÈGLE #7 : Rebuild Docker OBLIGATOIRE après modification de code

```
┌─────────────────────────────────────────────────────────────────────────┐
│            ⚠️  REBUILD OBLIGATOIRE - CODE NON MONTÉ EN VOLUME  ⚠️        │
├─────────────────────────────────────────────────────────────────────────┤
│                                                                         │
│  Les containers suivants utilisent COPY (pas de volume) :               │
│  ═══════════════════════════════════════════════════════                │
│  • ogmit-prep-worker-meta-1/2  → Code Python copié à /app/              │
│  • ogmit-prep-worker-1/2       → Code Python copié à /app/              │
│  • ogmit-*-dash                → Build React copié                      │
│                                                                         │
│  ⇒ Un simple restart NE SUFFIT PAS après modification du code !         │
│  ⇒ Il faut REBUILDER l'image Docker puis recréer le container.          │
│                                                                         │
│  Les containers avec volumes (restart suffit) :                         │
│  ══════════════════════════════════════════════                         │
│  • ogmit-*-api                 → Code monté via volume                  │
│                                                                         │
└─────────────────────────────────────────────────────────────────────────┘
```

**Commandes de rebuild (Unraid sans docker-compose) :**

```bash
# 1. Rebuilder l'image
ssh unraid "docker build -t ogmit-prep-worker-meta:latest /mnt/user/appdata/o-gmit/prep/worker-meta"

# 2. Arrêter et supprimer l'ancien container
ssh unraid "docker stop ogmit-prep-worker-meta-1 && docker rm ogmit-prep-worker-meta-1"

# 3. Relancer avec la nouvelle image (copier la commande depuis Dockge)
ssh unraid "docker run -d --name ogmit-prep-worker-meta-1 --restart unless-stopped \
  -v /mnt/user/appdata/o-gmit/shared/config:/app/config \
  -v /mnt/user/DATA:/app/mnt_data:ro \
  -e WORKER_META_ID=1 -e LOG_LEVEL=INFO \
  -e PREP_API_URL=http://ogmit-prep-api:9002 \
  --network ogmit-network \
  ogmit-prep-worker-meta:latest"
```

**Pour les dashboards React :**
```bash
# Build local (node_modules fonctionnent mieux via SMB)
cd /Volumes/appdata/o-gmit/<brique>/dash && npm run build

# Rebuild Docker SANS CACHE
ssh unraid "docker build --no-cache -t ogmit-<brique>-dash:latest /mnt/user/appdata/o-gmit/<brique>/dash"

# Recréer le container
ssh unraid "docker stop ogmit-<brique>-dash && docker rm ogmit-<brique>-dash"
# puis docker run... (voir Dockge pour les paramètres)
```

### RÈGLE #8 : User Shares UNIQUEMENT - JAMAIS les pools (CRITIQUE)

```
┌─────────────────────────────────────────────────────────────────────────┐
│            ⚠️  UNRAID - USER SHARES OBLIGATOIRES  ⚠️                     │
├─────────────────────────────────────────────────────────────────────────┤
│                                                                         │
│  TOUJOURS utiliser les USER SHARES :                                    │
│  ════════════════════════════════════                                   │
│  • /mnt/user/DATA/          → Données rushes/proxies (principal)        │
│  • /mnt/user/SSD_DATA/      → Si besoin spécifique SSD/cache            │
│  • /mnt/user/HDD_DATA/      → Si besoin spécifique HDD/archive          │
│  • /mnt/user/appdata/       → Code et configuration                     │
│                                                                         │
│  JAMAIS accéder directement aux pools :                                 │
│  ══════════════════════════════════════                                 │
│  • /mnt/cache/...           → INTERDIT (crée des split folders)         │
│  • /mnt/archive/...         → INTERDIT (crée des split folders)         │
│                                                                         │
│  POURQUOI : Unraid utilise shfs (Share File System) pour gérer          │
│  intelligemment la répartition des données entre pools. Écrire          │
│  directement sur un pool crée des "split folders" qui peuvent           │
│  causer des erreurs ENOSPC même avec de l'espace disponible.            │
│                                                                         │
│  NE JAMAIS MODIFIER :                                                   │
│  • Configuration des shares Unraid (shareUseCache, etc.)                │
│  • Paramètres du mover                                                  │
│  • Laisser Unraid gérer ses fichiers                                    │
│                                                                         │
└─────────────────────────────────────────────────────────────────────────┘
```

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
| hub | `ogmit-hub` | 8090 | Production |
| backup | `ogmit-backup-api` | 9001 | Production |
| backup | `ogmit-backup-dash` | 8501 | Production |
| backup | `ogmit-backup-pwa` | 8010 | Production |
| prep | `ogmit-prep-api` | 9002 | Production |
| prep | `ogmit-prep-dash` | 8502 | Production |
| prep | `ogmit-prep-worker-1` | - | Production |
| prep | `ogmit-prep-worker-meta-1` | - | Production |
| notes | `ogmit-notes-api` | 9003 | Production |
| notes | `ogmit-notes-pwa` | 8030 | Production |
| notes | `ogmit-notes-dash` | 8503 | Production |
| edit | `ogmit-edit-api` | 9004 | Production |
| edit | `ogmit-edit-dash` | 8504 | Production |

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
VERSION GLOBALE : v14.0.0 (tag release GitHub)
  │
  ├── B0 Hub    : v1.0.0 (production) ← Control Center stabilisé
  ├── B1 Backup : v2.0.0 (production) ← Ingest sécurisé, SSE tokens éphémères
  ├── B2 Prep   : v5.0.0 (production) ← GPU VAAPI, multi-workers, dual timecode
  ├── B3 Notes  : v1.0.0 (production) ← PWA offline-first + app Capacitor
  ├── B4 Edit   : v4.0.0 (production) ← XML FCP7, dashboard, sélection jours/opérateurs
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
# ÉTAPE 1 : Logs Docker (via WiFi - interface prioritaire)
ssh unraid "docker logs ogmit-backup-api --tail 100"
# Ou via Dockge: http://192.168.1.100:5001

# ÉTAPE 2 : Vérifier les données backend (via SMB)
cat /Volumes/appdata/o-gmit/shared/data/tasks.json | python3 -m json.tool | head -50

# ÉTAPE 3 : Vérifier ce que l'API renvoie (via WiFi prioritaire)
curl -s -H "X-API-Token: demo_admin_xxx" http://192.168.1.100:9001/api/jobs | python3 -m json.tool
```

**Si les données sont NULL → Le problème est BACKEND, pas UI !**

---

## COMMANDES UTILES

### Interfaces réseau Unraid (PRIORITÉS)

```
┌─────────────────────────────────────────────────────────────────────────┐
│                    INTERFACE RÉSEAU - UNIQUE                            │
├─────────────────────────────────────────────────────────────────────────┤
│                                                                         │
│  SSH / API / Dockge / SMB → Ethernet 192.168.1.100                     │
│  ══════════════════════════════════════════════════                     │
│  SEULE interface active. Utiliser cette IP pour tout.                   │
│                                                                         │
│  INTERFACES INACTIVES (référence historique uniquement) :               │
│  • Thunderbolt 10.10.1.1 / 10.10.2.1 → NE PLUS UTILISER               │
│  • WiFi plateau 192.168.0.1 → NE PLUS UTILISER                         │
│                                                                         │
└─────────────────────────────────────────────────────────────────────────┘
```

| Interface | IP | Statut |
|-----------|-----|--------|
| **Ethernet** | **`192.168.1.100`** | **ACTIVE — utiliser pour tout** |
| ~~WiFi plateau~~ | ~~`192.168.0.1`~~ | **INACTIF** |
| ~~Thunderbolt~~ | ~~`10.10.1.1`~~ | **INACTIF** |
| ~~Thunderbolt 2~~ | ~~`10.10.2.1`~~ | **INACTIF** |

### Connexion et vérification

```bash
# Vérifier montages SMB (via 192.168.1.100 en local)
ls /Volumes/appdata/o-gmit/    # Code serveur (utilisateur: remi)
ls /Volumes/SSD_DATA/           # Rushes nettoyés LRT (utilisateur: ogmit) ← DONNÉES ACTIVES
ls /Volumes/HDD_DATA/           # Backup référence projet - LECTURE SEULE (utilisateur: ogmit)

# SSH vers Unraid (⚠️ ROOT - voir RÈGLE #6)
ssh unraid                      # → 192.168.1.100

# SSH vers serveur de test WWP (Synology)
ssh nas-wwp                     # → 192.168.1.200 (référence uniquement)

# Containers Docker (via Dockge ou CLI)
ssh unraid "docker ps"
# Interface Dockge: http://192.168.1.100:5001
```

### Appels API - AUTHENTIFICATION OBLIGATOIRE

```
┌─────────────────────────────────────────────────────────────────────────┐
│            ⚠️  TOUTES LES API NÉCESSITENT UN TOKEN  ⚠️                   │
├─────────────────────────────────────────────────────────────────────────┤
│                                                                         │
│  ERREUR FRÉQUENTE : Oublier le header X-API-Token dans les appels API. │
│                                                                         │
│  RÈGLE : TOUJOURS inclure -H "X-API-Token: <token>" dans les curl.     │
│                                                                         │
│  Endpoints publics (sans auth) :                                        │
│  • /health ou / (health check basique)                                  │
│                                                                         │
│  Endpoints protégés (auth obligatoire) :                                │
│  • /api/* (tous les autres endpoints)                                   │
│                                                                         │
└─────────────────────────────────────────────────────────────────────────┘
```

**Token admin pour tests :** Lire depuis `/Volumes/appdata/o-gmit/shared/config/tokens.yaml`

```bash
# IP unique : 192.168.1.100 (seule interface active)
SERVER_IP="192.168.1.100"

# ❌ MAUVAIS - Erreur "Token API manquant"
curl -s "http://$SERVER_IP:9004/api/databases/status"

# ✅ BON - Avec token d'authentification
curl -s "http://$SERVER_IP:9004/api/databases/status" \
  -H "X-API-Token: demo_admin_xxx"

# Exemples par brique :
# B1 Backup (9001)
curl -s "http://$SERVER_IP:9001/api/health" -H "X-API-Token: demo_admin_xxx"

# B2 Prep (9002)
curl -s "http://$SERVER_IP:9002/api/tasks" -H "X-API-Token: demo_admin_xxx"

# B3 Notes (9003)
curl -s "http://$SERVER_IP:9003/api/notes" -H "X-API-Token: demo_admin_xxx"

# B4 Edit (9004)
curl -s "http://$SERVER_IP:9004/api/databases/status" -H "X-API-Token: demo_admin_xxx"
```

### Gestion des services

```bash
# Logs d'une brique (⚠️ SSH ROOT)
ssh unraid "docker logs ogmit-backup-api --tail 100"
ssh unraid "docker logs ogmit-prep-api --tail 100"

# Redémarrer une brique (via Dockge recommandé)
ssh unraid "docker restart ogmit-backup-api"

# Rebuild via Dockge:
# 1. Aller sur http://192.168.1.100:5001
# 2. Sélectionner le stack (ex: backup)
# 3. Cliquer "Update" ou "Restart"

# IMPORTANT: Rebuild dashboards React (après modification TypeScript/React)
# 1. Build local (node_modules fonctionnent mieux via SMB)
cd /Volumes/appdata/o-gmit/<brique>/dash && npm run build

# 2. Rebuild Docker SANS CACHE (sinon couche COPY dist/ en cache)
ssh unraid "docker build --no-cache -t ogmit-<brique>-dash:latest /mnt/system/appdata/o-gmit/<brique>/dash"

# 3. Recréer le container
ssh unraid "docker stop ogmit-<brique>-dash && docker rm ogmit-<brique>-dash"
ssh unraid "docker run -d --name ogmit-<brique>-dash --restart unless-stopped -p <PORT>:80 -e TZ=Europe/Paris --network ogmit-network ogmit-<brique>-dash:latest"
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
/Volumes/appdata/o-gmit/        # Mount SMB: smb://192.168.1.100/appdata (utilisateur: remi)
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
├── edit/                       # B4 - Production
│   ├── api/src/                # FastAPI + XML generator
│   ├── dash/                   # Dashboard
│   └── CLAUDE.md               # Contexte B4
├── hub/                        # B0 - Production
│   └── CLAUDE.md               # Contexte B0
├── shared/                     # Ressources partagées
│   ├── config/                 # YAML de configuration
│   └── data/                   # Données runtime
└── docs/                       # Documentation
```

### Unraid - Données (Rushes)

```
/Volumes/SSD_DATA/              # Mount SMB: smb://192.168.1.100/SSD_DATA (utilisateur: ogmit)
│                               # ← DONNÉES ACTIVES : rushes projet nettoyés, sans doublons
├── DEMO-PROJECT/
│   ├── RUSHES/                 # Rushes nettoyés (structure mise à jour post-production)
│   │   └── PARTICIPANTS/       # Classement par participant
│   ├── PROXIES/                # Proxies générés par B2
│   ├── PHOTOS/ SOUNDS/ XML/

/Volumes/HDD_DATA/              # Mount SMB: smb://192.168.1.100/HDD_DATA (utilisateur: ogmit)
│                               # ← LECTURE SEULE - backup référence état fin projet
│                               # ⚠️ NE PAS MODIFIER
├── DEMO-PROJECT/     # État brut fin projet (avec doublons)
├── o-gmit/                     # Backup OGMIT mi-janvier 2026
└── o-gmit_10-03-26/            # Backup OGMIT complet 10 mars 2026 ← RÉFÉRENCE ACTUELLE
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
| 2026-03-10 | **v14.1.0** | **Post-production - Remise en ordre** - Projet DEMO PROJECT terminé (fév 2026). Nettoyage worktrees Git. SSH GitHub réparé (passage SSH, clé ed25519). `nas-ogmit` renommé `nas-wwp`, `unraidwifi` supprimé. Backup `o-gmit_10-03-26` créé sur HDD_DATA. Sync production Unraid→Mac→GitHub (20 fichiers, commit c4da6e2). Données : DATA → SSD_DATA (propre) + HDD_DATA (référence lecture seule). |
| 2026-01-14 | **v14.0.0** | **Toutes briques en production** - B0 Hub et B4 Edit passent en production. Nettoyage logs (heartbeat, PWA debug, SSE ping). Documentation mise à jour pour Unraid. 16 containers Docker opérationnels. |
| 2026-01-12 | v13.1.0 | **Sécurité + B2 Prep** - Audit 21 points (19 faux positifs). B0 Hub: auth endpoints. B1 PWA: SEC D-01 tokens SSE éphémères. B2: GPU encoding VAAPI, 2-workers, priorités, **dual timecode (LTC audio + métadonnées v4.2.1)** |
| 2026-01-07 | v13.0.0 | **Migration Unraid** - Orico CF56 Pro, multi-interface réseau, Dockge |
| 2025-12-09 | v12.5.0 | Architecture multi-CLAUDE.md, isolation briques, versioning dual |
| 2025-12-08 | v12.2.0 | Nomenclature complète, convention ports |
| 2025-12-06 | v12.0.0 | Architecture unifiée |
| 2025-12-03 | v11.0.0 | Dashboard React remplace Streamlit |

---

## CONTACTS

- **Développeur:** Rémi Chapeaublanc
- **Repository:** https://github.com/remichapeaublanc/O-GMIT
