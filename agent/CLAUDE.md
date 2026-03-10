# AGENT MACOS - Contexte Claude Code

**Version brique:** v1.3.0
**Version globale:** v14.1.0
**Statut:** PRODUCTION
**Date:** 2026-03-10

---

## IDENTITÉ

**Agent macOS** : Client natif Python pour transfert haute performance des cartes mémoire via rsync.

### Caractéristiques

| Propriété | Valeur |
|-----------|--------|
| Langage | Python 3.11+ |
| Performance | ~200 Mo/s (rsync natif) |
| Protocole | HTTP REST + SSE |
| OS | macOS uniquement |

---

## RÈGLE CRITIQUE : SOURCE DE VÉRITÉ

```
┌─────────────────────────────────────────────────────────────────────────┐
│                 AGENT MACOS - OÙ ÉDITER LES FICHIERS                    │
├─────────────────────────────────────────────────────────────────────────┤
│                                                                         │
│  ⚠️  EXCEPTION UNIQUE DU PROJET O-GMIT                                  │
│                                                                         │
│  ✅ ÉDITER ICI : /Users/example/Documents/O-GMIT_Master/agent/ │
│  ❌ NE JAMAIS ÉDITER : /Volumes/appdata/o-gmit/backup/agent/             │
│     (c'est une COPIE de sauvegarde, pas la source)                      │
│                                                                         │
│  WORKFLOW :                                                             │
│  1. Éditer sur Mac local : agent/src/                                   │
│  2. Tester : python3 src/main.py                                        │
│  3. Sync vers NAS : rsync agent/ /Volumes/appdata/o-gmit/backup/agent/   │
│  4. Git push depuis Mac local                                           │
│                                                                         │
│  POURQUOI ? L'agent tourne sur le Mac, pas sur le NAS.                  │
│  Le code doit être édité là où il s'exécute.                            │
│                                                                         │
└─────────────────────────────────────────────────────────────────────────┘
```

---

## PÉRIMÈTRE STRICT

### Ce que l'agent PEUT modifier

```
/Users/example/Documents/O-GMIT_Master/agent/
├── src/                        # ✅ Code Python
│   ├── main.py                 # Point d'entrée
│   ├── api_client.py           # Client API
│   └── modules/                # Modules fonctionnels
├── requirements.txt            # ✅ Dépendances
├── setup_wizard.py             # ✅ Assistant config
├── .env                        # ✅ Configuration locale
└── .env.template               # ✅ Template config
```

### Ce que l'agent NE PEUT PAS modifier

```
❌ /Volumes/appdata/o-gmit/*               # TOUT le NAS
❌ /Users/.../O-GMIT_Master/server/*      # Code serveur (copie)
```

L'agent communique avec le serveur **uniquement via API HTTP**.

---

## ARCHITECTURE INTERNE

### Structure (`agent/src/`)

```
src/
├── main.py                     # Point d'entrée, orchestration
├── api_client.py               # Client HTTP vers API serveur
│
└── modules/
    ├── card_scanner.py         # Détection et scan des cartes
    ├── scanner.py              # Scan fichiers (manifeste, hash)
    ├── worker.py               # Exécution transferts rsync
    ├── poller.py               # Polling commandes serveur
    └── sse_client.py           # Client Server-Sent Events
```

### Fichiers de configuration

```
agent/
├── .env                        # Configuration active
├── .env.template               # Template pour nouveaux déploiements
├── requirements.txt            # Dépendances Python
├── setup_wizard.py             # Assistant de configuration
└── venv/                       # Environnement virtuel
```

---

## PRINCIPE FONDAMENTAL

### "Le Serveur décide, l'Agent obéit"

L'agent ne prend **JAMAIS** de décision métier :

| L'agent... | Le serveur... |
|------------|---------------|
| Détecte les cartes | Décide si NEW/DUPLICATE/DELTA |
| Scanne les fichiers | Calcule le chemin de destination |
| Exécute rsync | Décide quand démarrer/arrêter |
| Rapporte la progression | Gère les statuts des jobs |
| Informe des erreurs | Décide de la stratégie de retry |

### Flux de communication

