# Audit Technique Complet - Brique 1 (Rushes Backup)

**Version auditée** : v11.5.4
**Date** : 6 décembre 2025
**Objectif** : Audit exhaustif du code pour validation externe

---

## 1. Vue d'Ensemble de l'Architecture

### 1.1 Composants du Système

```
┌─────────────────────────────────────────────────────────────────┐
│                         NAS SYNOLOGY                             │
│  ┌─────────────────┐  ┌─────────────────┐  ┌─────────────────┐  │
│  │   API Server    │  │   Dashboard     │  │   PWA Agent     │  │
│  │   (FastAPI)     │  │   (React)       │  │   (JavaScript)  │  │
│  │   Port 9000     │  │   Port 8501     │  │   Port 8080     │  │
│  │   Python 3.11   │  │   TypeScript    │  │   Vanilla JS    │  │
│  └────────┬────────┘  └────────┬────────┘  └────────┬────────┘  │
│           │                    │                    │           │
│           └────────────────────┼────────────────────┘           │
│                    ┌───────────▼───────────┐                    │
│                    │    Stockage NAS       │                    │
│                    │  /volume1/O-GMIT_Data │                    │
│                    │                       │                    │
│                    │  - tasks.json         │                    │
│                    │  - files_index.db     │                    │
│                    │  - .uploads_temp/     │                    │
│                    └───────────────────────┘                    │
└─────────────────────────────────────────────────────────────────┘
                                │
                    ┌───────────┴───────────┐
                    │                       │
           ┌────────▼────────┐    ┌────────▼────────┐
           │  Agent macOS    │    │  Navigateur Web │
           │  (Python 3.x)   │    │  (PWA)          │
           │  rsync          │    │  File API       │
           └─────────────────┘    └─────────────────┘
```

### 1.2 Flux de Données Principal

```
1. Insertion carte mémoire
   ├── Agent macOS: Détection via polling filesystem
   └── PWA: Sélection manuelle via File System Access API

2. Identification de la carte
   ├── Calcul signature (taille totale + hash premier fichier)
   ├── Génération manifest (quick hash par fichier)
   └── Appel API /api/cards/identify

3. Création du job (Dashboard)
   ├── Saisie métadonnées (cadreur, caméra, date)
   ├── Calcul final_path côté serveur
   └── POST /api/jobs/create

4. Transfert (Agent)
   ├── Agent macOS: rsync avec --partial
   └── PWA: Upload chunk par chunk avec hash

5. Vérification (Serveur)
   ├── Comparaison hash source vs destination
   └── Marquage VERIFIED_OK ou CORRUPTED

6. Indexation (files_index.db)
   └── Enregistrement fichiers pour détection doublons futurs
```

---

## 2. API Server (FastAPI)

### 2.1 Structure des Fichiers

| Fichier | Lignes | Responsabilité |
|---------|--------|----------------|
| `main.py` | ~800 | Point d'entrée, routes principales, health check |
| `state.py` | ~600 | Gestion état global (jobs, cartes, agents) |
| `routes/jobs.py` | ~400 | CRUD jobs, claim, update, verify |
| `routes/uploads.py` | ~350 | Upload chunked PWA, assemblage fichiers |
| `card_identity.py` | ~300 | Identification cartes (NEW, DUPLICATE, DELTA, RESUMABLE) |
| `files_index.py` | ~250 | Index SQLite des fichiers transférés |
| `auth.py` | ~100 | Authentification par token |
| `blocked_devices.py` | ~80 | Gestion blocage devices |
| `constants.py` | ~50 | Constantes partagées |

### 2.2 Modèle de Données Principal (Job)

