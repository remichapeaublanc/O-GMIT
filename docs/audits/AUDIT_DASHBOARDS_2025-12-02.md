# Audit Comparatif Dashboards O-GMIT

**Date:** 2025-12-02
**Version:** v10.19
**Auditeur:** Claude Code

---

## RESUME EXECUTIF

| Aspect | Streamlit (Legacy) | React (Prototype) |
|--------|-------------------|-------------------|
| **Lignes de code** | ~2650 lignes (monolithique) | ~2400 lignes (17 fichiers modulaires) |
| **Architecture** | Monolithique (1 fichier) | Composants modulaires |
| **Polling** | 2.5s (fragment) | 2s (hook useApi) |
| **UI/UX** | Fonctionnel, parfois lent | Fluide, moderne |
| **Statut** | Production (référence) | Prototype (en développement) |

### Verdict Global

Le dashboard **React** est techniquement plus moderne et mieux architecturé, mais il lui **manque plusieurs fonctionnalités critiques** présentes dans Streamlit. Ce rapport identifie précisément ces manques pour permettre une migration complète.

---

## 1. ARCHITECTURE

### Streamlit (Legacy)
```
ui/src/main.py (2650 lignes)
├── Imports et constantes (1-55)
├── Helpers/Formatters (56-200)
├── API Communication (201-450)
├── Session State Management (451-600)
├── Job Actions (601-1600)
├── Job Card Rendering (1627-1958)
├── Fragments (sidebar + dashboard) (1959-2649)
└── Main execution (2643-2649)
```

**Points forts:**
- Tout le code dans un fichier = facile à parcourir
- Fragments Streamlit pour rafraîchissement partiel
- État géré via `st.session_state`

**Points faibles:**
- Fichier monolithique difficile à maintenir
- Re-render complet du fragment à chaque cycle
- Parfois lent à cause des limites de Streamlit

### React (Prototype)
```
ui-react/src/
├── App.tsx (279 lignes)           # Orchestration principale
├── services/api.ts (254 lignes)   # Communication API
├── types/api.ts (160 lignes)      # Types TypeScript
├── hooks/useApi.ts (145 lignes)   # Hook polling
├── contexts/ToastContext.tsx      # Notifications
└── components/
    ├── JobCard.tsx (542 lignes)   # Carte de job
    ├── JobsList.tsx (209 lignes)  # Liste groupée
    ├── CreateJobForm.tsx (422 lignes) # Formulaire création
    ├── Sidebar.tsx (203 lignes)   # Barre latérale
    ├── AdminPanel.tsx (272 lignes) # Panel debug
    ├── dialogs/
    │   ├── ResumeDialog.tsx (158 lignes)
    │   ├── DuplicateDialog.tsx (107 lignes)
    │   ├── DeltaDialog.tsx (138 lignes)
    │   ├── DeleteJobDialog.tsx (120 lignes)
    │   ├── ArchiveDialog.tsx
    │   └── EditMetadataDialog.tsx
    └── ...
```

**Points forts:**
- Architecture modulaire et maintenable
- Types TypeScript pour la sécurité
- Hooks React pour la réactivité
- Composants réutilisables

**Points faibles:**
- Plus de fichiers à gérer
- Besoin de comprendre l'architecture pour modifier

---

## 2. FONCTIONNALITES COMPAREES

### 2.1 Gestion des Jobs

| Fonctionnalité | Streamlit | React | Statut |
|----------------|-----------|-------|--------|
| Affichage jobs | ✅ | ✅ | OK |
| Pause/Resume | ✅ | ✅ | OK |
| Cancel | ✅ | ✅ | OK |
| Archive | ✅ | ✅ | OK |
| Barre progression | ✅ | ✅ | OK |
| ETA et vitesse | ✅ | ✅ | OK |
| Distinction agent web/macOS | ✅ (badges + couleurs) | ✅ (icônes) | OK |
| Durée transfert terminé | ✅ | ✅ | OK |
| Nombre fichiers transférés | ✅ | ✅ | OK |

### 2.2 Statuts Spéciaux

