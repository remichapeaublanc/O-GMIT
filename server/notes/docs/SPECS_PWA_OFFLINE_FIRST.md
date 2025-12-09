# Spécifications PWA Offline-First pour Brique 3

**Date** : 6 décembre 2025
**Version** : 1.0
**Objectif** : Contraintes techniques critiques pour une PWA de saisie terrain 100% offline

---

## Résumé Exécutif

Ce document synthétise les contraintes techniques critiques pour développer une PWA Offline-First robuste, basé sur une analyse exhaustive des architectures local-first et des limitations des navigateurs.

**Points critiques identifiés :**
1. **IndexedDB + Dexie.js** (pas localStorage)
2. **Stores normalisés** (pas de documents imbriqués)
3. **Workbox** pour Service Worker (pas de code manuel)
4. **Outbox Pattern** (sync_queue obligatoire)
5. **iOS : Installation obligatoire** (règle des 7 jours)
6. **Fallbacks multi-stratégies** pour la synchronisation

---

## 1. CONTRAINTE CRITIQUE : Stockage Local

### Le problème

> **localStorage est TECHNIQUEMENT INAPTE** pour une application de saisie riche. Limité à 5 Mo, synchrone (bloque le thread), et ne supporte que des chaînes de caractères.

### Solution OBLIGATOIRE : IndexedDB

**IndexedDB** est une base de données transactionnelle NoSQL intégrée au navigateur, capable de stocker :
- Des objets JavaScript structurés
- Des fichiers/Blobs (images compressées)
- Plusieurs mégaoctets à gigaoctets de données

#### Wrapper recommandé : Dexie.js

```javascript
// Syntaxe native IndexedDB (verbeuse, sujette aux erreurs)
const request = indexedDB.open('myDB', 1);
request.onerror = () => { /* ... */ };
request.onsuccess = () => { /* ... */ };
// 50+ lignes pour une simple requête

// Syntaxe Dexie.js (fluide, robuste)
import Dexie from 'dexie';

const db = new Dexie('ogmit_notes');
db.version(1).stores({
  notes: 'id, operator, created_at, synced, dirty',
  images: 'id, noteId, mimeType, created_at',
  sync_queue: '++id, created_at, retry_count'
});

// Requête simple
const unsyncedNotes = await db.notes.where('synced').equals(false).toArray();
```

**Avantages Dexie.js** :
- Syntaxe fluide basée sur Promises
- Gestion robuste des transactions
- Support TypeScript excellent
- Simplification des requêtes complexes

### Architecture des Object Stores

| Object Store | Description | Clé primaire | Index secondaires |
|--------------|-------------|--------------|-------------------|
| **notes** | Métadonnées + contenu des notes | `id` (UUID v4 client) | `updatedAt`, `synced`, `dirty`, `authorId` |
| **images** | Photos compressées (Blob) | `id` (UUID v4) | `noteId` (clé étrangère) |
| **sync_queue** | File d'attente des mutations | `++id` (auto-incr) | `created_at`, `retry_count` |
| **preferences** | Config utilisateur | `key` | - |

### Gestion des relations One-to-Many

**ANTI-PATTERN : Documents imbriqués**

```javascript
// NE PAS FAIRE - Charge les images en mémoire à chaque lecture
const note = {
  id: 'note_123',
  content: 'Ma note',
  images: [
    { data: /* 500 Ko de Blob */ },
    { data: /* 800 Ko de Blob */ }
  ]
};
```

**PATTERN CORRECT : Stores normalisés**

```javascript
// FAIRE - Lazy loading des images
const note = await db.notes.get('note_123');
const images = await db.images.where('noteId').equals('note_123').toArray();

// Les images sont chargées séparément, à la demande
```

---

## 2. CONTRAINTE CRITIQUE : iOS et Safari

### Le problème des 7 jours

> **Safari (iOS) applique une politique d'éviction AGRESSIVE** : si une origine n'est pas visitée pendant 7 jours, TOUTES ses données (IndexedDB, localStorage, Cache) sont SUPPRIMÉES.