```python
Job = {
    "id": str,                    # UUID
    "status": str,                # PENDING, RUNNING, PAUSED, VERIFYING_SERVER,
                                  # VERIFIED_OK, FAILED, CORRUPTED, CANCELLED
    "agent_id": str,              # Identifiant de l'agent
    "device_id": str,             # Identifiant unique du device (PWA)
    "drive_mountpoint": str,      # Point de montage (macOS: /Volumes/X, PWA: webkitRelativePath)
    "destination_path": str,      # Chemin racine projet
    "final_path": str,            # Chemin final calculé par serveur (avec incrément)

    # Métadonnées
    "project_name": str,
    "cadreur": str,
    "camera": str,
    "shoot_date": str,            # Format YYYY-MM-DD

    # Progression
    "progress": int,              # 0-100
    "speed": str,                 # "123.4 Mo/s"
    "eta": str,                   # "12:34"
    "verification_progress": int, # 0-100

    # Flags
    "delta_mode": bool,           # Copier uniquement nouveaux fichiers
    "prescan_validated": bool,    # Carte pré-scannée, pas de re-identification
    "source_card_available": bool,# Carte source insérée
    "cancelled_by_user": bool,    # Distingue CANCELLED vs FAILED

    # Statistiques
    "total_files": int,
    "total_size": int,            # Octets
    "files_count": int,           # Fichiers transférés

    # Dates
    "created_at": str,            # ISO format
    "updated_at": str,

    # Erreurs
    "error_message": str,
    "corrupted_files": list,      # Liste fichiers corrompus si CORRUPTED
}
```

### 2.3 Endpoints Critiques

| Endpoint | Méthode | Authentification | Description |
|----------|---------|------------------|-------------|
| `/api/health` | GET | Non | Health check |
| `/api/state` | GET | Non | État global (jobs, agents, cartes) |
| `/api/jobs/create` | POST | Oui | Création job avec calcul final_path |
| `/api/jobs/claim/{id}` | POST | Oui | Claim job par agent |
| `/api/jobs/update/{id}` | POST | Oui | Mise à jour statut/progression |
| `/api/jobs/verify/{id}` | POST | Oui | Lancement vérification |
| `/api/cards/identify` | POST | Oui | Identification carte |
| `/api/cards/register-v2` | POST | Oui | Enregistrement fichiers post-transfert |
| `/api/upload/init` | POST | Oui | Initialisation upload PWA |
| `/api/upload/chunk` | POST | Oui | Upload chunk avec hash |
| `/api/agent/drives` | POST | Oui | Heartbeat agent + disques |
| `/api/agent/disconnect` | POST | Oui | Notification déconnexion |

### 2.4 Gestion de l'État (state.py)

**Stockage** : Fichier JSON (`tasks.json`) avec sauvegarde atomique.

```python
# Structure tasks.json
{
    "jobs": [...],
    "agents": {
        "agent_id": {
            "last_seen": "ISO timestamp",
            "drives": [...]
        }
    },
    "available_cards": {
        "agent_id:mountpoint": {
            "status": "AVAILABLE",
            "signature": "...",
            ...
        }
    },
    "blocked_devices": ["device_id", ...]
}
```

**Points d'attention** :
- Sauvegarde atomique via fichier temporaire + rename
- Pas de lock fichier (risque corruption si crash pendant écriture)
- Pas de WAL (Write-Ahead Log)

### 2.5 Vérification d'Intégrité

