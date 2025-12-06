# O-GMIT - Guide Claude Code

**Version actuelle:** v11.5.4
**Date de mise à jour:** 2025-12-05

---

## 🚨 RÈGLE ABSOLUE : ISOLATION DES BRIQUES 🚨

### Principe fondamental

O-GMIT est composé de **4 briques indépendantes** :

| Brique | Nom | Statut | Container(s) |
|--------|-----|--------|--------------|
| **1** | Rushes Backup | ✅ Production (v11.5.4) | `ogmit-api-server`, `ogmit-dashboard`, `ogmit-pwa-server` |
| **2** | Rushes Preparation | 📋 En développement | `ogmit-preparation`, `ogmit-proxy-factory` |
| **3** | Operators Notes | 📋 Planifié | À définir |
| **4** | Editor Assistant | 📋 Planifié | À définir |

### Règle d'isolation STRICTE

**Quand on travaille sur une brique, on NE TOUCHE PAS aux autres briques.**

#### Pourquoi ?
1. **Beta testeurs** : Une brique peut être en cours d'utilisation pendant qu'on développe une autre
2. **Crash-safety** : Si une brique crashe, les autres doivent continuer à fonctionner
3. **Déploiement indépendant** : Chaque brique peut être mise à jour sans affecter les autres

#### Ce que ça implique concrètement

| Situation | ✅ Autorisé | ❌ Interdit |
|-----------|-------------|-------------|
| Je travaille sur Brique 2 | Modifier `preparation/`, `proxy-factory/` | Modifier `api/src/`, `dashboard/`, `pwa/` |
| Je travaille sur Brique 3 | Modifier `notes/` (futur) | Modifier le code des Briques 1 ou 2 |
| Bug dans Brique 1 pendant dev Brique 2 | Créer une note, traiter plus tard | Corriger immédiatement dans la même session |

#### Communication inter-briques

Les briques communiquent **uniquement** via :
- **Événements Redis/JSON** : `backup_completed`, `preparation_done`, etc.
- **Bases de données séparées** : `files_index.db` (B1), `media_index.db` (B2), etc.
- **API REST** : Endpoints dédiés et versionnés

**Jamais** via :
- ❌ Import direct de modules d'une autre brique
- ❌ Accès direct à la base de données d'une autre brique
- ❌ Modification de fichiers partagés

#### Indicateur de contexte

Pour clarifier sur quelle brique on travaille, utiliser un préfixe :
- `[BRIQUE 1]` : Backup des rushes
- `[BRIQUE 2]` : Préparation des rushes
- `[BRIQUE 3]` : Notes des cadreurs
- `[BRIQUE 4]` : Assistant monteur

---

## 🚨 MÉTHODOLOGIE DE DEBUGGING OBLIGATOIRE 🚨

### RÈGLE ABSOLUE : DATA-FIRST, JAMAIS UI-FIRST

Quand un élément UI ne s'affiche pas, **TOUJOURS** suivre cet ordre :

#### ✅ ÉTAPE 1 : Vérifier les DONNÉES (5 min max)