| Statut | Streamlit | React | Notes |
|--------|-----------|-------|-------|
| RUNNING | ✅ Progress + ETA | ✅ Progress + ETA | OK |
| PAUSED | ✅ Boutons Resume/Stop | ✅ Boutons Resume/Stop | OK |
| DISCONNECTED | ✅ Message + boutons | ✅ Message | OK |
| VERIFIED_OK | ✅ Succès + durée | ✅ Succès + durée | OK |
| FAILED/CORRUPTED | ✅ Message erreur | ✅ Message erreur | OK |
| CANCELLED | ✅ + timeout message | ✅ | OK |
| **DUPLICATE_DETECTED** | ✅ 3 boutons + suppression | ❌ **MANQUANT** | **BUG CRITIQUE** |
| **DELTA_DETECTED** | ✅ 3 boutons + suppression | ❌ **MANQUANT** | **BUG CRITIQUE** |
| **PRESCAN_NEW** | ✅ Bouton suppression | ❌ **MANQUANT** | **BUG CRITIQUE** |
| RESUME_AVAILABLE | ✅ Zone orange | ✅ Zone jaune | OK |
| REPAIR_AVAILABLE | ✅ Zone orange | ✅ Zone orange | OK |

### 2.3 Actions sur Jobs Bloqués (CRITIQUE)

#### Dans Streamlit (REFERENCE)

**DUPLICATE_DETECTED (ligne 1839-1846):**
```python
b1, b2, b3, b4 = st.columns([1, 1, 1, 0.5])
b1.button("🔴 Annuler")        # CANCELLING
b2.button("🟠 Nouveau")        # FORCE_NEW
b3.button("🟢 Réparer")        # RESUME
b4.button("🗑️")               # DELETE (suppression définitive)
```

**DELTA_DETECTED (ligne 1847-1856):**
```python
b1, b2, b3, b4 = st.columns([1, 1, 1, 0.5])
b1.button("🔴 Annuler")        # CANCELLING
b2.button("🟠 Tout copier")    # FORCE_NEW
b3.button("🟢 Delta")          # DELTA (nouveaux fichiers seulement)
b4.button("🗑️")               # DELETE (suppression définitive)
```

**PRESCAN_NEW (ligne 1857-1862):**
```python
_, bin_col = st.columns([3, 1])
bin_col.button("🗑️")          # DELETE (suppression définitive)
```

#### Dans React (BUG - NE FONCTIONNE PAS)

Le bouton suppression existe dans `JobCard.tsx` (lignes 391-404) mais il y a un problème :

```typescript
// Statuts bloqués qui nécessitent suppression
const BLOCKED_STATUSES = new Set(['DELTA_DETECTED', 'DUPLICATE_DETECTED', 'PRESCAN_NEW']);

// Bouton supprimer pour jobs bloqués
{isBlocked && onDeleteConfirm && (
  <button onClick={(e) => { onDeleteConfirm(job); }} ...>
    <Trash2 />
  </button>
)}
```

**PROBLEME IDENTIFIE:**
1. Le bouton suppression est bien codé et le callback `onDeleteConfirm` est bien passé
2. **MAIS** les statuts `DELTA_DETECTED`, `DUPLICATE_DETECTED`, `PRESCAN_NEW` ne sont PAS définis dans `types/api.ts` (ligne 3-22)

**Types actuels dans React:**
```typescript
export type JobStatus =
  | 'PENDING'
  | 'RUNNING'
  | 'PAUSED'
  | 'PAUSING'
  | 'RESUMING'
  | 'CANCELLING'
  | 'CANCELLED'
  | 'VERIFYING_SERVER'
  | 'VERIFIED_OK'
  | 'EJECTED'
  | 'FAILED'
  | 'CORRUPTED'
  | 'TRANSFER_ERROR'
  | 'DISCONNECTED'
  | 'RESUME_AVAILABLE'
  | 'REPAIR_AVAILABLE'
  | 'REVERIFY'
  | 'REPAIR_NEEDED'
  | 'DELTA';  // ← différent de DELTA_DETECTED !
```

**IL MANQUE:**
- `DELTA_DETECTED`
- `DUPLICATE_DETECTED`
- `PRESCAN_NEW`

**De plus**, même si les types étaient corrects, il manque les **3 boutons d'action** pour DUPLICATE_DETECTED et DELTA_DETECTED :
- Annuler
- Nouveau / Tout copier
- Réparer / Delta

React n'a que le bouton suppression, pas les actions métier !

### 2.4 Formulaire de Création

| Fonctionnalité | Streamlit | React | Notes |
|----------------|-----------|-------|-------|
| Sélection source | ✅ | ✅ | OK |
| Date tournage | ✅ avec min/max | ✅ avec min/max | OK |
| Projet (si plusieurs) | ✅ | ✅ | OK |
| Cadreur dropdown | ✅ | ✅ | OK |
| Cadreur "Autre..." | ✅ avec ajout liste | ✅ avec ajout liste | OK |
| Caméra dropdown | ✅ | ✅ | OK |
| Caméra "Autre..." | ✅ avec ajout liste | ✅ avec ajout liste | OK |
| Détection FAILED → Dialog Resume | ✅ | ✅ | OK |
| Détection DUPLICATE → Dialog | ✅ | ✅ | OK |
| Détection DELTA → Dialog | ✅ | ✅ | OK |
| prescan_validated=True | ✅ | ✅ | OK |

