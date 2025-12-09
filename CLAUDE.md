# O-GMIT - Guide Claude Code

**Version actuelle:** v12.5.0
**Date de mise à jour:** 2025-12-09

---

## 🧭 VISION O-GMIT

### Mission

O-GMIT (Outil de Gestion Média IT) est une solution intégrée pour les professionnels de la production audiovisuelle. Le système permet de sécuriser, organiser et préparer les rushes depuis le terrain jusqu'au montage.

### Les 5 Briques

| Brique | Nom | Fonction principale |
|--------|-----|---------------------|
| **B0** | Hub | Control Center - Vue unifiée de tous les services |
| **B1** | Backup | Ingest sécurisé des cartes mémoire (Agent macOS + PWA) |
| **B2** | Prep | Génération de proxies et préparation des rushes |
| **B3** | Notes | PWA de prise de notes terrain |
| **B4** | Edit | Assistant monteur et gestion des projets DaVinci |

### Public cible

- **DIT (Digital Imaging Technician)** : Sécurisation des rushes sur le terrain
- **Data Manager** : Organisation et archivage
- **Monteur** : Préparation des médias pour DaVinci Resolve
- **Réalisateur/Producteur** : Suivi de la production

---

## 🚨 RÈGLES COMPORTEMENTALES OBLIGATOIRES 🚨

### RÈGLE #1 : Ne jamais modifier sans permission explicite

**JAMAIS de corrections automatiques.** Quand tu identifies un problème :

1. ✅ Signaler le problème avec le contexte
2. ✅ Proposer une solution
3. ✅ Attendre ma validation explicite ("oui", "vas-y", "ok")
4. ❌ Ne JAMAIS implémenter sans validation

**Exception unique** : Corrections demandées explicitement dans le message de l'utilisateur.

### RÈGLE #2 : Logs Docker AVANT toute correction

**Quand il y a un problème, TOUJOURS vérifier les logs Docker en premier.**

```bash
# TOUJOURS commencer par là
ssh nas-ogmit "sudo /usr/local/bin/docker logs ogmit-backup-api --tail 100"
```

**Méthodologie obligatoire :**
1. Lire les logs pour **comprendre** le problème (pas deviner)
2. Identifier la cause racine
3. Proposer une correction qui ne casse pas le code existant
4. Si la correction risque d'impacter un autre module/brique/fonction → **demander mon avis**

### RÈGLE #3 : Recherche complémentaire pour problèmes bloquants

**Dès qu'un problème est bloquant ou persistant**, demander une recherche complémentaire :

```
"Je rencontre un problème bloquant avec [X].
Peux-tu faire une recherche complémentaire avec ce prompt :

---
[PROMPT CLAIR AVEC CONTEXTE]
Contexte : [description sans référence à notre code interne]
Question : [question précise]
---

J'attends le rapport avant de continuer."
```

**Pourquoi ?** Les recherches prennent peu de temps et nous ont débloqués de nombreuses fois.

### RÈGLE #4 : Isolation des briques

**Quand on travaille sur une brique, on NE TOUCHE PAS aux autres briques.**

| Brique | Statut | Dossier NAS |
|--------|--------|-------------|
| **B0 Hub** | Prototype | `/Volumes/O-GMIT_Server/hub/` |
| **B1 Backup** | Production | `/Volumes/O-GMIT_Server/backup/` |
| **B2 Prep** | Développement | `/Volumes/O-GMIT_Server/prep/` |
| **B3 Notes** | Prototype | `/Volumes/O-GMIT_Server/notes/` |
| **B4 Edit** | Prototype | `/Volumes/O-GMIT_Server/edit/` |

### RÈGLE #5 : Préfixe de contexte

Pour clarifier sur quelle brique on travaille :
- `[B0 HUB]` : Control Center
- `[B1 BACKUP]` : Ingest cartes mémoire
- `[B2 PREP]` : Préparation rushes
- `[B3 NOTES]` : Notes terrain PWA
- `[B4 EDIT]` : Assistant monteur

---

## 🚨 MÉTHODOLOGIE DE DEBUGGING OBLIGATOIRE 🚨

