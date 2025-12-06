# O-GMIT v12.0.0 - Nomenclature et Architecture Unifiée

**Date:** 2025-12-06
**Version:** 12.0.0

---

## 1. Vue d'ensemble des Briques

O-GMIT est composé de **5 briques** indépendantes, chacune avec un rôle spécifique :

| Brique | Nom Court | Nom Complet | Description |
|--------|-----------|-------------|-------------|
| **B0** | `hub` | **Hub** | Control Center - Monitoring unifié de toutes les briques |
| **B1** | `backup` | **Backup** | Ingest sécurisé des cartes mémoire vers le NAS |
| **B2** | `prep` | **Preparation** | Filtrage rushes, organisation, génération proxies |
| **B3** | `notes` | **Notes** | PWA Offline-First pour notes terrain |
| **B4** | `edit` | **Edit** | Assistant monteur - Génération XML FCP7/Premiere |

---

## 2. Composants par Brique

Chaque brique peut avoir jusqu'à 4 types de composants :

| Type | Suffixe | Description | Technologie |
|------|---------|-------------|-------------|
| **API** | `-api` | Backend REST | FastAPI (Python) |
| **Dashboard** | `-dash` | Interface admin web | React ou Streamlit |
| **Agent** | `-agent` | Client lourd natif | Python (macOS) |
| **PWA** | `-pwa` | App web progressive | JavaScript + Service Worker |

### Tableau des composants