```
┌─────────────────────────────────────────────────────────────────────┐
│                       RÈGLE DES 7 JOURS iOS                          │
│                                                                      │
│   Jour 1: Utilisateur crée des notes                                │
│   Jour 2: ... (pas d'utilisation)                                   │
│   Jour 3: ... (pas d'utilisation)                                   │
│   Jour 4: ... (pas d'utilisation)                                   │
│   Jour 5: ... (pas d'utilisation)                                   │
│   Jour 6: ... (pas d'utilisation)                                   │
│   Jour 7: ... (pas d'utilisation)                                   │
│   Jour 8: ⚠️ Safari SUPPRIME TOUTES LES DONNÉES                     │
│                                                                      │
│   RÉSULTAT: Notes perdues si non synchronisées !                    │
└─────────────────────────────────────────────────────────────────────┘
```

### Solution OBLIGATOIRE : Installation sur l'écran d'accueil

Une PWA **installée** sur l'écran d'accueil iOS est traitée différemment :
- Stockage isolé et persistant
- Pas de limite temporelle (7 jours)
- Toujours soumise à la pression disque globale

**Conséquence pour O-GMIT** :

L'application DOIT :
1. Détecter si elle tourne dans Safari iOS non installée
2. Afficher un **guide d'installation visuel** expliquant comment l'ajouter à l'écran d'accueil
3. Bloquer/limiter l'utilisation tant que non installée (optionnel mais recommandé)

```javascript
// Détection Safari iOS non installé
function isIOSSafariNotInstalled() {
  const isIOS = /iPad|iPhone|iPod/.test(navigator.userAgent);
  const isSafari = /Safari/.test(navigator.userAgent) && !/Chrome/.test(navigator.userAgent);
  const isStandalone = window.matchMedia('(display-mode: standalone)').matches
                       || window.navigator.standalone === true;

  return isIOS && isSafari && !isStandalone;
}

if (isIOSSafariNotInstalled()) {
  showInstallPrompt(); // Afficher le guide d'installation
}
```

### Guide d'installation iOS

```html
<div id="ios-install-prompt" class="install-prompt">
  <h2>Installez O-GMIT Notes</h2>
  <p>Pour utiliser l'application hors ligne de manière fiable :</p>
  <ol>
    <li>Appuyez sur le bouton <strong>Partager</strong> <span class="icon">↑</span></li>
    <li>Sélectionnez <strong>"Sur l'écran d'accueil"</strong></li>
    <li>Confirmez avec <strong>"Ajouter"</strong></li>
  </ol>
  <img src="assets/ios-install-guide.png" alt="Guide d'installation">
</div>
```

---

## 3. CONTRAINTE CRITIQUE : Background Sync

### Le problème

> **L'API Background Sync n'est PAS supportée par Safari (iOS/macOS) ni Firefox en 2025**. Le Service Worker ne peut pas être réveillé en arrière-plan sur ces navigateurs.

| Stratégie | Chrome/Android | Safari/iOS | Firefox |
|-----------|----------------|------------|---------|
| Background Sync API | ✅ Oui | ❌ Non | ❌ Non |
| Service Worker réveil | ✅ Oui | ❌ Non | ❌ Non |

### Solution OBLIGATOIRE : Stratégie multi-fallback

```javascript
// sync.js - Stratégie hybride

class SyncManager {
  constructor(db) {
    this.db = db;
    this.setupListeners();
  }

  setupListeners() {
    // 1. Background Sync (Chrome/Android uniquement)
    if ('serviceWorker' in navigator && 'sync' in window.registration) {
      // Utiliser l'API native quand disponible
    }

    // 2. Fallback : événement 'online'
    window.addEventListener('online', () => {
      console.log('Network reconnected, triggering sync...');
      this.processQueue();
    });

    // 3. Fallback : visibilitychange (CRITIQUE pour iOS)
    document.addEventListener('visibilitychange', () => {
      if (document.visibilityState === 'visible' && navigator.onLine) {
        console.log('App visible + online, triggering sync...');
        this.processQueue();
      }
    });

    // 4. Fallback : au démarrage de l'app
    if (navigator.onLine) {
      this.processQueue();
    }
  }

  async processQueue() {
    // Implémenter avec mutex pour éviter les sync parallèles
    // ...
  }
}
```