```bash
# 1. Vérifier le fichier de données backend
cat /Volumes/O-GMIT_Server/data/tasks.json | jq '.jobs[0] | {id, device_id, status}'

# 2. Vérifier les logs Docker API IMMÉDIATEMENT
ssh nas-ogmit "sudo /usr/local/bin/docker logs ogmit-api-server --tail 100 | grep 'device_id\|DEBUG\|ERROR'"

# 3. Vérifier ce que l'API renvoie réellement
curl -H "X-API-Token: ..." http://192.168.1.200:9000/api/jobs | jq '.[0].device_id'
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

**Identifier EXACTEMENT où la donnée disparaît.**

#### ✅ ÉTAPE 3 : Seulement si données OK → Debug UI

Si et SEULEMENT SI les données arrivent correctement au frontend :
- Vérifier la condition d'affichage (logs console)
- Vérifier le code du composant
- Vérifier le cache navigateur

#### ❌ CE QU'IL NE FAUT JAMAIS FAIRE

- ❌ Modifier l'UI sans vérifier les données
- ❌ Rebuild/redéployer avant de vérifier les logs
- ❌ Demander les logs navigateur avant les logs Docker
- ❌ Supposer qu'un champ existe sans vérifier
- ❌ Passer plus de 30min sans diagnostic → STOP et revoir la méthode

### Checklist Debug Anti-Tourner-En-Rond

Avant toute modification de code UI :
- [ ] `cat tasks.json | grep <champ>` → Le champ existe ?
- [ ] `docker logs api-server | grep <champ>` → L'API reçoit/renvoie ?
- [ ] `curl /api/endpoint | jq .<champ>` → La donnée est présente ?
- [ ] Console navigateur → La donnée arrive au frontend ?
- [ ] **Seulement maintenant** : Debug du composant UI

### Temps Maximum par Étape

- **Vérification données backend** : 5 min max
- **Trace du flux** : 10 min max
- **Fix backend si nécessaire** : variable
- **Rebuild/test** : 5 min max

**Si après 30min aucun progrès → ARRÊTER et revoir méthodologie**

---

## ⚠️ DOCUMENT DE RÉFÉRENCE OBLIGATOIRE ⚠️

### ARCHITECTURE_LOGIQUE_AGENT_SERVEUR.md

**Chemin:** `docs/architecture/ARCHITECTURE_LOGIQUE_AGENT_SERVEUR.md`

Ce document est la **source de vérité absolue** pour toute la logique Agent/Serveur. En cas de doute ou de bug, **toujours se référer à ce document**, pas au code existant (qui peut contenir des bugs).

#### Règle N°1 : "Le Serveur décide, l'Agent obéit"

| Composant | Rôle |
|-----------|------|
| **Serveur** | Cerveau - Décide, pilote, détient la vérité |
| **Agent** | Bras - Obéit, informe, exécute |

#### Ce que l'Agent NE FAIT JAMAIS

- ❌ Décider si une carte est un doublon
- ❌ Décider si un transfert doit être en mode delta
- ❌ Décider de reprendre un transfert échoué
- ❌ **Décider du chemin de destination** (le serveur calcule `final_path`)
- ❌ Changer le statut d'un job de sa propre initiative
- ❌ Créer des jobs
- ❌ Proposer des choix à l'utilisateur

#### Ce que le Serveur décide

- ✅ Calcul du `final_path` complet avec incrément automatique
- ✅ Type de transfert (NEW, DELTA, RESUME)
- ✅ Création des jobs avec tous les paramètres
- ✅ Gestion des flags (`source_card_available`, `delta_mode`, etc.)

---

## 🔄 RÈGLE DE COHÉRENCE INTER-AGENTS (CRITIQUE)

### Vérification Obligatoire Multi-Agents

O-GMIT dispose de **deux agents** avec des fonctionnements légèrement différents :

| Agent | Technologie | Spécificité |
|-------|-------------|-------------|
| **Agent macOS** | Python | Application native, accès fichiers local |
| **Agent Web (PWA)** | JavaScript | Fonctionne dans le navigateur |

**Les deux agents interagissent avec la même API et le même Dashboard.**

### Règle Obligatoire

**Pour TOUTE modification sur l'un des deux agents, il est OBLIGATOIRE de :**

1. **Vérifier l'impact sur l'autre agent** avant de valider la modification
2. **S'assurer que la logique reste cohérente** entre les deux agents
3. **Tester ou simuler mentalement le scénario** sur les deux agents

### Objectif de Cohérence

Dans l'idéal, les deux agents doivent avoir :
- ✅ **La même logique métier** (identification cartes, gestion statuts, etc.)
- ✅ **Les mêmes appels API** (endpoints, paramètres, format de données)
- ✅ **Le même comportement utilisateur** (messages, feedbacks, erreurs)

### Exceptions Documentées

Pour certains cas particuliers seulement, les agents peuvent avoir une logique ou un fonctionnement propre. **Toute exception DOIT être :**

1. **Justifiée techniquement** (contrainte navigateur, limitation Python, etc.)
2. **Documentée explicitement** dans le code avec un commentaire `// EXCEPTION AGENT: ...`
3. **Listée dans ce document** (section ci-dessous)

