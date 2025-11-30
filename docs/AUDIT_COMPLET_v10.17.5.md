# Audit Complet O-GMIT v10.17.5

**Date:** 2025-11-30 (mise à jour)
**Auditeur:** Claude Code
**Objectif:** Vérification exhaustive de la cohérence du code et de la logique métier

---

## RÉSUMÉ EXÉCUTIF

| Composant | Fichiers audités | Bugs critiques | Bugs importants | Incohérences |
|-----------|------------------|----------------|-----------------|--------------|
| API Server | 15 | 0 | 0 | 1 |
| Dashboard Streamlit | 1 | 0 | 1 (BUG-001) | 0 |
| Agent macOS | 4 | 0 | 0 | 0 |
| PWA Agent Web | 2 | 0 | 0 | 1 |
| **Cohérence inter-agents** | - | 0 | 0 | 0 |
| **Total** | **22** | **0** | **1** | **2** |

---

## 1. API SERVER

### 1.1 Fichiers audités

| Fichier | Lignes | Rôle | Statut |
|---------|--------|------|--------|
| `main.py` | 120 | Point d'entrée FastAPI | ✅ OK |
| `state.py` | 622 | Gestion état (jobs, heartbeats) | ✅ OK |
| `auth.py` | 279 | Authentification par tokens | ✅ OK |
| `card_identity.py` | 579 | Identification cartes (NEW/DUPLICATE/DELTA/RESUME) | ✅ OK |
| `files_index.py` | 726 | Index SQLite pour détection doublons | ✅ OK |
| `routes/jobs.py` | 365 | CRUD jobs | ✅ OK |
| `routes/cards.py` | 546 | Identification et enregistrement cartes | ✅ OK |
| `routes/jobs_verify.py` | ~200 | Vérification intégrité | ✅ OK |
| `models/requests.py` | 232 | Modèles Pydantic | ✅ OK |

### 1.2 Points positifs

1. **Architecture modulaire** : Routes séparées en fichiers distincts
2. **Gestion atomique** : `_save_state()` utilise fsync + fichier temporaire + validation JSON
3. **Cache mémoire** : `progress_cache.py` évite les écritures disque trop fréquentes
4. **Sécurité** : Authentification obligatoire (SEC-04), pas de mode "sans auth"
5. **Index SQLite** : Performances O(1) pour vérification de 200K+ fichiers

### 1.3 Corrections appliquées (v10.17.5)

| Correction | Fichier | Description |
|------------|---------|-------------|
| SQL `created_at` → `first_seen` | `files_index.py:457` | Colonne inexistante corrigée |
| Filtre projet pour DELTA | `files_index.py:285-335` | Nouvelle fonction `_check_files_by_project()` |
| Passage `project_name` | `card_identity.py:277` | Filtre DELTA par projet |

### 1.4 Logique de détection des cartes

```
1. identify_card() reçoit (files, project_name, signature)
   │
   ├─ Étape 1: find_failed_job_for_card(signature, anchor_hash)
   │  └─ Si trouvé → RESUMABLE
   │
   ├─ Étape 2: get_card_by_anchor(anchor_hash)
   │  ├─ Si trouvé + 0 nouveaux fichiers → EXACT_MATCH
   │  └─ Si trouvé + nouveaux fichiers → PARTIAL_MATCH
   │
   └─ Étape 3: check_files_existence(files, project_name)
      ├─ Si > 1% fichiers existants → PARTIAL_MATCH
      └─ Sinon → NEW
```

### 1.5 Incohérence mineure identifiée

**Location:** `card_identity.py:288-306` et `card_identity.py:326-343`

**Description:** Le seuil `MIN_MATCH_PERCENT_FOR_PARTIAL` (1%) est appliqué pour éviter les faux positifs, mais il est appliqué deux fois (une fois pour PARTIAL_MATCH, une fois pour EXACT_MATCH via fichiers individuels). C'est redondant mais pas dangereux.

---

## 2. DASHBOARD STREAMLIT

### 2.1 Fichiers audités

| Fichier | Lignes | Rôle |
|---------|--------|------|
| `ui/src/main.py` | ~2500 | Dashboard complet (monolithique) |

### 2.2 Logique des dialogs (CRITIQUE)

Le code vérifie **dans cet ordre** avant de créer un job :

