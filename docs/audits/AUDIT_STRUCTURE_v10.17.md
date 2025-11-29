# Audit de Structure du Code O-GMIT v10.17

**Date**: 29 novembre 2025
**Objectif**: Identifier les incohérences et proposer un refactoring en petits fichiers

---

## 1. État Actuel - Taille des Fichiers

### Fichiers Critiques (> 1000 lignes) 🔴

| Fichier | Lignes | Problème |
|---------|--------|----------|
| `ui/pwa/index.html` | 3735 | Monolithique, HTML+CSS+JS mélangés |
| `ui/src/main.py` | 2039 | Dashboard entier dans un fichier |
| `api/src/main.py` | 1924 | Tous les endpoints API dans un fichier |
| `api/src/upload.py` | 1324 | Logique upload PWA complexe |
| `agent/worker.py` | 1034 | Worker rsync monolithique |

### Fichiers Moyens (300-1000 lignes) 🟠

| Fichier | Lignes | Contenu |
|---------|--------|---------|
| `api/src/files_index.py` | 654 | Index de fichiers |
| `api/src/state.py` | 608 | Gestion état/jobs |
| `api/src/card_identity.py` | 567 | Identité cartes |
| `api/src/metadata_update.py` | 518 | Mise à jour métadonnées |
| `api/src/config_lists.py` | 512 | Listes dynamiques |
| `api/src/activity_log.py` | 498 | Log d'activité |
| `api/src/card_registry.py` | 471 | Registre cartes |
| `agent/card_scanner.py` | 478 | Scanner de cartes |
| `api/src/progress_cache.py` | 415 | Cache progressions |

### Fichiers Bien Dimensionnés (< 300 lignes) 🟢

| Fichier | Lignes | Contenu |
|---------|--------|---------|
| `api/src/auth.py` | 278 | Authentification |
| `api/src/blocked_devices.py` | 240 | Blocage devices |
| `agent/api_client.py` | 295 | Client API |
| `agent/main.py` | 176 | Point d'entrée |
| `agent/poller.py` | 125 | Polling serveur |
| `api/src/constants.py` | 117 | Constantes |

---

## 2. Incohérences Détectées

### 2.1 Fichiers Manquants dans le Repo Git 🔴

Ces fichiers existent sur le serveur mais pas dans le repo local :
- `api/src/blocked_devices.py`
- `api/src/card_identity.py`
- `api/src/files_index.py`
- `api/src/test_v10_15.py`

### 2.2 Fichiers Différents entre Serveur et Repo 🟠

Ces fichiers ont divergé :
- `api/src/progress_cache.py`
- `api/src/state.py`
- `api/src/upload.py`

### 2.3 Duplication de tokens.yaml ⚠️

Le fichier `tokens.yaml` existe à deux endroits :
- `/Volumes/O-GMIT_Server/api/tokens.yaml` (racine api)
- `/Volumes/O-GMIT_Server/api/src/tokens.yaml` (vide, 0 lignes)

### 2.4 Fichiers de Config Éparpillés

Configuration dispersée :
- `/config/constants.yaml` - constantes globales
- `/config/settings.yaml` - settings
- `/config/client_config.json` - config client
- `/config/operators.json` - liste cadreurs
- `/config/cameras.json` - liste caméras
- `/config/custom_entries.json` - entrées custom
- `/api/tokens.yaml` - tokens auth

---

## 3. Proposition de Refactoring

### 3.1 API - Découpage de main.py (1924 → ~8 fichiers)

```
api/src/
├── main.py              (~150 lignes) - App FastAPI, middleware, config
├── routes/
│   ├── __init__.py
│   ├── health.py        (~50 lignes)  - /api/heartbeat, /api/health
│   ├── state.py         (~100 lignes) - /api/state
│   ├── jobs.py          (~200 lignes) - /api/jobs/*
│   ├── uploads.py       (~300 lignes) - /api/uploads/*
│   ├── config.py        (~150 lignes) - /api/config/*
│   ├── admin.py         (~100 lignes) - /api/admin/*
│   ├── cards.py         (~100 lignes) - /api/cards/*
│   ├── activity.py      (~100 lignes) - /api/activity-log/*
│   └── system.py        (~100 lignes) - /api/system/*
├── models/
│   ├── __init__.py
│   ├── requests.py      (~100 lignes) - Tous les BaseModel de requêtes
│   └── responses.py     (~50 lignes)  - Modèles de réponses
└── services/            (fichiers existants renommés)
    ├── auth.py
    ├── state.py
    ├── upload.py
    ├── ...
```