```
┌─────────────────────┐         ┌─────────────────────┐
│     AGENT MACOS     │         │   API SERVEUR       │
│   (Mac local)       │         │  (192.168.1.100:9001)│
├─────────────────────┤         ├─────────────────────┤
│                     │         │                     │
│  1. Détecte carte   │         │                     │
│         ↓           │         │                     │
│  POST /cards/identify ──────► │  Analyse signature  │
│         ↓           │ ◄────── │  Retourne: NEW      │
│                     │         │                     │
│  2. Attend ordre    │         │                     │
│         ↓           │         │                     │
│  GET /jobs/pending  │ ◄────── │  Job PENDING trouvé │
│         ↓           │         │                     │
│                     │         │                     │
│  3. Exécute rsync   │         │                     │
│         ↓           │         │                     │
│  POST /jobs/update  ──────►   │  Enregistre progress│
│         ↓           │         │                     │
│                     │         │                     │
│  4. Transfert fini  │         │                     │
│         ↓           │         │                     │
│  POST /jobs/complete ─────►   │  Lance vérification │
│                     │         │                     │
└─────────────────────┘         └─────────────────────┘
```

---

## MODULES DÉTAILLÉS

### main.py - Orchestration

```python
# Boucle principale
async def main():
    while True:
        # 1. Vérifier nouvelles cartes
        new_cards = card_scanner.detect_new_cards()
        for card in new_cards:
            await api_client.identify_card(card)

        # 2. Polling commandes serveur
        commands = await api_client.poll_commands()
        for cmd in commands:
            await execute_command(cmd)

        # 3. Heartbeat
        await api_client.heartbeat()

        await asyncio.sleep(1)
```

### card_scanner.py - Détection cartes

```python
# Détecte les volumes montés (exclut système)
IGNORED_VOLUMES = ["Macintosh HD", "Time Machine", "docker"]

def detect_new_cards():
    volumes = os.listdir("/Volumes")
    cards = [v for v in volumes if v not in IGNORED_VOLUMES]
    return [scan_card(v) for v in cards]

def scan_card(volume):
    # Calcule signature: taille totale + hash premiers fichiers
    return {
        "path": f"/Volumes/{volume}",
        "signature": calculate_signature(volume),
        "manifest": build_manifest(volume)
    }
```

### worker.py - Transfert rsync

```python
# Transfert avec rsync natif
async def transfer_rsync(job):
    cmd = [
        "rsync", "-av", "--progress",
        "--checksum",  # Vérification intégrité
        job["source_path"] + "/",
        job["destination_path"]
    ]

    process = await asyncio.create_subprocess_exec(
        *cmd,
        stdout=asyncio.subprocess.PIPE,
        stderr=asyncio.subprocess.PIPE
    )

    # Parse output pour progression
    async for line in process.stdout:
        progress = parse_rsync_progress(line)
        await api_client.update_progress(job["id"], progress)
```

### poller.py - Polling commandes

```python
# Récupère les commandes du serveur
async def poll_commands():
    response = await api_client.get("/api/agent/commands")
    return response.json()

# Commandes possibles
COMMANDS = {
    "START_JOB": start_job,
    "PAUSE_JOB": pause_job,
    "RESUME_JOB": resume_job,
    "CANCEL_JOB": cancel_job,
    "SCAN_CARD": scan_card,
}
```

---

## CONFIGURATION

### .env (requis)

**Configuration Unraid (mise à jour 2026-03-10) :**
```bash
# IP unique active : 192.168.1.100 (Ethernet)
# ⚠️ WiFi plateau (192.168.0.1) et Thunderbolt (10.10.1.1) : INACTIFS - ne plus utiliser
API_BASE_URL=http://192.168.1.100:9001

# Token d'authentification (format: lrt_<role>_<id>_<hash>)
API_TOKEN=demo_admin_xxxxxxxxxxxxxxxx

# ID unique de cet agent
AGENT_ID=MacBook-Pro-Demo

# Point de montage SMB (données rushes actives)
NAS_LOCAL_MOUNT=/Volumes/SSD_DATA

# SMB: smb://192.168.1.100/SSD_DATA
# User: ogmit / Pass: ogmitagent

# Intervalle de polling (secondes)
POLLING_INTERVAL=1
```

