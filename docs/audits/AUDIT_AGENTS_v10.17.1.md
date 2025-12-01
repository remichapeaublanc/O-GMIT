# AUDIT COMPLET - Agents O-GMIT v10.17.1
Date: 2025-11-30

## Vue d'ensemble

Cet audit compare les fonctionnalités des deux agents (macOS et PWA) avec l'implémentation côté serveur (API + Dashboard) pour identifier les incohérences et fonctionnalités manquantes.

---

## 1. MATRICE DES STATUTS

### Statuts supportés par chaque composant

| Statut | Agent macOS | Agent PWA | API Serveur | Dashboard UI |
|--------|:-----------:|:---------:|:-----------:|:------------:|
| **PENDING** | ✅ | ✅ | ✅ | ✅ |
| **RUNNING** | ✅ | ✅ | ✅ | ✅ |
| **PAUSED** | ✅ | ✅ | ✅ | ✅ |
| **PAUSING** | ✅ | ✅ | ✅ | ⚠️ (pas de bouton) |
| **RESUMING** | ✅ | ✅ | ✅ | ⚠️ (pas de bouton) |
| **CANCELLING** | ✅ | ✅ | ✅ | ⚠️ (pas de bouton) |
| **CANCELLED** | ✅ | ✅ | ✅ | ✅ (dans ERROR_STATUSES) |
| **DUPLICATE_DETECTED** | ✅ | ✅ | ✅ | ✅ (boutons OK) |
| **DELTA_DETECTED** | ✅ | ✅ | ✅ | ✅ (v10.17.1 corrigé) |
| **RESUME_AVAILABLE** | ✅ | ✅ | ✅ | ✅ (v10.17.1 corrigé) |
| **TRANSFER_COMPLETE** | ✅ | ✅ | ✅ | ⚠️ (affiché mais pas boutons) |
| **VERIFYING_SERVER** | ✅ | ✅ | ✅ | ✅ |
| **VERIFIED_OK** | ✅ | ✅ | ✅ | ✅ |
| **EJECTED** | ✅ | N/A | ✅ | ✅ |
| **EJECT_REQUESTED** | ✅ | N/A | ✅ | ⚠️ (pas bouton spécifique) |
| **FAILED** | ✅ | ✅ | ✅ | ✅ (ERROR_STATUSES) |
| **CORRUPTED** | ✅ | ✅ | ✅ | ✅ (ERROR_STATUSES) |
| **FAILED_EJECT** | ✅ | N/A | ✅ | ✅ (ERROR_STATUSES) |
| **TRANSFER_ERROR** | ✅ | ✅ | ✅ | ✅ (ERROR_STATUSES) |
| **RETRYING** | ✅ | ✅ | ✅ | ⚠️ (pas affiché) |
| **DISCONNECTED** | N/A | ✅ | ✅ | ✅ |
| **BLOCKED** | N/A | ✅ | ✅ | ⚠️ (pas affiché) |

### Légende
- ✅ = Supporté et fonctionnel
- ⚠️ = Partiellement supporté ou manquant
- N/A = Non applicable pour cet agent

---

## 2. MATRICE DES ACTIONS/COMMANDES

### Actions utilisateur depuis le Dashboard

| Action | Agent macOS | Agent PWA | API Serveur | Dashboard |
|--------|:-----------:|:---------:|:-----------:|:---------:|
| **Pause** | ✅ | ✅ | ✅ | ✅ |
| **Resume** (après pause) | ✅ | ✅ | ✅ | ✅ |
| **Cancel** | ✅ | ✅ | ✅ | ✅ |
| **Force New** (doublon) | ✅ | ✅ | ✅ | ✅ |
| **Resume** (réparation) | ✅ | ✅ | ✅ | ✅ (v10.17.1) |
| **Delta** (nouveaux seuls) | ✅ | ✅ | ✅ | ✅ (v10.17.1) |
| **Eject** | ✅ | N/A | ✅ | ⚠️ (pas bouton) |
| **Block Device** | N/A | ✅ | ✅ | ✅ |
| **Unblock Device** | N/A | ✅ | ✅ | ⚠️ (admin) |
| **Modify Metadata** | ✅ | ⚠️ | ✅ | ✅ |
| **Archive** | ✅ | ✅ | ✅ | ✅ |

---

## 3. MATRICE DES ENDPOINTS API

### Endpoints utilisés par Agent macOS