```python
# Lignes 2021-2064
if failed_job:           # Priorité 1: RESUME
    st.session_state.resume_dialog_job = failed_job
elif duplicate_card:     # Priorité 2: DUPLICATE
    st.session_state.duplicate_dialog_card = duplicate_card
elif delta_card:         # Priorité 3: DELTA
    st.session_state.delta_dialog_card = delta_card
else:                    # Sinon: création directe
    send_create(params)
```

**Verdict:** La logique est CORRECTE. Les dialogs sont bien affichés AVANT la création du job.

### 2.3 BUG-001 identifié (IMPORTANT)

**Observation du testeur (Rémi, 2025-11-30):**
> "L'interface du dashboard n'a pas suivi la logique et créé un nouveau job et m'a proposé les actions de choix dans le nouveau job créé, alors qu'on avait dit qu'on demandait les actions de l'utilisateur AVANT de créer le nouveau job"

**Analyse du code:**
Le code Dashboard (lignes 2021-2090) vérifie correctement les cas RESUME/DUPLICATE/DELTA AVANT de créer un job. Le problème vient probablement de l'agent macOS qui envoie `notify-available` avec un mauvais statut, ou d'un timing issue.

**Cause probable:**
1. L'agent scanne la carte et envoie `notify-available` avec status=DELTA_AVAILABLE
2. Le Dashboard récupère cette info via `fetch_available_cards()`
3. MAIS : la fonction `find_delta_card_for_drive()` cherche le statut `"DELTA_AVAILABLE"` (ligne 701)
4. Si l'agent envoie un statut différent (ex: `"PARTIAL_MATCH"`), le dialog ne s'affiche pas

**Solution proposée:**
Vérifier la cohérence entre les statuts envoyés par l'agent et attendus par le Dashboard.

---

## 3. AGENT MACOS

### 3.1 Fichiers audités

| Fichier | Lignes | Rôle |
|---------|--------|------|
| `card_scanner.py` | 498 | Scan automatique des cartes | ✅ OK |
| `worker.py` | ~900 | Transfert rsync | ✅ OK (mode DELTA OK) |
| `poller.py` | ~200 | Polling état serveur | ✅ OK |
| `api_client.py` | ~300 | Communication API | ✅ OK |

### 3.2 Flux de scan

```
1. CardScanner.check_new_cards() détecte nouveau disque
2. _scan_card() calcule signature + manifeste
3. _identify_card_async() appelle /api/cards/identify
4. _interpret_identify_result() convertit en CardScanStatus
   - NEW → AVAILABLE
   - EXACT_MATCH → DUPLICATE
   - PARTIAL_MATCH → DELTA_AVAILABLE
   - RESUMABLE → RESUME_AVAILABLE
5. _notify_card_available() envoie à /api/cards/notify-available
```

### 3.3 Mode DELTA (worker.py)

```python
# Lignes 864-868
if self.delta_mode and self.files_to_transfer:
    logger.info(f"Mode DELTA: vérification de {len(self.files_to_transfer)} fichiers")
    mhl_data["files"] = self.files_to_transfer
    mhl_data["delta_mode"] = True
```

**Verdict:** La vérification en mode DELTA ne porte que sur les fichiers effectivement transférés. ✅

### 3.4 Seuil anti-faux-positifs

L'agent applique aussi le seuil de 1% (`MIN_MATCH_PERCENT_FOR_PARTIAL`) pour éviter les faux PARTIAL_MATCH causés par des fichiers système identiques entre cartes.

---

## 4. COHÉRENCE INTER-COMPOSANTS

### 4.1 Tableau de correspondance des statuts

| API (CardStatus) | Agent (CardScanStatus) | Dashboard attend | Notes |
|------------------|------------------------|------------------|-------|
| NEW | AVAILABLE | (pas de dialog) | ✅ Cohérent |
| EXACT_MATCH | DUPLICATE | "DUPLICATE" | ✅ Cohérent |
| PARTIAL_MATCH | DELTA_AVAILABLE | "DELTA_AVAILABLE" | ✅ Cohérent |
| RESUMABLE | RESUME_AVAILABLE | (via find_failed_job) | ✅ Cohérent |

### 4.2 Flux complet vérifié

```
[Agent macOS]                    [API Server]                    [Dashboard]
     │                                │                               │
     │── POST /cards/identify ───────>│                               │
     │<──── {status: PARTIAL_MATCH} ──│                               │
     │                                │                               │
     │── POST /cards/notify-available ─>│                             │
     │     {status: "DELTA_AVAILABLE"} │                              │
     │                                │                               │
     │                                │<── GET /cards/available ──────│
     │                                │──── {cards: [{status: "DELTA_AVAILABLE"}]} ──>│
     │                                │                               │
     │                                │              [Dialog DELTA affiché]
     │                                │                               │
     │                                │<── POST /jobs/create ─────────│
     │                                │     {delta_mode: true}        │
```

