# Session Blocage/Déblocage Devices PWA - 2025-12-05

## Contexte

Implémentation de la fonctionnalité de blocage/déblocage des devices PWA (agents web) dans O-GMIT v11.5.3.

## Objectifs de la session

1. ✅ Ajouter le paramètre `reason` à la fonction `block_device()` côté backend
2. ✅ Renommer "Mode Débogage" en "Mode Admin" dans la sidebar
3. ⚠️ **PROBLÈME EN COURS** : Faire que le bouton "Bloquer" se transforme en "Débloquer" quand un device est bloqué

---

## Ce qui a été fait

### 1. ✅ Ajout du paramètre `reason` à `block_device()`

**Fichier** : `/Volumes/O-GMIT_Server/api/src/blocked_devices.py`

**Problème initial** : L'API recevait `reason` depuis le Dashboard mais la fonction `block_device()` ne l'acceptait pas.

**Solution** :
```python
def block_device(
    device_id: str,
    local_ip: str = None,
    blocked_by: str = "admin",
    job_id: str = None,
    token_name: str = None,
    reason: str = None  # ← AJOUTÉ v11.5.3
) -> Dict[str, Any]:
```

Et dans le `block_entry` :
```python
block_entry = {
    "device_id": device_id,
    "local_ip": effective_ip,
    "token_name": token_name,
    "blocked_at": time.time(),
    "blocked_by": blocked_by,
    "trigger_job_id": job_id,
    "reason": reason or "Bloqué par l'administrateur"  # ← AJOUTÉ v11.5.3
}
```

**Status** : ✅ Fonctionne - Les devices sont maintenant bloqués avec une raison

---

### 2. ✅ Renommage "Mode Débogage" → "Mode Admin"

**Fichier** : `/Volumes/O-GMIT_Server/dashboard/src/components/AdminPanel.tsx`

**Changement** :
```tsx
<div className="flex items-center gap-2 text-sm text-ogmit-text-muted">
  <Shield className="w-4 h-4" />
  Mode Admin  {/* ← Anciennement "Mode Débogage" */}
</div>
```

**Status** : ✅ Fonctionne - Le panneau s'appelle maintenant "Mode Admin"

---

### 3. ⚠️ Bouton dynamique Bloquer/Débloquer

**Objectif** : Le bouton 🚫 "Bloquer" devrait se transformer en 🔓 "Débloquer" quand le device est déjà bloqué.

#### Architecture implémentée

**1. Dashboard (`App.tsx`)**
- État `blockedDeviceIds` : `Set<string>` contenant les IDs des devices bloqués
- Fonction `loadBlockedDevices()` : Charge la liste via `getBlockedDevices()`
- Fonction `handleJobAction()` : Recharge **à la fois** les jobs ET les devices bloqués
- Passage de `blockedDeviceIds` à `JobsList`

**2. JobsList**
- Reçoit `blockedDeviceIds` en prop
- Calcule `isDeviceBlocked` pour chaque job : `job.device_id ? blockedDeviceIds.has(job.device_id) : false`
- Passe `isDeviceBlocked` à `JobCard`

**3. HistoryPanel**
- Reçoit `blockedDeviceIds` en prop
- Passe à `GroupSection` → `JobCard`

**4. JobCard**
- Reçoit `isDeviceBlocked` en prop
- Affiche conditionnellement :
  - Si `isDeviceBlocked === true` : Bouton 🔓 vert "Débloquer"
  - Si `isDeviceBlocked === false` : Bouton 🚫 rouge "Bloquer"

#### Code implémenté

**App.tsx (lignes 39-68)** :
```tsx
// v11.5.3: Liste des device IDs bloqués
const [blockedDeviceIds, setBlockedDeviceIds] = useState<Set<string>>(new Set());

// v11.5.3: Charger les devices bloqués
const loadBlockedDevices = async () => {
  try {
    const response = await getBlockedDevices();
    const ids = new Set(response.blocked_devices.map((d: any) => d.device_id));
    setBlockedDeviceIds(ids);
  } catch (error) {
    console.error('Erreur chargement devices bloqués:', error);
  }
};

// v11.5.3: Charger les devices bloqués au montage
useEffect(() => {
  loadBlockedDevices();
}, []);

// v11.5.3: Callback pour recharger à la fois les jobs ET les devices bloqués
const handleJobAction = async () => {
  await Promise.all([refresh(), loadBlockedDevices()]);
};
```