#### Exceptions Actuelles

| Fonctionnalité | Agent macOS | Agent PWA | Raison |
|----------------|-------------|-----------|--------|
| Scan système fichiers | `os.walk()` natif | FileSystem API navigateur | Contrainte technique navigateur |
| rsync pour transfert | Appel rsync natif | Upload chunk par chunk | Pas de rsync dans navigateur |
| Heartbeat | via API polling | via API + localStorage | Persistance session navigateur |

### Checklist Modification Agent

Avant de valider une modification sur un agent :

- [ ] Est-ce que l'autre agent fait la même chose ?
- [ ] Est-ce que les appels API sont identiques ?
- [ ] Est-ce que le comportement utilisateur est cohérent ?
- [ ] Si exception : est-elle documentée et justifiée ?

---

## PERMISSIONS ET AUTORISATIONS

### Autorisations accordées par défaut

L'utilisateur (Rémi) autorise Claude Code à :

1. **Modifier tous les fichiers du projet** sans demander confirmation
2. **Lire les fichiers locaux** dans :
   - `/Users/example/Documents/`
   - `/Users/example/Desktop/`
   - `/Volumes/O-GMIT_Server/` (NAS monté en SMB)
3. **Accéder au serveur NAS en SSH** pour vérifier les logs et l'état
4. **Vérifier automatiquement les résultats des tests** en lisant les logs et fichiers JSON

### Connexion SSH au serveur NAS

```bash
# Connexion SSH au NAS Synology (alias configuré dans ~/.ssh/config)
ssh nas-ogmit

# Équivalent à: ssh -i ~/.ssh/id_ogmit -p 2222 remi@192.168.1.200
```

### Accès Docker

Claude Code a un accès **complet** aux commandes Docker via sudo sans mot de passe.

```bash
# Voir les containers
ssh nas-ogmit "sudo /usr/local/bin/docker ps"

# Logs API (dernières 50 lignes)
ssh nas-ogmit "sudo /usr/local/bin/docker logs ogmit-api-server --tail 50"

# Logs en temps réel
ssh nas-ogmit "sudo /usr/local/bin/docker logs ogmit-api-server -f"

# Redémarrer un container
ssh nas-ogmit "sudo /usr/local/bin/docker restart ogmit-api-server"

# Redémarrer tous les services O-GMIT
ssh nas-ogmit "sudo /usr/local/bin/docker restart ogmit-api-server ogmit-dashboard ogmit-pwa-server"

# Build et redémarrer le dashboard
ssh nas-ogmit "cd /volume1/O-GMIT_Server && sudo /usr/local/bin/docker-compose build dashboard"
ssh nas-ogmit "sudo /usr/local/bin/docker-compose -f /volume1/O-GMIT_Server/docker-compose.yml up -d dashboard"
```

### Containers O-GMIT (v11.0.0)

| Container | Port | Description |
|-----------|------|-------------|
| `ogmit-api-server` | 9000 | API FastAPI |
| `ogmit-dashboard` | 8501 | Dashboard React |
| `ogmit-pwa-server` | 8080 | PWA Agent Web |

**Note:** Le dashboard Streamlit a été supprimé en v11.0.0, remplacé par React.

### ⚠️ IMPORTANT : Différence de déploiement API vs Dashboard

Les services ont des méthodes de déploiement **différentes** :

| Service | Méthode | Après modification du code |
|---------|---------|---------------------------|
| **API** | Volume monté | `docker restart ogmit-api-server` suffit |
| **Dashboard** | Image compilée | Doit être **rebuild** (voir ci-dessous) |
| **PWA** | Volume monté | `docker restart ogmit-pwa-server` suffit |