| Endpoint | Implémenté | Route |
|----------|:----------:|-------|
| `POST /api/agent/drives` | ✅ | routes/jobs.py |
| `POST /api/jobs/claim/{job_id}` | ✅ | routes/jobs.py |
| `POST /api/jobs/update/{job_id}` | ✅ | routes/jobs.py |
| `POST /api/jobs/verify/{job_id}` | ✅ | routes/jobs_verify.py |
| `POST /api/jobs/check` | ✅ | routes/jobs.py |
| `GET /api/state` | ✅ | routes/state.py |
| `POST /api/cards/identify` | ✅ | routes/cards.py |
| `POST /api/cards/register-v2` | ✅ | routes/cards.py |
| `POST /api/cards/notify-available` | ✅ | routes/cards.py |
| `POST /api/cards/notify-removed` | ✅ | routes/cards.py |

### Endpoints utilisés par Agent PWA

| Endpoint | Implémenté | Route |
|----------|:----------:|-------|
| `GET /api/config/client` | ✅ | routes/config.py |
| `GET /api/config/lists` | ✅ | routes/config.py |
| `POST /api/config/operators` | ✅ | routes/config.py |
| `POST /api/config/cameras` | ✅ | routes/config.py |
| `POST /api/cards/identify` | ✅ | routes/cards.py |
| `POST /api/cards/register-v2` | ✅ | routes/cards.py |
| `POST /api/uploads/init` | ✅ | routes/uploads.py |
| `POST /api/uploads/{id}/chunk` | ✅ | routes/uploads.py |
| `POST /api/uploads/{id}/complete-file` | ✅ | routes/uploads.py |
| `POST /api/uploads/{id}/complete` | ✅ | routes/uploads.py |
| `GET /api/uploads/{id}/status` | ✅ | routes/uploads.py |
| `POST /api/uploads/{id}/resume` | ✅ | routes/uploads.py |
| `POST /api/uploads/{id}/update-status` | ✅ | routes/uploads.py |
| `POST /api/uploads/{id}/ack-command` | ✅ | routes/uploads.py |
| `POST /api/uploads/{id}/error` | ✅ | routes/uploads.py |
| `POST /api/device/check-blocked` | ⚠️ | (vérifié dans init) |

---

## 4. PROBLÈMES IDENTIFIÉS ET CORRIGÉS

### Corrections v10.17.1 (cette session)

| Problème | Fichier | Correction |
|----------|---------|------------|
| `CANCELLED` non détecté comme RESUMABLE | `state.py:397` | Ajouté `CANCELLED` à `FAILED_STATUSES` |
| Pas de boutons pour `DELTA_DETECTED` | `ui/main.py:1526` | Ajouté boutons Annuler/Tout copier/Delta |
| Pas de boutons pour `RESUME_AVAILABLE` | `ui/main.py:1532` | Ajouté boutons Annuler/Nouveau/Reprendre |
| `files_index.py` non initialisé | `main.py` | Ajouté import et init au démarrage |
| `card_identity.py` non utilisé | `routes/cards.py` | Intégré dans `/api/cards/identify` |

### Problèmes potentiels restants

1. **Statut RETRYING non affiché** - Le Dashboard ne montre pas ce statut transitoire
2. **Statut BLOCKED non affiché** - Manque indicateur visuel pour devices bloqués
3. **Bouton Eject manquant** - Pas de bouton pour éjecter manuellement depuis Dashboard
4. **EJECT_REQUESTED** - Pas de gestion spécifique dans le Dashboard

---

## 5. MODES DE TRANSFERT

### Agent macOS

| Mode | Déclencheur | Flags rsync | Destination |
|------|-------------|-------------|-------------|
| **STANDARD** | Nouvelle carte / Force New | `-av --info=progress2` | Nouveau dossier |
| **RESUME** | Job FAILED réinséré | `--inplace --size-only` | Même dossier que précédent |
| **DELTA** | Nouveaux fichiers détectés | `--files-from --relative` | Dossier existant |

### Agent PWA

| Mode | Déclencheur | Comportement |
|------|-------------|--------------|
| **STANDARD** | Nouvelle carte / Force New | Upload tous les fichiers |
| **RESUME** | Upload interrompu | Skip fichiers complétés |
| **DELTA** | Partial match + choix user | Upload nouveaux fichiers uniquement |

---

## 6. SCÉNARIOS DE DÉTECTION DE CARTE

