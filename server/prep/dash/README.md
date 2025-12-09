# O-GMIT Dashboard React

**Version:** 11.0.0

Dashboard principal de O-GMIT en React, remplaçant l'ancienne interface Streamlit depuis la v11.0.0.

## Stack technique

- **React 18** + TypeScript
- **Vite** (build tool)
- **Tailwind CSS** (styling)
- **Lucide React** (icônes)

## Architecture

```
dashboard/
├── src/
│   ├── components/     # Composants React
│   │   ├── JobCard.tsx
│   │   ├── JobsList.tsx
│   │   ├── CreateJobForm.tsx
│   │   ├── LoginForm.tsx
│   │   ├── ProgressBar.tsx
│   │   ├── Sidebar.tsx
│   │   ├── StatusBadge.tsx
│   │   └── dialogs/
│   │       ├── DeltaDialog.tsx
│   │       ├── DuplicateDialog.tsx
│   │       ├── ResumeDialog.tsx
│   │       └── ...
│   ├── hooks/          # Hooks personnalisés
│   │   └── useApi.ts   # Gestion état + polling
│   ├── services/       # Services API
│   │   └── api.ts
│   ├── types/          # Types TypeScript
│   │   └── api.ts
│   ├── contexts/       # Contextes React
│   │   └── ToastContext.tsx
│   ├── App.tsx         # Composant principal
│   ├── main.tsx        # Point d'entrée
│   └── index.css       # Styles globaux
├── dist/               # Build de production
├── Dockerfile          # Nginx avec fichiers statiques
├── nginx.conf          # Config proxy API
└── package.json
```

## Accès

- **URL** : http://192.168.1.200:8501
- **Port Docker** : 8501 (configurable via `DASHBOARD_PORT`)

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
docker-compose up -d --build dashboard

# Voir les logs
docker logs ogmit-dashboard -f
```

## Fonctionnalités

- Authentification par token
- Liste des jobs en temps réel (polling 2s)
- Création de jobs avec métadonnées
- Dialogs de confirmation (DELTA, DUPLICATE, RESUME)
- Modification des métadonnées post-transfert
- Panel d'administration
- Notifications toast