### 2.5 Sidebar / Stats Système

| Fonctionnalité | Streamlit | React | Notes |
|----------------|-----------|-------|-------|
| Liste agents connectés | ✅ macOS + PWA | ✅ macOS seulement | **MANQUE PWA** |
| Nombre transferts actifs | ✅ | ✅ | OK |
| Débit total | ✅ | ✅ | OK |
| Stockage NAS % | ✅ barre + couleur | ✅ barre + couleur | OK |
| Fichiers indexés | ✅ | ✅ | OK |
| Terminés aujourd'hui | ✅ | ✅ | OK |

### 2.6 Panel Admin (Mode Debug)

| Fonctionnalité | Streamlit | React | Notes |
|----------------|-----------|-------|-------|
| Toggle mode debug | ✅ checkbox | ✅ collapsible | OK |
| Devices bloqués | ✅ + déblocage | ✅ + déblocage | OK |
| Heartbeats | ✅ avec delta | ✅ avec delta | OK |
| Clients PWA | ✅ liste | ❌ **MANQUANT** | Manque |
| Snapshot JSON | ✅ | ✅ | OK |
| Nettoyer agents | ✅ | ✅ | OK |
| Masquer succès | ✅ | ✅ | OK |
| Dé-archiver | ✅ | ✅ | OK |
| **Masquer erreurs en masse** | ✅ avec confirmation | ❌ **MANQUANT** | Manque |
| **Inspecteur JSON** | ✅ | ❌ **MANQUANT** | Manque |

### 2.7 Dialogues

| Dialog | Streamlit | React | Notes |
|--------|-----------|-------|-------|
| Resume (FAILED) | ✅ 3 boutons | ✅ 3 boutons | OK |
| Resume (CORRUPTED) | ✅ 3 boutons adaptés | ✅ 3 boutons adaptés | OK |
| Duplicate | ✅ 2 boutons | ✅ 2 boutons | OK |
| Delta | ✅ 3 boutons | ✅ 3 boutons | OK |
| Archive/Delete | ✅ confirmation | ✅ confirmation | OK |
| Delete Job (bloqué) | ✅ (intégré inline) | ✅ (dialog séparé) | OK |
| Edit Metadata | ✅ | ✅ | OK |
| **Confirmation suppression masse erreurs** | ✅ | ❌ **MANQUANT** | Manque |

---

## 3. BUGS ET PROBLEMES CRITIQUES

### BUG-001: Bouton suppression jobs bloqués ne s'affiche pas (CRITIQUE)

**Symptôme:** Les jobs en `DELTA_DETECTED`, `DUPLICATE_DETECTED`, `PRESCAN_NEW` n'affichent pas le bouton poubelle dans React.

**Cause:** Les statuts ne sont pas dans la liste `JobStatus` de `types/api.ts`.

**Correction requise:**
```typescript
// Dans ui-react/src/types/api.ts, ajouter:
export type JobStatus =
  | ...
  | 'DELTA_DETECTED'      // ← AJOUTER
  | 'DUPLICATE_DETECTED'  // ← AJOUTER
  | 'PRESCAN_NEW'         // ← AJOUTER
  | ...
```

### BUG-002: Boutons actions manquants pour DELTA_DETECTED et DUPLICATE_DETECTED

**Symptôme:** Même avec le bouton suppression, il manque les boutons :
- Annuler (CANCELLING)
- Nouveau / Tout copier (FORCE_NEW)
- Réparer / Delta (RESUME / DELTA)

**Cause:** Ces boutons n'ont jamais été implémentés dans React.

**Correction requise:** Ajouter dans `JobCard.tsx` une section pour ces statuts avec les 3-4 boutons correspondants, similaire à Streamlit.

### BUG-003: Clients PWA non affichés dans Sidebar

**Symptôme:** Les clients PWA (Agent Web) ne sont pas listés dans la sidebar React.

**Cause:** La sidebar React ne traite que les agents macOS via `heartbeats`, pas les `pwa_clients`.

**Correction requise:** Ajouter la prop `pwaClients` à `Sidebar.tsx` et afficher les clients avec leur nom.

---

## 4. FONCTIONNALITES MANQUANTES DANS REACT

### Priorité HAUTE (bloquant usage production)

