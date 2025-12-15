# AUDIT COMPLET - BRIQUE 2 PREP O-GMIT

**Date:** 2025-12-08
**Version auditee:** v12.0.0
**Composants:** API, Dashboard React, Worker FFmpeg, Pipeline

---

## RESUME EXECUTIF

| Categorie | Critiques | Importants | Mineurs | Total |
|-----------|-----------|------------|---------|-------|
| API Backend | 15 | 8 | 12 | 35 |
| Dashboard React | 12 | 8 | 6 | 26 |
| Worker/Pipeline | 5 | 4 | 3 | 12 |
| **TOTAL** | **32** | **20** | **21** | **73** |

**Etat global:** NON FONCTIONNEL - Le dashboard ne peut pas communiquer avec l'API car les endpoints n'existent pas.

---

## 1. API BACKEND (/prep/api/src/)

### 1.1 PROBLEMES CRITIQUES - ENDPOINTS MANQUANTS

**C'est la cause principale du dysfonctionnement du dashboard.**

| ID | Endpoint attendu par Dashboard | Status API | Impact |
|----|--------------------------------|------------|--------|
| P-01 | `POST /api/tasks/{id}/classify` | N'EXISTE PAS | Bouton "Classifier" ne fait rien |
| P-02 | `POST /api/tasks/{id}/extract` | N'EXISTE PAS | Extraction impossible |
| P-03 | `POST /api/tasks/{id}/proxy/start` | N'EXISTE PAS | Generation proxies impossible |
| P-04 | `POST /api/tasks/{id}/pause` | N'EXISTE PAS | Pause impossible |
| P-05 | `POST /api/tasks/{id}/resume` | N'EXISTE PAS | Reprise impossible |
| P-06 | `GET /api/stats` | STRUCTURE DIFFERENTE | Stats mal affichees |

### 1.2 PROBLEMES CRITIQUES - PIPELINE

| ID | Fichier | Ligne | Description | Impact |
|----|---------|-------|-------------|--------|
| P-07 | main.py | 89-95 | `run_pipeline()` async passe a `background_tasks.add_task()` mais jamais await | Taches restent PENDING indefiniment |
| P-08 | main.py | 156-180 | Pas de verrou sur pipeline_running | Race condition si 2 syncs simultanes |
| P-09 | database.py | 45-60 | `created_at` stocke en ISO string | Dashboard attend timestamp Unix |
| P-10 | database.py | 112-130 | `update_task()` n'enregistre pas tous les champs | Metadonnees perdues |

### 1.3 PROBLEMES CRITIQUES - TYPES ET DONNEES

| ID | Fichier | Description | Impact |
|----|---------|-------------|--------|
| P-11 | database.py | Champ `operator_name` en base | Dashboard utilise `cadreur` |
| P-12 | database.py | Champ `rush_count` en base | Dashboard utilise `rush_files` |
| P-13 | database.py | Champ `total_size` peut etre NULL | `formatBytes(undefined)` = "undefined o" |
| P-14 | main.py:GET /api/stats | Retourne `{tasks_count, pending, ...}` | Dashboard attend `{storage: {...}, files: {...}}` |
| P-15 | brique1_sync.py | `source_path` peut utiliser `final_path` ou `destination_path` | Chemins incoherents |

### 1.4 PROBLEMES IMPORTANTS

| ID | Fichier | Description |
|----|---------|-------------|
| P-16 | main.py | Pas de validation des chemins source_path (path traversal possible) |
| P-17 | main.py | CORS `allow_origins=["*"]` trop permissif |
| P-18 | brique1_sync.py | Token API en clair dans variables d'environnement |
| P-19 | database.py | Pas d'index sur `status` dans SQLite (performances) |
| P-20 | proxy_generator.py | Pas de limite sur taille fichier input |
| P-21 | proxy_generator.py | FFmpeg sans timeout (fichier corrompu = process bloque) |
| P-22 | webhook.py | Webhook vers Brique 1 sans retry en cas d'echec |
| P-23 | main.py | Logs sensibles non filtres |

### 1.5 CODE MORT ET INCONSISTANCES

| Fichier | Description |
|---------|-------------|
| main.py | Route `/api/tasks/{id}/classify` commentee mais jamais implementee |
| database.py | Fonction `get_tasks_by_status()` jamais appelee |
| pipeline.py | Variable `BATCH_SIZE` definie mais non utilisee |

---

