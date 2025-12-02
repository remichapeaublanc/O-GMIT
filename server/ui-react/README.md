# O-GMIT Dashboard React (Prototype)

Version prototype du dashboard O-GMIT en React, en parallèle de l'interface Streamlit existante.

## Objectif

Évaluer si React résout les problèmes de stabilité rencontrés avec Streamlit :
- Bugs `@st.fragment` avec rafraîchissement automatique
- Erreurs JavaScript "removeChild" lors de changements d'état brutaux
- Latence due au polling Streamlit

## Stack technique

- **React 18** + TypeScript
- **Vite** (build tool ultra-rapide)
- **Tailwind CSS** (styling)
- **Lucide React** (icônes)

## Architecture

```
ui-react/
├── src/
│   ├── components/     # Composants React
│   │   ├── JobCard.tsx
│   │   ├── JobsList.tsx
│   │   ├── LoginForm.tsx
│   │   ├── ProgressBar.tsx
│   │   ├── Sidebar.tsx
│   │   └── StatusBadge.tsx
│   ├── hooks/          # Hooks personnalisés
│   │   └── useApi.ts   # Gestion état + polling
│   ├── services/       # Services API
│   │   └── api.ts
│   ├── types/          # Types TypeScript
│   │   └── api.ts
│   ├── App.tsx         # Composant principal
│   ├── main.tsx        # Point d'entrée
│   └── index.css       # Styles globaux
├── Dockerfile          # Build multi-stage
├── nginx.conf          # Config proxy API
└── package.json
```

## Accès

- **URL** : http://192.168.1.200:8502
- **Port Docker** : 8502 (configurable via `REACT_PORT`)

## Comparaison avec Streamlit

| Aspect | Streamlit (8501) | React (8502) |
|--------|------------------|--------------|
| Polling | 2.5s via @fragment | 2s via setInterval |
| State | Session state (rerun) | React state (immutable) |
| DOM | Virtuel Streamlit | Virtuel React |
| Erreurs JS | Fréquentes (fragment) | Rares (React stable) |
| Temps réel | Polling uniquement | Polling (WebSocket prévu) |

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
cd /volume1/docker/O-GMIT_Server
docker-compose up -d --build ui-react

# Voir les logs
docker logs ogmit-react-server -f
```

## Prochaines étapes

1. [ ] Tester la stabilité avec changements d'état brutaux
2. [ ] Comparer les performances avec Streamlit
3. [ ] Ajouter WebSocket pour temps réel natif
4. [ ] Formulaire de création de job
5. [ ] Vue historique des jobs archivés

## Notes

Ce prototype fonctionne en **parallèle** de l'interface Streamlit existante.
Les deux interfaces consomment la même API et sont interchangeables.