**JobCard.tsx** (extrait du bouton) :
```tsx
{/* v11.5.3: Bouton bloquer/débloquer device (après Annuler) */}
{isWebAgent && job.device_id && (
  isDeviceBlocked ? (
    <button onClick={/* débloquer */} className="... text-emerald-400 ...">
      <Unlock className="w-4 h-4" />
    </button>
  ) : (
    <button onClick={/* bloquer */} className="... text-red-400 ...">
      <Ban className="w-4 h-4" />
    </button>
  )
)}
```

**Fichiers modifiés** :
- `/Volumes/O-GMIT_Server/dashboard/src/App.tsx`
- `/Volumes/O-GMIT_Server/dashboard/src/components/JobsList.tsx`
- `/Volumes/O-GMIT_Server/dashboard/src/components/HistoryPanel.tsx`
- `/Volumes/O-GMIT_Server/dashboard/src/components/JobCard.tsx`
- `/Volumes/O-GMIT_Server/dashboard/src/components/AdminPanel.tsx`

**Services API** :
- `getBlockedDevices()` : Récupère la liste des devices bloqués
- `blockDevice({ device_id, local_ip, reason })` : Bloque un device
- `unblockDevice(device_id)` : Débloque un device

---

## ⚠️ PROBLÈME ACTUEL

**Symptôme** : Le bouton ne se transforme pas après blocage/déblocage

**Tests effectués** :
1. ✅ Blocage d'un device fonctionne (visible dans Mode Admin)
2. ✅ Déblocage depuis Mode Admin fonctionne
3. ❌ Le bouton dans la JobCard reste 🚫 "Bloquer" même après blocage

**Hypothèses explorées** :
1. ✅ Container Docker bloqué → Résolu (down + up -d)
2. ⚠️ `blockedDeviceIds` pas rechargé après action → `handleJobAction()` devrait le faire
3. ❓ Timing entre l'appel API et le rechargement ?
4. ❓ `isDeviceBlocked` pas recalculé correctement ?

---

## Debugging à faire (pour nouvelle session)

### 1. Vérifier que `blockedDeviceIds` est bien chargé

**Console navigateur** :
```javascript
// Dans App.tsx, ajouter temporairement :
console.log('blockedDeviceIds:', Array.from(blockedDeviceIds));
```

### 2. Vérifier que `isDeviceBlocked` est passé correctement

**Console navigateur** :
```javascript
// Dans JobCard.tsx, ajouter temporairement :
console.log('Job:', job.id, 'device_id:', job.device_id, 'isDeviceBlocked:', isDeviceBlocked);
```

### 3. Vérifier l'ordre des appels API

**Network tab du navigateur** :
- Après clic sur "Bloquer" :
  1. POST `/admin/devices/block` → devrait retourner 200
  2. GET `/state` (refresh)
  3. GET `/admin/devices/blocked` (loadBlockedDevices)

### 4. Vérifier le timing

Possibilité que `loadBlockedDevices()` soit appelé **avant** que le device soit vraiment bloqué côté serveur.

**Solution potentielle** :
```tsx
const handleJobAction = async () => {
  await refresh();
  // Petit délai pour laisser le backend se synchroniser
  await new Promise(r => setTimeout(r, 100));
  await loadBlockedDevices();
};
```

### 5. Vérifier la réponse de `getBlockedDevices()`

**Console navigateur** :
```javascript
// Test manuel
const response = await fetch('http://192.168.1.200:9000/api/admin/devices/blocked', {
  headers: { 'X-API-Token': 'demo_admin_xxxxxxxxxxxxxxxx' }
});
const data = await response.json();
console.log('Blocked devices:', data);
```