## 2. DASHBOARD REACT (/prep/dash/src/)

### 2.1 PROBLEMES CRITIQUES - AFFICHAGE

| ID | Fichier | Ligne | Probleme | Symptome visible |
|----|---------|-------|----------|------------------|
| D-01 | utils/format.ts | 12 | `formatDate(ts)` fait `ts * 1000` | "Invalid Date" (car ts est ISO string) |
| D-02 | utils/format.ts | 25 | `formatBytes(undefined)` non gere | "undefined o" |
| D-03 | components/TaskCard.tsx | 45 | Utilise `task.cadreur` | "Sans nom" (champ = `operator_name`) |
| D-04 | components/TaskCard.tsx | 52 | Utilise `task.rush_files` | "0 fichiers" (champ = `rush_count`) |
| D-05 | components/TaskCard.tsx | 58 | Utilise `task.total_size` | "undefined o" si NULL |

### 2.2 PROBLEMES CRITIQUES - APPELS API

| ID | Fichier | Ligne | Description | Impact |
|----|---------|-------|-------------|--------|
| D-06 | services/api.ts | 78 | `classifyTask()` appelle `/api/tasks/{id}/classify` | Endpoint n'existe pas |
| D-07 | services/api.ts | 89 | `extractTask()` appelle `/api/tasks/{id}/extract` | Endpoint n'existe pas |
| D-08 | services/api.ts | 101 | `startProxy()` appelle `/api/tasks/{id}/proxy/start` | Endpoint n'existe pas |
| D-09 | services/api.ts | 45 | `getStats()` attend structure differente | Stats incorrectes ou erreur |
| D-10 | hooks/useApi.ts | 67 | Erreurs silencieuses (catch vide) | Aucun feedback utilisateur |

### 2.3 PROBLEMES CRITIQUES - CONFIGURATION

| ID | Fichier | Description | Impact |
|----|---------|-------------|--------|
| D-11 | vite.config.ts | Proxy target `localhost:9002` | Ne fonctionne pas en Docker |
| D-12 | types/task.ts | Interface Task non synchronisee avec API | TypeScript ne protege pas |

### 2.4 PROBLEMES IMPORTANTS

| ID | Fichier | Description |
|----|---------|-------------|
| D-13 | App.tsx | Polling toutes les 5s meme si pas de taches actives |
| D-14 | components/Sidebar.tsx | Version hardcodee "v11.0" (devrait etre v12.0.0) |
| D-15 | hooks/useSSE.ts | SSE non implemente (TODO dans code) |
| D-16 | services/api.ts | Pas de gestion du timeout reseau |
| D-17 | components/TaskList.tsx | Pas de pagination (performance avec beaucoup de taches) |
| D-18 | utils/format.ts | Pas de gestion timezone |

### 2.5 DUPLICATION DE CODE

Les fonctions suivantes sont dupliquees entre Dashboard Backup et Dashboard Prep:
- `formatBytes()` - 2 implementations differentes
- `formatDate()` - 2 implementations differentes
- `cleanAgentName()` - existe dans Backup, absente dans Prep

---

## 3. WORKER ET PIPELINE (/prep/worker/)

### 3.1 PROBLEMES CRITIQUES

| ID | Fichier | Description | Impact |
|----|---------|-------------|--------|
| W-01 | proxy_generator.py | FFmpeg sans `-y` flag | Bloque si fichier existe |
| W-02 | proxy_generator.py | Pas de verification espace disque | Echec silencieux |
| W-03 | pipeline.py | Exception non catchee dans boucle principale | Worker crash |
| W-04 | pipeline.py | Pas de heartbeat vers API | Tache bloquee sans detection |
| W-05 | metadata_extractor.py | ffprobe sans timeout | Process zombie possible |

### 3.2 PROBLEMES IMPORTANTS

| ID | Fichier | Description |
|----|---------|-------------|
| W-06 | proxy_generator.py | Preset `ultrafast` = qualite basse |
| W-07 | pipeline.py | Pas de reprise apres crash (taches perdues) |
| W-08 | deep_hash.py | Hash sur premiers 10MB seulement (faux positifs possibles) |
| W-09 | classifier.py | Regles hardcodees (pas configurable) |

---

## 4. ANALYSE DES CAUSES RACINES

### 4.1 Pourquoi le Dashboard ne fonctionne pas