### Workbox Background Sync (Recommandé)

```javascript
// sw.js avec Workbox
import { BackgroundSyncPlugin } from 'workbox-background-sync';
import { registerRoute } from 'workbox-routing';
import { NetworkOnly } from 'workbox-strategies';

// Queue pour les requêtes API qui échouent
const bgSyncPlugin = new BackgroundSyncPlugin('notes-sync-queue', {
  maxRetentionTime: 24 * 60, // 24 heures
  onSync: async ({ queue }) => {
    // Workbox gère automatiquement le fallback
    // Sur Safari : replay au prochain démarrage du SW
    let entry;
    while ((entry = await queue.shiftRequest())) {
      try {
        await fetch(entry.request.clone());
      } catch (error) {
        await queue.unshiftRequest(entry);
        throw error;
      }
    }
  },
});

// Appliquer aux routes API
registerRoute(
  ({ url }) => url.pathname.startsWith('/api/notes'),
  new NetworkOnly({
    plugins: [bgSyncPlugin],
  }),
  'POST'
);
```

---

## 4. PATTERN OBLIGATOIRE : Outbox (Sync Queue)

### Principe

> L'action utilisateur est **découplée** de l'envoi réseau. La note est d'abord sauvegardée localement, puis synchronisée en arrière-plan.

```
┌─────────────────────────────────────────────────────────────────────┐
│                       OUTBOX PATTERN                                 │
│                                                                      │
│   1. Utilisateur clique "Sauvegarder"                               │
│      │                                                               │
│      ▼                                                               │
│   2. Sérialiser l'intention                                         │
│      { type: 'CREATE_NOTE', payload: {...}, timestamp: 123456 }     │
│      │                                                               │
│      ▼                                                               │
│   3. TRANSACTION IndexedDB (atomique)                               │
│      ├── Stocker la note dans 'notes' (synced: false)               │
│      └── Ajouter la mutation dans 'sync_queue'                      │
│      │                                                               │
│      ▼                                                               │
│   4. UI mise à jour IMMÉDIATEMENT (Optimistic UI)                   │
│      │                                                               │
│      ▼                                                               │
│   5. Déclencher sync si online                                      │
│      └── sw.sync.register('sync-notes') OU processQueue()           │
│                                                                      │
└─────────────────────────────────────────────────────────────────────┘
```

### Implémentation

```javascript
// db.js
async function saveNote(note) {
  const db = await getDB();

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

function triggerSync() {
  if ('serviceWorker' in navigator && 'sync' in window.registration) {
    navigator.serviceWorker.ready.then(reg => {
      reg.sync.register('sync-notes');
    });
  } else if (navigator.onLine) {
    // Fallback immédiat
    syncManager.processQueue();
  }
}
```

---

## 5. Gestion des Conflits

### Stratégie recommandée : Résolution Manuelle Différée

Pour une application de saisie professionnelle, **Last-Write-Wins est DANGEREUX** (risque de perte de données).

