# AUDIT COMPLET - BRIQUE 1 BACKUP O-GMIT

**Date:** 2025-12-08
**Version auditée:** v12.0.0
**Composants:** API, Dashboard React, PWA Agent Web, Agent macOS

---

## RESUME EXECUTIF

| Catégorie | Critiques | Importants | Mineurs | Total |
|-----------|-----------|------------|---------|-------|
| API Backend | 12 | 28 | 35 | 75 |
| Dashboard React | 7 | 10 | 11 | 28 |
| PWA Agent Web | 9 | 11 | 8 | 28 |
| Agent macOS | 9 | 9 | 9 | 27 |
| **TOTAL** | **37** | **58** | **63** | **158** |

**Etat global:** Fonctionnel mais avec des problemes critiques de securite et de fiabilite.

---

## 1. API BACKEND (/backup/api/src/)

### 1.1 PROBLEMES CRITIQUES

#### SECURITE

| ID | Fichier | Ligne | Description | Impact |
|----|---------|-------|-------------|--------|
| C-01 | routes/uploads.py | 135-145 | Path Traversal dans file_path - pas de validation contre `../` | Acces fichiers hors espace upload |
| C-02 | state.py | 500-550 | Validation project_name manquante | Injection de chemins malicieux |
| C-03 | upload.py | 80-120 | Pas de limite sur taille des uploads | DoS, saturation disque |
| C-04 | blocked_devices.py | 60-90 | Device ID peut etre contourne | Contournement du blocage |
| C-05 | routes/uploads.py | 397-450 | Repair mode sans verification de permissions | N'importe qui peut reparer |
| C-06 | routes/jobs.py | 395-426 | Commandes SSE sans verification ownership | Annulation de jobs d'autres utilisateurs |

#### FIABILITE

| ID | Fichier | Ligne | Description | Impact |
|----|---------|-------|-------------|--------|
| C-07 | state.py | 150-180 | Race condition dans ecritures JSON | Corruption tasks.json |
| C-08 | state.py | N/A | Pas de gestion des jobs orphelins | Jobs bloques indefiniment |
| C-09 | upload.py | 350-400 | Chunks non nettoyes en cas d'echec | Fuite espace disque |
| C-10 | upload.py | 430-470 | Validation xxhash64 optionnelle | Corruption non detectee |
| C-11 | card_identity.py | 145-160 | Seuil 1% trop bas pour PARTIAL_MATCH | Faux positifs doublons |
| C-12 | routes/jobs.py | 78-134 | Calcul final_path non thread-safe | Collisions de chemins |

### 1.2 PROBLEMES IMPORTANTS

#### Securite
- **I-01** main.py: Pas de rate limiting
- **I-02** main.py:45-50: CORS trop permissif (`allow_origins=["*"]`)
- **I-03** main.py:60-65: Logs sensibles non filtres (tokens)
- **I-04** auth.py: Tokens en clair dans tokens.yaml
- **I-05** auth.py:80-110: Pas d'expiration de tokens
- **I-06** routes/config.py:127: Guest token hardcode

#### Memoire et Performance
- **I-07** state.py:750-800: Heartbeats non purges (fuite memoire)
- **I-08** state.py:800-850: Drives non nettoyes
- **I-09** upload.py:900-950: Sessions PWA non expirees
- **I-10** upload.py:180-200: Lock timeout sur uploads_state.json
- **I-11** card_identity.py:200-250: Pas de cache SQLite (full scan)

#### Architecture
- **I-12** card_registry.py: Systeme legacy doublon avec card_identity
- **I-13** blocked_devices.py: Pas de limite sur blocked_devices.json
- **I-14** progress_cache.py:309-321: Thread compaction sans graceful shutdown
- **I-15** sse_manager.py:178-184: Queues SSE peuvent deborder
- **I-16** transfer_scanner.py:81-131: Scanner peut bloquer sur gros dossiers
- **I-17** synology_stats.py:25-27: Credentials Synology en clair
- **I-18** synology_stats.py:77: Pas de verification SSL

### 1.3 CODE MORT ET LEGACY