| Scénario | Réponse API | Action proposée |
|----------|-------------|-----------------|
| A: Nouvelle carte | `NEW` | Transfert complet auto |
| B: Job FAILED existant | `RESUMABLE` | Boutons: Annuler/Nouveau/Reprendre |
| C: Carte formatée | `NEW` | Transfert complet auto |
| D: Doublon exact | `EXACT_MATCH` | Boutons: Annuler/Forcer |
| E: Nouveaux fichiers | `PARTIAL_MATCH` | Boutons: Annuler/Tout/Delta |
| F: Accumulation jours | `PARTIAL_MATCH` | Boutons: Annuler/Tout/Delta |
| G: Fichiers supprimés | `NEW` ou `PARTIAL_MATCH` | Selon % correspondance |
| H: Backup identique | `EXACT_MATCH` | Boutons: Annuler/Forcer |

---

## 7. FONCTIONNALITÉS SPÉCIALES

### Agent macOS uniquement

| Fonctionnalité | Status | Description |
|----------------|:------:|-------------|
| Pré-scan automatique | ✅ | Scan carte à l'insertion (~2-3s) |
| Signature carte | ✅ | Hash unique pour identification |
| Retry automatique | ✅ | 3 tentatives avec backoff |
| Éjection sécurisée | ✅ | `diskutil eject` après succès |
| Mode silencieux | ✅ | Éjection sans notification |
| Hash rapide (xxhash64) | ✅ | Début+fin pour gros fichiers |

### Agent PWA uniquement

| Fonctionnalité | Status | Description |
|----------------|:------:|-------------|
| Upload chunké | ✅ | Chunks de 60 MB |
| Device fingerprint | ✅ | ID unique navigateur |
| Blocage device | ✅ | Admin peut bloquer |
| Polling commandes | ✅ | Toutes les 1.5s |
| Reprise navigateur | ✅ | Après fermeture/crash |
| Historique local | ✅ | 30 jours en localStorage |

### Partagées

| Fonctionnalité | macOS | PWA | Description |
|----------------|:-----:|:---:|-------------|
| Détection doublons | ✅ | ✅ | Via `/api/cards/identify` |
| Mode DELTA | ✅ | ✅ | Upload nouveaux fichiers uniquement |
| Mode RESUME | ✅ | ✅ | Reprise après interruption |
| Pause/Resume | ✅ | ✅ | Commandes admin |
| Cancel | ✅ | ✅ | Annulation manuelle |
| Vérification serveur | ✅ | ✅ | Hash check post-transfert |

---

## 8. CONSTANTES IMPORTANTES

### Agent macOS
```python
MAX_RETRIES = 3
RETRY_DELAY_BASE = 5  # secondes
RETRY_BACKOFF = 2     # multiplicateur (5, 10, 20s)
HASH_THRESHOLD_SIZE = 50 MB  # Seuil signature virtuelle
MIN_MATCH_PERCENT_FOR_PARTIAL = 1.0  # Seuil doublon
```

### Agent PWA
```javascript
CHUNK_SIZE = 60 MB
RETRY_ATTEMPTS = 5
RETRY_DELAY_BASE = 5000  // ms
RETRY_MAX_DELAY = 60000  // ms
UPLOAD_TIMEOUT = 300000  // 5 min par chunk
QUICK_HASH_THRESHOLD = 50 MB
```

### Serveur
```python
# state.py
FAILED_STATUSES = {"FAILED", "TRANSFER_ERROR", "CORRUPTED", "CANCELLED", "RESUME_AVAILABLE"}

# card_identity.py
MIN_MATCH_PERCENT_FOR_PARTIAL = 1.0  # 1%
```

---

## 9. RECOMMANDATIONS

### Corrections prioritaires

1. ⚠️ **Tester le workflow complet RESUME** après les corrections v10.17.1
2. ⚠️ **Ajouter indicateur RETRYING** dans le Dashboard
3. ⚠️ **Ajouter bouton Eject manuel** pour agent macOS

### Améliorations futures

1. Unifier les constantes entre agents (seuils, timeouts)
2. Ajouter logs détaillés pour debug RESUMABLE
3. Améliorer gestion erreurs réseau côté PWA
4. Ajouter indicateur visuel "Device bloqué" dans Dashboard

---

## 10. FICHIERS MODIFIÉS (v10.17.1)

| Fichier | Modification |
|---------|-------------|
| `/Volumes/O-GMIT_Server/api/src/state.py` | `CANCELLED` dans `FAILED_STATUSES` |
| `/Volumes/O-GMIT_Server/api/src/routes/cards.py` | Intégration `card_identity.py` |
| `/Volumes/O-GMIT_Server/api/src/main.py` | Import `files_index` |
| `/Volumes/O-GMIT_Server/ui/src/main.py` | Boutons DELTA_DETECTED + RESUME_AVAILABLE |

Tous synchronisés vers le repo Git local.

---

*Audit généré automatiquement par Claude Code*
*Version: v10.17.1*