```
┌─────────────────────────────────────────────────────────────────────┐
│                  RÉSOLUTION MANUELLE DIFFÉRÉE                        │
│                                                                      │
│   1. SyncManager reçoit HTTP 409 Conflict                           │
│      │                                                               │
│      ▼                                                               │
│   2. Marquer la note : conflict: true                               │
│      │                                                               │
│      ▼                                                               │
│   3. Stocker la version serveur : server_version: {...}             │
│      │                                                               │
│      ▼                                                               │
│   4. Notifier l'utilisateur (Toast/Badge)                           │
│      │                                                               │
│      ▼                                                               │
│   5. Interface de résolution                                         │
│      ┌────────────────────────────────────────────────────────┐     │
│      │  ⚠️ Conflit détecté                                     │     │
│      │                                                         │     │
│      │  VOTRE VERSION                  VERSION SERVEUR        │     │
│      │  ─────────────────              ────────────────        │     │
│      │  "Plan moto super"              "Plan moto (modifié     │     │
│      │                                  par Sandro)"           │     │
│      │                                                         │     │
│      │  [Garder la mienne]  [Garder serveur]  [Fusionner]     │     │
│      └────────────────────────────────────────────────────────┘     │
│      │                                                               │
│      ▼                                                               │
│   6. Nouvelle version résolue → sync_queue                          │
│                                                                      │
└─────────────────────────────────────────────────────────────────────┘
```

### Implémentation serveur (HTTP 409)

```python
# routes/notes_sync.py

@router.post("/sync")
async def sync_notes(request: SyncRequest):
    for note in request.notes:
        existing = await get_note_by_id(note.id)

        if existing and existing.version > note.version:
            # Conflit détecté
            raise HTTPException(
                status_code=409,
                detail={
                    "conflict": True,
                    "note_id": note.id,
                    "client_version": note.version,
                    "server_version": existing.version,
                    "server_data": existing.dict()
                }
            )

        # Pas de conflit : sauvegarder
        await upsert_note(note)
```

---

## 6. Optimisation des Images

### Le problème

> Sur iOS, une PWA en arrière-plan qui traite une image haute résolution peut être **tuée par le système** (OOM - Out Of Memory) sans avertissement.

### Solution : Compression AVANT stockage

```javascript
// images.js

const MAX_WIDTH = 1920;
const MAX_HEIGHT = 1080;
const JPEG_QUALITY = 0.8;

async function compressImage(file) {
  return new Promise((resolve, reject) => {
    const img = new Image();
    const canvas = document.createElement('canvas');
    const ctx = canvas.getContext('2d');

    img.onload = () => {
      // Calculer les nouvelles dimensions
      let { width, height } = img;

      if (width > MAX_WIDTH) {
        height = (height * MAX_WIDTH) / width;
        width = MAX_WIDTH;
      }
      if (height > MAX_HEIGHT) {
        width = (width * MAX_HEIGHT) / height;
        height = MAX_HEIGHT;
      }

      canvas.width = width;
      canvas.height = height;

      // Redessiner
      ctx.drawImage(img, 0, 0, width, height);

      // Convertir en Blob JPEG compressé
      canvas.toBlob(
        (blob) => resolve(blob),
        'image/jpeg',
        JPEG_QUALITY
      );

      // Libérer la mémoire
      URL.revokeObjectURL(img.src);
    };

    img.onerror = reject;
    img.src = URL.createObjectURL(file);
  });
}

// Résultat : image de 5-10 Mo → 200-500 Ko
```

### Libération mémoire obligatoire

```javascript
// Quand l'image n'est plus visible
function displayImage(blob, imgElement) {
  const url = URL.createObjectURL(blob);
  imgElement.src = url;

  // CRITIQUE : révoquer l'URL quand l'image n'est plus nécessaire
  imgElement.onload = () => {
    // L'image est affichée, on peut révoquer
    // (garder une référence si besoin de réafficher)
  };
}

function cleanupImage(imgElement) {
  if (imgElement.src.startsWith('blob:')) {
    URL.revokeObjectURL(imgElement.src);
  }
  imgElement.src = '';
}
```

---

## 7. Service Worker avec Workbox

### Structure recommandée

