# O-GMIT Notes - Application Capacitor

Application native iOS/Android pour la prise de notes terrain, avec stockage SQLite persistant.

## Pourquoi Capacitor ?

La version PWA d'O-GMIT Notes utilise IndexedDB pour le stockage local. Sur iOS Safari, les données IndexedDB peuvent être supprimées après **7 jours d'inactivité** (politique d'éviction Apple).

Cette version Capacitor résout ce problème en utilisant **SQLite natif**, qui n'est pas soumis à cette limitation.

## Architecture

```
app/
├── src/                        # Code source web
│   ├── index.html              # Interface principale
│   ├── css/main.css            # Styles
│   ├── js/
│   │   ├── app.js              # Logique principale
│   │   ├── db-sqlite.js        # Couche SQLite/localStorage
│   │   └── sync.js             # Synchronisation API
│   └── assets/icons/           # Icônes app
├── ios/                        # Projet Xcode (généré)
├── android/                    # Projet Android Studio (généré)
├── capacitor.config.ts         # Configuration Capacitor
├── package.json                # Dépendances
└── scripts/build.sh            # Script de build
```

## Prérequis

- Node.js 18+
- npm 9+
- Pour iOS: Xcode 15+ (macOS uniquement)
- Pour Android: Android Studio avec SDK 33+

## Installation

```bash
cd /Volumes/O-GMIT_Server/notes/app

# Installer les dépendances
npm install

# Initialiser le projet iOS
npx cap add ios
npx cap sync ios

# Initialiser le projet Android
npx cap add android
npx cap sync android
```

## Build et déploiement

### iOS

```bash
# Synchroniser les fichiers web
npx cap sync ios

# Ouvrir dans Xcode
npx cap open ios
```

Dans Xcode:
1. Sélectionner un appareil/simulateur
2. Cmd+R pour lancer

### Android

```bash
# Synchroniser les fichiers web
npx cap sync android

# Ouvrir dans Android Studio
npx cap open android
```

Dans Android Studio:
1. Sélectionner un appareil/émulateur
2. Cliquer sur Run

## Configuration

Au premier lancement, l'app demande:
- **URL du serveur**: `http://192.168.1.200:9003`
- **Token API**: Token d'authentification (demander à l'admin)

## Stockage des données

| Plateforme | Méthode | Emplacement |
|------------|---------|-------------|
| iOS | SQLite | `Library/CapacitorDatabase/` |
| Android | SQLite | Base de données app privée |
| Browser | localStorage | Fallback pour développement |

## Différences avec la PWA

| Fonctionnalité | PWA | Capacitor |
|----------------|-----|-----------|
| Stockage | IndexedDB (Dexie) | SQLite natif |
| Éviction iOS 7j | ⚠️ Oui | ✅ Non |
| Installation | Via navigateur | App Store / APK |
| GPS | Web Geolocation API | Plugin natif |
| Notifications | Push web | Push natif |

## Développement

### Mode développement web

Pour tester dans le navigateur:

```bash
# Serveur de développement simple
cd src
python3 -m http.server 8080
# Ouvrir http://localhost:8080
```

Note: En mode navigateur, le stockage utilise localStorage comme fallback.

### Live Reload

Pour le développement avec rechargement automatique:

```bash
# Dans capacitor.config.ts, ajouter:
server: {
  url: 'http://VOTRE_IP:8080',
  cleartext: true
}

# Puis resync
npx cap sync
```

## Plugins Capacitor utilisés

- `@capacitor/core` - Core framework
- `@capacitor/geolocation` - GPS natif
- `@capacitor/network` - État réseau
- `@capacitor/app` - Lifecycle app
- `@capacitor/status-bar` - Personnalisation barre de statut
- `@capacitor/splash-screen` - Écran de démarrage
- `@capacitor-community/sqlite` - Base de données SQLite

## Permissions requises

### iOS (Info.plist)
- `NSLocationWhenInUseUsageDescription` - Accès GPS
- `NSCameraUsageDescription` - Photos (si ajouté)

### Android (AndroidManifest.xml)
- `ACCESS_FINE_LOCATION` - GPS précis
- `ACCESS_COARSE_LOCATION` - GPS approximatif
- `INTERNET` - Accès réseau
- `ACCESS_NETWORK_STATE` - État réseau

## Dépannage

### SQLite ne se charge pas
Vérifier que le plugin est bien initialisé dans `db-sqlite.js`.

### GPS ne fonctionne pas
- iOS: Vérifier que les permissions sont accordées dans Réglages
- Android: Activer la localisation dans les paramètres système

### Erreur de connexion API
- Vérifier l'URL du serveur dans les paramètres
- S'assurer que le NAS est accessible sur le réseau local
- Vérifier le token API

## Versions

- v1.0.0 (2025-12-15): Version initiale Capacitor
  - Migration depuis PWA
  - SQLite natif
  - GPS via plugin Capacitor

## Voir aussi

- `../pwa/` - Version PWA originale
- `../CLAUDE.md` - Contexte complet B3 Notes
- `../docs/` - Documentation technique
