# Architecture Communication et Analyse de Charge O-GMIT

**Version:** 1.0
**Date:** 2025-12-05
**Auteur:** Claude Code (audit technique)
**Statut:** Document de référence pour optimisations futures

---

## Table des matières

1. [Résumé exécutif](#1-résumé-exécutif)
2. [Architecture actuelle par client](#2-architecture-actuelle-par-client)
3. [Analyse des flux de données](#3-analyse-des-flux-de-données)
4. [Problèmes identifiés](#4-problèmes-identifiés)
5. [Estimation de charge en production](#5-estimation-de-charge-en-production)
6. [Limites et seuils critiques](#6-limites-et-seuils-critiques)
7. [Optimisations recommandées](#7-optimisations-recommandées)
8. [Plan d'implémentation](#8-plan-dimplémentation)

---

## 1. Résumé exécutif

### Contexte

O-GMIT utilise une architecture hybride **SSE (Server-Sent Events) + HTTP Polling** pour la communication entre les clients (Dashboard, PWA, Agent macOS) et le serveur API.

### Constat principal

| Client | SSE implémenté | SSE utilisé | Efficacité |
|--------|----------------|-------------|------------|
| Dashboard React | ✅ | ✅ | Optimale |
| PWA Agent Web | ✅ | ✅ | **Sous-optimale** (doublons) |
| Agent macOS | ✅ | ❌ | **Non utilisé** |

### Impact pour la production

- **Charge actuelle supportable** : ~10 req/sec pour 20 agents web + 3 agents macOS
- **Doublon identifié** : La PWA fait 2 requêtes parallèles (sync + heartbeat) qui pourraient être fusionnées
- **Potentiel inexploité** : L'agent macOS a un client SSE prêt mais non intégré

---

## 2. Architecture actuelle par client

### 2.1 Dashboard React

```
┌─────────────────────────────────────────────────────────────────────┐
│                        DASHBOARD REACT                               │
├─────────────────────────────────────────────────────────────────────┤
│                                                                      │
│  useSSE.ts                          useApi.ts                        │
│  ┌──────────────────┐               ┌──────────────────┐            │
│  │ EventSource      │               │ fetchState()     │            │
│  │ /api/stream      │               │ /api/state       │            │
│  │                  │               │                  │            │
│  │ Événements:      │               │ Intervalle:      │            │
│  │ • job_progress   │               │ • 10s si SSE OK  │            │
│  │ • job_updated    │               │ • 2s si SSE KO   │            │
│  │ • job_created    │               │                  │            │
│  │ • job_deleted    │               │                  │            │
│  │ • ping (30s)     │               │                  │            │
│  └────────┬─────────┘               └────────┬─────────┘            │
│           │                                  │                       │
│           │ Push (temps réel)                │ Pull (backup/sync)    │
│           │                                  │                       │
│           └──────────────┬───────────────────┘                       │
│                          ▼                                           │
│                   État React unifié                                  │
│                                                                      │
└─────────────────────────────────────────────────────────────────────┘

Fichiers: dashboard/src/hooks/useSSE.ts, dashboard/src/hooks/useApi.ts
```

**Fonctionnement:**
1. SSE établit une connexion persistante pour recevoir les updates en push
2. HTTP polling toutes les 10s sert de "sanity check" pour s'assurer que l'état est synchronisé
3. Si SSE se déconnecte, le polling passe à 2s (mode dégradé)

**Verdict: Architecture optimale, pas de doublon**

---

### 2.2 PWA Agent Web

```
┌─────────────────────────────────────────────────────────────────────┐
│                          PWA AGENT WEB                               │
├─────────────────────────────────────────────────────────────────────┤
│                                                                      │
│  http.js              commands.js              commands.js           │
│  ┌────────────┐       ┌────────────┐          ┌────────────┐        │
│  │ SSE        │       │ Polling    │          │ Heartbeat  │        │
│  │ /api/stream│       │ interval   │          │ /api/pwa/  │        │
│  │            │       │            │          │ heartbeat  │        │
│  │ Reçoit:    │       │ Envoie:    │          │            │        │
│  │ • command  │       │ • status   │          │ Envoie:    │        │
│  │            │       │ • progress │          │ • présence │        │
│  │            │       │ • speed    │          │ • device_id│        │
│  │            │       │ • eta      │          │            │        │
│  └─────┬──────┘       └─────┬──────┘          └─────┬──────┘        │
│        │                    │                       │                │
│        │ Push               │ POST toutes           │ POST toutes    │
│        │ (commandes)        │ les 5s (SSE OK)       │ les 5s         │
│        │                    │ les 1.5s (SSE KO)     │                │
│        │                    │                       │                │
│  ┌─────▼────────────────────▼───────────────────────▼──────────┐    │
│  │                                                              │    │
│  │  ⚠️ PROBLÈME: 2 requêtes parallèles toutes les 5 secondes   │    │
│  │                                                              │    │
│  │  1. syncStatusToServer('RUNNING', true)                      │    │
│  │     → POST /api/uploads/{id}/update-status                   │    │
│  │     → Body: {status, progress, speed, eta}                   │    │
│  │                                                              │    │
│  │  2. sendPwaHeartbeat()                                       │    │
│  │     → POST /api/pwa/heartbeat                                │    │
│  │     → Body: {} (juste présence)                              │    │
│  │                                                              │    │
│  │  Ces 2 appels POURRAIENT être fusionnés en 1 seul           │    │
│  │                                                              │    │
│  └──────────────────────────────────────────────────────────────┘    │
│                                                                      │
└─────────────────────────────────────────────────────────────────────┘

Fichiers: pwa/js/http.js, pwa/js/commands.js (lignes 31-60, 335-461)
```

**Code problématique (commands.js:31-41):**
```javascript
uploadState.pollingInterval = setInterval(async () => {
    if (!uploadState.uploadId) return;

    try {
        // ⚠️ Exécuté À CHAQUE intervalle, même si SSE connecté
        if (uploadState.isUploading && !uploadState.isPaused) {
            syncStatusToServer('RUNNING', true);  // POST #1
        }

        // Le check SSE arrive APRÈS l'envoi des métriques
        if (OGMIT.sseConnected) return;

        // ... polling commandes (skip si SSE OK)
    }
}, OGMIT.sseConnected ? 5000 : 1500);
```

**Verdict: Doublon identifié - 2 POST/5s au lieu de 1**

---

### 2.3 Agent macOS

```
┌─────────────────────────────────────────────────────────────────────┐
│                         AGENT macOS                                  │
├─────────────────────────────────────────────────────────────────────┤
│                                                                      │
│  sse_client.py (EXISTE)           poller.py (UTILISÉ)               │
│  ┌────────────────────┐           ┌────────────────────┐            │
│  │                    │           │                    │            │
│  │  Client SSE prêt   │           │  Polling HTTP      │            │
│  │  mais NON IMPORTÉ  │           │  GET /api/state    │            │
│  │  dans main.py      │           │  Toutes les 2s     │            │
│  │                    │           │                    │            │
│  │  ❌ Non utilisé    │           │  ✅ Actif          │            │
│  │                    │           │                    │            │
│  └────────────────────┘           └─────────┬──────────┘            │
│                                             │                        │
│                                             │ GET /api/state         │
│                                             │ (état complet ~2-10 Ko)│
│                                             │                        │
│                                   ┌─────────▼──────────┐            │
│                                   │ Traitement local:  │            │
│                                   │ • Détection jobs   │            │
│                                   │ • Commandes        │            │
│                                   │ • Status workers   │            │
│                                   └────────────────────┘            │
│                                                                      │
│  AUSSI pendant transfert (worker.py):                               │
│  • update_job_status() → POST /api/jobs/update/{id}                 │
│  • Fréquence: ~1/sec (mise à jour progression rsync)                │
│                                                                      │
└─────────────────────────────────────────────────────────────────────┘

Fichiers:
- agent/src/modules/sse_client.py (existe, non utilisé)
- agent/src/modules/poller.py (polling actif)
- agent/src/main.py (n'importe pas sse_client)
```

**Verdict: Potentiel SSE inexploité, polling HTTP pur**

---

## 3. Analyse des flux de données

### 3.1 Matrice des endpoints utilisés

| Endpoint | Méthode | Dashboard | PWA | Agent macOS | Fréquence |
|----------|---------|-----------|-----|-------------|-----------|
| `/api/stream` | SSE | ✅ | ✅ | ❌ | Persistant |
| `/api/state` | GET | ✅ 10s | ❌ | ✅ 2s | Polling |
| `/api/uploads/{id}/status` | GET | ❌ | ✅ 1.5-5s | ❌ | Polling |
| `/api/uploads/{id}/update-status` | POST | ❌ | ✅ 5s | ❌ | Sync métriques |
| `/api/pwa/heartbeat` | POST | ❌ | ✅ 5s | ❌ | Présence |
| `/api/jobs/update/{id}` | POST | ❌ | ❌ | ✅ ~1s | Progress rsync |
| `/api/agent/drives` | POST | ❌ | ❌ | ✅ ~10s | Scan cartes |

### 3.2 Diagramme de séquence - Upload PWA

```
┌─────────┐          ┌─────────┐          ┌─────────┐
│   PWA   │          │   API   │          │Dashboard│
└────┬────┘          └────┬────┘          └────┬────┘
     │                    │                    │
     │ SSE /api/stream    │                    │
     │ ◄──────────────────┤                    │
     │                    │                    │
     │ POST /api/uploads/init                  │
     │ ──────────────────►│                    │
     │                    │ SSE: job_created   │
     │                    │ ──────────────────►│
     │                    │                    │
     ├────────────────────┼────────────────────┤
     │     BOUCLE UPLOAD (toutes les 5s)       │
     ├────────────────────┼────────────────────┤
     │                    │                    │
     │ POST update-status │                    │
     │ ──────────────────►│                    │
     │                    │ SSE: job_progress  │
     │                    │ ──────────────────►│
     │                    │                    │
     │ POST heartbeat     │                    │
     │ ──────────────────►│ (pas de SSE)       │
     │                    │                    │
     ├────────────────────┼────────────────────┤
     │     FIN BOUCLE - Répète toutes les 5s   │
     └────────────────────┴────────────────────┘
```

---

## 4. Problèmes identifiés

### 4.1 PROB-01: Double requête PWA (sync + heartbeat)

**Gravité:** Moyenne
**Impact:** Doublement du trafic PWA

**Description:**
La PWA envoie deux requêtes HTTP distinctes toutes les 5 secondes pendant un upload:
1. `syncStatusToServer()` → POST `/api/uploads/{id}/update-status`
2. `sendPwaHeartbeat()` → POST `/api/pwa/heartbeat`

**Ces deux appels servent des objectifs qui pourraient être combinés:**
- Sync: Informer le serveur de la progression
- Heartbeat: Informer le serveur que l'agent est vivant

**Localisation:**
- `pwa/js/commands.js` lignes 31-60 (polling avec sync)
- `pwa/js/commands.js` lignes 335-461 (heartbeat)

---

### 4.2 PROB-02: SSE non utilisé par l'Agent macOS

**Gravité:** Faible
**Impact:** Latence commandes plus élevée (2s vs instantané)

**Description:**
Le fichier `agent/src/modules/sse_client.py` implémente un client SSE complet, mais il n'est jamais importé ni utilisé dans `main.py`. L'agent fait donc du polling HTTP pur toutes les 2 secondes.

**Conséquence:**
- Une commande PAUSE/CANCEL met jusqu'à 2s pour être reçue
- Avec SSE, ce serait instantané (<100ms)

**Localisation:**
- `agent/src/modules/sse_client.py` (implémentation complète)
- `agent/src/main.py` (n'importe pas sse_client)

---

### 4.3 PROB-03: Intervalle polling PWA non adaptatif après init

**Gravité:** Faible
**Impact:** Complexité inutile

**Description:**
L'intervalle du polling PWA est calculé une seule fois au démarrage de `setInterval()`:
```javascript
}, OGMIT.sseConnected ? 5000 : 1500);
```

Si SSE se connecte/déconnecte pendant l'upload, l'intervalle ne change pas dynamiquement.

---

## 5. Estimation de charge en production

### 5.1 Paramètres de production

| Paramètre | Valeur |
|-----------|--------|
| Durée événement | 10 jours |
| Agents macOS | 3 |
| Agents Web simultanés max | 20 |
| Dashboard | 1-2 instances |

### 5.2 Calcul du trafic HTTP

#### Situation actuelle (avec doublons)

| Source | Calcul | Req/min |
|--------|--------|---------|
| Dashboard HTTP sync | 1 × 6 req/min | 6 |
| Agent macOS polling | 3 × 30 req/min | 90 |
| Agent macOS progress | 3 × 60 req/min (pendant transfert) | 180 |
| PWA sync métriques | 20 × 12 req/min | 240 |
| PWA heartbeat | 20 × 12 req/min | 240 |
| **TOTAL PEAK** | | **756 req/min** |

**Soit ~12.6 req/sec en pic**

#### Après optimisation (fusion sync+heartbeat PWA)

| Source | Calcul | Req/min |
|--------|--------|---------|
| Dashboard HTTP sync | 1 × 6 req/min | 6 |
| Agent macOS polling | 3 × 30 req/min | 90 |
| Agent macOS progress | 3 × 60 req/min | 180 |
| PWA sync+heartbeat fusionné | 20 × 12 req/min | 240 |
| **TOTAL PEAK** | | **516 req/min** |

**Soit ~8.6 req/sec en pic (-32%)**

### 5.3 Calcul de la bande passante

| Flux | Taille | Fréquence | Bande passante |
|------|--------|-----------|----------------|
| GET /api/state (macOS) | ~5 Ko | 90/min | 450 Ko/min |
| POST update-status (PWA) | ~0.5 Ko | 240/min | 120 Ko/min |
| POST heartbeat (PWA) | ~0.2 Ko | 240/min | 48 Ko/min |
| SSE events | ~0.5 Ko | ~100/min | 50 Ko/min |
| **TOTAL** | | | **~670 Ko/min** |

**Soit ~11 Ko/sec - Négligeable comparé aux transferts de données (~700 Mo/s)**

---

## 6. Limites et seuils critiques

### 6.1 Capacité du serveur NAS Synology

| Ressource | Limite estimée | Usage actuel | Marge |
|-----------|----------------|--------------|-------|
| Requêtes HTTP/sec | ~100-200 | ~13 | **10x** |
| Connexions SSE simultanées | ~500 | ~25 | **20x** |
| CPU (traitement requêtes) | 100% | ~5-10% | **10x** |
| RAM (état en mémoire) | 2 Go | ~50 Mo | **40x** |

### 6.2 Points de rupture théoriques

| Scénario | Limite atteinte | Symptôme |
|----------|-----------------|----------|
| >100 agents web simultanés | CPU API saturé | Latence >1s |
| >500 connexions SSE | Limite fd Linux | Échec nouvelles connexions |
| >1000 jobs dans tasks.json | Parsing lent | Latence polling >500ms |
| >10000 fichiers/carte | Scan manifeste lent | Upload init >30s |

### 6.3 Verdict pour la production prévue

```
Configuration: 3 macOS + 20 PWA + 1 Dashboard
Charge: ~13 req/sec, ~11 Ko/sec
Capacité: ~100-200 req/sec

MARGE DE SÉCURITÉ: ~10x
VERDICT: ✅ AUCUN RISQUE
```

---

## 7. Optimisations recommandées

### 7.1 OPT-01: Fusionner sync et heartbeat PWA

**Priorité:** P2 (post-production)
**Gain:** -32% requêtes PWA
**Complexité:** Faible

**Implémentation:**

1. Créer un nouvel endpoint `/api/pwa/sync` qui accepte:
```json
{
  "upload_id": "upl_xxx",
  "status": "RUNNING",
  "progress": 45,
  "speed": "125.5 Mo/s",
  "eta": "2:30",
  "device_id": "fp_xxx"
}
```

2. Modifier `commands.js` pour remplacer les 2 appels par 1:
```javascript
// AVANT (2 appels)
syncStatusToServer('RUNNING', true);
sendPwaHeartbeat();

// APRÈS (1 appel)
syncWithHeartbeat('RUNNING', true);
```

3. L'API met à jour à la fois:
   - Le job (progress, speed, eta)
   - La session PWA (last_seen, device_id)

---

### 7.2 OPT-02: Activer SSE pour l'Agent macOS

**Priorité:** P3 (amélioration future)
**Gain:** Latence commandes instantanée
**Complexité:** Moyenne

**Implémentation:**

1. Importer et initialiser le SSE client dans `main.py`:
```python
from modules.sse_client import init_sse_client, get_sse_client

# Au démarrage
sse_client = init_sse_client(API_URL, API_TOKEN, AGENT_ID)
```

2. Dans la boucle principale, vérifier les commandes SSE:
```python
# En plus du polling
cmd = sse_client.get_command() if sse_client else None
if cmd:
    await handle_sse_command(cmd)
```

3. Réduire la fréquence du polling HTTP (2s → 10s) car les commandes arrivent via SSE.

---

### 7.3 OPT-03: Polling adaptatif dynamique PWA

**Priorité:** P4 (nice to have)
**Gain:** Meilleure réactivité si SSE tombe
**Complexité:** Faible

**Implémentation:**

Utiliser un intervalle dynamique qui se réajuste:
```javascript
function adjustPollingInterval() {
    const newInterval = OGMIT.sseConnected ? 5000 : 1500;
    if (currentInterval !== newInterval) {
        clearInterval(uploadState.pollingInterval);
        uploadState.pollingInterval = setInterval(pollServer, newInterval);
        currentInterval = newInterval;
    }
}
```

---

### 7.4 OPT-04: Compression gzip pour /api/state

**Priorité:** P4 (nice to have)
**Gain:** -70% bande passante pour gros états
**Complexité:** Très faible

**Implémentation:**

Déjà supporté par FastAPI/uvicorn, vérifier que c'est activé:
```python
# main.py
from fastapi.middleware.gzip import GZipMiddleware
app.add_middleware(GZipMiddleware, minimum_size=1000)
```

---

## 8. Plan d'implémentation

### Phase 1: Production immédiate (pas de changement)

L'architecture actuelle est **suffisante** pour la production prévue.
Aucune modification n'est requise avant l'événement.

### Phase 2: Post-production (v11.6 ou v12)

| ID | Optimisation | Effort | Impact |
|----|--------------|--------|--------|
| OPT-01 | Fusion sync+heartbeat PWA | 2-4h | -32% req PWA |
| OPT-02 | SSE Agent macOS | 4-8h | Latence cmds |
| OPT-03 | Polling adaptatif PWA | 1-2h | Réactivité |
| OPT-04 | Gzip /api/state | 0.5h | Bande passante |

### Ordre recommandé

1. **OPT-01** en premier (meilleur ratio effort/gain)
2. **OPT-04** (trivial à activer)
3. **OPT-02** si latence commandes devient un problème
4. **OPT-03** si SSE instable en production

---

## Annexe A: Commandes de diagnostic

### Vérifier le nombre de requêtes en temps réel

```bash
# Sur le NAS, compter les requêtes/min
ssh nas-ogmit "sudo /usr/local/bin/docker logs ogmit-api-server --since 1m 2>&1 | grep -c 'HTTP'"
```

### Vérifier les connexions SSE actives

```bash
# Appeler l'endpoint de stats SSE
curl -H "X-API-Token: $TOKEN" http://192.168.1.200:9000/api/admin/sse-stats
```

### Mesurer la taille de /api/state

```bash
curl -s -H "X-API-Token: $TOKEN" http://192.168.1.200:9000/api/state | wc -c
```

---

## Annexe B: Références fichiers

| Composant | Fichier | Lignes clés |
|-----------|---------|-------------|
| Dashboard SSE | `dashboard/src/hooks/useSSE.ts` | 54-269 |
| Dashboard HTTP | `dashboard/src/hooks/useApi.ts` | 53-276 |
| PWA SSE | `pwa/js/http.js` | 95-212 |
| PWA Polling | `pwa/js/commands.js` | 21-63 |
| PWA Heartbeat | `pwa/js/commands.js` | 335-472 |
| PWA Sync | `pwa/js/commands.js` | 255-324 |
| Agent macOS SSE (non utilisé) | `agent/src/modules/sse_client.py` | 1-365 |
| Agent macOS Polling | `agent/src/modules/poller.py` | 59-245 |
| API SSE Manager | `api/src/sse_manager.py` | 1-457 |
| API Endpoint State | `api/src/routes/state.py` | 1-250 |

---

*Document généré par Claude Code - Audit architecture v11.5.4*
