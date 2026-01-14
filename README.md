# O-GMIT - Outil de Gestion Média IT

**Version:** 14.0.0
**Date:** Janvier 2026
**Serveur:** Unraid Orico CF56 Pro

---

## Description

O-GMIT est une suite d'outils professionnels pour la gestion de médias en production vidéo/cinéma. Conçu pour le terrain, il assure la **sécurité, l'organisation et la traçabilité** des rushes depuis l'ingest jusqu'à l'export vers le montage.

## Statistiques du projet

| Métrique | Valeur |
|----------|--------|
| Fichiers de code | 255 |
| Lignes de code | ~90 000 |
| Stack | Python/FastAPI (60%), React/TypeScript (23%), Vanilla JS (13%) |

## Les 5 Briques

| Brique | Nom | Description | Statut | Port API |
|--------|-----|-------------|--------|----------|
| **B0** | Hub | Control Center - Monitoring unifié | **Production** | 8090 |
| **B1** | Backup | Ingest sécurisé des cartes mémoire | **Production** | 9001 |
| **B2** | Prep | Génération proxies, organisation rushes | **Production** | 9002 |
| **B3** | Notes | PWA Offline-First pour notes terrain | **Production** | 9003 |
| **B4** | Edit | Assistant monteur - XML FCP7/Premiere | **Production** | 9004 |

## Architecture

```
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

## Fonctionnalités principales

### B1 - Backup (Production)
- **Transfert sécurisé** : Copie via rsync avec vérification xxHash64
- **Détection de doublons** : Signature de carte, évite les copies redondantes
- **Mode Delta** : Copie uniquement les nouveaux fichiers
- **Reprise après erreur** : Continue un transfert interrompu
- **Multi-agents** : Agent macOS natif (~200 Mo/s) + PWA pour mobile
- **Dashboard React** : Interface moderne avec authentification SSO

### B2 - Prep (Production)
- **Proxies automatiques** : Génération GPU VAAPI (HEVC 10-bit)
- **Multi-workers** : 2 workers parallèles avec priorités
- **Organisation** : Structure RUSHES/, PROXIES/, PHOTOS/, SOUNDS/
- **Dual timecode** : Extraction LTC audio + métadonnées FFprobe
- **Classification** : 7 catégories de fichiers automatiques

### B3 - Notes (Production)
- **PWA Offline-First** : Fonctionne sans réseau
- **Sync bidirectionnelle** : Réconciliation automatique des conflits
- **GPS capture** : Géolocalisation des notes terrain
- **App Capacitor** : Version iOS/Android native (pas d'éviction 7j)

### B4 - Edit (Production)
- **XML FCP7** : Génération automatique pour Premiere Pro
- **Multicam** : Synchronisation par timecode
- **Notes intégrées** : Markers depuis B3 dans la timeline
- **Dashboard** : Sélection jours, opérateurs, résolution/FPS

## Containers Docker (Dockge)

| Stack | Containers | Ports |
|-------|------------|-------|
| hub | ogmit-hub | 8090 |
| backup | ogmit-backup-api, ogmit-backup-dash, ogmit-backup-pwa | 9001, 8501, 8010 |
| prep | ogmit-prep-api, ogmit-prep-dash, ogmit-prep-worker-1/2, ogmit-prep-worker-meta-1/2 | 9002, 8502 |
| notes | ogmit-notes-api, ogmit-notes-pwa, ogmit-notes-dash | 9003, 8030, 8503 |
| edit | ogmit-edit-api, ogmit-edit-dash | 9004, 8504 |

## Structure du projet

```
/mnt/user/appdata/o-gmit/       # Serveur Unraid (source de vérité)
├── hub/                        # B0 - Control Center
├── backup/                     # B1 - Ingest sécurisé
│   ├── api/                    # FastAPI backend
│   ├── dash/                   # React dashboard
│   └── pwa/                    # PWA agent web
├── prep/                       # B2 - Préparation rushes
│   ├── api/                    # FastAPI + orchestrateur
│   ├── dash/                   # React dashboard
│   ├── worker/                 # Workers proxy FFmpeg
│   └── worker-meta/            # Worker scan + classification
├── notes/                      # B3 - Notes terrain
│   ├── api/                    # FastAPI backend
│   ├── pwa/                    # PWA offline-first
│   └── app/                    # App Capacitor iOS/Android
├── edit/                       # B4 - Assistant monteur
│   ├── api/                    # FastAPI + XML generator
│   └── dash/                   # React dashboard
└── shared/                     # Ressources partagées
    ├── config/                 # YAML centralisée
    └── data/                   # Bases SQLite runtime
```

## URLs et Ports

### Réseau local (WiFi plateau)

| Service | URL |
|---------|-----|
| Hub | http://192.168.0.1:8090 |
| Backup Dashboard | http://192.168.0.1:8501 |
| Backup PWA | http://192.168.0.1:8010 |
| Prep Dashboard | http://192.168.0.1:8502 |
| Notes PWA | http://192.168.0.1:8030 |
| Edit Dashboard | http://192.168.0.1:8504 |
| Dockge | http://192.168.0.1:5001 |

### URLs publiques (domaines)

| Service | URL |
|---------|-----|
| Hub | https://hub.example.com |
| Upload | https://upload.example.com |
| Backup | https://backup.example.com |
| Prep | https://prep.example.com |
| Notes | https://note.example.com |
| Edit | https://edit.example.com |

## Authentification

Toutes les API nécessitent un token dans le header `X-API-Token` :

```bash
# Sans token -> 401 Unauthorized
curl http://192.168.0.1:9001/api/jobs

# Avec token -> OK
curl -H "X-API-Token: demo_xxx" http://192.168.0.1:9001/api/jobs
```

Les tokens sont configurés dans `shared/config/tokens.yaml`.

## Documentation

| Document | Description |
|----------|-------------|
| [CLAUDE.md](CLAUDE.md) | Guide Claude Code global |
| backup/CLAUDE.md | Contexte B1 Backup |
| prep/CLAUDE.md | Contexte B2 Prep |
| notes/CLAUDE.md | Contexte B3 Notes |
| edit/CLAUDE.md | Contexte B4 Edit |

## Changelog v14.0.0

- **Toutes briques en production** : B0 Hub et B4 Edit passent en production
- **16 containers Docker** : Architecture complète opérationnelle sur Unraid
- **Nettoyage logs** : Réduction verbosité (heartbeat, PWA debug, SSE ping)
- **Documentation** : Mise à jour complète pour environnement Unraid

### v13.1.0 (précédent)

- **Migration Unraid** : Nouveau serveur Orico CF56 Pro (Intel i5-1240P)
- **GPU encoding** : VAAPI HEVC 10-bit avec priorités multi-workers
- **Dual timecode** : Extraction LTC audio + métadonnées B2
- **Dashboard B4** : Sélection jours, config séquence, notes count
- **Sécurité** : Tokens SSE éphémères, auth SSO cookies partagés

## Auteur

Développé par **Rémi Chapeaublanc** pour la production audiovisuelle.

## Licence

Propriétaire - Tous droits réservés