**Pour déployer des modifications du Dashboard React :**

```bash
# 1. Build le code React (sur le Mac via SMB)
cd /Volumes/O-GMIT_Server/dashboard && npm run build

# 2. Reconstruire l'image Docker (sur le NAS)
ssh nas-ogmit "cd /volume1/O-GMIT_Server && sudo /usr/local/bin/docker-compose build dashboard"

# 3. Relancer avec la nouvelle image
ssh nas-ogmit "cd /volume1/O-GMIT_Server && sudo /usr/local/bin/docker-compose up -d dashboard"
```

Un simple `docker restart` ne suffit PAS pour le Dashboard car les fichiers sont copiés dans l'image au moment du build, pas montés en volume.

### Token API Admin

```bash
API_TOKEN="demo_admin_xxxxxxxxxxxxxxxx"

# Exemple d'utilisation
curl -H "X-API-Token: $API_TOKEN" http://192.168.1.200:9000/api/admin/logs?lines=50
```

### Accès complets disponibles

| Ressource | Méthode | Commande |
|-----------|---------|----------|
| **Code serveur** | SMB | `cat /Volumes/O-GMIT_Server/api/src/main.py` |
| **Dashboard React** | SMB | `cat /Volumes/O-GMIT_Server/dashboard/src/App.tsx` |
| **tasks.json** | SMB | `cat /Volumes/O-GMIT_Server/data/tasks.json` |
| **api.log** | SSH | `ssh nas-ogmit "cat /volume1/O-GMIT_Server/data/api.log"` |
| **SQLite** | SSH | `ssh nas-ogmit "sqlite3 /volume1/O-GMIT_Server/data/files_index.db 'SELECT...'"` |
| **Docker logs** | SSH+sudo | `ssh nas-ogmit "sudo /usr/local/bin/docker logs ogmit-api-server --tail 50"` |
| **API state** | curl | `curl -H "X-API-Token: ..." http://192.168.1.200:9000/api/state` |

---

## RÈGLES CRITIQUES - À LIRE EN PREMIER

### 1. SOURCE DE VÉRITÉ

**LE CODE SERVEUR SUR LE NAS EST LA SEULE SOURCE DE VÉRITÉ.**

```
SOURCE DE VÉRITÉ (à éditer) : /Volumes/O-GMIT_Server/
BACKUP LOCAL (NE JAMAIS ÉDITER) : /Users/example/Documents/O-GMIT_Master/server/
```

| Action | Chemin correct |
|--------|----------------|
| Éditer le code | `/Volumes/O-GMIT_Server/` |
| Lire le code pour comprendre | `/Volumes/O-GMIT_Server/` |
| Faire un backup | Copier de NAS → Local |
| Push sur GitHub | Depuis Local (après sync depuis NAS) |

### 2. WORKFLOW OBLIGATOIRE

```
1. AVANT toute modification :
   - Vérifier que le NAS est monté : ls /Volumes/O-GMIT_Server/
   - Comparer NAS vs Local si doute

2. ÉDITER uniquement sur le NAS :
   - /Volumes/O-GMIT_Server/api/src/       → Code API
   - /Volumes/O-GMIT_Server/dashboard/src/ → Dashboard React
   - /Volumes/O-GMIT_Server/pwa/           → PWA Agent Web

3. APRÈS modifications :
   - Tester sur le serveur (docker restart)
   - Vérifier les logs
   - Synchroniser vers Local : rsync -av /Volumes/O-GMIT_Server/ server/
   - Commit et Push depuis Local

4. JAMAIS :
   - Ne JAMAIS éditer /Users/.../O-GMIT_Master/server/
   - Ne JAMAIS copier du Local vers le NAS
```

### 3. ERREURS FATALES À ÉVITER

| Erreur | Conséquence | Prévention |
|--------|-------------|------------|
| Éditer le code Local au lieu du NAS | Perte de modifications | Toujours vérifier le chemin |
| Copier Local → NAS | Écrasement du code à jour | Toujours NAS → Local |
| Push sans sync depuis NAS | Code obsolète sur GitHub | Sync avant chaque commit |