### RÈGLE ABSOLUE : DATA-FIRST, JAMAIS UI-FIRST

Quand un élément UI ne s'affiche pas, **TOUJOURS** suivre cet ordre :

#### ✅ ÉTAPE 1 : Vérifier les LOGS Docker (immédiatement)

```bash
# Premier réflexe - LOGS
ssh nas-ogmit "sudo /usr/local/bin/docker logs ogmit-backup-api --tail 100 | grep -E 'ERROR|WARNING|DEBUG'"
```

#### ✅ ÉTAPE 2 : Vérifier les DONNÉES

```bash
# Fichier de données backend
cat /Volumes/O-GMIT_Server/shared/data/tasks.json | python3 -m json.tool | head -50

# Ce que l'API renvoie réellement
curl -s -H "X-API-Token: demo_admin_xxxxxxxxxxxxxxxx" http://192.168.1.200:9001/api/jobs | python3 -m json.tool | head -30
```

**Si les données sont NULL → Le problème est dans le BACKEND, pas l'UI !**

#### ✅ ÉTAPE 3 : Tracer le flux de données

```
Frontend (PWA/Agent)
  ↓ Donnée envoyée ? → console.log()
API Endpoint
  ↓ Donnée reçue ? → Logs Docker
API Model (Pydantic)
  ↓ Champ existe ? → models/*.py
API Business Logic
  ↓ Donnée stockée ? → tasks.json / DB
API Response
  ↓ Donnée renvoyée ? → curl
Frontend Reception
  ↓ Donnée reçue ? → Network tab
```

#### ❌ CE QU'IL NE FAUT JAMAIS FAIRE

- ❌ Modifier l'UI sans vérifier les données
- ❌ Rebuild/redéployer avant de vérifier les logs
- ❌ Deviner le problème au lieu de le comprendre
- ❌ Passer plus de 30min sans diagnostic → STOP et revoir la méthode

---

## 📁 NOMENCLATURE v12.2.0

### Architecture 3 containers par brique

Chaque brique suit la même architecture pour faciliter la maintenance :
- **API** : Backend FastAPI - logique métier et communication
- **Dash** : Dashboard React - interface utilisateur admin
- **PWA** : Progressive Web App - interface mobile/terrain
- **Worker** : Moteur de travail interne (si nécessaire) - pas de port exposé

### Convention des ports

| Type | Pattern | Description |
|------|---------|-------------|
| **Hub** | 8000 | Control Center unique |
| **API** | 900X | X = numéro de brique (1-4) |
| **Dashboard** | 850X | X = numéro de brique (1-4) |
| **PWA** | 80X0 | X = numéro de brique (1-4) |
| **Worker** | - | Pas de port (communication interne Docker) |

### Tableau complet des containers et ports

| Brique | API | Dashboard | PWA | Worker |
|--------|-----|-----------|-----|--------|
| **B0 Hub** | `ogmit-hub` :8000 | - | - | - |
| **B1 Backup** | `ogmit-backup-api` :9001 | `ogmit-backup-dash` :8501 | `ogmit-backup-pwa` :8010 | `ogmit-backup-worker`* |
| **B2 Prep** | `ogmit-prep-api` :9002 | `ogmit-prep-dash` :8502 | `ogmit-prep-pwa`* :8020 | `ogmit-prep-worker` |
| **B3 Notes** | `ogmit-notes-api` :9003 | `ogmit-notes-dash`* :8503 | `ogmit-notes-pwa` :8030 | `ogmit-notes-worker`* |
| **B4 Edit** | `ogmit-edit-api` :9004 | `ogmit-edit-dash` :8504 | `ogmit-edit-pwa`* :8040 | `ogmit-edit-worker`* |

*\* = à créer quand nécessaire*

### Résumé rapide des ports

```
Hub:     8000

         API    Dash   PWA    Worker
Backup:  9001   8501   8010   -
Prep:    9002   8502   8020   -
Notes:   9003   8503   8030   -
Edit:    9004   8504   8040   -
```

### Vocabulaire de Communication