---

## Solution alternative (si le problème persiste)

### Option A : Polling périodique

Au lieu de se fier uniquement au rechargement manuel, recharger `blockedDeviceIds` toutes les 5 secondes :

```tsx
useEffect(() => {
  const interval = setInterval(() => {
    loadBlockedDevices();
  }, 5000);
  return () => clearInterval(interval);
}, []);
```

### Option B : État local dans JobCard

Stocker un état `isBlocked` dans JobCard qui est mis à jour immédiatement après l'action :

```tsx
const [localIsBlocked, setLocalIsBlocked] = useState(isDeviceBlocked);

// Dans le onClick du bouton Bloquer
setLocalIsBlocked(true);
await blockDevice(...);

// Utiliser localIsBlocked au lieu de isDeviceBlocked pour l'affichage
```

### Option C : Rechargement complet forcé

Forcer un rechargement de toute la page après blocage/déblocage (brutal mais efficace) :

```tsx
await blockDevice(...);
window.location.reload();
```

---

## État des services Docker

```bash
# Vérifier l'état
ssh nas-ogmit "sudo /usr/local/bin/docker ps | grep ogmit"

# Containers actifs :
- ogmit-api-server (Port 9000)
- ogmit-dashboard (Port 8501) ← Redémarré proprement
- ogmit-pwa-server (Port 8080)
```

**Note** : Le container Dashboard a été nettoyé (`down` puis `up -d`) pour éviter les problèmes de nom avec hash.

---

## Commandes utiles pour redémarrage

```bash
# Rebuild Dashboard complet
cd /Volumes/O-GMIT_Server/dashboard && npm run build
ssh nas-ogmit "cd /volume1/O-GMIT_Server && sudo /usr/local/bin/docker-compose build dashboard"
ssh nas-ogmit "cd /volume1/O-GMIT_Server && sudo /usr/local/bin/docker-compose down dashboard"
ssh nas-ogmit "cd /volume1/O-GMIT_Server && sudo /usr/local/bin/docker-compose up -d dashboard"

# Vérifier les logs
ssh nas-ogmit "sudo /usr/local/bin/docker logs ogmit-dashboard --tail 50"
ssh nas-ogmit "sudo /usr/local/bin/docker logs ogmit-api-server --tail 50"

# Redémarrer juste l'API (si changements backend)
ssh nas-ogmit "sudo /usr/local/bin/docker restart ogmit-api-server"
```

---

## Prochaines étapes

1. **Debug approfondi** : Ajouter des console.log pour tracer le flux de données
2. **Tester manuellement** : Vérifier les appels API dans la console navigateur
3. **Si échec** : Implémenter une des solutions alternatives (polling ou état local)
4. **Une fois fonctionnel** : Nettoyer les console.log et synchroniser vers Git

---

## Fichiers à synchroniser vers Git (après résolution)

```bash
# Synchroniser NAS → Local
rsync -av --exclude 'node_modules' --exclude '__pycache__' \
  /Volumes/O-GMIT_Server/api/src/blocked_devices.py \
  /Volumes/O-GMIT_Server/dashboard/src/ \
  /Users/example/Documents/O-GMIT_Master/server/

# Commit
cd /Users/example/Documents/O-GMIT_Master
git add .
git commit -m "🔓 v11.5.3 - Bouton dynamique Bloquer/Débloquer devices PWA

- Ajout paramètre 'reason' à block_device()
- Renommage 'Mode Débogage' → 'Mode Admin'
- Bouton dynamique selon état blocked/unblocked
- Rechargement auto des blockedDeviceIds après action

🤖 Generated with Claude Code
Co-Authored-By: Claude <noreply@anthropic.com>"
```

---

## Notes importantes

- **DATA-FIRST** : Toujours vérifier les données backend avant de modifier l'UI
- **Logs Docker** : Si Container Manager Synology affiche des erreurs, vérifier en SSH
- **Hard refresh** : Toujours Ctrl+Shift+R après rebuild Dashboard (fichiers en cache)