**Algorithme** :
1. Réception du manifest source (hash calculés par l'agent)
2. Pour chaque fichier du manifest :
   - Calculer le hash du fichier destination
   - Comparer avec hash source
3. Si tous les hash correspondent → VERIFIED_OK
4. Si différences → CORRUPTED avec liste des fichiers corrompus

**Hash utilisé** : xxHash64 (rapide, non cryptographique)

**Méthode de hash** :
- Fichiers > 50 Mo : Hash du premier Mo + dernier Mo ("quick hash")
- Fichiers < 50 Mo : Signature virtuelle (taille + chemin relatif)

### 2.6 Index des Fichiers (files_index.py)

**Base SQLite** : `files_index.db`

```sql
CREATE TABLE files (
    id INTEGER PRIMARY KEY,
    quick_hash TEXT NOT NULL,
    size INTEGER NOT NULL,
    path TEXT NOT NULL,
    project_name TEXT,
    job_id TEXT,
    cadreur TEXT,
    camera TEXT,
    shoot_date TEXT,
    indexed_at TEXT
);

CREATE INDEX idx_quick_hash ON files(quick_hash);
CREATE INDEX idx_project_name ON files(project_name);
```

**Usage** : Détection de doublons via comparaison quick_hash.

---

## 3. Dashboard (React/TypeScript)

### 3.1 Structure des Fichiers

| Fichier | Lignes | Responsabilité |
|---------|--------|----------------|
| `App.tsx` | ~1200 | Composant principal, logique métier |
| `services/api.ts` | ~300 | Client API avec gestion erreurs |
| `components/JobCard.tsx` | ~400 | Affichage job individuel |
| `components/CreateJobForm.tsx` | ~350 | Formulaire création job |
| `components/Sidebar.tsx` | ~200 | Navigation et filtres |

### 3.2 Gestion de l'État

- Polling toutes les 2 secondes sur `/api/state`
- State local React (useState/useReducer)
- Pas de state management externe (Redux, Zustand)

### 3.3 Points d'Attention UI

- Refresh auto désactivé pendant édition formulaire
- Gestion des erreurs réseau avec retry automatique
- Distinction erreurs auth vs erreurs réseau

---

## 4. PWA Agent Web

### 4.1 Structure des Fichiers

| Fichier | Lignes | Responsabilité |
|---------|--------|----------------|
| `index.html` | ~500 | Structure HTML + inline CSS/JS critique |
| `js/app.js` | ~800 | Logique principale, état global |
| `js/upload.js` | ~600 | Upload chunked avec retry |
| `js/hash.js` | ~320 | Calcul hash xxHash64 |
| `js/config.js` | ~100 | Configuration |
| `js/http.js` | ~150 | Client HTTP |
| `js/ui.js` | ~200 | Manipulation DOM |
| `js/device.js` | ~100 | Identification device |
| `js/commands.js` | ~150 | Gestion commandes serveur |
| `nginx.conf` | ~50 | Proxy vers API |

### 4.2 Algorithme de Hash (hash.js)

```javascript
// Quick hash compatible avec Agent macOS
async function computeFileHashQuick(file, filePath) {
    const QUICK_HASH_THRESHOLD = 50 * 1024 * 1024;  // 50 Mo
    const QUICK_HASH_SAMPLE_SIZE = 1024 * 1024;     // 1 Mo

    // Petits fichiers: signature virtuelle
    if (file.size < QUICK_HASH_THRESHOLD) {
        const hasher = xxhashInstance.create64();
        const sigData = `${file.size}_${filePath}`;
        hasher.update(new TextEncoder().encode(sigData));
        return `small_${hasher.digest().toString(16)}`;
    }

    // Gros fichiers: hash premier + dernier Mo
    const hasher = xxhashInstance.create64();

    // Premier Mo
    const firstChunk = file.slice(0, QUICK_HASH_SAMPLE_SIZE);
    hasher.update(new Uint8Array(await firstChunk.arrayBuffer()));

    // Dernier Mo
    const lastChunk = file.slice(-QUICK_HASH_SAMPLE_SIZE);
    hasher.update(new Uint8Array(await lastChunk.arrayBuffer()));

    return hasher.digest().toString(16);
}
```

### 4.3 Upload Chunked (upload.js)

```javascript
// Configuration upload
const CHUNK_SIZE = 4 * 1024 * 1024;  // 4 Mo
const MAX_RETRIES = 3;
const CONCURRENT_UPLOADS = 1;  // Séquentiel pour éviter surcharge

// Processus upload
1. Initialisation: POST /api/upload/init
   → Retourne upload_id

2. Pour chaque chunk:
   - Calcul hash du chunk (xxHash64)
   - POST /api/upload/chunk avec hash
   - Serveur vérifie hash avant écriture
   - Retry si échec (max 3)

3. Finalisation: (automatique côté serveur)
   - Assemblage chunks
   - Vérification intégrité globale
```

### 4.4 Gestion Offline/Reconnexion

- Pas de Service Worker (pas d'offline cache)
- Heartbeat toutes les 30 secondes
- Détection perte connexion via échec heartbeat
- Possibilité de reprendre upload interrompu

---

## 5. Agent macOS (Python)

### 5.1 Structure des Fichiers

| Fichier | Lignes | Responsabilité |
|---------|--------|----------------|
| `main.py` | ~230 | Point d'entrée, boucle principale |
| `api_client.py` | ~390 | Client API REST |
| `modules/worker.py` | ~1360 | Worker rsync avec ETA |
| `modules/poller.py` | ~250 | Polling serveur, dispatch commandes |
| `modules/card_scanner.py` | ~535 | Scan automatique cartes |
| `modules/scanner.py` | ~100 | Détection disques montés |

### 5.2 Boucle Principale (main.py)

```python
async def main_loop():
    # Initialisation
    card_scanner = init_card_scanner(...)
    project_name = get_project_name_from_server()

    while True:
        # 1. Scan disques
        drives = get_available_drives()

        # 2. Heartbeat (envoi état au serveur)
        update_drives(drives)

        # 3. Détecter cartes retirées
        for removed_card in (previous - current):
            await stop_workers_for_mountpoint(removed_card)
            notify_card_removed(removed_card)

        # 4. Scanner nouvelles cartes
        await card_scanner.check_new_cards(drives)

        # 5. Polling commandes serveur
        await poll_server(agent_id, drives)

        await asyncio.sleep(2)  # Intervalle configurable
```

### 5.3 Worker rsync (worker.py)

**Commande rsync de base** :
```bash
rsync -av --info=progress2 --outbuf=L --no-inc-recursive \
    --exclude "*.mhl.json" \
    --exclude ".Spotlight-V100" \
    --exclude ".fseventsd" \
    --exclude ".Trashes" \
    --exclude ".DS_Store" \
    --exclude "._*" \
    SOURCE/ DESTINATION/
```

**Modes supportés** :
- `STANDARD` : Copie complète
- `RESUME` : Reprise avec `--partial --inplace`
- `DELTA` : Copie sélective avec `--files-from`
- `REPAIR` : Recopie fichiers corrompus

**Algorithme ETA** :
```python
# Lissage exponentiel avec pessimisme dynamique
SMOOTHING_ALPHA = 0.15          # Réactivité
PESSIMISM_BASE = 0.3            # Facteur pessimiste
ETA_SMOOTHING = 0.15            # Lissage ETA

# Calcul vitesse moyenne avec variance
avg_speed = avg_speed + SMOOTHING_ALPHA * (instant_speed - avg_speed)
var_speed = (1 - SMOOTHING_ALPHA) * var_speed + SMOOTHING_ALPHA * diff * (...)

# ETA pessimiste
pessimistic_speed = avg_speed - (dynamic_k * sigma)
eta = remaining_bytes / pessimistic_speed
```

### 5.4 Classification Erreurs rsync

| Code | Type | Action |
|------|------|--------|
| 0, 24 | Succès | Continuer |
| 5 (I/O error) | Fatal | Arrêter |
| 10 (Connection closed) | Récupérable | Retry |
| 11 (File vanished) | Fatal | Arrêter |
| 12 (Protocol error) | Récupérable | Retry |
| 23 (Partial transfer) | Récupérable | Retry |
| 28 (No space) | Fatal | Arrêter |
| 30 (Timeout) | Récupérable | Retry |

### 5.5 Scan Automatique Cartes (card_scanner.py)

```python
class CardScanStatus(Enum):
    SCANNING = "SCANNING"
    AVAILABLE = "AVAILABLE"           # Nouvelle carte
    FAILED_JOB_FOUND = "FAILED_JOB_FOUND"  # Job existant à reprendre
    DELTA_AVAILABLE = "DELTA_AVAILABLE"    # Nouveaux fichiers
    DUPLICATE = "DUPLICATE"           # Doublon exact
    ERROR = "ERROR"
```

**Processus de scan** :
1. Calcul signature (taille totale + hash premier fichier > 1Mo)
2. Génération manifest (quick hash par fichier)
3. Appel API `/api/cards/identify`
4. Notification serveur `/api/cards/notify-available`

---

## 6. Points Techniques Critiques

### 6.1 Cohérence Hash entre Agents

**CRITIQUE** : Les deux agents (macOS et PWA) DOIVENT calculer les mêmes hash.

| Paramètre | Agent macOS | PWA |
|-----------|-------------|-----|
| Seuil quick hash | 50 Mo | 50 Mo |
| Taille sample | 1 Mo | 1 Mo |
| Algorithme | xxHash64 | xxHash64 |
| Petits fichiers | `small_{hash(size_path)}` | `small_{hash(size_path)}` |
| Gros fichiers | hash(first_1Mo + last_1Mo) | hash(first_1Mo + last_1Mo) |

**Risque** : Si les algorithmes divergent, la détection de doublons échoue.

### 6.2 Calcul du final_path (Serveur)

**Responsabilité** : Le SERVEUR calcule le chemin final, pas l'agent.

```python
# Algorithme d'incrémentation
def calculate_final_path(base_path, template):
    idx = 1
    while True:
        candidate = f"{base_path}/{template.format(idx=idx)}"
        if not exists(candidate):
            return candidate
        idx += 1
```

**Exemple** :
- Template : `{card_name}_{idx:02d}_{camera}_{cadreur}_{date}`
- Résultat : `DJI_01_Mavic3_Remi_2025-12-06`

### 6.3 Gestion des Doublons

**Statuts d'identification** :
- `NEW` : Aucun fichier connu → transfert complet
- `EXACT_MATCH` : Tous fichiers connus → doublon, demander action
- `PARTIAL_MATCH` : Certains fichiers nouveaux → mode DELTA possible
- `RESUMABLE` : Job FAILED existant avec même signature → reprise possible

**Seuil de tolérance** : Si < 1% des fichiers correspondent, considérer comme `NEW`.

### 6.4 Atomicité des Sauvegardes

**Problème** : Le fichier `tasks.json` n'a pas de protection transactionnelle.

**Implémentation actuelle** :
```python
# Sauvegarde atomique via rename
temp_path = f"{state_file}.tmp"
with open(temp_path, 'w') as f:
    json.dump(state, f, indent=2)
os.rename(temp_path, state_file)
```

**Risques** :
- Corruption si crash pendant `json.dump`
- Pas de WAL (perte possible des dernières modifications)
- Pas de backup automatique

### 6.5 Sécurité

**Authentification** :
- Token API via header `X-API-Token`
- Tokens stockés dans `tokens.yaml` (YAML, non chiffré)
- Pas de rotation automatique

**Protection path traversal** :
```python
# worker.py
def _ui_to_local_path(self, ui_path):
    if ui_path.startswith("/nas"):
        rel = ui_path[5:]
        full_path = os.path.normpath(os.path.join(NAS_LOCAL_MOUNT, rel))
        if not full_path.startswith(os.path.normpath(NAS_LOCAL_MOUNT)):
            raise ValueError("Path traversal attempt detected")
        return full_path
```

**Endpoints publics** :
- `/api/health` - Pas d'auth
- `/api/state` - Pas d'auth (lecture seule)

---

## 7. Métriques du Code

### 7.1 Taille par Composant

| Composant | Fichiers | Lignes totales |
|-----------|----------|----------------|
| API Server | 9 | ~2900 |
| Dashboard React | 5 | ~2450 |
| PWA Agent Web | 9 | ~2500 |
| Agent macOS | 5 | ~2765 |
| **Total** | **28** | **~10615** |

### 7.2 Dépendances Critiques

**API Server** :
- FastAPI 0.104+
- Pydantic 2.x
- xxhash
- PyYAML

**Agent macOS** :
- Python 3.9+
- requests
- xxhash
- python-dotenv

**PWA** :
- xxhash-wasm (via CDN)
- Aucun framework

**Dashboard** :
- React 18+
- TypeScript
- Vite
- Axios (ou fetch)

---

## 8. Patterns et Anti-Patterns Observés

### 8.1 Patterns Positifs

1. **Séparation des responsabilités** : Serveur décide, Agent exécute
2. **Retry automatique** avec backoff exponentiel (rsync)
3. **Hash rapide** pour détection doublons (évite hash complet)
4. **Sauvegarde atomique** via rename
5. **Classification erreurs** pour retry intelligent

### 8.2 Anti-Patterns / Points de Vigilance

1. **Single Point of Failure** : `tasks.json` unique sans réplication
2. **Polling intensif** : 2 secondes peut surcharger avec beaucoup d'agents
3. **Pas de queue de messages** : Communication directe API→Agent
4. **Pas de cache distribué** : État en mémoire + fichier JSON
5. **Couplage fort** : PWA dépend de nginx proxy pour éviter CORS

### 8.3 Dette Technique Identifiée

1. **Dashboard** : Pas de state management (tout dans App.tsx)
2. **PWA** : Variables globales (`window.OGMIT`)
3. **API** : Pas de pagination sur `/api/state` (performance si beaucoup de jobs)
4. **Agent** : Dépendance rsync (non portable Windows)

---

## 9. Statistiques de Fiabilité Observées

### 9.1 Mécanismes de Résilience

| Mécanisme | Implémenté | Détails |
|-----------|------------|---------|
| Retry rsync | ✅ | 3 tentatives, backoff exponentiel |
| Retry upload PWA | ✅ | 3 tentatives par chunk |
| Reprise transfert | ✅ | `--partial` rsync, chunks PWA |
| Détection déconnexion | ✅ | Heartbeat + timeout |
| Vérification intégrité | ✅ | Hash comparé source/destination |
| Réparation fichiers | ✅ | Mode REPAIR si CORRUPTED |

### 9.2 Cas Non Gérés

| Scénario | Comportement Actuel |
|----------|---------------------|
| Crash serveur pendant vérification | Job reste en VERIFYING_SERVER |
| Perte réseau pendant upload chunk | Retry 3x puis FAILED |
| NAS plein | Erreur rsync code 28, FAILED |
| Fichier modifié pendant transfert | Hash mismatch → CORRUPTED |
| Deux agents sur même carte | Race condition possible |

---

## 10. Configuration et Déploiement

### 10.1 Variables d'Environnement (Agent)

```bash
API_BASE_URL=http://192.168.1.200:9000
AGENT_ID=macbook-remi
API_TOKEN=beta_admin_xxxxx
NAS_LOCAL_MOUNT=/Volumes/O-GMIT_Data
POLLING_INTERVAL=2
LOG_LEVEL=INFO
LOG_TO_FILE=TRUE
```

### 10.2 Configuration Serveur (settings.yaml)

```yaml
version: "11.5.4"
project_name: "MON_PROJET"
paths:
  data_root: "/app/mnt_data"
  uploads_temp: "/app/mnt_data/.uploads_temp"
agent:
  heartbeat_timeout: 60
  job_timeout: 300
verification:
  enabled: true
  hash_algorithm: "xxhash64"
```

### 10.3 Docker Compose

```yaml
services:
  api:
    build: ./api
    ports: ["9000:9000"]
    volumes:
      - ./config:/app/config
      - ./data:/app/data
      - /volume1/O-GMIT_Data:/app/mnt_data
    environment:
      - LOG_LEVEL=INFO

  dashboard:
    build: ./dashboard
    ports: ["8501:80"]
    depends_on: [api]

  pwa:
    image: nginx:alpine
    ports: ["8080:80"]
    volumes:
      - ./pwa:/usr/share/nginx/html
      - ./pwa/nginx.conf:/etc/nginx/conf.d/default.conf
    depends_on: [api]
```

---

## 11. Annexe : Liste Complète des Fichiers Audités

### API Server
- `/Volumes/O-GMIT_Server/api/src/main.py`
- `/Volumes/O-GMIT_Server/api/src/state.py`
- `/Volumes/O-GMIT_Server/api/src/routes/jobs.py`
- `/Volumes/O-GMIT_Server/api/src/routes/uploads.py`
- `/Volumes/O-GMIT_Server/api/src/card_identity.py`
- `/Volumes/O-GMIT_Server/api/src/files_index.py`
- `/Volumes/O-GMIT_Server/api/src/auth.py`
- `/Volumes/O-GMIT_Server/api/src/blocked_devices.py`
- `/Volumes/O-GMIT_Server/api/src/constants.py`

### Dashboard
- `/Volumes/O-GMIT_Server/dashboard/src/App.tsx`
- `/Volumes/O-GMIT_Server/dashboard/src/services/api.ts`

### PWA
- `/Volumes/O-GMIT_Server/pwa/index.html`
- `/Volumes/O-GMIT_Server/pwa/js/app.js`
- `/Volumes/O-GMIT_Server/pwa/js/upload.js`
- `/Volumes/O-GMIT_Server/pwa/js/hash.js`
- `/Volumes/O-GMIT_Server/pwa/js/config.js`
- `/Volumes/O-GMIT_Server/pwa/js/http.js`
- `/Volumes/O-GMIT_Server/pwa/js/ui.js`
- `/Volumes/O-GMIT_Server/pwa/js/device.js`
- `/Volumes/O-GMIT_Server/pwa/js/commands.js`
- `/Volumes/O-GMIT_Server/pwa/nginx.conf`

### Agent macOS
- `/Users/example/Documents/O-GMIT_Master/agent/src/main.py`
- `/Users/example/Documents/O-GMIT_Master/agent/src/api_client.py`
- `/Users/example/Documents/O-GMIT_Master/agent/src/modules/worker.py`
- `/Users/example/Documents/O-GMIT_Master/agent/src/modules/poller.py`
- `/Users/example/Documents/O-GMIT_Master/agent/src/modules/card_scanner.py`
- `/Users/example/Documents/O-GMIT_Master/agent/src/modules/scanner.py`

### Configuration
- `/Volumes/O-GMIT_Server/config/settings.yaml`
- `/Volumes/O-GMIT_Server/docker-compose.yml`

---

*Document généré le 6 décembre 2025*