| On dit | Ça veut dire |
|--------|--------------|
| "l'API backup" | `ogmit-backup-api` - Backend FastAPI port 9001 |
| "le dash backup" | `ogmit-backup-dash` - Dashboard React port 8501 |
| "la PWA backup" | `ogmit-backup-pwa` - App mobile port 8010 |
| "le worker prep" | `ogmit-prep-worker` - Encodeur FFmpeg (pas de port) |
| "l'agent backup" | Agent macOS natif (pas Docker) |
| "le hub" | Control Center port 8000 |

---

## 🔧 SOURCE DE VÉRITÉ ET WORKFLOW

### Clarification Mac Local vs NAS

```
┌─────────────────────────────────────────────────────────────────────────┐
│  MAC LOCAL                              NAS SYNOLOGY                    │
│  /Users/.../O-GMIT_Master/              /Volumes/O-GMIT_Server/ (SMB)   │
│                                                                         │
│  agent/  ═══════ MAÎTRE ══════════════► backup/agent/  (COPIE)         │
│          (Éditer ici)                   (Copie pour déploiement)        │
│                                                                         │
│  server/ ◄══════ COPIE ════════════════ [tout le reste]  (MAÎTRE)      │
│          (Ne jamais éditer)             (Éditer ici)                    │
│                                                                         │
│  docs/   ◄═══════════════════════════► docs/                           │
│          (Sync bidirectionnel)                                          │
│                                                                         │
│  .git/   ──────────────────────────────► GitHub                        │
│          (Push depuis Mac local)                                        │
└─────────────────────────────────────────────────────────────────────────┘
```

### Règle simple

| Composant | Source de vérité | Éditer où ? |
|-----------|------------------|-------------|
| **Code serveur** (API, Dash, PWA) | NAS | `/Volumes/O-GMIT_Server/` |
| **Agent macOS** | Mac Local | `/Users/.../O-GMIT_Master/agent/` |
| **Documentation** | Bidirectionnel | Où c'est pratique |

### WORKFLOW OBLIGATOIRE

```
MODIFICATION CODE SERVEUR :
1. Vérifier NAS monté : ls /Volumes/O-GMIT_Server/
2. Éditer sur le NAS : /Volumes/O-GMIT_Server/backup/, prep/, etc.
3. Tester : docker restart ogmit-backup-api
4. Commit et Push depuis Mac local

MODIFICATION AGENT MACOS :
1. Éditer sur Mac : /Users/.../O-GMIT_Master/agent/
2. Tester : python3 src/main.py
3. Copier vers NAS si nécessaire
4. Commit et Push
```

### ❌ ERREURS FATALES À ÉVITER

| Erreur | Conséquence |
|--------|-------------|
| Éditer `server/` sur Mac local | Écrasé au prochain sync |
| Modifier code sans vérifier logs | Correction aveugle |
| Corriger sans permission | Casse potentielle |

---

## 🛠️ COMMANDES UTILES (Testées et Fonctionnelles)

### Connexion et vérification

```bash
# Vérifier NAS monté
ls /Volumes/O-GMIT_Server/

# SSH vers NAS (alias configuré)
ssh nas-ogmit

# Vérifier containers Docker
ssh nas-ogmit "sudo /usr/local/bin/docker ps"
```

### Logs Docker (PREMIER RÉFLEXE)

```bash
# Logs API Backup
ssh nas-ogmit "sudo /usr/local/bin/docker logs ogmit-backup-api --tail 100"

# Logs avec filtre erreurs
ssh nas-ogmit "sudo /usr/local/bin/docker logs ogmit-backup-api --tail 100 | grep -E 'ERROR|WARNING'"

# Logs Prep Worker
ssh nas-ogmit "sudo /usr/local/bin/docker logs ogmit-prep-worker --tail 100"

# Suivre les logs en temps réel
ssh nas-ogmit "sudo /usr/local/bin/docker logs -f ogmit-backup-api"
```

### API et données

