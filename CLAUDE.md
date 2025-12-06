# O-GMIT - Guide Claude Code

**Version actuelle:** v12.0.0
**Date de mise à jour:** 2025-12-06

---

## 🛑 RÈGLE #1 - AVANT TOUTE MODIFICATION 🛑

### OÙ ÉDITER LES FICHIERS ?

```
┌─────────────────────────────────────────────────────────────────────────────┐
│                    🛑 STOP - LIRE AVANT D'ÉDITER 🛑                         │
├─────────────────────────────────────────────────────────────────────────────┤
│                                                                             │
│  CODE SERVEUR (API, Dashboard, PWA, Hub, Config)                           │
│  ══════════════════════════════════════════════                            │
│  ✅ ÉDITER ICI : /Volumes/O-GMIT_Server/                                   │
│  ❌ NE JAMAIS ÉDITER : /Users/.../O-GMIT_Master/server/                    │
│                                                                             │
│  AGENT MACOS                                                                │
│  ═══════════                                                                │
│  ✅ ÉDITER ICI : /Users/.../O-GMIT_Master/agent/                           │
│  ❌ NE JAMAIS ÉDITER : /Volumes/O-GMIT_Server/backup/agent/                │
│                                                                             │
├─────────────────────────────────────────────────────────────────────────────┤
│  ⚠️  /Volumes/O-GMIT_Server/ = NAS monté en SMB (PAS un dossier local!)    │
│  ⚠️  Les modifications sur le NAS sont IMMÉDIATEMENT actives               │
└─────────────────────────────────────────────────────────────────────────────┘
```

### WORKFLOW OBLIGATOIRE

**Pour modifier du code SERVEUR :**
```bash
# 1. Vérifier que le NAS est monté
ls /Volumes/O-GMIT_Server/

# 2. ÉDITER DIRECTEMENT SUR LE NAS
#    Exemple: /Volumes/O-GMIT_Server/backup/api/src/main.py

# 3. Tester (rebuild si nécessaire)
ssh nas-ogmit "sudo /usr/local/bin/docker restart ogmit-backup-api"

# 4. SYNC NAS → LOCAL (pour Git)
rsync -av --exclude 'node_modules' --exclude '__pycache__' --exclude 'venv' \
  /Volumes/O-GMIT_Server/ /Users/example/Documents/O-GMIT_Master/server/

# 5. Commit et Push
git add -A && git commit -m "..." && git push
```

**Pour modifier l'AGENT macOS :**
```bash
# 1. ÉDITER EN LOCAL
#    /Users/example/Documents/O-GMIT_Master/agent/

# 2. Tester
cd agent && python3 src/main.py

# 3. SYNC LOCAL → NAS (copie de déploiement)
rsync -av agent/ /Volumes/O-GMIT_Server/backup/agent/

# 4. Commit et Push
git add -A && git commit -m "..." && git push
```

### ❌ ERREURS FATALES

| Si tu fais ça... | Conséquence |
|------------------|-------------|
| Éditer `/Users/.../server/` puis sync vers NAS | **ÉCRASEMENT** du code à jour sur le NAS |
| Éditer `/Volumes/.../backup/agent/` | **ÉCRASÉ** au prochain sync depuis Mac |
| `rsync Local→NAS` pour code serveur | **PERTE** des modifications NAS |
| Push sans sync NAS→Local | Code **OBSOLÈTE** sur GitHub |

---

## 🚨 NOMENCLATURE v12.0.0 🚨

### Les 5 Briques O-GMIT

| Brique | Nom Court | Containers Docker | Ports |
|--------|-----------|-------------------|-------|
| **B0** | `hub` | `ogmit-hub` | 8000 |
| **B1** | `backup` | `ogmit-backup-api`, `ogmit-backup-dash`, `ogmit-backup-pwa` | 9001, 8501, 8010 |
| **B2** | `prep` | `ogmit-prep` | 9002, 8502 |
| **B3** | `notes` | `ogmit-notes` | 9003, 8030 |
| **B4** | `edit` | `ogmit-edit` | 9004, 8504 |