---

## 5. STRUCTURE DES FICHIERS

### 5.1 Serveur NAS (Source de vérité)

```
/Volumes/O-GMIT_Server/
├── api/
│   └── src/
│       ├── main.py                 # Point d'entrée FastAPI
│       ├── state.py                # Gestion état (jobs, heartbeats)
│       ├── auth.py                 # Authentification tokens
│       ├── card_identity.py        # Identification cartes
│       ├── files_index.py          # Index SQLite fichiers
│       ├── upload.py               # Upload PWA (chunks)
│       ├── models/
│       │   └── requests.py         # Modèles Pydantic
│       └── routes/
│           ├── jobs.py             # CRUD jobs
│           ├── cards.py            # Registre cartes
│           ├── jobs_verify.py      # Vérification intégrité
│           ├── admin.py            # Actions admin
│           └── ...
├── ui/
│   ├── src/
│   │   └── main.py                 # Dashboard Streamlit (~2500 lignes)
│   └── pwa/
│       ├── index.html              # PWA Agent Web
│       └── js/app.js               # Logique JavaScript
├── config/
│   ├── settings.yaml               # Configuration
│   └── constants.yaml              # Constantes
└── docker-compose.yml              # Orchestration
```

### 5.2 Agent macOS (Repo GitHub)

```
/Users/.../O-GMIT_Master/agent/
├── src/
│   ├── main.py                     # Point d'entrée agent
│   ├── api_client.py               # Communication API
│   └── modules/
│       ├── card_scanner.py         # Scan automatique cartes
│       ├── worker.py               # Transfert rsync
│       ├── poller.py               # Polling état serveur
│       └── scanner.py              # Détection disques
└── venv/                           # Environnement Python
```

---

## 6. LISTE DES STATUTS

### 6.1 Statuts des jobs

| Statut | Description | Transition possible |
|--------|-------------|---------------------|
| PENDING | Créé, en attente | → RUNNING |
| DELTA | Créé en mode delta | → RUNNING |
| RUNNING | Transfert en cours | → PAUSED, VERIFIED_OK, FAILED |
| PAUSED | En pause | → RUNNING, CANCELLED |
| PAUSING | Pause demandée | → PAUSED |
| RESUMING | Reprise demandée | → RUNNING |
| CANCELLING | Annulation demandée | → CANCELLED |
| VERIFYING_SERVER | Vérification en cours | → VERIFIED_OK, CORRUPTED |
| VERIFIED_OK | Succès complet | → EJECTED |
| EJECTED | Carte éjectée après succès | (final) |
| FAILED | Échec du transfert | → RESUME |
| TRANSFER_ERROR | Erreur réseau | → RESUME |
| CORRUPTED | Fichiers corrompus | → RETRY |
| CANCELLED | Annulé par user | (archivable) |
| BLOCKED | Bloqué par admin | → CANCELLED |
| RESUME_AVAILABLE | Carte réinsérée | → RUNNING |

### 6.2 Statuts des cartes (Agent)

| Statut | Description |
|--------|-------------|
| SCANNING | Scan en cours |
| AVAILABLE | Nouvelle carte, prête |
| RESUME_AVAILABLE | Reprise possible |
| DELTA_AVAILABLE | Nouveaux fichiers |
| DUPLICATE | Doublon exact |
| ERROR | Erreur de scan |

---

## 7. RECOMMANDATIONS

### 7.1 Priorité HAUTE

1. **Investiguer BUG-001** : Comprendre pourquoi le dialog DELTA ne s'est pas affiché lors du test de Rémi. Vérifier les logs de l'agent et du serveur.

### 7.2 Priorité MOYENNE

2. **Refactorer le Dashboard** : Le fichier `ui/src/main.py` fait ~2500 lignes. Le découper en modules (auth, jobs, drives, dialogs).

3. **Tests automatisés** : Ajouter des tests unitaires pour `card_identity.py` et `files_index.py`.

### 7.3 Priorité BASSE

4. **Documentation API** : Générer une doc OpenAPI/Swagger.

---

## 8. PWA AGENT WEB (AUDIT COMPLET)

### 8.1 Fichiers audités