```javascript
// sw.js
import { precacheAndRoute } from 'workbox-precaching';
import { registerRoute } from 'workbox-routing';
import { StaleWhileRevalidate, NetworkFirst, CacheFirst } from 'workbox-strategies';
import { BackgroundSyncPlugin } from 'workbox-background-sync';
import { ExpirationPlugin } from 'workbox-expiration';

// 1. Pre-caching des assets (atomique)
precacheAndRoute(self.__WB_MANIFEST);

// 2. Stratégie pour les images (immutables)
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

// 3. Stratégie pour l'API en lecture (données fraîches préférées)
registerRoute(
  ({ url }) => url.pathname.startsWith('/api/') && !url.pathname.includes('/sync'),
  new NetworkFirst({
    cacheName: 'api-cache',
    networkTimeoutSeconds: 3,
  })
);

// 4. Stratégie pour l'API en écriture (Background Sync)
const bgSyncPlugin = new BackgroundSyncPlugin('notes-sync', {
  maxRetentionTime: 24 * 60, // 24h
});

registerRoute(
  ({ url, request }) => url.pathname.includes('/api/notes/sync') && request.method === 'POST',
  new NetworkOnly({
    plugins: [bgSyncPlugin],
  }),
  'POST'
);
```

---

## 8. Manifest PWA Complet

```json
{
  "name": "O-GMIT Notes - Operators Notes",
  "short_name": "Notes",
  "description": "Application de prise de notes terrain pour cadreurs",
  "start_url": "/notes/",
  "scope": "/notes/",
  "display": "standalone",
  "orientation": "portrait",
  "background_color": "#1a1a2e",
  "theme_color": "#e94560",
  "icons": [
    {
      "src": "assets/icons/icon-192.png",
      "sizes": "192x192",
      "type": "image/png",
      "purpose": "any maskable"
    },
    {
      "src": "assets/icons/icon-512.png",
      "sizes": "512x512",
      "type": "image/png",
      "purpose": "any maskable"
    }
  ],
  "screenshots": [
    {
      "src": "assets/screenshots/mobile.png",
      "sizes": "390x844",
      "type": "image/png",
      "form_factor": "narrow",
      "label": "Liste des notes"
    },
    {
      "src": "assets/screenshots/desktop.png",
      "sizes": "1920x1080",
      "type": "image/png",
      "form_factor": "wide",
      "label": "Vue desktop"
    }
  ],
  "categories": ["productivity", "utilities"],
  "launch_handler": {
    "client_mode": "navigate-existing"
  }
}
```

**Notes sur les screenshots** :
- Obligatoires pour iOS 17+ pour une interface d'installation enrichie
- `form_factor: "narrow"` pour mobile
- `form_factor: "wide"` pour desktop

---

## 9. Algorithme de Synchronisation Complet