| Brique | API | Dashboard | Agent | PWA |
|--------|-----|-----------|-------|-----|
| **B0 Hub** | `hub` (intégré) | (intégré à l'API) | - | - |
| **B1 Backup** | `backup-api` | `backup-dash` | `backup-agent` | `backup-pwa` |
| **B2 Prep** | `prep` (API+Dash) | (intégré) | - | - |
| **B3 Notes** | `notes` (API+PWA) | - | - | (intégré) |
| **B4 Edit** | `edit` (API+Dash) | (intégré) | - | - |

---

## 3. Ports Réseau

### Logique de numérotation

- **API** : Port 900X (où X = numéro de brique)
- **Dashboard** : Port 850X
- **PWA** : Port 80X0

### Tableau des ports

| Brique | API | Dashboard | PWA | Agent |
|--------|-----|-----------|-----|-------|
| **B0 Hub** | 8000 | (intégré) | - | - |
| **B1 Backup** | 9001 | 8501 | 8010 | (local) |
| **B2 Prep** | 9002 | 8502 | - | - |
| **B3 Notes** | 9003 | - | 8030 | - |
| **B4 Edit** | 9004 | 8504 | - | - |

### URLs d'accès (réseau local)

| Service | URL |
|---------|-----|
| Hub (Control Center) | http://192.168.1.200:8000 |
| Backup Dashboard | http://192.168.1.200:8501 |
| Backup PWA | http://192.168.1.200:8010 |
| Backup API | http://192.168.1.200:9001/api |
| Prep Dashboard | http://192.168.1.200:8502 |
| Notes PWA | http://192.168.1.200:8030 |
| Edit Dashboard | http://192.168.1.200:8504 |

---

## 4. Noms des Containers Docker

Convention : `ogmit-{brique}[-{composant}]`

| Container | Service | Description |
|-----------|---------|-------------|
| `ogmit-hub` | Hub | Control Center |
| `ogmit-backup-api` | Backup API | Backend FastAPI |
| `ogmit-backup-dash` | Backup Dashboard | React dashboard |
| `ogmit-backup-pwa` | Backup PWA | Agent web (Nginx) |
| `ogmit-prep` | Prep | API + Dashboard Streamlit |
| `ogmit-notes` | Notes | API + PWA (Nginx) |
| `ogmit-edit` | Edit | API + Dashboard Streamlit |

---

## 5. Structure des Dossiers

### Sur le NAS (Source de vérité)

```
/volume1/O-GMIT_Server/           # Code source
│
├── hub/                          # B0 - Control Center
│   ├── src/
│   │   └── main.py              # API + Dashboard intégré
│   ├── Dockerfile
│   └── requirements.txt
│
├── backup/                       # B1 - Backup
│   ├── api/                      # Backend FastAPI
│   │   ├── src/
│   │   │   ├── main.py
│   │   │   ├── state.py
│   │   │   ├── routes/
│   │   │   └── models/
│   │   ├── tests/
│   │   ├── Dockerfile
│   │   └── requirements.txt
│   ├── dash/                     # Dashboard React
│   │   ├── src/
│   │   ├── dist/                # Build compilé
│   │   ├── Dockerfile
│   │   └── package.json
│   ├── pwa/                      # PWA Agent Web
│   │   ├── js/
│   │   ├── css/
│   │   ├── nginx.conf
│   │   └── index.html
│   └── agent/                    # Agent macOS
│       ├── src/
│       ├── requirements.txt
│       └── README.md
│
├── prep/                         # B2 - Preparation
│   ├── src/
│   │   ├── main.py              # API
│   │   ├── dashboard.py         # Streamlit
│   │   ├── filter_rules.py
│   │   ├── organizer.py
│   │   └── proxy_factory.py
│   ├── Dockerfile
│   └── requirements.txt
│
├── notes/                        # B3 - Notes
│   ├── src/
│   │   └── main.py              # API
│   ├── pwa/
│   │   ├── js/
│   │   ├── css/
│   │   ├── sw.js
│   │   └── index.html
│   ├── nginx.conf
│   ├── Dockerfile
│   └── requirements.txt
│
├── edit/                         # B4 - Edit
│   ├── src/
│   │   ├── main.py              # API
│   │   ├── dashboard.py         # Streamlit
│   │   ├── xml_generator.py
│   │   └── media_index.py
│   ├── Dockerfile
│   └── requirements.txt
│
├── shared/                       # Partagé entre briques
│   ├── config/                   # Configuration
│   │   ├── settings.yaml
│   │   ├── constants.yaml
│   │   └── tokens.yaml
│   └── data/                     # Données runtime
│       ├── tasks.json
│       ├── files_index.db
│       └── backups/
│
├── docs/                         # Documentation
│   ├── architecture/
│   ├── guides/
│   └── NOMENCLATURE.md          # Ce fichier
│
├── docker-compose.yml
├── .env
└── README.md
```

### Données métier

```
/volume1/O-GMIT_Data/             # Données métier (rushes, etc.)
├── PROD_*/                       # Productions
├── .proxies/                     # Proxies générés (B2)
├── .notes/                       # Notes terrain (B3)
├── .exports/                     # Exports XML (B4)
└── .uploads_temp/                # Uploads temporaires
```

---

## 6. Vocabulaire de Communication

### Quand on parle d'un composant

| Expression | Signification |
|------------|---------------|
| "l'API backup" | `backup-api` - Backend FastAPI Brique 1 |
| "le dash backup" | `backup-dash` - Dashboard React Brique 1 |
| "la PWA backup" | `backup-pwa` - App mobile pour uploads |
| "l'agent backup" | `backup-agent` - App macOS native |
| "le hub" | Control Center - monitoring unifié |
| "prep" | Brique 2 complète (API + Dashboard) |
| "notes" | Brique 3 complète (API + PWA) |
| "edit" | Brique 4 complète (API + Dashboard) |

### Commandes Docker courantes

```bash
# Redémarrer un service
docker restart ogmit-backup-api
docker restart ogmit-backup-dash

# Voir les logs
docker logs ogmit-backup-api --tail 50
docker logs ogmit-notes -f

# Rebuild un service
docker-compose build backup-api
docker-compose build prep

# Redémarrer après rebuild
docker-compose up -d backup-api
```

---

## 7. Reverse Proxy (Production)

### Configuration Nginx suggérée

Pour l'accès via domaines personnalisés (ex: dashboard.example.com) :

```nginx
# Hub - hub.domain.com
server {
    listen 443 ssl;
    server_name hub.domain.com;
    location / {
        proxy_pass http://192.168.1.200:8000;
        proxy_set_header Host $host;
        proxy_set_header X-Real-IP $remote_addr;
    }
}

# Backup Dashboard - dashboard.domain.com
server {
    listen 443 ssl;
    server_name dashboard.domain.com;
    location / {
        proxy_pass http://192.168.1.200:8501;
        proxy_set_header Host $host;
        proxy_set_header X-Real-IP $remote_addr;
    }
    location /api/ {
        proxy_pass http://192.168.1.200:9001;
    }
}

# Backup PWA - pwa.domain.com
server {
    listen 443 ssl;
    server_name pwa.domain.com;
    location / {
        proxy_pass http://192.168.1.200:8010;
        proxy_set_header Host $host;
        proxy_set_header X-Real-IP $remote_addr;
    }
}

# Notes PWA - notes.domain.com
server {
    listen 443 ssl;
    server_name notes.domain.com;
    location / {
        proxy_pass http://192.168.1.200:8030;
        proxy_set_header Host $host;
        proxy_set_header X-Real-IP $remote_addr;
    }
}
```

### Domaines suggérés

| Service | Domaine suggéré |
|---------|-----------------|
| Hub | `hub.domain.com` |
| Backup Dashboard | `dashboard.domain.com` |
| Backup PWA | `pwa.domain.com` ou `upload.domain.com` |
| Prep Dashboard | `prep.domain.com` |
| Notes PWA | `notes.domain.com` |
| Edit Dashboard | `edit.domain.com` |

---

## 8. Migration vers NAS Production (ORICO)

### Différences de configuration

| Paramètre | NAS Dev (Synology) | NAS Prod (ORICO) |
|-----------|-------------------|------------------|
| IP | 192.168.1.200 | À définir |
| Volume données | /volume1/O-GMIT_Data | À définir |
| SSH Port | 2222 | Standard (22) |
| Docker path | /usr/local/bin/docker | docker |

### Checklist migration

1. [ ] Copier tout `/volume1/O-GMIT_Server/` vers le NAS prod
2. [ ] Adapter `.env` avec les nouvelles IPs
3. [ ] Adapter `docker-compose.yml` (chemins volumes)
4. [ ] Vérifier accès volumes de données
5. [ ] `docker-compose build`
6. [ ] `docker-compose up -d`
7. [ ] Tester chaque service

---

## 9. Résumé Visuel

```
                        ┌─────────────────────────────────────┐
                        │           O-GMIT HUB (B0)           │
                        │         Control Center              │
                        │            :8000                    │
                        └─────────────────────────────────────┘
                                         │
         ┌───────────────┬───────────────┼───────────────┬───────────────┐
         │               │               │               │               │
         ▼               ▼               ▼               ▼               │
┌─────────────────┐ ┌─────────────┐ ┌─────────────┐ ┌─────────────┐      │
│     BACKUP      │ │    PREP     │ │    NOTES    │ │    EDIT     │      │
│      (B1)       │ │    (B2)     │ │    (B3)     │ │    (B4)     │      │
├─────────────────┤ ├─────────────┤ ├─────────────┤ ├─────────────┤      │
│ backup-api      │ │  prep       │ │  notes      │ │  edit       │      │
│   :9001         │ │   :9002     │ │   :9003     │ │   :9004     │      │
├─────────────────┤ ├─────────────┤ ├─────────────┤ ├─────────────┤      │
│ backup-dash     │ │  (dash)     │ │             │ │  (dash)     │      │
│   :8501         │ │   :8502     │ │             │ │   :8504     │      │
├─────────────────┤ └─────────────┘ ├─────────────┤ └─────────────┘      │
│ backup-pwa      │                 │  (pwa)      │                      │
│   :8010         │                 │   :8030     │                      │
├─────────────────┤                 └─────────────┘                      │
│ backup-agent    │                                                      │
│   (macOS)       │                                                      │
└─────────────────┘                                                      │
```

---

## 10. Historique des changements

| Date | Version | Changement |
|------|---------|------------|
| 2025-12-06 | v12.0.0 | Migration vers architecture unifiée, nouvelle nomenclature |
| - | v11.x | Brique 1 uniquement (api, dashboard, pwa séparés) |