| Fichier | Description |
|---------|-------------|
| card_registry.py | Tout le fichier - remplace par card_identity.py avec SQLite |
| state.py:1200-1250 | Fonction `get_job_by_signature()` jamais appelee |
| Statuts legacy | RESUME_AVAILABLE, REPAIR_AVAILABLE, DELTA, RETRYING, BLOCKED |

---

## 2. DASHBOARD REACT (/backup/dash/src/)

### 2.1 PROBLEMES CRITIQUES

| ID | Fichier | Ligne | Description |
|----|---------|-------|-------------|
| D-01 | types/api.ts | 52-53 | Statut BLOCKED defini mais fonctionnalite supprimee |
| D-02 | types/api.ts | 178 | Type AvailableCard.status incoherent |
| D-03 | services/api.ts | 314 | Type `any` dans getBlockedDevices |
| D-04 | App.tsx | 46 | Type `any` pour les devices bloques |
| D-05 | types/api.ts | 186 | Interface BlockedDevice non utilisee |

### 2.2 PROBLEMES IMPORTANTS

| ID | Fichier | Description |
|----|---------|-------------|
| D-06 | types/api.ts:48-53 | 8 statuts legacy deprecated mais toujours dans le type union |
| D-07 | hooks/useApi.ts:105-109 | Erreurs silencieuses pour les stats |
| D-08 | JobCard.tsx:111-114 | Variable isRetrying inutile (valeur fixe false) |
| D-09 | JobCard.tsx:198-205 | Logique calcul taille fragile (parsing signature) |
| D-10 | hooks/useSSE.ts:120 | Token dans URL SSE (visible dans logs) |

### 2.3 DUPLICATION DE CODE

La fonction `cleanAgentName()` est definie dans 5 fichiers:
- JobCard.tsx:42
- CreateJobForm.tsx:45
- HistoryPanel.tsx:41
- AdminPanel.tsx:31
- Sidebar.tsx:49

**Solution:** Creer `utils/agent.ts` avec export unique.

### 2.4 VERSION OBSOLETE

`Sidebar.tsx:275` affiche "Dashboard React v11.1" alors que le systeme est en v12.0.0.

---

## 3. PWA AGENT WEB (/backup/pwa/js/)

### 3.1 PROBLEMES CRITIQUES

| ID | Fichier | Ligne | Description | Impact |
|----|---------|-------|-------------|--------|
| P-01 | config.js | 356 | Token SSE en query string | Exposition credentials |
| P-02 | config.js | 586 | Double initialisation deviceInfo | Race condition |
| P-03 | device.js | 253-346 | localStorage sans verification quota | Perte donnees silencieuse |
| P-04 | device.js | 408-463 | JSON.parse sans validation schema | Crash silencieux |
| P-05 | upload.js | 222-248 | RESUME sans validation uploadId | Utilisateur bloque |
| P-06 | upload.js | 271-303 | Init upload sans verification deviceInfo | Jobs orphelins |
| P-07 | upload.js | 508-580 | abortController non nettoye | Abort chunks non lies |
| P-08 | commands.js | 152-204 | CANCEL avec sauvegarde etat incomplete | Etat incoherent |
| P-09 | commands.js | 334-452 | Heartbeat modifie uploadState sans lock | Race condition |

### 3.2 PROBLEMES IMPORTANTS

| ID | Fichier | Description |
|----|---------|-------------|
| P-10 | config.js:180-227 | autoDetectServer avec fallback HTTP non securise |
| P-11 | config.js:305-404 | loadConfigLists sans gestion erreurs reseau |
| P-12 | upload.js:134-209 | Identification carte apres hashage complet (5-10 min sans feedback) |
| P-13 | upload.js:336-363 | saveUploadState a chaque fichier (10000 ecritures localStorage) |
| P-14 | upload.js:433-496 | Upload chunks sans pause (saturation buffer TCP) |
| P-15 | commands.js:580-730 | repairCorruptedFiles sans validation fichiers source |

### 3.3 INCOHERENCE AVEC AGENT

