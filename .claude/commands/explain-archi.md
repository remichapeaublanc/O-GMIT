---
description: Génère des diagrammes ASCII de l'architecture O-GMIT
argument-hint: [global|B0|B1|B2|B3|B4|flux-données|containers]
model: haiku
---

# Explain Architecture - Diagrammes ASCII

Génère des diagrammes ASCII pour visualiser l'architecture O-GMIT.

---

## TYPES DE DIAGRAMMES DISPONIBLES

### 1. `global` - Vue d'ensemble complète
Architecture des 5 briques avec leurs connexions.

### 2. `B0|B1|B2|B3|B4` - Architecture d'une brique
Structure interne d'une brique spécifique.

### 3. `flux-données` - Flux de données entre briques
Comment les données circulent dans le système.

### 4. `containers` - Architecture Docker
Vue des containers et leurs ports.

---

## DIAGRAMMES PRÉ-DÉFINIS

### global
```
                        ┌─────────────────────────────────┐
                        │         O-GMIT HUB (B0)         │
                        │       Control Center :8090      │
                        └─────────────────────────────────┘
                                       │
          ┌────────────┬───────────────┼───────────────┬────────────┐
          │            │               │               │            │
          ▼            ▼               ▼               ▼            ▼
    ┌──────────┐ ┌──────────┐   ┌──────────┐   ┌──────────┐
    │  BACKUP  │ │   PREP   │   │  NOTES   │   │   EDIT   │
    │   (B1)   │ │   (B2)   │   │   (B3)   │   │   (B4)   │
    │  :9001   │ │  :9002   │   │  :9003   │   │  :9004   │
    │PRODUCTION│ │   DEV    │   │PROTOTYPE │   │PROTOTYPE │
    └──────────┘ └──────────┘   └──────────┘   └──────────┘
          │            │               │               │
          └────────────┴───────────────┴───────────────┘
                               │
                    ┌──────────────────────┐
                    │   shared/            │
                    │   ├── config/        │
                    │   └── data/          │
                    └──────────────────────┘
```

### B1 (Backup)
```
┌─────────────────────────────────────────────────────────────────┐
│                        B1 BACKUP                                 │
├─────────────────────────────────────────────────────────────────┤
│                                                                 │
│  ┌─────────────┐    ┌─────────────┐    ┌─────────────┐         │
│  │   PWA       │───▶│    API      │◀───│  Dashboard  │         │
│  │   :8010     │    │   :9001     │    │   :8501     │         │
│  │  (terrain)  │    │  (FastAPI)  │    │  (React)    │         │
│  └─────────────┘    └──────┬──────┘    └─────────────┘         │
│                            │                                    │
│                            ▼                                    │
│                    ┌───────────────┐                            │
│                    │    Agent      │                            │
│                    │   (macOS)     │                            │
│                    │  Polling USB  │                            │
│                    └───────┬───────┘                            │
│                            │                                    │
│                            ▼                                    │
│                    ┌───────────────┐                            │
│                    │  shared/data  │                            │
│                    │  tasks.json   │                            │
│                    │  files_index  │                            │
│                    └───────────────┘                            │
│                                                                 │
└─────────────────────────────────────────────────────────────────┘
```

### B2 (Prep)
```
┌─────────────────────────────────────────────────────────────────┐
│                        B2 PREP                                   │
├─────────────────────────────────────────────────────────────────┤
│                                                                 │
│  ┌─────────────┐         ┌─────────────┐                        │
│  │  Dashboard  │────────▶│    API      │                        │
│  │   :8502     │         │   :9002     │                        │
│  │ (Streamlit) │         │  (FastAPI)  │                        │
│  └─────────────┘         └──────┬──────┘                        │
│                                 │                               │
│                    ┌────────────┼────────────┐                  │
│                    ▼            ▼            ▼                  │
│             ┌──────────┐ ┌──────────┐ ┌──────────┐              │
│             │  Worker  │ │  Worker  │ │  Scanner │              │
│             │  Proxy   │ │   Meta   │ │          │              │
│             │ (FFmpeg) │ │(FFprobe) │ │          │              │
│             └──────────┘ └──────────┘ └──────────┘              │
│                    │            │            │                  │
│                    └────────────┼────────────┘                  │
│                                 ▼                               │
│                    ┌───────────────────────┐                    │
│                    │   /mnt/user/DATA/     │                    │
│                    │   PROXIES générés     │                    │
│                    └───────────────────────┘                    │
│                                                                 │
└─────────────────────────────────────────────────────────────────┘
```