```bash
# Token API Admin
API_TOKEN="demo_admin_xxxxxxxxxxxxxxxx"

# Health check
curl -s -H "X-API-Token: $API_TOKEN" http://192.168.1.200:9001/api/health | python3 -m json.tool

# Liste des jobs
curl -s -H "X-API-Token: $API_TOKEN" http://192.168.1.200:9001/api/jobs | python3 -m json.tool

# Fichier tasks.json
cat /Volumes/O-GMIT_Server/shared/data/tasks.json | python3 -m json.tool | head -50

# SQLite files_index
ssh nas-ogmit "sqlite3 /volume1/O-GMIT_Server/shared/data/files_index.db 'SELECT COUNT(*) FROM files;'"
```

### Gestion containers

```bash
# Redémarrer un service
ssh nas-ogmit "sudo /usr/local/bin/docker restart ogmit-backup-api"

# Redémarrer toute la Brique 1
ssh nas-ogmit "sudo /usr/local/bin/docker restart ogmit-backup-api ogmit-backup-dash ogmit-backup-pwa"

# Rebuild complet Brique 1
ssh nas-ogmit "cd /volume1/O-GMIT_Server && sudo /usr/local/bin/docker-compose build backup-api backup-dash backup-pwa"
ssh nas-ogmit "cd /volume1/O-GMIT_Server && sudo /usr/local/bin/docker-compose up -d backup-api backup-dash backup-pwa"
```

### Agent macOS

```bash
# Lancer l'agent (depuis le dossier agent)
cd /Users/example/Documents/O-GMIT_Master/agent
source venv/bin/activate
python3 src/main.py
```

---

## 🎬 LOGIQUE MÉTIER (Brique 1 - Backup)

### Cycle de vie d'un transfert

```
1. INSERTION CARTE
   └─ Agent détecte nouveau disque
   └─ Scan automatique (signature + manifeste)
   └─ API /api/cards/identify
      ├─ NEW → Prêt pour transfert
      ├─ DUPLICATE → Déjà transférée
      ├─ DELTA → Nouveaux fichiers
      └─ RESUMABLE → Transfert à reprendre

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

## 🎨 PROXY FACTORY (Brique 2 - Prep)

### Encodeurs disponibles

| Encodeur | Usage | Performance |
|----------|-------|-------------|
| `libx264` | Développement/Fallback | CPU, lent mais universel |
| `hevc_qsv` | Production NAS | Intel QuickSync, rapide |

### Configuration proxy

```yaml
# settings.yaml
proxy:
  codec: "hevc_qsv"  # ou "libx264"
  resolution: "540p"  # 960x540
  bitrate: "2M"
```

---

## 📚 DOCUMENTS DE RÉFÉRENCE

| Document | Description |
|----------|-------------|
| `docs/NOMENCLATURE.md` | Nomenclature complète v12.0.0 |
| `docs/architecture/ARCHITECTURE_LOGIQUE_AGENT_SERVEUR.md` | Logique Agent/Serveur |
| `docs/architecture/ARCHITECTURE_GLOBALE_O-GMIT.md` | Architecture 4 briques |
| `docs/specs/SPECS_*.md` | Spécifications techniques |
| `docs/WORKFLOW_DEVELOPPEMENT.md` | Guide workflow Mac/NAS |

---

## 📜 HISTORIQUE DES VERSIONS

| Date | Version | Changements majeurs |
|------|---------|---------------------|
| 2025-12-09 | **v12.5.0** | Version stable beta : audit complet P1-P3, correction bug cross-agent DELTA, migration card_registry→files_index |
| 2025-12-08 | v12.2.0 | Nomenclature complète : architecture 3 containers/brique, convention ports unifiée (API 900X, Dash 850X, PWA 80X0) |
| 2025-12-08 | v12.1.0 | Ajout règles comportementales, commandes testées, vision restaurée |
| 2025-12-06 | v12.0.0 | Architecture unifiée, nouvelle nomenclature |
| 2025-12-05 | v11.5.4 | Fix PWA, déblocage automatique |
| 2025-12-03 | v11.0.0 | Dashboard React remplace Streamlit |

---

## 👤 CONTACTS

- **Développeur:** Rémi Chapeaublanc
- **Repository:** https://github.com/remichapeaublanc/O-GMIT