### Vocabulaire de Communication

| On dit | Ça veut dire |
|--------|--------------|
| "l'API backup" | `ogmit-backup-api` - Backend FastAPI port 9001 |
| "le dash backup" | `ogmit-backup-dash` - Dashboard React port 8501 |
| "la PWA backup" | `ogmit-backup-pwa` - App mobile port 8010 |
| "l'agent backup" | Agent macOS natif (pas Docker) |
| "le hub" | Control Center port 8000 |
| "prep" | Brique 2 complète (API + Dashboard) |
| "notes" | Brique 3 complète (API + PWA) |
| "edit" | Brique 4 complète (API + Dashboard) |

### Documentation détaillée

**Voir `docs/NOMENCLATURE.md`** pour la documentation complète (structure dossiers, reverse proxy, migration, etc.)

---

## 🚨 RÈGLE ABSOLUE : ISOLATION DES BRIQUES 🚨

### Principe fondamental

**Quand on travaille sur une brique, on NE TOUCHE PAS aux autres briques.**

| Brique | Statut | Dossier NAS |
|--------|--------|-------------|
| **B0 Hub** | Prototype | `/Volumes/O-GMIT_Server/hub/` |
| **B1 Backup** | Production v11.5.4 | `/Volumes/O-GMIT_Server/backup/` |
| **B2 Prep** | Prototype | `/Volumes/O-GMIT_Server/prep/` |
| **B3 Notes** | Prototype | `/Volumes/O-GMIT_Server/notes/` |
| **B4 Edit** | Prototype | `/Volumes/O-GMIT_Server/edit/` |

### Indicateur de contexte

Pour clarifier sur quelle brique on travaille, utiliser un préfixe :
- `[B0 HUB]` : Control Center
- `[B1 BACKUP]` : Ingest cartes mémoire
- `[B2 PREP]` : Préparation rushes
- `[B3 NOTES]` : Notes terrain PWA
- `[B4 EDIT]` : Assistant monteur

---

## 🚨 MÉTHODOLOGIE DE DEBUGGING OBLIGATOIRE 🚨

### RÈGLE ABSOLUE : DATA-FIRST, JAMAIS UI-FIRST

Quand un élément UI ne s'affiche pas, **TOUJOURS** suivre cet ordre :

#### ✅ ÉTAPE 1 : Vérifier les DONNÉES (5 min max)

```bash
# 1. Vérifier le fichier de données backend
cat /Volumes/O-GMIT_Server/shared/data/tasks.json | jq '.jobs[0] | {id, device_id, status}'

# 2. Vérifier les logs Docker API IMMÉDIATEMENT
ssh nas-ogmit "sudo /usr/local/bin/docker logs ogmit-backup-api --tail 100 | grep 'device_id\|DEBUG\|ERROR'"

# 3. Vérifier ce que l'API renvoie réellement
curl -H "X-API-Token: ..." http://192.168.1.200:9001/api/jobs | jq '.[0].device_id'
```

**Si les données sont NULL → Le problème est dans le BACKEND, pas l'UI !**

#### ✅ ÉTAPE 2 : Tracer le flux de données (si NULL)

```
Frontend (PWA/Agent)
  ↓ Donnée envoyée ? → Vérifier console.log()
API Endpoint
  ↓ Donnée reçue ? → Vérifier logs Docker
API Model (Pydantic)
  ↓ Champ existe ? → Vérifier models/*.py
API Business Logic
  ↓ Donnée stockée ? → Vérifier tasks.json / DB
API Response
  ↓ Donnée renvoyée ? → Vérifier curl
Frontend Reception
  ↓ Donnée reçue ? → Vérifier Network tab
```

#### ❌ CE QU'IL NE FAUT JAMAIS FAIRE