---

## ARCHITECTURE v11.0.0

### Vue d'ensemble

```
┌─────────────────────────────────────────────────────────────────┐
│                         NAS SYNOLOGY                             │
│                      IP: 192.168.1.200                           │
│  ┌─────────────────┐  ┌─────────────────┐  ┌─────────────────┐  │
│  │   API Server    │  │   Dashboard     │  │   PWA Agent     │  │
│  │   (FastAPI)     │  │   (React)       │  │   (JavaScript)  │  │
│  │   Port 9000     │  │   Port 8501     │  │   Port 8080     │  │
│  └────────┬────────┘  └────────┬────────┘  └────────┬────────┘  │
│           └────────────────────┼────────────────────┘           │
│                    ┌───────────▼───────────┐                    │
│                    │    Stockage NAS       │                    │
│                    │  /volume1/O-GMIT_Data │                    │
│                    └───────────────────────┘                    │
└─────────────────────────────────────────────────────────────────┘
                                │
                    ┌───────────┴───────────┐
                    │                       │
           ┌────────▼────────┐    ┌────────▼────────┐
           │  Agent macOS    │    │  Navigateur Web │
           │  (Python)       │    │  (PWA)          │
           └─────────────────┘    └─────────────────┘
```

### Structure NAS (Source de vérité)

```
/Volumes/O-GMIT_Server/
├── api/                          # API FastAPI
│   ├── src/
│   │   ├── main.py              # Point d'entrée
│   │   ├── state.py             # Gestion état global
│   │   ├── auth.py              # Authentification
│   │   ├── card_identity.py     # Identification cartes
│   │   ├── files_index.py       # Index SQLite
│   │   ├── models/
│   │   │   └── requests.py      # Modèles Pydantic
│   │   └── routes/
│   │       ├── jobs.py          # CRUD jobs
│   │       ├── cards.py         # Cartes
│   │       ├── uploads.py       # Uploads PWA
│   │       └── ...
│   ├── tests/
│   ├── Dockerfile
│   └── requirements.txt
│
├── dashboard/                    # Dashboard React (v11.0.0)
│   ├── src/
│   │   ├── App.tsx
│   │   ├── components/
│   │   │   ├── JobCard.tsx
│   │   │   ├── CreateJobForm.tsx
│   │   │   ├── Sidebar.tsx
│   │   │   └── dialogs/
│   │   ├── services/
│   │   │   └── api.ts
│   │   ├── hooks/
│   │   └── types/
│   ├── public/
│   ├── Dockerfile
│   ├── package.json
│   └── vite.config.ts
│
├── pwa/                          # PWA Agent Web
│   ├── index.html
│   ├── manifest.json
│   ├── nginx.conf
│   ├── css/
│   │   └── main.css
│   └── js/
│       └── app.js
│
├── config/                       # Configuration
│   ├── settings.yaml
│   └── constants.yaml
│
├── data/                         # Données runtime
│   ├── tasks.json
│   ├── files_index.db
│   └── backups/
│
├── docker-compose.yml
├── .env
└── README.md
```

### Structure Local (Backup Git)

```
/Users/example/Documents/O-GMIT_Master/
├── server/                      # MIROIR du NAS (NE PAS ÉDITER)
│   ├── api/
│   ├── dashboard/
│   ├── pwa/
│   ├── config/
│   └── docker-compose.yml
│
├── agent/                       # Agent macOS (OK à éditer)
│   ├── src/
│   │   ├── main.py
│   │   ├── api_client.py
│   │   └── modules/
│   │       ├── card_scanner.py
│   │       ├── worker.py
│   │       ├── poller.py
│   │       └── scanner.py
│   ├── requirements.txt
│   └── venv/
│
├── docs/                        # Documentation (OK à éditer)
│   ├── architecture/
│   ├── audits/
│   ├── guides/
│   ├── planning/
│   ├── specs/
│   └── tests/
│
├── CLAUDE.md                    # Ce fichier
├── .gitignore
└── README.md
```