```javascript
// SyncManager.js

class SyncManager {
  constructor(db) {
    this.db = db;
    this.isSyncing = false;
  }

  async processQueue() {
    // 1. Mutex : éviter les sync parallèles
    if (this.isSyncing) {
      console.log('Sync already in progress, skipping');
      return;
    }
    this.isSyncing = true;

    try {
      // 2. Lire la queue, triée par date
      const queue = await this.db.sync_queue.orderBy('created_at').toArray();

      if (queue.length === 0) {
        console.log('Queue empty, nothing to sync');
        return;
      }

      console.log(`Processing ${queue.length} items in sync queue`);

      // 3. Itérer sur chaque tâche
      for (const task of queue) {
        try {
          await this.processTask(task);

          // Succès : supprimer de la queue
          await this.db.sync_queue.delete(task.id);

          // Marquer la donnée comme synced
          if (task.type === 'NOTE') {
            await this.db.notes.update(task.payload.id, { synced: true, dirty: false });
          }

        } catch (error) {
          await this.handleSyncError(task, error);
        }
      }

    } finally {
      // 5. Relâcher le mutex
      this.isSyncing = false;
    }
  }

  async processTask(task) {
    const response = await fetch('/api/notes/sync', {
      method: 'POST',
      headers: {
        'Content-Type': 'application/json',
        'X-API-Token': await this.getToken()
      },
      body: JSON.stringify({
        device_id: await this.getDeviceId(),
        notes: [task.payload]
      })
    });

    if (response.status === 409) {
      // Conflit : gérer spécifiquement
      const conflict = await response.json();
      await this.handleConflict(task, conflict);
      return;
    }

    if (!response.ok) {
      throw new Error(`HTTP ${response.status}`);
    }

    return response.json();
  }

  async handleSyncError(task, error) {
    const status = error.message?.match(/HTTP (\d+)/)?.[1];

    if (status === '400' || status === '401' || status === '403') {
      // Erreur client irrécupérable : supprimer de la queue
      console.error(`Unrecoverable error for task ${task.id}, removing from queue`);
      await this.db.sync_queue.delete(task.id);
      this.notifyUser(`Erreur de synchronisation : ${error.message}`);
      return;
    }

    // Erreur récupérable (réseau, serveur 5xx) : incrémenter retry
    const newRetryCount = (task.retry_count || 0) + 1;

    if (newRetryCount >= 5) {
      console.error(`Max retries reached for task ${task.id}`);
      await this.db.sync_queue.delete(task.id);
      this.notifyUser('Synchronisation échouée après plusieurs tentatives');
      return;
    }

    // Mettre à jour le compteur de retry
    await this.db.sync_queue.update(task.id, { retry_count: newRetryCount });

    // Exponential backoff : attendre avant la prochaine tentative
    const delay = Math.pow(2, newRetryCount) * 1000; // 2s, 4s, 8s, 16s
    console.log(`Retry ${newRetryCount} in ${delay}ms`);
  }

  async handleConflict(task, conflict) {
    // Marquer la note locale comme en conflit
    await this.db.notes.update(task.payload.id, {
      conflict: true,
      server_version: conflict.server_data
    });

    // Supprimer de la queue (sera réajoutée après résolution)
    await this.db.sync_queue.delete(task.id);

    // Notifier l'utilisateur
    this.notifyUser('Conflit détecté - Résolution manuelle requise');
  }
}
```

---

## 10. Checklist d'implémentation

### Stockage
- [ ] Utiliser IndexedDB via Dexie.js (pas localStorage)
- [ ] Stores normalisés : `notes`, `images`, `sync_queue`, `preferences`
- [ ] Pas de documents imbriqués pour les binaires

### iOS
- [ ] Détecter Safari iOS non installé
- [ ] Afficher guide d'installation
- [ ] Screenshots dans manifest.json (form_factor)
- [ ] Tester la persistance après 7+ jours

### Synchronisation
- [ ] Implémenter Outbox Pattern (sync_queue)
- [ ] Workbox Background Sync + fallbacks
- [ ] Événements `online` et `visibilitychange`
- [ ] Sync au démarrage de l'app
- [ ] Mutex pour éviter les sync parallèles
- [ ] Exponential backoff sur erreurs

### Conflits
- [ ] Serveur renvoie HTTP 409 avec version serveur
- [ ] Client marque la note `conflict: true`
- [ ] Interface de résolution manuelle
- [ ] Test avec deux devices modifiant la même note

### Images
- [ ] Compression AVANT stockage (canvas → JPEG 80%)
- [ ] Résolution max 1920x1080
- [ ] `URL.revokeObjectURL()` après affichage

### Service Worker
- [ ] Workbox pour toutes les stratégies
- [ ] Pre-caching des assets critiques
- [ ] Cache-First pour images
- [ ] Network-First pour API lecture
- [ ] Background Sync pour API écriture

---

## Références

- [Dexie.js Documentation](https://dexie.org/)
- [Workbox](https://developer.chrome.com/docs/workbox)
- [MDN - IndexedDB](https://developer.mozilla.org/en-US/docs/Web/API/IndexedDB_API)
- [MDN - Background Sync](https://developer.mozilla.org/en-US/docs/Web/API/Background_Synchronization_API)
- [web.dev - Storage for the web](https://web.dev/articles/storage-for-the-web)
- [Safari Storage Quotas](https://developer.mozilla.org/en-US/docs/Web/API/Storage_API/Storage_quotas_and_eviction_criteria)

---

*Document créé le 6 décembre 2025*
