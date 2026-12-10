# O-GMIT — Outil de Gestion Média IT *(Prototype / Proof of Concept)*

> [!WARNING]
> **Statut : Prototype / Proof of Concept (archivé) — Remplacé par Bivouac-DIT**
>
> **O-GMIT** était un premier **prototype / Proof of Concept** développé pour l'ingest sécurisé, la préparation et le suivi des rushes sur tournage.
>
> Ce projet n'est plus maintenu : **il a été entièrement réécrit de zéro en Rust pour donner naissance à Bivouac-DIT** (voir le dépôt d'installation public : [remichapeaublanc/bivouac-dit-unraid](https://github.com/remichapeaublanc/bivouac-dit-unraid)).
>
> Ce dépôt est partagé à titre d'archive technique et de démonstration d'architecture.

> [!NOTE]
> **Nettoyage avant publication** : toutes les bases de données SQLite, données runtime, manifestes de tournage, listes d'opérateurs/invités, logos clients, mots de passe, tokens API et informations personnelles ont été supprimés du dépôt et de son historique Git.

---

## Description

O-GMIT explorait une suite modulaire pour la gestion de médias en production audiovisuelle : sécurisation des cartes mémoire sur le terrain, génération automatique de proxies matériels, prise de notes terrain hors-ligne et export vers le montage (XML FCP7 / Premiere Pro).

## Aperçu technique du prototype

| Métrique | Valeur |
|---|---|
| Fichiers de code | ~250 |
| Lignes de code | ~90 000 |
| Stack | Python / FastAPI (backend & agent macOS), React / TypeScript (dashboards), Vanilla JS / Capacitor (PWA offline-first), Docker |

## Les 5 Briques

| Brique | Nom | Fonction | Port API |
|---|---|---|---|
| **B0** | Hub | Control Center — Monitoring unifié des services | 8090 |
| **B1** | Backup | Ingest sécurisé des cartes mémoire (agent macOS + PWA + rsync / xxHash64) | 9001 |
| **B2** | Prep | Génération de proxies GPU (VAAPI HEVC 10-bit), dual timecode, organisation | 9002 |
| **B3** | Notes | PWA offline-first + app Capacitor de prise de notes terrain géolocalisées | 9003 |
| **B4** | Edit | Assistant monteur — génération XML FCP7 / Premiere Pro avec markers | 9004 |

## Architecture

```text
                    ┌─────────────────────────────────────┐
                    │           O-GMIT HUB (B0)           │
                    │         Control Center :8090        │
                    └─────────────────────────────────────┘
                                     │
       ┌─────────────┬───────────────┼───────────────┬─────────────┐
       │             │               │               │             │
       ▼             ▼               ▼               ▼             ▼
┌─────────────┐ ┌─────────────┐ ┌─────────────┐ ┌─────────────┐
│   BACKUP    │ │    PREP     │ │    NOTES    │ │    EDIT     │
│    (B1)     │ │    (B2)     │ │    (B3)     │ │    (B4)     │
│   :9001     │ │   :9002     │ │   :9003     │ │   :9004     │
│   :8501     │ │   :8502     │ │   :8030     │ │   :8504     │
│   :8010     │ │  + Workers  │ │   :8503     │ │             │
│  + Agent    │ │             │ │             │ │             │
└─────────────┘ └─────────────┘ └─────────────┘ └─────────────┘
```

## Fonctionnalités explorées

- **B1 — Backup** : copie via rsync avec empreintes xxHash64, détection de doublons par signature de carte, mode delta, reprise après coupure, agent macOS natif et PWA d'upload, authentification par tokens et SSE éphémères.
- **B2 — Prep** : transcodage proxy accéléré par GPU (Intel VAAPI HEVC 10-bit), file multi-workers priorisée, classification automatique des médias et extraction dual timecode (LTC audio + métadonnées FFprobe).
- **B3 — Notes** : PWA offline-first avec synchronisation bidirectionnelle, capture GPS et empaquetage mobile Capacitor.
- **B4 — Edit** : génération de séquences XML FCP7/Premiere multicam synchronisées par timecode avec intégration des markers terrain.

## Structure du dépôt

```text
├── agent/                  # Agent macOS d'ingest
├── INSTALLER.command       # Script d'installation macOS du prototype
├── docs/                   # Notes techniques (réseau, benchmarks GPU, workers)
└── server/
    ├── hub/                # B0 — Control Center
    ├── backup/             # B1 — API FastAPI, dashboard React, PWA
    ├── prep/               # B2 — API FastAPI, dashboard React, workers FFmpeg
    ├── notes/              # B3 — API FastAPI, PWA offline-first, app Capacitor, dashboard
    ├── edit/               # B4 — API FastAPI, générateur XML, dashboard
    └── shared/             # Configuration exemple & modules partagés
```

## Authentification (exemple)

Les endpoints `/api/*` attendaient un token configuré localement dans `server/shared/config/tokens.yaml` (jamais versionné) :

```bash
curl -H "X-API-Token: demo_admin_xxxxxxxxxxxxxxxx" http://localhost:9001/api/jobs
```

## Auteur

Développé par **Rémi Chapeaublanc** — aujourd'hui remplacé par **Bivouac-DIT**.