**Interface réseau Unraid :**
| Interface | IP | Statut |
|-----------|-----|--------|
| **Ethernet** | **192.168.1.100** | **ACTIVE — utiliser pour tout** |
| ~~WiFi plateau~~ | ~~192.168.0.1~~ | **INACTIF** |
| ~~Thunderbolt~~ | ~~10.10.1.1~~ | **INACTIF** |

### setup_wizard.py

Assistant interactif pour configurer un nouvel agent :

```bash
python3 setup_wizard.py
# → Demande l'URL du serveur
# → Demande le token
# → Génère le DEVICE_ID
# → Crée le fichier .env
```

---

## COMMANDES DE DEBUG

### Lancement et test

```bash
# Activer l'environnement
cd /Users/example/Documents/O-GMIT_Master/agent
source venv/bin/activate

# Lancer l'agent
python3 src/main.py

# Lancer avec debug
DEBUG=1 python3 src/main.py
```

### Vérification

```bash
# Test connexion API (IP unique active)
curl -s -H "X-API-Token: $API_TOKEN" http://192.168.1.100:9001/api/health
# ⚠️ WiFi plateau (192.168.0.1) et Thunderbolt (10.10.1.1) : INACTIFS

# Logs agent (dans le terminal de lancement)
# Si LOG_TO_FILE=TRUE, voir agent.log dans le dossier agent/
```

### Synchronisation vers NAS

```bash
# Copier l'agent vers le NAS (backup)
rsync -av --exclude 'venv' --exclude '__pycache__' --exclude '.env' \
  /Users/example/Documents/O-GMIT_Master/agent/ \
  /Volumes/appdata/o-gmit/backup/agent/
```

---

## DÉPENDANCES

### requirements.txt

```
requests>=2.31.0
httpx>=0.26.0
python-dotenv>=1.0.0
psutil>=5.9.7
xxhash>=3.4.1
watchdog>=3.0.0
aiofiles>=23.2.1
```

### Installation

```bash
cd agent
python3 -m venv venv
source venv/bin/activate
pip install -r requirements.txt
```

---

## COMMUNICATION AVEC L'API

### Endpoints utilisés

| Endpoint | Méthode | Usage |
|----------|---------|-------|
| `/api/health` | GET | Vérifier connexion |
| `/api/cards/identify` | POST | Identifier une carte |
| `/api/jobs` | GET | Liste jobs pour cet agent |
| `/api/jobs/{id}/update` | POST | Mise à jour progression |
| `/api/jobs/{id}/complete` | POST | Signaler fin transfert |
| `/api/agent/heartbeat` | POST | Heartbeat toutes les 1s |
| `/api/agent/commands` | GET | Récupérer commandes |

### Headers requis

```python
headers = {
    "X-API-Token": os.getenv("API_TOKEN"),
    "X-Device-ID": os.getenv("DEVICE_ID"),
    "X-Agent-Type": "macos"
}
```

---

## HISTORIQUE BRIQUE

| Date | Version | Changements |
|------|---------|-------------|
| 2026-03-10 | **v1.3.1** | Post-production : Thunderbolt inactif, API et SMB via 192.168.1.100 (local) / 192.168.1.100 (terrain). NAS_LOCAL_MOUNT → SSD_DATA. |
| 2026-01-06 | v1.3.0 | Migration Unraid (Thunderbolt 10.10.1.1, SMB DATA) — Thunderbolt désormais inactif |
| 2025-12-09 | v1.2.0 | Fix DELTA cross-agent |
| 2025-12-06 | v1.1.0 | Intégration v12 |
| 2025-12-03 | v1.0.0 | Version stable |

---

## TODO DÉVELOPPEMENT

- [ ] Service Worker macOS (LaunchAgent)
- [ ] Interface GUI (menu bar)
- [ ] Gestion multi-cartes simultanées
- [ ] Logs rotatifs
- [ ] Auto-update

---

## CONTACT

Pour les questions spécifiques à l'Agent macOS :
- Ce fichier pour le contexte
- `/Volumes/appdata/o-gmit/backup/CLAUDE.md` pour le contexte B1 Backup
- `/Volumes/appdata/o-gmit/CLAUDE.md` pour les règles globales