- ❌ Modifier l'UI sans vérifier les données
- ❌ Rebuild/redéployer avant de vérifier les logs
- ❌ Passer plus de 30min sans diagnostic → STOP et revoir la méthode

---

## PERMISSIONS ET AUTORISATIONS

### Connexion SSH au serveur NAS

```bash
ssh nas-ogmit
# Équivalent à: ssh -i ~/.ssh/id_ogmit -p 2222 remi@192.168.1.200
```

### Commandes Docker courantes

```bash
# Voir les containers
ssh nas-ogmit "sudo /usr/local/bin/docker ps"

# Logs d'un service
ssh nas-ogmit "sudo /usr/local/bin/docker logs ogmit-backup-api --tail 50"

# Redémarrer un service
ssh nas-ogmit "sudo /usr/local/bin/docker restart ogmit-backup-api"

# Redémarrer toute la Brique 1
ssh nas-ogmit "sudo /usr/local/bin/docker restart ogmit-backup-api ogmit-backup-dash ogmit-backup-pwa"

# Rebuild le dashboard backup
cd /Volumes/O-GMIT_Server/backup/dash && npm run build
ssh nas-ogmit "cd /volume1/O-GMIT_Server && sudo /usr/local/bin/docker-compose build backup-dash"
ssh nas-ogmit "cd /volume1/O-GMIT_Server && sudo /usr/local/bin/docker-compose up -d backup-dash"
```

### Containers O-GMIT (v12.0.0)

| Container | Port | Description |
|-----------|------|-------------|
| `ogmit-hub` | 8000 | Control Center |
| `ogmit-backup-api` | 9001 | API FastAPI Backup |
| `ogmit-backup-dash` | 8501 | Dashboard React Backup |
| `ogmit-backup-pwa` | 8010 | PWA Agent Web Backup |
| `ogmit-prep` | 9002/8502 | Brique 2 (API + Dash) |
| `ogmit-notes` | 9003/8030 | Brique 3 (API + PWA) |
| `ogmit-edit` | 9004/8504 | Brique 4 (API + Dash) |

### Token API Admin

```bash
API_TOKEN="demo_admin_xxxxxxxxxxxxxxxx"
curl -H "X-API-Token: $API_TOKEN" http://192.168.1.200:9001/api/admin/logs?lines=50
```

---

## ARCHITECTURE v12.0.0

### Vue d'ensemble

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
│ backup-api  │ │  prep       │ │  notes      │ │  edit       │
│   :9001     │ │   :9002     │ │   :9003     │ │   :9004     │
├─────────────┤ ├─────────────┤ ├─────────────┤ ├─────────────┤
│ backup-dash │ │  (dash)     │ │             │ │  (dash)     │
│   :8501     │ │   :8502     │ │             │ │   :8504     │
├─────────────┤ └─────────────┘ ├─────────────┤ └─────────────┘
│ backup-pwa  │                 │  (pwa)      │
│   :8010     │                 │   :8030     │
├─────────────┤                 └─────────────┘
│backup-agent │
│  (macOS)    │
└─────────────┘
```

### Structure NAS (Source de vérité)

```
/Volumes/O-GMIT_Server/
├── hub/                          # B0 - Control Center
├── backup/                       # B1 - Backup
│   ├── api/                      # Backend FastAPI
│   ├── dash/                     # Dashboard React
│   ├── pwa/                      # PWA Agent Web
│   └── agent/                    # Agent macOS
├── prep/                         # B2 - Preparation
├── notes/                        # B3 - Notes
├── edit/                         # B4 - Edit
├── shared/                       # Partagé entre briques
│   ├── config/                   # settings.yaml, tokens.yaml
│   └── data/                     # tasks.json, *.db
├── docs/                         # Documentation
├── docker-compose.yml
└── .env
```

---

## LOGIQUE MÉTIER (Brique 1 - Backup)

### Cycle de vie d'un transfert

```
1. INSERTION CARTE
   └─ Agent détecte nouveau disque
   └─ Scan automatique (signature + manifeste)
   └─ API /api/cards/identify
      ├─ NEW → Prêt pour transfert
      ├─ DUPLICATE → Déjà transférée
      ├─ DELTA → Nouveaux fichiers
      └─ RESUMABLE → Transfert échoué à reprendre

