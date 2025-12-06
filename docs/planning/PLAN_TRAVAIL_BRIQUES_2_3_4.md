# Plan de Travail : Briques 2, 3, 4 + Control Center

**Version** : 1.1
**Date** : 2025-12-06
**Objectif** : Mise en production avant le projet Orico DIT Station
**Contrainte** : Temps limité - priorisation stricte

---

## 0. Vue d'Ensemble des Composants

```
┌─────────────────────────────────────────────────────────────────────────┐
│                    O-GMIT CONTROL CENTER (NOUVEAU)                       │
│                         Port 8000 (React)                                │
│  ┌─────────────────────────────────────────────────────────────────┐    │
│  │  [Santé NAS]  [Docker Status]  [Stockage]  [Réseau]  [Alertes]  │    │
│  └─────────────────────────────────────────────────────────────────┘    │
│                                                                          │
│  ┌──────────────┐ ┌──────────────┐ ┌──────────────┐ ┌──────────────┐   │
│  │  BRIQUE 1    │ │  BRIQUE 2    │ │  BRIQUE 3    │ │  BRIQUE 4    │   │
│  │  Backup      │ │  Preparation │ │  Notes       │ │  Editor      │   │
│  │  ✅ 3 jobs   │ │  🔄 2 proxies│ │  📝 45 notes │ │  📦 1 export │   │
│  │  [Ouvrir →]  │ │  [Ouvrir →]  │ │  [Ouvrir →]  │ │  [Ouvrir →]  │   │
│  └──────────────┘ └──────────────┘ └──────────────┘ └──────────────┘   │
└─────────────────────────────────────────────────────────────────────────┘
         │                 │                 │                 │
         ▼                 ▼                 ▼                 ▼
┌──────────────┐  ┌──────────────┐  ┌──────────────┐  ┌──────────────┐
│  Dashboard   │  │  Dashboard   │  │  PWA Notes   │  │  Dashboard   │
│  Brique 1    │  │  Brique 2    │  │  Brique 3    │  │  Brique 4    │
│  Port 8501   │  │  Port 8502   │  │  Port 8080   │  │  Port 8503   │
└──────────────┘  └──────────────┘  └──────────────┘  └──────────────┘
```

---

## 1. État des Lieux

### 1.1 Brique 1 : Rushes Backup ✅ EN PRODUCTION

| Composant | Statut | Version |
|-----------|--------|---------|
| API Server | ✅ Production | v11.5.4 |
| Dashboard React | ✅ Production | v11.5.4 |
| PWA Agent Web | ✅ Production | v11.5.4 |
| Agent macOS | ✅ Production | v11.5.4 |