### flux-données
```
┌─────────────────────────────────────────────────────────────────┐
│                    FLUX DE DONNÉES O-GMIT                        │
├─────────────────────────────────────────────────────────────────┤
│                                                                 │
│   TERRAIN                STUDIO                  POST-PROD      │
│                                                                 │
│  ┌─────────┐         ┌─────────────┐         ┌─────────────┐   │
│  │  Carte  │         │   Rushes    │         │   Proxies   │   │
│  │ mémoire │────────▶│  sécurisés  │────────▶│   + XML     │   │
│  └─────────┘   B1    └─────────────┘   B2    └─────────────┘   │
│       │                     │                       │          │
│       ▼                     ▼                       ▼          │
│  ┌─────────┐         ┌─────────────┐         ┌─────────────┐   │
│  │  Notes  │         │   Index     │         │  Timeline   │   │
│  │ terrain │────────▶│  fichiers   │────────▶│   montage   │   │
│  └─────────┘   B3    └─────────────┘   B4    └─────────────┘   │
│                                                                 │
└─────────────────────────────────────────────────────────────────┘
```

### containers
```
┌─────────────────────────────────────────────────────────────────┐
│                    CONTAINERS DOCKER                             │
├─────────────────────────────────────────────────────────────────┤
│                                                                 │
│  NAS Unraid (192.168.0.1 WiFi / 10.10.1.1 Thunderbolt)          │
│  ┌─────────────────────────────────────────────────────────┐   │
│  │                                                         │   │
│  │  B0   ogmit-hub              :8090                      │   │
│  │  ─────────────────────────────────────                  │   │
│  │  B1   ogmit-backup-api       :9001  (PRODUCTION)        │   │
│  │       ogmit-backup-dash      :8501                      │   │
│  │       ogmit-backup-pwa       :8010                      │   │
│  │  ─────────────────────────────────────                  │   │
│  │  B2   ogmit-prep-api         :9002                      │   │
│  │       ogmit-prep-dash        :8502                      │   │
│  │       ogmit-prep-worker-proxy                           │   │
│  │       ogmit-prep-worker-meta                            │   │
│  │  ─────────────────────────────────────                  │   │
│  │  B3   ogmit-notes-api        :9003                      │   │
│  │       ogmit-notes-pwa        :8030                      │   │
│  │  ─────────────────────────────────────                  │   │
│  │  B4   ogmit-edit-api         :9004                      │   │
│  │       ogmit-edit-dash        :8504                      │   │
│  │                                                         │   │
│  └─────────────────────────────────────────────────────────┘   │
│                                                                 │
│  Mac Local                                                      │
│  ┌─────────────────────────────────────────────────────────┐   │
│  │  Agent B1 (Python)  - Polling USB, rsync transfers      │   │
│  └─────────────────────────────────────────────────────────┘   │
│                                                                 │
└─────────────────────────────────────────────────────────────────┘
```

---

## WORKFLOW

### Étape 1 : Identifier le type de diagramme
Depuis `$ARGUMENTS` : global, Bx, flux-données, ou containers

### Étape 2 : Générer le diagramme
- Utiliser les templates ci-dessus
- Adapter si demande spécifique

### Étape 3 : Ajouter contexte si utile
- Ports et URLs d'accès
- Statut des services
- Liens vers documentation

---

## DÉMARRAGE

**Type de diagramme :** $ARGUMENTS

1. Identifie le type demandé
2. Génère le diagramme ASCII approprié
3. Ajoute les informations contextuelles

**Diagrammes disponibles : global, B0, B1, B2, B3, B4, flux-données, containers**