```
SYMPTOME: "Invalid Date"
CAUSE: formatDate() multiplie par 1000 (attend Unix timestamp)
       mais database.py stocke des ISO strings
SOLUTION: Modifier formatDate() pour detecter le type

SYMPTOME: "undefined o" pour les tailles
CAUSE: formatBytes() ne gere pas undefined/null
       et task.total_size peut etre NULL en base
SOLUTION: Ajouter guard `if (!bytes) return "0 o"`

SYMPTOME: "Sans nom" pour le cadreur
CAUSE: Dashboard utilise task.cadreur
       API renvoie task.operator_name
SOLUTION: Aligner les noms de champs

SYMPTOME: Bouton "Classifier" ne fait rien
CAUSE: Appelle POST /api/tasks/{id}/classify
       Endpoint n'existe pas dans main.py
SOLUTION: Implementer l'endpoint ou supprimer le bouton

SYMPTOME: Taches restent en PENDING
CAUSE: run_pipeline() est async mais passe a background_tasks
       sans await, donc ne demarre jamais
SOLUTION: Utiliser asyncio.create_task() ou implementer correctement
```

### 4.2 Mismatch Types Frontend/Backend

| Frontend (TypeScript) | Backend (Python) | Base (SQLite) |
|-----------------------|------------------|---------------|
| `cadreur: string` | `operator_name` | `operator_name TEXT` |
| `rush_files: number` | `rush_count` | `rush_count INTEGER` |
| `created_at: number` | `created_at` (ISO) | `created_at TEXT` |
| `total_size: number` | `total_size` | `total_size INTEGER NULL` |

---

## 5. CLASSIFICATION PAR PRIORITE

### PRIORITE 1 - BLOQUANT (A corriger immediatement)

1. **P-07** Pipeline async non await - taches ne demarrent jamais
2. **D-01** formatDate() - "Invalid Date"
3. **D-03/D-04** Noms de champs incorrects - donnees non affichees
4. **D-02/D-05** formatBytes() sans guard - "undefined o"
5. **P-01 a P-05** Endpoints manquants - boutons non fonctionnels

### PRIORITE 2 - FONCTIONNALITE

1. **P-09** Alignement types timestamps
2. **P-11/P-12** Alignement noms de champs API/Frontend
3. **D-11** Vite proxy configuration
4. **W-03** Exception handling worker
5. **P-14** Structure stats coherente

### PRIORITE 3 - SECURITE

1. **P-16** Path traversal validation
2. **P-17** CORS restrictif
3. **P-18** Tokens securises

### PRIORITE 4 - QUALITE

1. Supprimer code mort
2. Ajouter tests unitaires
3. Factoriser code duplique
4. Documentation API (OpenAPI)

---

## 6. PLAN DE CORRECTION SUGGERE

### Phase 1 - Rendre le Dashboard fonctionnel (Urgent)

```python
# 1. Fix formatDate dans utils/format.ts
export const formatDate = (value: string | number): string => {
  if (!value) return '-';
  const date = typeof value === 'number'
    ? new Date(value * 1000)
    : new Date(value);
  return date.toLocaleString('fr-FR');
};

# 2. Fix formatBytes
export const formatBytes = (bytes?: number): string => {
  if (bytes === undefined || bytes === null) return '0 o';
  // ... reste du code
};

# 3. Fix noms de champs dans TaskCard.tsx
const operator = task.operator_name || task.cadreur || 'Sans nom';
const rushCount = task.rush_count || task.rush_files || 0;
```

### Phase 2 - Implementer endpoints manquants

```python
# Dans main.py - ajouter les routes
@app.post("/api/tasks/{task_id}/classify")
async def classify_task(task_id: str):
    # Implementer classification
    pass

@app.post("/api/tasks/{task_id}/proxy/start")
async def start_proxy(task_id: str, background_tasks: BackgroundTasks):
    # Implementer generation proxy
    pass
```

### Phase 3 - Corriger le pipeline

```python
# Fix run_pipeline - utiliser asyncio.create_task
import asyncio

async def sync_and_process():
    # ...
    if not pipeline_running:
        asyncio.create_task(run_pipeline())  # Pas background_tasks
```

---

## 7. POINTS POSITIFS

- Architecture modulaire (separation API/Worker/Dashboard)
- Utilisation de FastAPI moderne
- Base SQLite pour persistance
- Support webhook pour communication inter-briques
- FFmpeg pour generation proxies
- Deep hash pour deduplication

---

*Rapport genere le 2025-12-08*