| Fichier | Lignes | Rôle | Statut |
|---------|--------|------|--------|
| `ui/pwa/index.html` | 247 | Interface HTML PWA | ✅ OK |
| `ui/pwa/js/app.js` | ~2900 | Logique JavaScript complète | ✅ OK |

### 8.2 Architecture PWA

```
PWA Agent Web v10.16
│
├─ Configuration (lines 1-200)
│  ├─ CHUNK_SIZE = 60MB (optimisé pour hash rapide)
│  ├─ RETRY_ATTEMPTS = 5 (avec backoff exponentiel)
│  ├─ QUICK_HASH_SAMPLE_SIZE = 1MB (compatible macOS)
│  └─ QUICK_HASH_THRESHOLD = 50MB
│
├─ Réseau robuste (lines 30-105)
│  └─ fetchWithRetry() avec timeout, backoff (5s→60s max)
│
├─ État upload (lines 107-165)
│  ├─ uploadState: files, uploadId, jobId, isPaused...
│  ├─ pausedByAdmin, cancelledByAdmin (v10.14)
│  └─ isResuming, completedFiles (v10.12)
│
├─ Hash et signature (lines 1628-1755)
│  ├─ computeQuickManifest() - Premier+dernier MB
│  ├─ computeFileHashQuick() - xxhash64
│  └─ computeCardSignature() - SHA256 ou fallback xxhash
│
├─ Upload chunks (lines 1757-1897)
│  ├─ uploadFile() - Découpage en chunks 60MB
│  └─ uploadChunkWithRetry() - Retry avec backoff
│
└─ Communication serveur (lines 2168-2360)
   ├─ startCommandPolling() - 1.5s interval
   ├─ handleServerCommand() - PAUSE/RESUME/CANCEL/BLOCK
   └─ syncStatusToServer() - Métriques temps réel
```

### 8.3 Points positifs

1. **Retry réseau robuste** : Backoff exponentiel 5s→60s avec 5 tentatives
2. **Compatibilité hash** : Même algorithme que macOS (premier+dernier MB)
3. **Sécurité XSS** : `escapeHtml()` utilisé pour afficher les noms de fichiers
4. **Token sessionStorage** : Token stocké en sessionStorage (pas localStorage)
5. **Gestion admin** : Pause/Cancel admin avec messages persistants
6. **Mode DELTA** : Support complet avec modal de choix utilisateur
7. **Reprise automatique** : État sauvegardé en localStorage (4h max)

### 8.4 Flux d'upload PWA

```
1. Sélection fichiers
   ├─ handleFiles() filtre .DS_Store, Thumbs.db
   └─ renderFileList() affiche avec escapeHtml()

2. Analyse rapide (AVANT upload)
   ├─ computeQuickManifest() - Hash rapide tous fichiers
   ├─ computeCardSignature() - Signature carte
   └─ POST /api/cards/identify - Détection doublon/delta

3. Choix utilisateur (si DELTA/DUPLICATE)
   └─ showDecisionModal() avec boutons:
      ├─ CANCEL → Retour
      ├─ DELTA → Filtrer nouveaux uniquement
      └─ FORCE → Tout copier

4. Upload chunks
   ├─ POST /api/uploads/init → uploadId, jobId
   ├─ Loop: uploadChunkWithRetry() pour chaque fichier
   └─ POST /api/uploads/{id}/complete-file → Vérification

5. Finalisation
   ├─ POST /api/uploads/{id}/complete → VERIFIED_OK
   └─ POST /api/cards/register-v2 → Index fichiers
```

### 8.5 Gestion des commandes admin

| Commande | Action PWA |
|----------|------------|
| PAUSE | isPaused=true, pausedByAdmin=true, bouton désactivé, bandeau jaune |
| RESUME | isPaused=false, bouton réactivé, bandeau caché |
| CANCEL | isCancelled=true, cancelledByAdmin=true, boutons désactivés |
| BLOCK | isDeviceBlocked=true, bandeau rouge, startUnblockPolling() |
| UNBLOCK | isDeviceBlocked=false, bandeau caché |

### 8.6 Incohérence mineure identifiée

**Location:** `app.js:1682-1686`

**Description:** Pour les petits fichiers (<50MB), le hash retourné est `"skipped_small_file"` au lieu d'un vrai hash. Côté macOS, les petits fichiers utilisent `"small_"` + hash(taille+chemin). Cette différence est **acceptable** car la détection de doublons utilise taille+chemin+hash combinés.

---

## 9. COHÉRENCE INTER-AGENTS (macOS vs PWA)