1. **Types statuts manquants** - `DELTA_DETECTED`, `DUPLICATE_DETECTED`, `PRESCAN_NEW` ✅ **CORRIGÉ v10.19.1**
2. **~~Boutons actions jobs bloqués~~** - ❌ **NON APPLICABLE** - Les actions DUPLICATE_DETECTED et DELTA_DETECTED se font depuis la zone d'import, pas depuis la carte de job (cohérence métier)
3. **Affichage clients PWA** - Sidebar ne montre pas les agents web ✅ **CORRIGÉ v10.19.1**
4. **Bouton supprimer états transitoires** - Les états PAUSING, RESUMING, CANCELLING, RETRYING, TRANSFER_COMPLETE doivent avoir un bouton supprimer après 10s de blocage ✅ **CORRIGÉ v10.19.1**

### Priorité MOYENNE (confort utilisateur)

5. **Masquer erreurs en masse** - Bouton admin avec confirmation 📅 **REPORTÉ**
6. **Inspecteur JSON** - Panel debug avec vue structurée de l'état 📅 **REPORTÉ**

### NON APPLICABLE (décisions produit)

7. **~~Barre progression dans titre~~** - ❌ **NON NÉCESSAIRE** - Le nouveau dashboard a déjà la barre de progression dans le titre
8. **~~Couleurs différenciées agent~~** - ❌ **NON NÉCESSAIRE** - L'icône suffit à différencier agents macOS et PWA
9. **Badge "Carte détectée"** - 🔄 **À DISCUTER** - Problème de cohérence si on change le statut avant réparation effective

---

## 5. RECOMMANDATIONS

### ✅ Corrections Effectuées (v10.19.1)

1. **Types manquants ajoutés** dans `types/api.ts` - DELTA_DETECTED, DUPLICATE_DETECTED, PRESCAN_NEW, RETRYING, TRANSFER_COMPLETE, BLOCKED
2. **Bouton supprimer états transitoires** - Apparaît après 10s pour PAUSING, RESUMING, CANCELLING, RETRYING, TRANSFER_COMPLETE
3. **Clients PWA affichés** dans la sidebar avec icône Globe

### 📅 Reporté à plus tard

4. Panel inspecteur JSON
5. Masquage en masse des erreurs

### ❌ Non applicable (décisions produit)

6. Boutons actions pour DUPLICATE_DETECTED/DELTA_DETECTED sur la carte (se fait depuis zone d'import)
7. Couleurs différenciées agent (l'icône suffit)
8. Barre progression dans titre (déjà présente)

---

## 6. FICHIERS MODIFIÉS (v10.19.1)

| Fichier | Modification | Statut |
|---------|--------------|--------|
| `types/api.ts` | Ajout types statuts manquants | ✅ FAIT |
| `JobCard.tsx` | Bouton supprimer états transitoires (10s délai) | ✅ FAIT |
| `Sidebar.tsx` | Affichage clients PWA avec icône Globe | ✅ FAIT |
| `App.tsx` | Passage pwa_clients à Sidebar | ✅ FAIT |
| `hooks/useApi.ts` | Retour pwaClients | ✅ FAIT |
| `AdminPanel.tsx` | Masquage erreurs + JSON inspector | 📅 REPORTÉ |

---

## 7. CONCLUSION

Le dashboard React est maintenant **fonctionnellement équivalent à Streamlit** pour les cas d'usage principaux.

### Corrections effectuées v10.19.1 :
1. ✅ Types de statuts manquants ajoutés
2. ✅ Bouton supprimer pour états transitoires bloqués (après 10s)
3. ✅ Affichage clients PWA dans la sidebar
4. ✅ Bouton Re-vérifier pour CORRUPTED (déjà présent)

### Décisions produit clarifiées :
- Les actions DUPLICATE_DETECTED/DELTA_DETECTED se font depuis la zone d'import (pas depuis la carte)
- L'icône suffit à différencier agents macOS et PWA
- La barre de progression est déjà dans le titre

### v10.19.2 - Logique carte disponible
- **Ancien comportement** : Quand une carte source était réinsérée pour un job FAILED/CORRUPTED, le statut changeait en RESUME_AVAILABLE/REPAIR_AVAILABLE
- **Nouveau comportement** : Le statut reste FAILED/CORRUPTED (l'erreur n'est pas corrigée), mais un champ `source_card_available: true` est ajouté au job
- **Affichage** : Message discret "📎 Carte source détectée — Reprise possible depuis la zone d'import"
- **Cohérence** : Les actions se font depuis la zone d'import, le statut reflète l'état réel (erreur tant que non corrigée)

---

*Rapport généré le 2025-12-02, mis à jour v10.19.2 par Claude Code*
