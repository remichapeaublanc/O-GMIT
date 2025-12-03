# O-GMIT - Orchestrator Global Media Ingest Tool

**Version:** 11.0.0
**Date:** 3 décembre 2025

---

## Description

O-GMIT est un système professionnel de transfert sécurisé de fichiers médias (rushes vidéo) depuis des cartes mémoire vers un NAS Synology. Conçu pour les productions vidéo/cinéma, il garantit l'intégrité des données avec vérification par hash et détection automatique des doublons.

## Fonctionnalités

- **Transfert sécurisé** : Copie via rsync avec vérification xxHash64
- **Détection de doublons** : Évite les copies redondantes automatiquement
- **Mode Delta** : Copie uniquement les nouveaux fichiers
- **Reprise après erreur** : Continue un transfert interrompu
- **Multi-agents** : Agent macOS natif + PWA pour téléphone/tablette
- **Dashboard React** : Interface moderne et réactive
- **Traçabilité** : Logs complets de toutes les opérations

## Architecture

```
┌────────────────────────────────────────────────┐
│              NAS SYNOLOGY (Docker)              │
│  ┌──────────┐  ┌───────────┐  ┌─────────────┐  │
│  │   API    │  │ Dashboard │  │  PWA Agent  │  │
│  │ FastAPI  │  │   React   │  │ JavaScript  │  │
│  │  :9000   │  │   :8501   │  │    :8080    │  │
│  └──────────┘  └───────────┘  └─────────────┘  │
└────────────────────────────────────────────────┘
         │                │
    ┌────┴────┐      ┌────┴────┐
    │ Agent   │      │   PWA   │
    │ macOS   │      │  Mobile │
    └─────────┘      └─────────┘
```

## Structure du Projet

```
O-GMIT_Master/
├── server/              # Code serveur (miroir du NAS)
│   ├── api/            # API FastAPI
│   ├── dashboard/      # Dashboard React
│   ├── pwa/            # PWA Agent Web
│   └── config/         # Configuration
│
├── agent/              # Agent macOS
│   └── src/
│       ├── main.py
│       └── modules/
│
└── docs/               # Documentation
    ├── architecture/
    ├── audits/
    ├── guides/
    └── planning/
```

## Installation

### Serveur (NAS Synology)

```bash
# Cloner le repo sur le NAS
git clone https://github.com/remichapeaublanc/O-GMIT.git /volume1/O-GMIT_Server

# Configurer les variables
cp .env.template .env
nano .env

# Démarrer les services
docker-compose up -d
```

### Agent macOS

```bash
# Cloner le repo
git clone https://github.com/remichapeaublanc/O-GMIT.git ~/O-GMIT

# Créer l'environnement virtuel
cd ~/O-GMIT/agent
python3 -m venv venv
source venv/bin/activate
pip install -r requirements.txt

# Configurer
cp .env.template .env
nano .env  # Renseigner API_URL et API_TOKEN

# Lancer
python3 src/main.py
```

## Utilisation

1. **Insérer une carte** mémoire dans le Mac
2. **L'agent détecte** automatiquement la carte
3. **Ouvrir le Dashboard** (http://NAS_IP:8501)
4. **Saisir les métadonnées** (projet, cadreur, caméra, date)
5. **Lancer le transfert**
6. **Attendre la vérification** (status VERIFIED_OK)
7. **Éjecter la carte** en toute sécurité

## URLs par défaut

| Service | URL | Description |
|---------|-----|-------------|
| Dashboard | http://NAS_IP:8501 | Interface principale |
| PWA | http://NAS_IP:8080 | Agent mobile |
| API | http://NAS_IP:9000 | API REST |

## Documentation

- [CLAUDE.md](CLAUDE.md) - Guide pour Claude Code
- [docs/architecture/](docs/architecture/) - Documentation technique
- [docs/guides/](docs/guides/) - Guides utilisateur
- [docs/planning/ROADMAP_FONCTIONNALITES.md](docs/planning/ROADMAP_FONCTIONNALITES.md) - Roadmap

## Changelog v11.0.0

- **Suppression Streamlit** : Le dashboard React devient l'interface principale
- **Restructuration** : Nouvelle organisation des dossiers (dashboard/, pwa/)
- **Simplification Docker** : 3 services au lieu de 4
- **Documentation** : Mise à jour complète

## Contribution

Ce projet est développé par Rémi Chapeaublanc pour un usage en production vidéo.

## Licence

Propriétaire - Tous droits réservés
