# Migration O-GMIT : Synology DS920+ vers Unraid Orico CF56 Pro

**Version:** v13.0.0
**Date migration:** 2026-01-06 / 2026-01-07
**Statut:** TERMINEE

---

## Sommaire

1. [Vue d'ensemble](#1-vue-densemble)
2. [Configuration Serveur Unraid](#2-configuration-serveur-unraid)
3. [Interfaces Reseau](#3-interfaces-reseau)
4. [Stacks Docker (Dockge)](#4-stacks-docker-dockge)
5. [Points de montage SMB](#5-points-de-montage-smb)
6. [Modifications effectuees](#6-modifications-effectuees)
7. [Bonnes pratiques etablies](#7-bonnes-pratiques-etablies)
8. [Checklist de validation](#8-checklist-de-validation)

---

## 1. Vue d'ensemble

### Ancien systeme (Synology DS920+)

| Element | Valeur |
|---------|--------|
| NAS | Synology DS920+ |
| IP principale | 192.168.1.200 |
| SSH Port | 2222 |
| Docker | docker-compose classique |
| Volumes | /volume1/O-GMIT_Server, /volume1/O-GMIT_Data |

### Nouveau systeme (Unraid Orico CF56 Pro)

| Element | Valeur |
|---------|--------|
| NAS | Unraid Orico CF56 Pro |
| Interfaces | Multi-interface (Thunderbolt + WiFi + Ethernet) |
| Docker | Dockge (interface web de gestion des stacks) |
| Volumes | /mnt/system/appdata/o-gmit (code), /mnt/user/DATA (donnees) |

### Avantages migration

- Performance Thunderbolt (~200 Mo/s vs ~100 Mo/s en Ethernet)
- Multi-interface pour differents usages (plateau, distant, direct)
- Interface Dockge plus intuitive pour gestion Docker
- Flexibilite Unraid pour extensions futures

---

## 2. Configuration Serveur Unraid

### Structure des dossiers

```
/mnt/system/appdata/o-gmit/     # Code serveur (SSD cache)
├── backup/                      # B1 - Ingest
├── prep/                        # B2 - Preparation
├── notes/                       # B3 - Notes terrain
├── edit/                        # B4 - XML Export
├── hub/                         # B0 - Control Center
├── shared/                      # Config + Data partages
│   ├── config/
│   └── data/
└── docs/

/mnt/user/DATA/                  # Donnees (Array Unraid)
├── PROJET/
│   └── RUSHES/
└── PROXIES/
```

### Configuration SSH (~/.ssh/config)

```
Host nas-ogmit
    HostName 10.10.1.1
    User root
    Port 22
```

---

## 3. Interfaces Reseau

### Configuration multi-interface

| Interface | IP | Subnet | Usage | Performance |
|-----------|-----|--------|-------|-------------|
| Thunderbolt 1 | 10.10.1.1 | 255.255.255.0 | Mac principal (Agent) | ~200 Mo/s |
| Thunderbolt 2 | 10.10.2.1 | 255.255.255.0 | Mac secondaire | ~200 Mo/s |
| WiFi (Hotspot) | 192.168.0.1 | 255.255.255.0 | iPads, PWA terrain | ~20 Mo/s |
| Ethernet | 192.168.1.100 | 255.255.255.0 | Internet, acces externe | ~100 Mo/s |
| Tailscale (VPN) | 100.64.0.1 | - | Acces distant | Variable |

### Ports exposes (tous interfaces)

| Service | Port | Description |
|---------|------|-------------|
| Dockge | 5001 | Interface gestion Docker |
| B0 Hub | 8090 | Control Center |
| B1 Backup API | 9001 | API ingest |
| B1 Backup Dash | 8501 | Dashboard React |
| B1 Backup PWA | 8010 | PWA Agent Web |
| B2 Prep API | 9002 | API preparation |
| B2 Prep Dash | 8502 | Dashboard |
| B3 Notes API | 9003 | API notes |
| B3 Notes PWA | 8030 | PWA Notes |
| B3 Notes Dash | 8503 | Dashboard |
| B4 Edit API | 9004 | API XML export |
| B4 Edit Dash | 8504 | Dashboard |

---

## 4. Stacks Docker (Dockge)

### Organisation des stacks

Chaque brique est un stack Dockge independant :

| Stack | Containers | Chemin compose |
|-------|------------|----------------|
| b0-hub | b0-hub-api | /opt/stacks/b0-hub |
| b1-backup | b1-backup-api, b1-backup-dash, b1-backup-pwa | /opt/stacks/b1-backup |
| b2-prep | b2-prep-api, b2-prep-dash, b2-prep-worker-* | /opt/stacks/b2-prep |
| b3-notes | b3-notes-api, b3-notes-pwa, b3-notes-dash | /opt/stacks/b3-notes |
| b4-edit | b4-edit-api, b4-edit-dash | /opt/stacks/b4-edit |

### Convention de nommage

- **Containers:** `bX-<brique>-<service>` (ex: b1-backup-api)
- **Stacks:** `bX-<brique>` (ex: b1-backup)
- **Volumes:** Montage direct vers `/mnt/system/appdata/o-gmit/<brique>`

### Acces Dockge

- URL: `http://<IP_INTERFACE>:5001`
- Exemples:
  - Thunderbolt: http://10.10.1.1:5001
  - WiFi: http://192.168.0.1:5001
  - Ethernet: http://192.168.1.100:5001

---

## 5. Points de montage SMB

### Shares Unraid

| Share | Chemin Unraid | Usage |
|-------|---------------|-------|
| appdata | /mnt/system/appdata | Code serveur (o-gmit/) |
| DATA | /mnt/user/DATA | Donnees rushes |

### Montage sur Mac

```bash
# Code serveur (via Thunderbolt)
open smb://10.10.1.1/appdata
# Monte sur: /Volumes/appdata/o-gmit/

# Donnees (via Thunderbolt)
open smb://10.10.1.1/DATA
# Monte sur: /Volumes/DATA/

# Credentials
# User: ogmit
# Pass: ogmitagent
```

---

## 6. Modifications effectuees

### Agent macOS (2026-01-06)

| Fichier | Modification |
|---------|--------------|
| agent/.env | API_BASE_URL: 10.10.1.1:9001, NAS_LOCAL_MOUNT: /Volumes/DATA |
| agent/installer_config.json | IPs Unraid, SMB paths, VPN IP |
| agent/.env.template | Exemples Unraid |
| agent/CLAUDE.md | Documentation v1.3.0 |
| agent/README.md | Instructions installation Unraid |

### PWA B1 Backup (2026-01-07)

| Fichier | Modification |
|---------|--------------|
| shared/config/settings.yaml | api_url_alias: api-backup (au lieu de api-ingest) |
| backup/pwa/nginx.conf | CSP connect-src pour toutes les interfaces |
| backup/pwa/js/config.js | GUEST_TOKEN format demo_guest_* |

---

## 7. Bonnes pratiques etablies

### 7.1 Configuration CSP (Content Security Policy)

**REGLE CRITIQUE:** Le CSP dans nginx.conf doit inclure TOUTES les interfaces reseau.

```nginx
# Exemple CSP pour PWA B1
set $csp_policy "...";
set $csp_policy "${csp_policy}connect-src 'self' ";
set $csp_policy "${csp_policy}http://10.10.1.1:* ";    # Thunderbolt 1
set $csp_policy "${csp_policy}http://10.10.2.1:* ";    # Thunderbolt 2
set $csp_policy "${csp_policy}http://192.168.0.1:* ";  # WiFi
set $csp_policy "${csp_policy}http://192.168.1.100:* ";# Ethernet
set $csp_policy "${csp_policy}ws://10.10.1.1:* ";      # WebSocket TB1
set $csp_policy "${csp_policy}ws://192.168.0.1:* ";    # WebSocket WiFi
set $csp_policy "${csp_policy}https://api-backup.example.com ";  # Public
set $csp_policy "${csp_policy}https://*.example.com ";           # Wildcard
set $csp_policy "${csp_policy}wss://*.example.com; ";            # WSS Public
```

### 7.2 Source de verite pour URLs

**settings.yaml** est la source de verite pour les URLs d'API.

```yaml
# shared/config/settings.yaml
urls:
  api_url_fallback: "http://192.168.0.1:9001"   # Fallback WiFi
  api_url_alias: "api-backup"                   # Alias pour domaine public
```

Les PWA/Dashboard lisent cette config au demarrage et construisent les URLs dynamiquement.

### 7.3 Format des tokens API

**Nouveau format v13:** `lrt_<role>_<id>_<hash>`

| Type | Exemple | Usage |
|------|---------|-------|
| Admin | demo_admin_xxx_yyy | Acces complet |
| Team | demo_team_xxx_yyy | Operateurs |
| Guest | demo_guest_xxx_yyy | Acces lecture seule |

Les tokens sont stockes dans `/Volumes/appdata/o-gmit/backup/api/tokens.yaml`.

### 7.4 Pas de valeurs hardcodees

- **INTERDIT:** IPs hardcodees dans le code JavaScript/Python
- **AUTORISE:** Fallback sur IP WiFi (192.168.0.1) dans settings.yaml
- **RAISON:** L'interface reseau peut changer (Thunderbolt/WiFi/Ethernet)

---

## 8. Checklist de validation

### Infrastructure

- [x] Serveur Unraid operationnel
- [x] Interfaces reseau configurees (TB1, TB2, WiFi, Ethernet)
- [x] Partages SMB accessibles
- [x] Dockge installe et accessible
- [x] SSH configure (nas-ogmit)

### Stacks Docker

- [x] B0 Hub deploye
- [x] B1 Backup deploye et fonctionnel
- [x] B2 Prep deploye
- [x] B3 Notes deploye et fonctionnel
- [x] B4 Edit deploye

### Agent macOS

- [x] Configuration .env mise a jour
- [x] installer_config.json mis a jour
- [x] Test connexion API (Thunderbolt)
- [x] Test montage SMB DATA

### PWA B1 Backup

- [x] CSP configure pour toutes interfaces
- [x] GUEST_TOKEN format v13
- [x] Test depuis WiFi (192.168.0.1)
- [x] Test depuis domaine public (upload.example.com)

### Documentation

- [x] CLAUDE.md global mis a jour (v13.0.0)
- [x] Ce document cree
- [ ] NETWORK_CONFIG.md a creer
- [ ] Audit hardcoded values sur B0-B4

---

## Annexe: Commits Git

| Commit | Description |
|--------|-------------|
| `484f93b` | feat(migration): Unraid - agent macOS + PWA B1 config |
| `8d93891` | fix(B1): GUEST_TOKEN migration vers format demo_guest_* |

---

**Document cree:** 2026-01-07
**Auteur:** Migration automatisee avec Claude Code