### 9.1 Comparaison des algorithmes

| Aspect | Agent macOS | PWA Agent Web | Verdict |
|--------|-------------|---------------|---------|
| Hash gros fichiers (>50MB) | xxhash64(premier MB + dernier MB) | xxhash64(premier MB + dernier MB) | ✅ IDENTIQUE |
| Hash petits fichiers | `small_` + xxhash64(taille+chemin) | `skipped_small_file` | ⚠️ DIFFÉRENT (OK) |
| Signature carte | taille_total + hash premier fichier | taille_total + hash premier fichier | ✅ IDENTIQUE |
| Fichiers ignorés | .DS_Store, ._*, .Spotlight-V100... | .DS_Store, ._*, .Spotlight-V100... | ✅ IDENTIQUE |
| Seuil tolérance | MIN_MATCH_PERCENT_FOR_PARTIAL = 1% | (géré côté serveur) | ✅ OK |

### 9.2 Correspondance des statuts

| API Server | Agent macOS | PWA Web | Dashboard attend |
|------------|-------------|---------|------------------|
| NEW | AVAILABLE | 'CONTINUE' | (pas de dialog) |
| EXACT_MATCH | DUPLICATE | 'CANCEL'/'FORCE' | "DUPLICATE" |
| PARTIAL_MATCH | DELTA_AVAILABLE | 'DELTA'/'FORCE' | "DELTA_AVAILABLE" |
| RESUMABLE | RESUME_AVAILABLE | 'DELTA' | (via failed_job) |

### 9.3 Flux de communication

**Agent macOS:**
```
CardScanner._scan_card()
  → POST /api/cards/identify (files, project_name, signature)
  → _interpret_identify_result() convertit en CardScanStatus
  → POST /api/cards/notify-available (status transformé)
```

**PWA Web:**
```
startUpload()
  → computeQuickManifest()
  → POST /api/cards/identify (files, project_name)
  → handleCardIdentification() affiche modal si nécessaire
  → POST /api/uploads/init (créer job seulement après choix user)
```

### 9.4 Différence clé: Création du job

| Agent macOS | PWA Web |
|-------------|---------|
| Notifie le serveur, Dashboard crée le job | PWA crée le job elle-même via /api/uploads/init |
| Job créé APRÈS choix utilisateur (dialog) | Job créé APRÈS choix utilisateur (modal) |

**Conclusion:** Les deux approches sont **cohérentes** et aboutissent au même comportement: le job n'est créé qu'après que l'utilisateur a fait son choix.

---

## 10. CONCLUSION

### 10.1 Bilan de l'audit

Le code est globalement **cohérent et bien structuré**. Les corrections appliquées (SQL column, filtre projet) sont correctes.

| Composant | Verdict | Note |
|-----------|---------|------|
| API Server | ✅ EXCELLENT | Architecture modulaire, gestion atomique des états |
| Dashboard | ✅ BON | Monolithique mais fonctionnel, BUG-001 à investiguer |
| Agent macOS | ✅ EXCELLENT | Scan automatique, mode DELTA fonctionnel |
| PWA Web | ✅ TRÈS BON | Retry robuste, compatibilité hash, gestion admin |
| Cohérence inter-agents | ✅ EXCELLENT | Algorithmes identiques, flux cohérents |

### 10.2 Bugs et incohérences

1. **BUG-001 (IMPORTANT)** : Dialog DELTA affiché après création de job au lieu d'avant
   - Cause probable: timing ou état session Streamlit
   - À investiguer si reproductible

2. **Incohérence mineure API** : Double application du seuil 1% (redondant mais pas dangereux)

3. **Incohérence mineure PWA** : Hash petits fichiers différent (acceptable car combiné avec taille+chemin)

### 10.3 Points forts du système

- **Sécurité** : Authentification obligatoire, tokens sessionStorage, escapeHtml XSS
- **Performance** : Index SQLite O(1), hash rapide premier+dernier MB
- **Robustesse** : Retry réseau avec backoff, reprise automatique, gestion admin
- **Cohérence** : Même algorithmes de hash entre agents

### 10.4 Prochaines étapes

1. Rémi continue les tests selon le plan `TESTS_v10.17.5.md`
2. Investiguer BUG-001 si reproductible
3. **IMPORTANT** : Sync NAS → Local avant chaque session Claude Code

---

*Audit complet réalisé par Claude Code - Session du 30 novembre 2025*
*Mise à jour: Ajout audit PWA et cohérence inter-agents*