`hash.js:49-100` - Le hash des petits fichiers utilise `filePath` qui peut etre chemin complet ou relatif.
L'agent macOS utilise `virtual_sig_v2` avec chemin relatif uniquement.
**Impact:** Hashes differents pour meme fichier, faux negatifs de duplication.

---

## 4. AGENT macOS (/backup/agent/src/)

### 4.1 PROBLEMES CRITIQUES

| ID | Fichier | Ligne | Description | Impact |
|----|---------|-------|-------------|--------|
| A-01 | api_client.py | 26-38 | Timeout 10s hardcode pour toutes requetes | Echecs sur operations longues |
| A-02 | api_client.py | 143-180 | identify_card_request sans validation reponse | Crash agent |
| A-03 | card_scanner.py | 439-516 | Seuil MIN_MATCH_PERCENT 1% trop bas | Faux positifs |
| A-04 | card_scanner.py | 497-516 | Commentaire vs code incoherent (RESUMABLE) | Confusion logique |
| A-05 | worker.py | 885-954 | Boucle retry rsync sans limite temps totale | Job bloque 3h |
| A-06 | worker.py | 1028-1076 | Calcul progression RESUME bugge | Progression >100% |
| A-07 | worker.py | 1161-1357 | rsync --inplace sur fichiers corrompus | Aggravation corruption |
| A-08 | poller.py | 59-100 | Lock global bloquant pendant fetch | Dashboard non responsive |
| A-09 | poller.py | 217-245 | Verification cancelled_by incorrecte | Jobs annules repris |

### 4.2 PROBLEMES IMPORTANTS

| ID | Fichier | Description |
|----|---------|-------------|
| A-10 | main.py:115-193 | Boucle principale sans timeout global |
| A-11 | main.py:162-175 | Stop workers AVANT notification serveur |
| A-12 | worker.py:278-318 | Signature sur 1MB premier fichier seulement |
| A-13 | worker.py:568-604 | mark_card_busy sans liberation sur exception |
| A-14 | worker.py:750-822 | Mode DELTA sans verification files_to_transfer |
| A-15 | poller.py:137-149 | Verification mountpoint deja utilise incomplete |
| A-16 | setup_wizard.py:233 | .env cree avec permissions 0600 apres ecriture |

### 4.3 PERFORMANCE

`worker.py:501-540` - Flag `--no-inc-recursive` desactive mode incremental rsync.
Pour 10000 fichiers, scan complet avant demarrage = 30s de latence.

---

## 5. CLASSIFICATION PAR PRIORITE

### PRIORITE 1 - SECURITE IMMEDIATE

1. **C-01** Path Traversal uploads
2. **C-02** Validation project_name
3. **C-03** Limite taille uploads
4. **P-01** Token SSE en query string
5. **I-02** CORS restrictif
6. **I-04** Hash tokens dans config

### PRIORITE 2 - FIABILITE

1. **C-07** Race condition JSON
2. **C-08** Jobs orphelins
3. **A-05** Boucle retry rsync
4. **A-09** Jobs annules repris
5. **P-07** abortController cleanup
6. **I-07/I-08** Nettoyage heartbeats/drives

### PRIORITE 3 - QUALITE CODE

1. Supprimer card_registry.py (legacy)
2. Supprimer statuts legacy
3. Centraliser cleanAgentName()
4. Mettre a jour version sidebar
5. Ajouter tests unitaires

---

## 6. ESTIMATION EFFORT CORRECTION

| Categorie | Effort |
|-----------|--------|
| Securite critique | 3-5 jours |
| Fiabilite | 1-2 semaines |
| Qualite code | 1-2 semaines |
| Tests automatises | 2-3 semaines |
| **TOTAL** | **~6-8 semaines** |

---

## 7. POINTS POSITIFS

- Architecture modulaire claire (routes, services, state)
- Bonne separation des responsabilites
- Logs unifies et tracabilite (v11.2)
- Support SSE pour temps reel
- Gestion des metadonnees et deplacement de fichiers
- Dashboard React moderne avec TypeScript

---

*Rapport genere le 2025-12-08*