2. CRÉATION JOB (Dashboard)
   └─ Utilisateur saisit métadonnées
   └─ API /api/jobs/create

3. TRANSFERT (Agent)
   └─ rsync avec progress
   └─ API /api/jobs/update (progression)

4. VÉRIFICATION (Serveur)
   └─ Comparaison hash source vs destination
   └─ Status VERIFIED_OK ou CORRUPTED

5. ENREGISTREMENT
   └─ Fichiers ajoutés à l'index SQLite
   └─ Job archivé
```

### Statuts des jobs

| Statut | Description |
|--------|-------------|
| `PENDING` | Job créé, en attente |
| `RUNNING` | Transfert en cours |
| `PAUSED` | En pause |
| `VERIFYING_SERVER` | Vérification en cours |
| `VERIFIED_OK` | Succès |
| `FAILED` | Échec |
| `CORRUPTED` | Fichiers corrompus |
| `CANCELLED` | Annulé |
| `DISCONNECTED` | Agent déconnecté |

---

## COMMANDES UTILES

### Vérification et debug

```bash
# Vérifier NAS monté
ls /Volumes/O-GMIT_Server/

# Logs API Backup
ssh nas-ogmit "sudo /usr/local/bin/docker logs ogmit-backup-api --tail 100"

# État des jobs
cat /Volumes/O-GMIT_Server/shared/data/tasks.json | python3 -m json.tool

# SQLite
ssh nas-ogmit "sqlite3 /volume1/O-GMIT_Server/shared/data/files_index.db 'SELECT COUNT(*) FROM files;'"

# Containers
ssh nas-ogmit "sudo /usr/local/bin/docker ps"
```

### Développement

```bash
# Synchroniser NAS → Local
rsync -av --exclude 'node_modules' --exclude '__pycache__' --exclude 'venv' /Volumes/O-GMIT_Server/ server/

# Redémarrer Brique 1
ssh nas-ogmit "sudo /usr/local/bin/docker restart ogmit-backup-api ogmit-backup-dash ogmit-backup-pwa"
```

### Agent macOS

```bash
cd /Volumes/O-GMIT_Server/backup/agent
source venv/bin/activate
python3 src/main.py
```

---

## DOCUMENTS DE RÉFÉRENCE

| Document | Description |
|----------|-------------|
| `docs/NOMENCLATURE.md` | Nomenclature complète v12.0.0 |
| `docs/architecture/ARCHITECTURE_LOGIQUE_AGENT_SERVEUR.md` | Logique Agent/Serveur (référence obligatoire) |
| `docs/architecture/ARCHITECTURE_GLOBALE_O-GMIT.md` | Architecture 4 briques |
| `docs/specs/SPECS_*.md` | Spécifications techniques |

---

## HISTORIQUE DES VERSIONS

| Date | Version | Changements majeurs |
|------|---------|---------------------|
| 2025-12-06 | **v12.0.0** | Architecture unifiée, nouvelle nomenclature (hub, backup, prep, notes, edit), migration structure dossiers, nouveaux ports |
| 2025-12-05 | v11.5.4 | Fix PWA, déblocage automatique, nettoyage temp |
| 2025-12-04 | v11.5.2 | Fix reprise PWA + Blocage devices |
| 2025-12-03 | v11.0.0 | Dashboard React remplace Streamlit |

---

## CONTACTS

- **Développeur:** Rémi Chapeaublanc
- **Repository:** https://github.com/remichapeaublanc/O-GMIT
