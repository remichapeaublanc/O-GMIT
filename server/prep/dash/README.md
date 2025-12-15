# O-GMIT B2 Prep Dashboard

**Version:** 3.1.0
**Brique:** B2 Prep (Génération Proxies)

Dashboard de préparation des rushes en React, interface principale pour la Brique 2.

## Stack technique

- **React 18** + TypeScript
- **Vite** (build tool)
- **Tailwind CSS** (styling)
- **Lucide React** (icônes)

## Architecture

```
dash/
├── src/
│   ├── components/          # Composants React
│   │   ├── SmartSorter.tsx  # Liste intelligente groupée
│   │   ├── TaskCard.tsx     # Carte tâche
│   │   ├── WorkersPanel.tsx # Panel multi-workers
│   │   ├── Sidebar.tsx      # Stats + contrôles
│   │   ├── LoginForm.tsx    # Authentification
│   │   └── ...
│   ├── services/
│   │   └── api.ts           # Client API REST
│   ├── types/
│   │   └── api.ts           # Types TypeScript
│   ├── contexts/
│   │   └── ToastContext.tsx # Notifications
│   ├── App.tsx              # Composant principal
│   └── main.tsx             # Point d'entrée
├── dist/                    # Build de production
├── Dockerfile               # Nginx avec fichiers statiques
├── nginx.conf               # Config proxy API
└── package.json
```

## Accès

- **URL** : http://192.168.1.200:8502
- **Port Docker** : 8502

## Authentification

Le dashboard requiert un token API (partagé avec B1).
Les tokens sont définis dans `/backup/api/tokens.yaml`.

## Développement local

```bash
# Installer les dépendances
npm install

# Lancer en mode développement
npm run dev

# Build de production
npm run build
```

## Déploiement Docker

```bash
# Build et démarrage du container
cd /volume1/O-GMIT_Server
docker-compose build prep-dash
docker-compose up -d prep-dash

# Voir les logs
docker logs ogmit-prep-dash -f
```

## Fonctionnalités

- Authentification par token
- Liste des tâches groupées (SmartSorter)
- Multi-workers avec pause/resume/kill
- Pipeline 3 modes (MANUAL, SEMI_AUTO, FULL_AUTO)
- Profils FFmpeg configurables
- Progression temps réel (polling 5s)
- Notifications toast

---

*Mis à jour le 15 décembre 2025*
