# O-GMIT Brique 3 : Operators Notes - Rapport d'Architecture

**Version** : 1.0 - Draft
**Date** : 6 décembre 2025
**Auteur** : Rémi Chapeaublanc & Claude Code

---

## Table des matières

1. [Résumé exécutif](#1-résumé-exécutif)
2. [Analyse des besoins](#2-analyse-des-besoins)
3. [Principes d'architecture](#3-principes-darchitecture)
4. [Architecture technique](#4-architecture-technique)
5. [Application PWA](#5-application-pwa)
6. [Synchronisation Offline-First](#6-synchronisation-offline-first)
7. [Modèle de données](#7-modèle-de-données)
8. [Matching Notes ↔ Rushes](#8-matching-notes--rushes)
9. [Interface utilisateur](#9-interface-utilisateur)
10. [Intégration inter-briques](#10-intégration-inter-briques)
11. [Déploiement](#11-déploiement)
12. [Annexes](#12-annexes)

---

## ⚠️ DOCUMENT DE RÉFÉRENCE OBLIGATOIRE

**Avant toute implémentation, consulter** : `docs/specs/SPECS_PWA_OFFLINE_FIRST.md`

Ce document contient les contraintes techniques critiques identifiées par la recherche :
- **iOS : Installation OBLIGATOIRE** (règle des 7 jours Safari)
- **IndexedDB + Dexie.js** (pas localStorage)
- **Workbox** pour Service Worker
- **Outbox Pattern** avec sync_queue
- **Stratégie multi-fallback** pour la synchronisation

---

## 1. Résumé exécutif

### 1.1 Objectif

La Brique 3 "Operators Notes" permet aux cadreurs de documenter leurs prises pendant ou après le tournage. Ces notes sont ensuite liées aux rushes correspondants pour aider le monteur à retrouver rapidement les bonnes séquences.

### 1.2 Contraintes clés

| Contrainte | Implication technique |
|------------|----------------------|
| **100% Offline** | PWA avec stockage local complet |
| **Multi-device** | iPhone, Android, Desktop (navigateur) |
| **Hors réseau** | Fonctionne sans WiFi ni 4G |
| **Sync automatique** | Quand le réseau est disponible |
| **Simple et intuitif** | Interface minimaliste, utilisable avec des gants |
| **Terrain** | Écran lisible en plein soleil, gros boutons |

### 1.3 Cas d'usage principal

```
TERRAIN (sans réseau)                    RETOUR AU CAMP (avec réseau)

┌─────────────────────┐                  ┌─────────────────────┐
│  Cadreur filme      │                  │  Cadreur connecte   │
│  une scène          │                  │  son téléphone      │
│         │           │                  │  au WiFi du NAS     │
│         ▼           │                  │         │           │
│  Ouvre l'app PWA    │                  │         ▼           │
│  (fonctionne offline)│                 │  Sync automatique   │
│         │           │                  │  des notes          │
│         ▼           │                  │         │           │
│  Dicte ou tape      │                  │         ▼           │
│  sa note            │     ──────▶      │  Notes visibles     │
│         │           │                  │  dans le Dashboard  │
│         ▼           │                  │         │           │
│  Note stockée       │                  │         ▼           │
│  localement         │                  │  Matching avec      │
│                     │                  │  les rushes B1/B2   │
└─────────────────────┘                  └─────────────────────┘
```

---

## 2. Analyse des besoins

### 2.1 Le problème

Sur un tournage multi-caméras, les cadreurs filment des centaines de plans par jour. Sans documentation :

- Le monteur passe des heures à chercher "la scène avec la moto au coucher de soleil"
- Les cadreurs oublient ce qu'ils ont filmé il y a 3 jours
- Les bonnes prises sont noyées parmi les ratées

### 2.2 Moments de prise de notes

| Moment | Contexte | Contraintes |
|--------|----------|-------------|
| **Pendant le tournage** | Entre deux prises | Ultra rapide, mains occupées, possiblement avec gants |
| **Pause déjeuner** | Temps calme | Plus de détails possibles |
| **Fin de journée** | Avant de rendre les cartes | Dernière chance avant backup |
| **Après backup** | Cartes déjà sauvegardées | Association rétroactive via Dashboard |

### 2.3 Types de notes

| Type | Exemple | Fréquence |
|------|---------|-----------|
| **Action** | "Moto double une voiture, beau coucher de soleil" | Très fréquent |
| **Technique** | "Mise au point ratée sur ce plan" | Fréquent |
| **Logistique** | "Changé de carte à 14h30" | Occasionnel |
| **Collaboration** | "Sandro a filmé sous un autre angle" | Fréquent |
| **Favori** | "GARDER - Super plan !" | Occasionnel |

### 2.4 Granularité des notes

**Décision importante** : Les notes sont associées à des **ensembles de rushes** (cartes sauvegardées), pas à des fichiers individuels.

Pourquoi :
- Plus rapide à saisir (pas besoin de chercher le bon fichier)
- Plus réaliste sur le terrain (le cadreur ne connaît pas le nom du fichier)
- Le matching précis peut se faire ensuite via timecode/date approximatifs
- Le monteur a quand même l'information contextuelle

---

## 3. Principes d'architecture

### 3.1 Offline-First

```
┌─────────────────────────────────────────────────────────────────────────────────┐
│                           OFFLINE-FIRST ARCHITECTURE                             │
│                                                                                  │
│   DEVICE (iPhone/Android/Desktop)                                               │
│   ┌─────────────────────────────────────────────────────────────────────────┐   │
│   │                                                                          │   │
│   │   ┌─────────────────┐         ┌─────────────────┐                       │   │
│   │   │   PWA (HTML/JS) │         │   IndexedDB     │                       │   │
│   │   │                 │◀───────▶│   (Local Store) │                       │   │
│   │   │   Vue.js ou     │         │                 │                       │   │
│   │   │   Vanilla JS    │         │   • notes[]     │                       │   │
│   │   │                 │         │   • sync_queue[]│                       │   │
│   │   └────────┬────────┘         │   • user_prefs  │                       │   │
│   │            │                  └─────────────────┘                       │   │
│   │            │                                                             │   │
│   │   ┌────────▼────────┐                                                   │   │
│   │   │  Service Worker │                                                   │   │
│   │   │                 │                                                   │   │
│   │   │  • Cache assets │                                                   │   │
│   │   │  • Background   │                                                   │   │
│   │   │    sync         │                                                   │   │
│   │   └────────┬────────┘                                                   │   │
│   │            │                                                             │   │
│   └────────────┼─────────────────────────────────────────────────────────────┘   │
│                │                                                                  │
│                │  Quand réseau disponible                                        │
│                ▼                                                                  │
│   ┌─────────────────────────────────────────────────────────────────────────┐   │
│   │                            NAS (Serveur)                                 │   │
│   │                                                                          │   │
│   │   ┌─────────────────┐         ┌─────────────────┐                       │   │
│   │   │  API Brique 3   │         │   notes.db      │                       │   │
│   │   │  (FastAPI)      │◀───────▶│   (SQLite)      │                       │   │
│   │   │  :9020          │         │                 │                       │   │
│   │   └─────────────────┘         └─────────────────┘                       │   │
│   │                                                                          │   │
│   └─────────────────────────────────────────────────────────────────────────┘   │
│                                                                                  │
└─────────────────────────────────────────────────────────────────────────────────┘
```

### 3.2 Indépendance

La Brique 3 fonctionne **indépendamment** :

- Si Brique 1 crashe → Les notes continuent à être prises
- Si Brique 2 crashe → Les notes sont quand même synchronisées
- Si le NAS est éteint → L'app fonctionne offline

La communication avec les autres briques se fait uniquement lors de la synchronisation.

### 3.3 Multi-device

Chaque cadreur peut avoir :
- Son iPhone personnel
- Une tablette partagée sur le plateau
- L'accès au Dashboard sur un PC

Toutes les notes sont synchronisées et fusionnées sur le serveur.

---

## 4. Architecture technique

### 4.1 Stack technologique

| Composant | Technologie | Justification |
|-----------|-------------|---------------|
| **App Mobile** | PWA (Progressive Web App) | Multi-plateforme, installable, offline |
| **Framework UI** | Vanilla JS ou Vue.js (léger) | Pas de dépendance lourde, offline-first |
| **Stockage local** | **IndexedDB + Dexie.js** | Grande capacité, API fluide, TypeScript |
| **Service Worker** | **Workbox (Google)** | Gestion cache et Background Sync robuste |
| **Gestion d'état** | **TanStack Query** (optionnel) | Optimistic UI, cache serveur |
| **API Serveur** | FastAPI (Python) | Cohérent avec les autres briques |
| **Base de données** | SQLite | Léger, pas de serveur externe |

> **IMPORTANT** : Ne PAS utiliser localStorage (limité à 5 Mo, synchrone, bloque le thread). Voir `SPECS_PWA_OFFLINE_FIRST.md` pour les détails.

### 4.2 Pourquoi PWA plutôt qu'app native ?

| Critère | PWA | App Native |
|---------|-----|------------|
| Multi-plateforme | ✅ Un seul code | ❌ iOS + Android séparés |
| Installation | ✅ Via navigateur | ❌ App Store (délais, review) |
| Mises à jour | ✅ Instantanées | ❌ Via stores |
| Offline | ✅ Service Worker | ✅ Natif |
| Accès fichiers | ⚠️ Limité | ✅ Complet |
| Notifications | ✅ Push notifications | ✅ Natif |
| Développement | ✅ 100% offline possible | ❌ Besoin de compte dev |

**Verdict** : PWA est suffisant pour notre cas d'usage (prise de notes simple).

### 4.3 Vue d'ensemble

```
┌─────────────────────────────────────────────────────────────────────────────────┐
│                              BRIQUE 3 : OPERATORS NOTES                          │
│                                                                                  │
│   ┌───────────────────────────────────────────────────────────────────────┐     │
│   │                            PWA CLIENTS                                 │     │
│   │                                                                        │     │
│   │   ┌─────────────┐    ┌─────────────┐    ┌─────────────┐               │     │
│   │   │   iPhone    │    │   Android   │    │   Desktop   │               │     │
│   │   │   Cadreur A │    │   Cadreur B │    │   Dashboard │               │     │
│   │   └──────┬──────┘    └──────┬──────┘    └──────┬──────┘               │     │
│   │          │                  │                  │                       │     │
│   │          └──────────────────┼──────────────────┘                       │     │
│   │                             │                                          │     │
│   └─────────────────────────────┼──────────────────────────────────────────┘     │
│                                 │                                                │
│                                 │ Sync (quand réseau)                            │
│                                 ▼                                                │
│   ┌───────────────────────────────────────────────────────────────────────┐     │
│   │                        NAS - NOTES SERVICE                             │     │
│   │                                                                        │     │
│   │   ┌─────────────────┐    ┌─────────────────┐    ┌─────────────────┐   │     │
│   │   │  API Notes      │    │   notes.db      │    │  Sync Engine    │   │     │
│   │   │  (FastAPI)      │◀──▶│   (SQLite)      │◀──▶│                 │   │     │
│   │   │  :9020          │    │                 │    │  • Merge        │   │     │
│   │   │                 │    │  • notes        │    │  • Conflicts    │   │     │
│   │   │  Endpoints:     │    │  • operators    │    │  • Timestamps   │   │     │
│   │   │  POST /sync     │    │  • devices      │    │                 │   │     │
│   │   │  GET /notes     │    │  • sync_log     │    │                 │   │     │
│   │   │                 │    │                 │    │                 │   │     │
│   │   └─────────────────┘    └─────────────────┘    └─────────────────┘   │     │
│   │                                                                        │     │
│   └───────────────────────────────────────────────────────────────────────┘     │
│                                 │                                                │
│                                 │ Événements                                     │
│                                 ▼                                                │
│   ┌───────────────────────────────────────────────────────────────────────┐     │
│   │                     COMMUNICATION INTER-BRIQUES                        │     │
│   │                                                                        │     │
│   │   Brique 1 (Backup)           Brique 2 (Preparation)                   │     │
│   │   ─────────────────           ──────────────────────                   │     │
│   │   • backup_completed    ───▶  • Matching notes ↔ rushes                │     │
│   │   • Liste des cartes          • Affichage dans Dashboard               │     │
│   │                                                                        │     │
│   └───────────────────────────────────────────────────────────────────────┘     │
│                                                                                  │
└─────────────────────────────────────────────────────────────────────────────────┘
```

---

## 5. Application PWA

### 5.1 Structure de l'application

```
pwa-notes/
├── index.html              # Point d'entrée
├── manifest.json           # Config PWA (icônes, nom, etc.)
├── sw.js                   # Service Worker
├── css/
│   └── main.css            # Styles (mode sombre, gros boutons)
├── js/
│   ├── app.js              # Logique principale
│   ├── db.js               # Gestion IndexedDB
│   ├── sync.js             # Synchronisation avec serveur
│   └── ui.js               # Interactions UI
└── assets/
    ├── icons/              # Icônes PWA (192x192, 512x512)
    └── sounds/             # Feedback sonore (optionnel)
```

### 5.2 manifest.json

```json
{
  "name": "O-GMIT Notes",
  "short_name": "Notes",
  "description": "Notes de terrain pour cadreurs",
  "start_url": "/notes/",
  "display": "standalone",
  "orientation": "portrait",
  "background_color": "#1a1a2e",
  "theme_color": "#e94560",
  "icons": [
    {
      "src": "assets/icons/icon-192.png",
      "sizes": "192x192",
      "type": "image/png"
    },
    {
      "src": "assets/icons/icon-512.png",
      "sizes": "512x512",
      "type": "image/png"
    }
  ]
}
```

### 5.3 Service Worker avec Workbox (sw.js)

> **IMPORTANT** : Utiliser Workbox plutôt que du code manuel. Le code manuel est sujet aux erreurs subtiles. Voir `SPECS_PWA_OFFLINE_FIRST.md` pour les détails.

```javascript
// sw.js - Service Worker avec Workbox
import { precacheAndRoute } from 'workbox-precaching';
import { registerRoute } from 'workbox-routing';
import { StaleWhileRevalidate, NetworkFirst, CacheFirst, NetworkOnly } from 'workbox-strategies';
import { BackgroundSyncPlugin } from 'workbox-background-sync';
import { ExpirationPlugin } from 'workbox-expiration';

// 1. Pre-caching des assets (atomique - si un fichier échoue, tout échoue)
precacheAndRoute(self.__WB_MANIFEST);

// 2. Stratégie pour les images uploadées (immutables, identifiées par hash/ID)
registerRoute(
  ({ request }) => request.destination === 'image',
  new CacheFirst({
    cacheName: 'images-cache',
    plugins: [
      new ExpirationPlugin({
        maxEntries: 100,
        maxAgeSeconds: 30 * 24 * 60 * 60, // 30 jours
      }),
    ],
  })
);

// 3. Stratégie pour l'API en lecture (données fraîches préférées, fallback cache)
registerRoute(
  ({ url }) => url.pathname.startsWith('/api/notes') && !url.pathname.includes('/sync'),
  new NetworkFirst({
    cacheName: 'api-cache',
    networkTimeoutSeconds: 3,
  })
);

// 4. Stratégie pour l'API en écriture (Background Sync avec fallback)
const bgSyncPlugin = new BackgroundSyncPlugin('notes-sync-queue', {
  maxRetentionTime: 24 * 60, // 24 heures
  // Workbox gère automatiquement le fallback pour Safari/Firefox
  // (replay au prochain démarrage du SW)
});

registerRoute(
  ({ url, request }) => url.pathname.includes('/api/notes/sync') && request.method === 'POST',
  new NetworkOnly({
    plugins: [bgSyncPlugin],
  }),
  'POST'
);
```

### 5.3.1 Fallbacks multi-stratégies pour iOS

> **CRITIQUE** : L'API Background Sync n'est PAS supportée par Safari (iOS/macOS) ni Firefox.

```javascript
// sync.js - Stratégie hybride obligatoire

class SyncManager {
  constructor(db) {
    this.db = db;
    this.isSyncing = false;
    this.setupFallbacks();
  }

  setupFallbacks() {
    // Fallback 1 : événement 'online'
    window.addEventListener('online', () => {
      console.log('[Sync] Network reconnected');
      this.processQueue();
    });

    // Fallback 2 : visibilitychange (CRITIQUE pour iOS)
    // Sur iOS, l'app est "gelée" en background, pas tuée
    document.addEventListener('visibilitychange', () => {
      if (document.visibilityState === 'visible' && navigator.onLine) {
        console.log('[Sync] App visible + online');
        this.processQueue();
      }
    });

    // Fallback 3 : au démarrage de l'app
    if (navigator.onLine) {
      this.processQueue();
    }
  }

  async processQueue() {
    // Mutex pour éviter les sync parallèles
    if (this.isSyncing) return;
    this.isSyncing = true;

    try {
      const queue = await this.db.sync_queue.orderBy('created_at').toArray();
      // ... traitement (voir SPECS_PWA_OFFLINE_FIRST.md)
    } finally {
      this.isSyncing = false;
    }
  }
}
```

### 5.4 Gestion IndexedDB avec Dexie.js (db.js)

> **RECOMMANDATION** : Utiliser Dexie.js plutôt que l'API native IndexedDB (verbeuse et sujette aux erreurs).

```javascript
// db.js - Gestion de la base de données locale avec Dexie.js
import Dexie from 'dexie';

// Définition du schéma
const db = new Dexie('ogmit_notes');

db.version(1).stores({
  // Notes : métadonnées et contenu
  // Format : 'primaryKey, index1, index2, ...'
  notes: 'id, operator, created_at, updated_at, synced, dirty, note_date',

  // Images : stockées séparément (lazy loading)
  // IMPORTANT : Ne PAS imbriquer les images dans les notes !
  images: 'id, noteId, mimeType, created_at',

  // Queue de synchronisation (Outbox Pattern)
  sync_queue: '++id, created_at, retry_count, type',

  // Préférences utilisateur
  preferences: 'key'
});

export default db;

// Outbox Pattern : sauvegarde locale + queue de sync
async function saveNote(note) {
  // Préparer la note
  note.id = note.id || crypto.randomUUID();
  note.synced = false;
  note.dirty = true;
  note.updated_at = new Date().toISOString();

  // Transaction atomique : note + queue
  await db.transaction('rw', [db.notes, db.sync_queue], async () => {
    // Sauvegarder la note
    await db.notes.put(note);

    // Ajouter à la queue de sync
    await db.sync_queue.add({
      type: 'NOTE',
      action: 'UPSERT',
      payload: note,
      created_at: new Date().toISOString(),
      retry_count: 0
    });
  });

  // Déclencher sync (non bloquant)
  triggerSync();

  return note;
}

// Requêtes avec Dexie (syntaxe fluide)
async function getNotes(filters = {}) {
  let query = db.notes.orderBy('created_at').reverse();

  // Filtres (Dexie ne supporte pas les filtres chaînés sur index multiples)
  const notes = await query.toArray();

  return notes.filter(n => {
    if (filters.operator && n.operator !== filters.operator) return false;
    if (filters.date && !n.created_at.startsWith(filters.date)) return false;
    return true;
  });
}

async function getUnsyncedNotes() {
  return db.sync_queue.orderBy('created_at').toArray();
}

async function clearSyncedItems(ids) {
  await db.sync_queue.bulkDelete(ids);
}

function triggerSync() {
  if ('serviceWorker' in navigator && 'sync' in window.registration) {
    navigator.serviceWorker.ready.then(reg => {
      reg.sync.register('sync-notes');
    });
  } else if (navigator.onLine) {
    // Fallback : sync immédiate (pour Safari/Firefox)
    window.syncManager?.processQueue();
  }
}
```

---

## 6. Synchronisation Offline-First

### 6.1 Stratégie de synchronisation

```
┌─────────────────────────────────────────────────────────────────────────────────┐
│                           SYNC STRATEGY                                          │
│                                                                                  │
│   1. CRÉATION DE NOTE (Offline)                                                  │
│   ───────────────────────────────                                                │
│   • Note créée avec UUID local                                                   │
│   • Stockée dans IndexedDB                                                       │
│   • Ajoutée à sync_queue                                                         │
│   • Flag synced = false                                                          │
│                                                                                  │
│   2. DÉTECTION RÉSEAU                                                            │
│   ───────────────────────                                                        │
│   • navigator.onLine = true                                                      │
│   • OU Background Sync triggered                                                 │
│   • OU Bouton "Sync Now" cliqué                                                  │
│                                                                                  │
│   3. ENVOI AU SERVEUR                                                            │
│   ───────────────────────                                                        │
│   • POST /api/notes/sync                                                         │
│   • Payload : toutes les notes de sync_queue                                     │
│   • Include : last_sync_timestamp                                                │
│                                                                                  │
│   4. RÉSOLUTION CONFLITS (Serveur)                                               │
│   ─────────────────────────────────                                              │
│   • Stratégie : Last-Write-Wins                                                  │
│   • Basé sur updated_at timestamp                                                │
│   • Merge des notes si même ID                                                   │
│                                                                                  │
│   5. RÉPONSE SERVEUR                                                             │
│   ──────────────────────                                                         │
│   • Liste des notes mises à jour depuis last_sync                                │
│   • Confirmation des notes reçues                                                │
│   • Nouveaux IDs serveur si besoin                                               │
│                                                                                  │
│   6. MISE À JOUR LOCALE                                                          │
│   ─────────────────────                                                          │
│   • Marquer notes comme synced = true                                            │
│   • Vider sync_queue                                                             │
│   • Importer les notes des autres devices                                        │
│   • Mettre à jour last_sync_timestamp                                            │
│                                                                                  │
└─────────────────────────────────────────────────────────────────────────────────┘
```

### 6.1.1 CRITIQUE : Contrainte iOS (Règle des 7 jours)

> **Safari (iOS) supprime TOUTES les données d'une origine non visitée pendant 7 jours.**

```
┌─────────────────────────────────────────────────────────────────────┐
│                       RISQUE iOS                                     │
│                                                                      │
│   Jour 1: Cadreur crée des notes sur le terrain                     │
│   Jour 2-7: Production terminée, pas d'accès à l'app                │
│   Jour 8: ⚠️ Safari SUPPRIME IndexedDB, Cache, localStorage         │
│                                                                      │
│   RÉSULTAT: Notes perdues si non synchronisées !                    │
└─────────────────────────────────────────────────────────────────────┘
```

**SOLUTION OBLIGATOIRE** : Forcer l'installation sur l'écran d'accueil.

```javascript
// ios-install-check.js

function isIOSSafariNotInstalled() {
  const isIOS = /iPad|iPhone|iPod/.test(navigator.userAgent);
  const isSafari = /Safari/.test(navigator.userAgent) && !/Chrome/.test(navigator.userAgent);
  const isStandalone = window.matchMedia('(display-mode: standalone)').matches
                       || window.navigator.standalone === true;

  return isIOS && isSafari && !isStandalone;
}

// Au démarrage de l'app
if (isIOSSafariNotInstalled()) {
  showIOSInstallPrompt();  // Afficher le guide d'installation
}
```

Une PWA **installée** sur iOS a un stockage isolé et persistant, exempt de la règle des 7 jours.

### 6.2 Gestion des conflits

Scénario : Deux cadreurs modifient la même note (rare mais possible).

```python
def resolve_conflict(local_note: Note, remote_note: Note) -> Note:
    """
    Stratégie : Last-Write-Wins avec fusion du contenu.

    Si les deux notes ont été modifiées :
    - On garde la version la plus récente (updated_at)
    - On ajoute un tag [Conflit] avec l'ancienne version en commentaire
    """
    if local_note.updated_at > remote_note.updated_at:
        winner = local_note
        loser = remote_note
    else:
        winner = remote_note
        loser = local_note

    # Ajouter trace du conflit
    if local_note.content != remote_note.content:
        winner.content += f"\n\n[Conflit résolu - Version précédente de {loser.operator}:]\n{loser.content}"
        winner.has_conflict = True

    return winner
```

### 6.3 API de synchronisation

```python
# routes/notes_sync.py

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel
from typing import List, Optional
from datetime import datetime

router = APIRouter(prefix="/api/notes", tags=["notes"])

class NoteSync(BaseModel):
    id: str
    operator: str
    content: str
    created_at: datetime
    updated_at: datetime
    card_reference: Optional[str] = None  # Référence à une carte Brique 1
    tags: List[str] = []
    is_favorite: bool = False

class SyncRequest(BaseModel):
    device_id: str
    operator: str
    last_sync: Optional[datetime] = None
    notes: List[NoteSync]

class SyncResponse(BaseModel):
    synced_ids: List[str]          # IDs confirmés comme reçus
    updated_notes: List[NoteSync]  # Notes modifiées par d'autres
    new_notes: List[NoteSync]      # Notes créées par d'autres
    server_time: datetime

@router.post("/sync", response_model=SyncResponse)
async def sync_notes(request: SyncRequest):
    """
    Synchronise les notes entre le device et le serveur.

    1. Reçoit les notes locales non synchronisées
    2. Les fusionne avec la base serveur
    3. Retourne les notes des autres devices depuis last_sync
    """
    synced_ids = []
    updated_notes = []
    new_notes = []

    # Traiter les notes entrantes
    for note in request.notes:
        existing = get_note_by_id(note.id)

        if existing:
            # Résoudre conflit si nécessaire
            merged = resolve_conflict(existing, note)
            update_note(merged)
            if merged.id != note.id:
                updated_notes.append(merged)
        else:
            # Nouvelle note
            create_note(note)

        synced_ids.append(note.id)

    # Récupérer les notes des autres devices
    if request.last_sync:
        other_notes = get_notes_since(
            since=request.last_sync,
            exclude_operator=request.operator
        )
        new_notes = [n for n in other_notes if n.id not in synced_ids]

    return SyncResponse(
        synced_ids=synced_ids,
        updated_notes=updated_notes,
        new_notes=new_notes,
        server_time=datetime.now()
    )
```

---

## 7. Modèle de données

### 7.1 Schéma SQLite (serveur)

```sql
-- notes.db
-- Base de données des notes des cadreurs

-- ═══════════════════════════════════════════════════════
-- TABLE : OPERATORS (Cadreurs)
-- ═══════════════════════════════════════════════════════

CREATE TABLE IF NOT EXISTS operators (
    id TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    device_ids TEXT,              -- JSON array des devices utilisés
    created_at TEXT NOT NULL,
    last_active TEXT
);

-- ═══════════════════════════════════════════════════════
-- TABLE : NOTES
-- ═══════════════════════════════════════════════════════

CREATE TABLE IF NOT EXISTS notes (
    id TEXT PRIMARY KEY,              -- UUID généré par le device
    operator_id TEXT NOT NULL,
    operator_name TEXT NOT NULL,      -- Dénormalisé pour affichage

    -- Contenu
    content TEXT NOT NULL,
    tags TEXT,                        -- JSON array ["action", "favori"]
    is_favorite INTEGER DEFAULT 0,

    -- Référence temporelle
    note_date TEXT,                   -- Date de la note (YYYY-MM-DD)
    note_time TEXT,                   -- Heure approximative (HH:MM)
    timecode_approx TEXT,             -- Timecode approximatif si connu

    -- Lien avec les rushes (optionnel)
    card_reference TEXT,              -- ID ou nom de la carte Brique 1
    backup_job_id TEXT,               -- Référence au job de backup
    matched_rushes TEXT,              -- JSON array des IDs rushes matchés

    -- Métadonnées
    device_id TEXT,                   -- Device qui a créé la note
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    synced_at TEXT,

    -- Conflits
    has_conflict INTEGER DEFAULT 0,
    conflict_history TEXT,            -- JSON des versions précédentes

    FOREIGN KEY (operator_id) REFERENCES operators(id)
);

CREATE INDEX IF NOT EXISTS idx_notes_operator ON notes(operator_id);
CREATE INDEX IF NOT EXISTS idx_notes_date ON notes(note_date);
CREATE INDEX IF NOT EXISTS idx_notes_card ON notes(card_reference);
CREATE INDEX IF NOT EXISTS idx_notes_synced ON notes(synced_at);

-- ═══════════════════════════════════════════════════════
-- TABLE : DEVICES
-- ═══════════════════════════════════════════════════════

CREATE TABLE IF NOT EXISTS devices (
    id TEXT PRIMARY KEY,              -- UUID du device
    operator_id TEXT,
    device_name TEXT,                 -- "iPhone de Rémi"
    device_type TEXT,                 -- "ios", "android", "desktop"
    last_sync TEXT,
    created_at TEXT NOT NULL,

    FOREIGN KEY (operator_id) REFERENCES operators(id)
);

-- ═══════════════════════════════════════════════════════
-- TABLE : SYNC LOG
-- ═══════════════════════════════════════════════════════

CREATE TABLE IF NOT EXISTS sync_log (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    device_id TEXT NOT NULL,
    operator_id TEXT,
    sync_type TEXT,                   -- "full", "incremental"
    notes_sent INTEGER,
    notes_received INTEGER,
    conflicts_resolved INTEGER,
    synced_at TEXT NOT NULL,

    FOREIGN KEY (device_id) REFERENCES devices(id)
);
```

### 7.2 Structure d'une note (JSON)

```json
{
  "id": "note_a1b2c3d4-e5f6-7890-abcd-ef1234567890",
  "operator_id": "op_remi",
  "operator_name": "Rémi",

  "content": "Super plan de la moto qui double au coucher de soleil. Sandro a filmé sous un autre angle.",
  "tags": ["action", "multicam", "favori"],
  "is_favorite": true,

  "note_date": "2025-12-06",
  "note_time": "17:30",
  "timecode_approx": "17:30:00:00",

  "card_reference": "DJI_01_Ronin4D_REMI_2025-12-06",
  "backup_job_id": "job_xyz789",
  "matched_rushes": null,

  "device_id": "device_iphone_remi",
  "created_at": "2025-12-06T17:32:15.000Z",
  "updated_at": "2025-12-06T17:32:15.000Z",
  "synced_at": null,

  "has_conflict": false,
  "conflict_history": null
}
```

---

## 8. Matching Notes ↔ Rushes

### 8.1 Stratégie de matching

Le matching se fait **au niveau des cartes/backups**, pas des fichiers individuels.

```
┌─────────────────────────────────────────────────────────────────────────────────┐
│                           MATCHING STRATEGY                                      │
│                                                                                  │
│   NOTE                                    RUSHES (Brique 1/2)                    │
│   ────                                    ────────────────────                   │
│                                                                                  │
│   operator: "Rémi"           ──────▶     cadreur: "REMI" (fuzzy match)          │
│   note_date: "2025-12-06"    ──────▶     shoot_date: "2025-12-06"               │
│   note_time: "17:30"         ──────▶     fichiers entre 17:00 et 18:00          │
│   card_reference: "DJI_01"   ──────▶     card_folder contains "DJI_01"          │
│                                                                                  │
│   RÉSULTAT : Liste de cartes/dossiers qui correspondent                         │
│              → Pas de fichier précis, mais un contexte                           │
│                                                                                  │
└─────────────────────────────────────────────────────────────────────────────────┘
```

### 8.2 Algorithme de matching

```python
def match_note_to_rushes(note: Note, rushes_index: List[RushGroup]) -> List[Match]:
    """
    Trouve les groupes de rushes correspondant à une note.

    Args:
        note: La note à matcher
        rushes_index: Index des rushes groupés par carte/backup

    Returns:
        Liste de matches avec score de confiance
    """
    matches = []

    for group in rushes_index:
        score = 0.0
        reasons = []

        # Match par opérateur (fuzzy)
        if fuzzy_match(note.operator_name, group.cadreur):
            score += 0.3
            reasons.append("operator_match")

        # Match par date
        if note.note_date == group.shoot_date:
            score += 0.3
            reasons.append("date_match")

        # Match par référence de carte (si spécifiée)
        if note.card_reference and note.card_reference in group.card_folder:
            score += 0.3
            reasons.append("card_reference_match")

        # Match par heure approximative
        if note.note_time and group.time_range:
            if is_time_in_range(note.note_time, group.time_range):
                score += 0.1
                reasons.append("time_match")

        if score > 0.5:  # Seuil minimum
            matches.append(Match(
                note_id=note.id,
                group_id=group.id,
                score=score,
                reasons=reasons
            ))

    # Trier par score décroissant
    matches.sort(key=lambda m: m.score, reverse=True)

    return matches
```

### 8.3 Affichage dans le Dashboard

Le matching est affiché dans la Brique 2 (Preparation) :

```
┌─────────────────────────────────────────────────────────────────────────────────┐
│                         RUSHES AVEC NOTES                                        │
│                                                                                  │
│   📂 DJI_01_Ronin4D_REMI_2025-12-06                                             │
│   ├── 156 fichiers | 45 Go | ✅ VERIFIED_OK                                      │
│   │                                                                              │
│   │   📝 Notes associées (2)                                                     │
│   │   ┌─────────────────────────────────────────────────────────────────────┐   │
│   │   │ ⭐ 17:30 - "Super plan moto au coucher de soleil"           [Rémi]  │   │
│   │   │    Tags: action, multicam, favori                                    │   │
│   │   │    Match: 90% (operator + date + card)                               │   │
│   │   ├─────────────────────────────────────────────────────────────────────┤   │
│   │   │ 16:45 - "Changé de batterie"                                [Rémi]  │   │
│   │   │    Tags: logistique                                                  │   │
│   │   │    Match: 60% (operator + date)                                      │   │
│   │   └─────────────────────────────────────────────────────────────────────┘   │
│   │                                                                              │
│   └── [Voir les rushes] [Ajouter une note]                                       │
│                                                                                  │
└─────────────────────────────────────────────────────────────────────────────────┘
```

---

## 9. Interface utilisateur

### 9.1 Écrans de l'application PWA

```
┌─────────────────────────────────────────────────────────────────────────────────┐
│                              PWA SCREENS                                         │
│                                                                                  │
│   1. ACCUEIL / LISTE DES NOTES                                                   │
│   ┌─────────────────────────────────────────────────────────────────────────┐   │
│   │  ┌──────────────────────────────────────────────────────────────────┐   │   │
│   │  │  O-GMIT Notes              [Sync ↻]  [⚙️]                        │   │   │
│   │  │  ─────────────────────────────────────────────────────────────── │   │   │
│   │  │  Rémi • 12 notes aujourd'hui                    [Offline ⚡]     │   │   │
│   │  └──────────────────────────────────────────────────────────────────┘   │   │
│   │                                                                          │   │
│   │  ┌──────────────────────────────────────────────────────────────────┐   │   │
│   │  │  ⭐ 17:30                                                        │   │   │
│   │  │  Super plan moto au coucher de soleil                            │   │   │
│   │  │  #action #multicam                                               │   │   │
│   │  └──────────────────────────────────────────────────────────────────┘   │   │
│   │  ┌──────────────────────────────────────────────────────────────────┐   │   │
│   │  │  16:45                                                           │   │   │
│   │  │  Changé de batterie                                              │   │   │
│   │  │  #logistique                                                     │   │   │
│   │  └──────────────────────────────────────────────────────────────────┘   │   │
│   │                                                                          │   │
│   │                    ┌──────────────────────┐                              │   │
│   │                    │   ➕ NOUVELLE NOTE   │                              │   │
│   │                    └──────────────────────┘                              │   │
│   └─────────────────────────────────────────────────────────────────────────┘   │
│                                                                                  │
│   2. NOUVELLE NOTE (Gros boutons, utilisable avec gants)                         │
│   ┌─────────────────────────────────────────────────────────────────────────┐   │
│   │  ┌──────────────────────────────────────────────────────────────────┐   │   │
│   │  │  Nouvelle Note                                      [Annuler]    │   │   │
│   │  └──────────────────────────────────────────────────────────────────┘   │   │
│   │                                                                          │   │
│   │  ┌──────────────────────────────────────────────────────────────────┐   │   │
│   │  │                                                                   │   │   │
│   │  │   Décrivez ce que vous avez filmé...                             │   │   │
│   │  │                                                                   │   │   │
│   │  │                                                                   │   │   │
│   │  │                                                                   │   │   │
│   │  └──────────────────────────────────────────────────────────────────┘   │   │
│   │                                                                          │   │
│   │  Tags rapides :                                                          │   │
│   │  ┌──────────┐ ┌──────────┐ ┌──────────┐ ┌──────────┐                    │   │
│   │  │ ⭐ Favori │ │  Action  │ │Technique │ │Multicam  │                    │   │
│   │  └──────────┘ └──────────┘ └──────────┘ └──────────┘                    │   │
│   │                                                                          │   │
│   │  Carte (optionnel) :                                                     │   │
│   │  ┌──────────────────────────────────────────────────────────────────┐   │   │
│   │  │  DJI_01                                                      ▼   │   │   │
│   │  └──────────────────────────────────────────────────────────────────┘   │   │
│   │                                                                          │   │
│   │                    ┌──────────────────────┐                              │   │
│   │                    │   ✓ ENREGISTRER      │                              │   │
│   │                    └──────────────────────┘                              │   │
│   └─────────────────────────────────────────────────────────────────────────┘   │
│                                                                                  │
│   3. PARAMÈTRES                                                                  │
│   ┌─────────────────────────────────────────────────────────────────────────┐   │
│   │  Votre nom : [Rémi                    ]                                  │   │
│   │                                                                          │   │
│   │  Serveur : [192.168.1.200:9020        ]                                  │   │
│   │                                                                          │   │
│   │  Sync automatique : [ON]                                                 │   │
│   │                                                                          │   │
│   │  Notes en attente de sync : 3                                            │   │
│   │                                                                          │   │
│   │  [🔄 Forcer la synchronisation]                                          │   │
│   │                                                                          │   │
│   │  [🗑️ Effacer les données locales]                                        │   │
│   └─────────────────────────────────────────────────────────────────────────┘   │
│                                                                                  │
└─────────────────────────────────────────────────────────────────────────────────┘
```

### 9.2 Design principles

| Principe | Implémentation |
|----------|----------------|
| **Gros boutons** | Min 48x48px, idéalement 64x64px |
| **Contraste élevé** | Mode sombre avec texte blanc |
| **Lisible au soleil** | Pas de gris clair, couleurs vives |
| **Feedback tactile** | Vibration sur action (si supporté) |
| **Pas de scroll horizontal** | Tout en une colonne |
| **Minimum de taps** | Nouvelle note en 2 taps max |

### 9.3 CSS optimisé terrain

```css
/* Styles optimisés pour utilisation terrain */

:root {
  --bg-dark: #1a1a2e;
  --bg-card: #16213e;
  --accent: #e94560;
  --text: #ffffff;
  --text-muted: #a0a0a0;
  --success: #4ade80;
  --warning: #fbbf24;
}

body {
  background: var(--bg-dark);
  color: var(--text);
  font-family: -apple-system, BlinkMacSystemFont, sans-serif;
  font-size: 18px; /* Plus grand que la normale */
  -webkit-tap-highlight-color: transparent;
  user-select: none;
}

/* Gros boutons tactiles */
.btn {
  min-height: 56px;
  min-width: 56px;
  padding: 16px 24px;
  font-size: 18px;
  font-weight: 600;
  border-radius: 12px;
  border: none;
  cursor: pointer;
  transition: transform 0.1s;
}

.btn:active {
  transform: scale(0.95);
}

.btn-primary {
  background: var(--accent);
  color: white;
}

.btn-fab {
  position: fixed;
  bottom: 24px;
  right: 24px;
  width: 72px;
  height: 72px;
  border-radius: 50%;
  font-size: 32px;
  box-shadow: 0 4px 12px rgba(0,0,0,0.3);
}

/* Tags tactiles */
.tag {
  display: inline-block;
  padding: 12px 16px;
  margin: 4px;
  border-radius: 20px;
  font-size: 16px;
  background: var(--bg-card);
  border: 2px solid transparent;
}

.tag.selected {
  border-color: var(--accent);
  background: rgba(233, 69, 96, 0.2);
}

/* Zone de texte grande */
textarea {
  width: 100%;
  min-height: 150px;
  padding: 16px;
  font-size: 18px;
  background: var(--bg-card);
  color: var(--text);
  border: 2px solid transparent;
  border-radius: 12px;
  resize: vertical;
}

textarea:focus {
  border-color: var(--accent);
  outline: none;
}

/* Indicateur de statut sync */
.sync-status {
  display: flex;
  align-items: center;
  gap: 8px;
  padding: 8px 12px;
  border-radius: 20px;
  font-size: 14px;
}

.sync-status.offline {
  background: rgba(251, 191, 36, 0.2);
  color: var(--warning);
}

.sync-status.synced {
  background: rgba(74, 222, 128, 0.2);
  color: var(--success);
}
```

---

## 10. Intégration inter-briques

### 10.1 Communication avec Brique 1

La Brique 3 peut **lire** les informations de la Brique 1 pour :
- Afficher la liste des cartes sauvegardées (pour référence dans les notes)
- Connaître les dates de tournage

```python
# Lecture seule des données Brique 1

async def get_available_cards() -> List[CardInfo]:
    """
    Récupère la liste des cartes sauvegardées depuis Brique 1.
    Appel en lecture seule, ne modifie rien.
    """
    # Option 1 : Appel API Brique 1
    response = await http_client.get("http://localhost:9000/api/cards/completed")

    # Option 2 : Lecture directe tasks.json (si même serveur)
    # Moins propre mais fonctionne offline
    with open("/app/data/tasks.json") as f:
        tasks = json.load(f)
    return [CardInfo.from_job(j) for j in tasks["jobs"] if j["status"] == "VERIFIED_OK"]
```

### 10.2 Événements émis

```python
# Événements que la Brique 3 émet

class Brique3Events:
    NOTE_CREATED = "note_created"
    # Payload: {note_id, operator, content_preview, card_reference}

    NOTE_UPDATED = "note_updated"
    # Payload: {note_id, changes}

    SYNC_COMPLETED = "notes_sync_completed"
    # Payload: {device_id, notes_synced, timestamp}
```

### 10.3 Consommation par Brique 2

La Brique 2 (Preparation) peut écouter ces événements pour :
- Afficher les notes associées aux rushes
- Mettre à jour le matching quand de nouvelles notes arrivent

---

## 11. Déploiement

### 11.1 docker-compose.yml (extrait)

```yaml
services:
  # ... autres services ...

  notes:
    build:
      context: ./notes
    container_name: ogmit-notes
    restart: unless-stopped
    ports:
      - "9020:9020"
    volumes:
      - ./config:/app/config:ro
      - ./data:/app/data
    environment:
      - DATA_DIR=/app/data

  notes-pwa:
    image: nginx:alpine
    container_name: ogmit-notes-pwa
    restart: unless-stopped
    ports:
      - "8090:80"
    volumes:
      - ./notes-pwa:/usr/share/nginx/html:ro
      - ./notes-pwa/nginx.conf:/etc/nginx/conf.d/default.conf:ro
```

### 11.2 Structure des dossiers

```
/volume1/O-GMIT_Server/
├── notes/                    # API Brique 3
│   ├── Dockerfile
│   ├── requirements.txt
│   └── src/
│       ├── main.py
│       ├── models.py
│       ├── sync.py
│       └── routes/
│
├── notes-pwa/                # Application PWA
│   ├── index.html
│   ├── manifest.json
│   ├── sw.js
│   ├── nginx.conf
│   ├── css/
│   └── js/
│
└── data/
    ├── notes.db              # Base SQLite Brique 3
    └── ...
```

---

## 12. Annexes

### 12.1 Checklist fonctionnelle

- [ ] Créer une note rapidement (< 5 secondes)
- [ ] Fonctionne 100% offline
- [ ] Sync automatique quand réseau disponible
- [ ] Multi-device (notes visibles sur tous les appareils)
- [ ] Tags prédéfinis (action, technique, favori, etc.)
- [ ] Référence optionnelle à une carte
- [ ] Affichage dans le Dashboard Brique 2
- [ ] Matching automatique notes ↔ rushes

### 12.2 Limites connues des PWA et contournements

| Limitation | Impact | Contournement |
|------------|--------|---------------|
| **iOS : règle des 7 jours** | Données supprimées si non visitée | **Installation OBLIGATOIRE** + guide visuel |
| iOS : pas de Background Sync | Sync seulement quand app visible | Fallbacks : `online` + `visibilitychange` + démarrage |
| iOS : pas de BeforeInstallPrompt | Pas de bannière d'installation native | Guide d'installation manuel dans l'app |
| Stockage limité | Pression disque peut évincer | Compresser images, limiter volume |
| Pas d'accès fichiers système | Pas de scan de carte | Non nécessaire pour B3 |

### 12.3 Checklist d'implémentation PWA

**Stockage**
- [ ] Utiliser IndexedDB via **Dexie.js** (pas localStorage)
- [ ] Stores normalisés : `notes`, `images`, `sync_queue`
- [ ] Pas de documents imbriqués pour les binaires

**iOS**
- [ ] Détecter Safari iOS non installé
- [ ] Afficher guide d'installation visuel
- [ ] Screenshots dans manifest.json (`form_factor`)
- [ ] Tester la persistance après 7+ jours

**Synchronisation**
- [ ] Implémenter Outbox Pattern (sync_queue)
- [ ] Workbox Background Sync + fallbacks
- [ ] Événements `online` et `visibilitychange`
- [ ] Sync au démarrage de l'app
- [ ] Mutex pour éviter les sync parallèles
- [ ] Exponential backoff sur erreurs

**Conflits**
- [ ] Serveur renvoie HTTP 409 avec version serveur
- [ ] Client marque la note `conflict: true`
- [ ] Interface de résolution manuelle

**Service Worker**
- [ ] Workbox pour toutes les stratégies
- [ ] Pre-caching des assets critiques
- [ ] Cache-First pour images
- [ ] Network-First pour API lecture
- [ ] Background Sync pour API écriture

### 12.4 Évolutions futures possibles

- Dictée vocale (Speech-to-Text, nécessite online ou modèle embarqué)
- Photos attachées aux notes (attention au stockage - compression obligatoire)
- Géolocalisation des notes
- Partage de notes entre projets

### 12.5 Références techniques

- [Dexie.js Documentation](https://dexie.org/)
- [Workbox](https://developer.chrome.com/docs/workbox)
- [MDN - IndexedDB](https://developer.mozilla.org/en-US/docs/Web/API/IndexedDB_API)
- [MDN - Background Sync](https://developer.mozilla.org/en-US/docs/Web/API/Background_Synchronization_API)
- [Safari Storage Quotas](https://developer.mozilla.org/en-US/docs/Web/API/Storage_API/Storage_quotas_and_eviction_criteria)

---

*Document de référence - Version 1.1 - 6 décembre 2025*
*Mis à jour avec les contraintes PWA Offline-First (SPECS_PWA_OFFLINE_FIRST.md)*
*Généré avec Claude Code*