**Actions restantes Brique 1** (issues de l'audit) :
- [ ] PATH-001 : Validation chemins API (sécurité)
- [ ] VERIFY-001 : Confirmer vérification Source & Destination
- [ ] JSON-001 : Backup automatique tasks.json

### 1.2 Documentation Disponible

| Document | Brique | Prêt |
|----------|--------|------|
| `ARCHITECTURE_BRIQUE_2_RUSHES_PREPARATION.md` | 2 | ✅ |
| `ARCHITECTURE_BRIQUE_3_OPERATORS_NOTES.md` | 3 | ✅ |
| `ARCHITECTURE_BRIQUE_4_EDITOR_ASSISTANT.md` | 4 | ✅ |
| `SPECS_FILTRAGE_EXHAUSTIF_MULTICAM.md` | 2 | ✅ |
| `SPECS_FFPROBE_METADATA.md` | 2 | ✅ |
| `SPECS_PWA_OFFLINE_FIRST.md` | 3 | ✅ |
| `SPECS_XML_FCP7_PREMIERE.md` | 4 | ✅ |
| `ARCHITECTURE_MATERIELLE_ORICO_DIT_STATION.md` | Infra | ✅ |

---

## 2. Priorisation des Briques

### 2.1 Analyse des Dépendances

```
BRIQUE 1 (Backup) ────────────────────────────────────────────────
     │                                                    ✅ DONE
     ▼
BRIQUE 2 (Preparation) ───────────────────────────────────────────
     │  - Filtrage rushes                                CRITIQUE
     │  - Organisation dossiers                          pour projet
     │  - Génération proxies                             Orico
     ▼
BRIQUE 4 (Editor Assistant) ──────────────────────────────────────
     │  - XML FCP7 pour Premiere                         Dépend de
     │  - Index clips                                    Brique 2
     │
     ▼
BRIQUE 3 (Operators Notes) ───────────────────────────────────────
     │  - PWA Offline-First                              Indépendant
     │  - Notes invités                                  mais moins
     │  - 150 utilisateurs Wi-Fi                         urgent
```

### 2.2 Ordre de Priorité

| Priorité | Brique | Raison |
|----------|--------|--------|
| **P0** | Brique 2 | Critique pour projet Orico (proxy factory pour monteurs) |
| **P1** | Brique 4 | Dépend de Brique 2, utile immédiatement après |
| **P2** | Brique 3 | Peut attendre, 150 invités = feature bonus |

---

## 3. Plan Brique 2 : Rushes Preparation

### 3.1 Scope Minimal Viable (MVP)

Pour le projet Orico, on a besoin de :

| Feature | Priorité | Complexité |
|---------|----------|------------|
| **Filtrage rushes automatique** | CRITIQUE | Moyenne |
| **Organisation par jour/cadreur** | CRITIQUE | Faible |
| **Génération proxies 720p HEVC** | CRITIQUE | Haute |
| Extraction métadonnées FFprobe | Utile | Moyenne |
| Liens symboliques | Utile | Faible |

### 3.2 Architecture Technique

```
/Volumes/O-GMIT_Server/
├── preparation/                    # NOUVEAU
│   ├── src/
│   │   ├── __init__.py
│   │   ├── filter.py              # Filtrage multi-fabricants
│   │   ├── organizer.py           # Organisation dossiers
│   │   ├── metadata.py            # Extraction FFprobe
│   │   └── proxy_queue.py         # File d'attente proxies
│   ├── Dockerfile
│   └── requirements.txt
│
├── proxy-factory/                  # NOUVEAU
│   ├── src/
│   │   ├── __init__.py
│   │   ├── transcoder.py          # FFmpeg QSV
│   │   ├── worker.py              # Worker pool
│   │   └── watcher.py             # Watchfolder
│   ├── Dockerfile
│   └── requirements.txt
```

### 3.3 Tâches Détaillées

#### Phase 1 : Filtrage Rushes (2-3 sessions)

| Tâche | Description | Specs |
|-------|-------------|-------|
| 2.1.1 | Créer `preparation/src/filter.py` | `SPECS_FILTRAGE_EXHAUSTIF_MULTICAM.md` |
| 2.1.2 | Implémenter `identify_source()` | Fingerprint par fabricant |
| 2.1.3 | Implémenter matrice de filtrage | Masters/Symbiotes/Proxies/Parasites |
| 2.1.4 | Gérer chaptering GoPro | Regex `G[HXL](\d{2})(\d{4})` |
| 2.1.5 | Gérer volumes atomiques (Insta360) | Copie dossier entier |
| 2.1.6 | Tests unitaires par fabricant | RED, ARRI, Sony, DJI, GoPro |

#### Phase 2 : Organisation (1-2 sessions)

| Tâche | Description |
|-------|-------------|
| 2.2.1 | Créer `preparation/src/organizer.py` |
| 2.2.2 | Structure `YYYY-MM-DD/Cadreur/Camera/` |
| 2.2.3 | Liens symboliques vers rushes originaux |
| 2.2.4 | Renommage sécurisé (sources consommateur) |

#### Phase 3 : Proxy Factory (3-4 sessions)

| Tâche | Description | Specs |
|-------|-------------|-------|
| 2.3.1 | Créer `proxy-factory/src/transcoder.py` | `SPECS_PROXY_PREMIERE_PRO.md` |
| 2.3.2 | Commande FFmpeg QSV HEVC 10-bit | Voir CLAUDE.md |
| 2.3.3 | Worker pool (2-3 jobs parallèles) | GNU Parallel ou Python multiprocessing |
| 2.3.4 | Watchfolder pour déclenchement auto | inotify ou polling |
| 2.3.5 | Progress reporting vers API | Nouveau endpoint `/api/proxies/` |
| 2.3.6 | Gestion des erreurs/retry | Backoff exponentiel |

#### Phase 4 : Intégration (1-2 sessions)

| Tâche | Description |
|-------|-------------|
| 2.4.1 | Endpoints API `/api/preparation/` |
| 2.4.2 | Événements `backup_completed` → déclenchement |
| 2.4.3 | UI Dashboard pour statut proxies |
| 2.4.4 | Tests d'intégration end-to-end |

### 3.4 Estimation Brique 2

| Phase | Sessions estimées |
|-------|-------------------|
| Phase 1 : Filtrage | 2-3 |
| Phase 2 : Organisation | 1-2 |
| Phase 3 : Proxy Factory | 3-4 |
| Phase 4 : Intégration | 1-2 |
| **Total** | **7-11 sessions** |

---

## 4. Plan Brique 4 : Editor Assistant

### 4.1 Scope MVP

| Feature | Priorité | Complexité |
|---------|----------|------------|
| **Génération XML FCP7** | CRITIQUE | Moyenne |
| Index clips SQLite | Utile | Faible |
| Interface Dashboard | Utile | Moyenne |

### 4.2 Tâches Détaillées

#### Phase 1 : Génération XML (2-3 sessions)

| Tâche | Description | Specs |
|-------|-------------|-------|
| 4.1.1 | Créer `editor-assistant/src/xml_generator.py` | `SPECS_XML_FCP7_PREMIERE.md` |
| 4.1.2 | Template xmeml v5 avec lxml | Voir specs |
| 4.1.3 | Mapping métadonnées → `<logginginfo>` | scene, shot, take, lognote |
| 4.1.4 | Gestion pathurl (file://) | Encodage URL strict |
| 4.1.5 | Audio stéréo (2 pistes mono linkées) | Voir specs |
| 4.1.6 | Tests import Premiere Pro | Validation manuelle |

#### Phase 2 : Index et UI (1-2 sessions)

| Tâche | Description |
|-------|-------------|
| 4.2.1 | SQLite `media_index.db` pour clips |
| 4.2.2 | Endpoint API `/api/editor/generate-xml` |
| 4.2.3 | UI Dashboard pour sélection/export |

### 4.3 Estimation Brique 4

| Phase | Sessions estimées |
|-------|-------------------|
| Phase 1 : XML Generator | 2-3 |
| Phase 2 : Index et UI | 1-2 |
| **Total** | **3-5 sessions** |

---

## 5. Plan Brique 3 : Operators Notes (P2)

### 5.1 Scope MVP

| Feature | Priorité | Complexité |
|---------|----------|------------|
| PWA Offline-First | Moyenne | Haute |
| IndexedDB + Dexie.js | Moyenne | Moyenne |
| Sync avec serveur | Moyenne | Moyenne |
| Upload médias invités | Basse | Haute (TUS) |

### 5.2 Note

Cette brique peut être **reportée** si le temps manque. Les 150 invités peuvent utiliser la PWA existante (Brique 1) en mode simplifié.

### 5.3 Estimation Brique 3

| Phase | Sessions estimées |
|-------|-------------------|
| PWA Offline-First | 3-4 |
| Sync serveur | 2-3 |
| Upload TUS | 2-3 |
| **Total** | **7-10 sessions** |

---

## 6. Planning Global

### 6.1 Ordre d'Exécution Optimal

```
SEMAINE 1-2 : BRIQUE 2 - Filtrage + Organisation
├── 2.1.1 → 2.1.6 : Filtrage multi-fabricants
└── 2.2.1 → 2.2.4 : Organisation dossiers

SEMAINE 2-3 : BRIQUE 2 - Proxy Factory
├── 2.3.1 → 2.3.6 : Transcodeur FFmpeg QSV
└── 2.4.1 → 2.4.4 : Intégration API/Dashboard

SEMAINE 3-4 : BRIQUE 4 - Editor Assistant
├── 4.1.1 → 4.1.6 : Génération XML FCP7
└── 4.2.1 → 4.2.3 : Index et UI

SEMAINE 4+ (SI TEMPS) : BRIQUE 3 - Operators Notes
└── PWA Offline-First + Sync
```

### 6.2 Jalons Critiques

| Jalon | Description | Bloquant pour |
|-------|-------------|---------------|
| **J0** | Control Center fonctionnel | Monitoring global |
| **J1** | Filtrage rushes fonctionnel | Organisation |
| **J2** | Proxy Factory opérationnel | Projet Orico |
| **J3** | XML FCP7 généré | Monteurs |
| J4 | PWA Offline | Invités (optionnel) |

### 6.3 Risques et Mitigations

| Risque | Impact | Mitigation |
|--------|--------|------------|
| FFmpeg QSV non dispo sur NAS | Bloquant | Tester sur Orico CF56 directement |
| Temps insuffisant Brique 3 | Moyen | Reporter post-projet |
| Bug critique Brique 1 | Haut | Isolation stricte (CLAUDE.md) |

---

## 7. Checklist de Démarrage

### Avant de commencer Brique 2

- [ ] Relire `SPECS_FILTRAGE_EXHAUSTIF_MULTICAM.md`
- [ ] Relire `SPECS_FFPROBE_METADATA.md`
- [ ] Vérifier structure dossiers NAS
- [ ] Tester FFmpeg QSV sur machine cible
- [ ] Créer branche Git `feature/brique-2`

### Règles pendant le développement

- [ ] **Isolation** : Ne pas toucher à Brique 1
- [ ] **Tests** : Tester chaque fabricant individuellement
- [ ] **Commits** : Un commit par feature
- [ ] **Documentation** : Mettre à jour CLAUDE.md si nouveau pattern

---

## 8. Références

| Document | Usage |
|----------|-------|
| `CLAUDE.md` | Règles et méthodologie |
| `SPECS_FILTRAGE_EXHAUSTIF_MULTICAM.md` | Filtrage rushes |
| `SPECS_PROXY_PREMIERE_PRO.md` | FFmpeg QSV |
| `SPECS_XML_FCP7_PREMIERE.md` | Génération XML |
| `SPECS_PWA_OFFLINE_FIRST.md` | IndexedDB/Workbox |
| `ARCHITECTURE_MATERIELLE_ORICO_DIT_STATION.md` | Contraintes matérielles |