### 3.2 Dashboard UI - Découpage de main.py (2039 → ~10 fichiers)

```
ui/src/
├── main.py              (~100 lignes) - Point d'entrée, layout principal
├── config.py            (~50 lignes)  - Configuration, constantes
├── auth/
│   ├── __init__.py
│   ├── login.py         (~100 lignes) - Page login, vérification token
│   └── session.py       (~50 lignes)  - Gestion session, cookies
├── api/
│   ├── __init__.py
│   ├── client.py        (~100 lignes) - fetch_state, send_action, etc.
│   ├── system.py        (~50 lignes)  - fetch_system_stats
│   └── metadata.py      (~50 lignes)  - preview/execute metadata update
├── components/
│   ├── __init__.py
│   ├── job_card.py      (~250 lignes) - render_job_card
│   ├── sidebar.py       (~200 lignes) - sidebar_fragment
│   ├── dashboard.py     (~300 lignes) - dashboard_fragment
│   └── dialogs.py       (~200 lignes) - Tous les @st.dialog
├── utils/
│   ├── __init__.py
│   ├── formatting.py    (~100 lignes) - format_eta, format_speed, etc.
│   └── sync.py          (~50 lignes)  - sync_state_with_api
└── callbacks.py         (~100 lignes) - on_action_click, on_archive_click
```

### 3.3 PWA - Découpage de index.html (3735 → structure modulaire)

```
ui/pwa/
├── index.html           (~200 lignes) - Structure HTML minimale
├── css/
│   ├── main.css         (~300 lignes) - Styles principaux
│   ├── components.css   (~200 lignes) - Composants UI
│   └── animations.css   (~100 lignes) - Animations
├── js/
│   ├── app.js           (~100 lignes) - Initialisation, config
│   ├── api.js           (~200 lignes) - Appels API, WebSocket
│   ├── upload.js        (~400 lignes) - Logique upload chunks
│   ├── ui.js            (~300 lignes) - Manipulation DOM, affichage
│   ├── storage.js       (~100 lignes) - LocalStorage, IndexedDB
│   ├── fingerprint.js   (~100 lignes) - Identification device
│   └── utils.js         (~100 lignes) - Fonctions utilitaires
└── manifest.json
```

### 3.4 Agent - Découpage de worker.py (1034 → ~5 fichiers)

```
agent/src/modules/
├── worker/
│   ├── __init__.py      (~50 lignes)  - Export AsyncRsyncWorker
│   ├── worker.py        (~300 lignes) - Classe principale, run()
│   ├── rsync.py         (~200 lignes) - Commandes rsync, parsing
│   ├── eta.py           (~150 lignes) - RobustEtaEstimator
│   ├── verification.py  (~150 lignes) - Vérification MHL
│   └── exceptions.py    (~50 lignes)  - RsyncRecoverableError, etc.
```

---

## 4. Priorités de Refactoring

### Phase 1 - Critique (synchronisation repo) 🔴
1. Copier tous les fichiers manquants du serveur vers le repo
2. Supprimer le tokens.yaml vide dans api/src/
3. Synchroniser les fichiers divergents

### Phase 2 - API (découpage main.py) 🟠
1. Créer structure `routes/` et `models/`
2. Extraire les endpoints par domaine
3. Tester chaque route individuellement

### Phase 3 - Dashboard UI 🟠
1. Créer structure `components/`, `api/`, `auth/`
2. Extraire les composants réutilisables
3. Séparer la logique métier de l'affichage

### Phase 4 - PWA (optionnel) 🟡
1. Séparer CSS/JS du HTML
2. Modulariser le JavaScript
3. Utiliser des modules ES6

### Phase 5 - Agent 🟡
1. Découper worker.py en modules
2. Extraire la logique rsync
3. Séparer l'estimation ETA

---

## 5. Avantages du Refactoring

1. **Lisibilité** : Fichiers plus courts, noms explicites
2. **Maintenabilité** : Modifications isolées, moins de conflits
3. **Testabilité** : Tests unitaires par module
4. **Réutilisabilité** : Composants partageables
5. **Debugging** : Erreurs localisées plus facilement
6. **Onboarding** : Nouveaux développeurs comprennent plus vite

---

## 6. Risques et Précautions

### Risques
- Casser des imports existants
- Références circulaires entre modules
- Régression fonctionnelle

### Précautions
- Faire un backup complet avant chaque phase
- Tester après chaque extraction
- Garder les anciens fichiers en .bak temporairement
- Documenter les nouveaux imports

---

*Rapport généré le 29/11/2025*
*🤖 Generated with [Claude Code](https://claude.com/claude-code)*