---

## VISION DU PROJET

### But

O-GMIT (Orchestrator - Global Media Ingest Tool) est un système de transfert sécurisé de fichiers médias (rushes vidéo) depuis des cartes mémoire vers un NAS, avec :

- **Vérification d'intégrité** : Hash xxHash64 de chaque fichier
- **Détection de doublons** : Éviter les copies redondantes
- **Traçabilité** : Logs de toutes les opérations
- **Multi-agents** : Support macOS natif et navigateur web (PWA)

### Contexte d'utilisation

- Production vidéo/cinéma sur le terrain
- Plusieurs cadreurs avec leurs propres cartes
- Un NAS central pour stocker tous les rushes
- Besoin de fiabilité absolue (pas de perte de données)

---

## LOGIQUE MÉTIER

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
   └─ Dialog de confirmation si DUPLICATE/DELTA/RESUME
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

### Flags sur les jobs

| Flag | Description |
|------|-------------|
| `delta_mode` | Copier uniquement les nouveaux fichiers |
| `prescan_validated` | Ne pas re-identifier la carte |
| `source_card_available` | Carte source insérée |

---

## COMMANDES UTILES

### Vérification et debug

```bash
# Vérifier NAS monté
ls /Volumes/O-GMIT_Server/

# Logs API
ssh nas-ogmit "sudo /usr/local/bin/docker logs ogmit-api-server --tail 100"

# État des jobs
cat /Volumes/O-GMIT_Server/data/tasks.json | python3 -m json.tool

# SQLite
ssh nas-ogmit "sqlite3 /volume1/O-GMIT_Server/data/files_index.db 'SELECT COUNT(*) FROM files;'"

# Containers
ssh nas-ogmit "sudo /usr/local/bin/docker ps"
```

### Développement

```bash
# Synchroniser NAS → Local
rsync -av --exclude 'node_modules' --exclude '__pycache__' /Volumes/O-GMIT_Server/ server/

# Redémarrer services
ssh nas-ogmit "sudo /usr/local/bin/docker restart ogmit-api-server ogmit-dashboard ogmit-pwa-server"
```

### Agent macOS

```bash
cd /Users/example/Documents/O-GMIT_Master/agent
source venv/bin/activate
python3 src/main.py
```

---

## CHECKLIST

### Avant modification
- [ ] NAS monté ?
- [ ] Je modifie sur le NAS ?

### Après modification
- [ ] Tester (docker restart)
- [ ] Vérifier logs
- [ ] Sync vers Local
- [ ] Commit et Push

---

## HISTORIQUE DES VERSIONS

| Date | Version | Changements majeurs |
|------|---------|---------------------|
| 2025-12-05 | **v11.5.4** | Fix acquittement commandes PWA (PAUSE/RESUME avec ack-command), Fix déblocage device automatique PWA, Fix RESUME mode détection jobs RUNNING/DISCONNECTED, Fix persistance cadreur/camera localStorage, Nettoyage automatique dossiers temp orphelins (24h) |
| 2025-12-04 | v11.5.2 | Fix reprise PWA + Blocage devices + Audit complet |
| 2025-12-04 | v11.1.3 | Fix statuts CANCELLED vs FAILED (flag cancelled_by_user), gestion déconnexions Dashboard (AuthError/NetworkError) |
| 2025-12-03 | v11.1.2 | PWA REPAIR ciblé (feature parity macOS), optimisation rsync RESUME (--partial) |
| 2025-12-03 | v11.1.0 | Heartbeat PWA (agents web visibles même sans transfert), Historique repliable |
| 2025-12-03 | v11.0.0 | Suppression Streamlit, React devient le dashboard principal |
| 2025-12-02 | v10.19.7 | Calcul final_path côté serveur, correction bugs dashboard |
| 2025-12-01 | v10.17.12 | Harmonisation agents, algorithme ETA |

---

## DOCUMENTS DE RÉFÉRENCE

### Structure docs/
```
docs/
├── architecture/     # Documentation technique
│   ├── ARCHITECTURE_LOGIQUE_AGENT_SERVEUR.md  ← RÉFÉRENCE OBLIGATOIRE
│   ├── ARCHITECTURE_FICHIERS.md
│   └── ARCHITECTURE_GLOBALE_O-GMIT.md
├── audits/           # Rapports d'audit
├── guides/           # Guides utilisateur
├── planning/         # Roadmap
│   └── ROADMAP_FONCTIONNALITES.md
├── specs/            # Spécifications
└── tests/            # Plans de tests
```

---

## BRIQUE 2 : RUSHES PREPARATION + PROXY FACTORY (À DÉVELOPPER)

### Contexte

La Brique 1 (Rushes Backup) est stable en v11.1.3. La prochaine étape est la Brique 2 qui comprend :

1. **Rush Detection** : Distinguer les vrais rushes des fichiers système/metadata
2. **Organization** : Structure propre par jour/cadreur/caméra (liens symboliques)
3. **Proxy Factory** : Génération automatique de proxies 720p HEVC 10-bit (PRIORITÉ HAUTE)

### Documentation de référence

- **Architecture** : `docs/architecture/ARCHITECTURE_GLOBALE_O-GMIT.md` (v2.1 - Brique 2 détaillée)
- **Recherche Proxy** : `/Users/example/Downloads/Proxy HEVC S-Log3 QSV Intel_Mac.pdf`

### Proxy Factory - Points clés

Le Proxy Factory utilise Intel QSV (Quick Sync Video) Gen12 pour encoder des proxies HEVC 10-bit tout en préservant les couleurs S-Log3.

**Principe : Strict Color Passthrough** - Pas de tone-mapping, le coloriste appliquera les LUTs.

**Commande FFmpeg référence** :

```bash
ffmpeg -y -hide_banner \
  -init_hw_device qsv=hw:/dev/dri/renderD128 \
  -filter_hw_device hw \
  -hwaccel qsv \
  -hwaccel_output_format qsv \
  -i "INPUT.MXF" \
  -vf "vpp_qsv=w=1280:h=720:format=p010le" \
  -c:v hevc_qsv \
  -profile:v main10 \
  -low_power 1 \
  -preset veryfast \
  -global_quality 25 \
  -look_ahead 0 \
  -g 24 \
  -color_primaries bt2020 \
  -colorspace bt2020nc \
  -color_trc unspecified \
  -tag:v hvc1 \
  -c:a aac -b:a 128k \
  "OUTPUT_PROXY.MP4"
```

**Points techniques critiques** :

| Paramètre | Valeur | Pourquoi |
|-----------|--------|----------|
| `vpp_qsv` | pas `scale_qsv` | scale_qsv échoue en 10-bit |
| `-low_power 1` | VDENC | Encodeur HW plus rapide |
| `-global_quality 25` | CQP | Qualité visuellement lossless |
| `-g 24` | GOP 24 | Scrubbing timeline précis |
| `-color_trc unspecified` | S-Log3 passthrough | Pas de tone-mapping |
| `-tag:v hvc1` | Tag Apple | Compatibilité QuickTime/Premiere |

**Performance cible** : >15x temps réel (360 fps pour source 24fps)

### Prochaines étapes Brique 2

1. [ ] Créer `server/api/src/routes/preparation.py` avec endpoints
2. [ ] Créer `server/proxy-factory/` avec Dockerfile et scripts
3. [ ] Intégrer GNU Parallel pour orchestration (2-3 jobs concurrent)
4. [ ] Tests sur NAS Synology avec Intel QSV
5. [ ] Interface Dashboard pour lancer/suivre la génération de proxies

---

## CONTACTS

- **Développeur:** Rémi Chapeaublanc
- **Repository:** https://github.com/remichapeaublanc/O-GMIT
