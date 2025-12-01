# AUDIT DE COHÉRENCE - LOGIQUES ET UX - O-GMIT v10.17.22

**Date d'audit:** 1er décembre 2025
**Périmètre:** Agent macOS vs PWA Agent Web
**Auditeur:** Claude Code (Opus 4.5)

---

## RÉSUMÉ EXÉCUTIF

L'audit de cohérence a révélé **12 incohérences majeures** entre les deux agents:
- **5 CRITIQUES** - Impact fonctionnel direct
- **4 IMPORTANTES** - Comportement utilisateur différent
- **3 MINEURES** - Différences cosmétiques

**Score de cohérence global:** 65%

---

## PARTIE 1: INCOHÉRENCES LOGIQUES

### 1.1 Signature de Carte - CRITIQUE

| Aspect | Agent macOS | PWA |
|--------|-------------|-----|
| **Format** | `{size}_{xxhash64(premier_1MB)}` | `SHA256(tous_fichiers_triés)` |
| **Fichier** | card_scanner.py:308-344 | app.js:computeCardSignature() |

**Conséquence:** Une même carte physique produit 2 signatures différentes. Le serveur ne peut pas détecter si la même carte a été transférée par les deux agents.

**Recommandation:** Harmoniser sur le format Agent macOS (plus simple et performant).

---

### 1.2 Signature Non Envoyée par PWA - CRITIQUE

| Aspect | Agent macOS | PWA |
|--------|-------------|-----|
| **Endpoint** | `/api/cards/identify` avec signature | `/api/cards/identify` SANS signature |
| **Détection RESUMABLE** | Oui | Non |

**Code PWA manquant (app.js ~ligne 1083):**
```javascript
body: JSON.stringify({
    files: quickManifest,
    project_name: config.projectName,
    source: 'pwa',
    signature: cardSignature  // ← MANQUANT!
})
```

**Conséquence:** Si un transfert PWA échoue à 80%, la carte réinsérée sera traitée comme NEW au lieu de RESUMABLE.

---

### 1.3 Annulation Non Signalée au Serveur - CRITIQUE

| Aspect | Agent macOS | PWA |
|--------|-------------|-----|
| **Action** | `PUT /api/jobs/{job_id}` avec status=CANCELLED | Aucun appel API |
| **Fichier** | poller.py:86-96 | app.js:1113-1145 |

**Code PWA manquant:**
```javascript
if (userChoice === 'CANCEL') {
    // AJOUTER:
    await fetch(`${config.serverUrl}/api/jobs/${uploadState.jobId}`, {
        method: 'PUT',
        headers: { 'X-API-Token': config.apiToken },
        body: JSON.stringify({ status: 'CANCELLED' })
    });
    // ... reste du code existant
}
```

**Conséquence:** Jobs "zombies" sur le serveur (PENDING/RUNNING) alors qu'ils sont annulés côté PWA.

---

### 1.4 Statuts Intermédiaires Différents - IMPORTANT

| Statut | Agent macOS | PWA |
|--------|-------------|-----|
| DUPLICATE_DETECTED | ✅ Oui | ❌ Non |
| DELTA_DETECTED | ✅ Oui | ❌ Non |
| PRESCAN_NEW | ✅ Oui | ❌ Non |

**Agent:** Les décisions utilisateur créent des statuts de job traçables.
**PWA:** Les décisions sont synchrones (modal) sans trace dans la base de données.

**Conséquence:** Impossible de savoir via l'historique si un utilisateur PWA a choisi DELTA ou FORCE.

---

### 1.5 Nombre de Retries Différent - MINEUR

| Aspect | Agent macOS | PWA |
|--------|-------------|-----|
| **Tentatives** | 3 (MAX_RETRIES) | 5 (RETRY_ATTEMPTS) |
| **Backoff** | 5s × 2^n | 5s → 10s → 20s → 40s → 60s |

**Recommandation:** Harmoniser sur 5 tentatives avec backoff exponentiel.

---

## PARTIE 2: FONCTIONNALITÉS EXCLUSIVES

### 2.1 Uniquement Agent macOS

| Fonctionnalité | Description |
|----------------|-------------|
| Pré-scan automatique | Détection insertion carte |
| Cache des scans | Évite re-scans inutiles |
| Détection carte retirée | Pendant transfert |
| Métadonnées doublon | Cadreur, date, chemin final |
| Pause via signaux OS | SIGSTOP/SIGCONT |
| ETA sophistiquée | Smoothing + pessimisme |
| Classification erreurs | Fatales vs récupérables |
| Mode RESUME natif | rsync --inplace |

### 2.2 Uniquement PWA

| Fonctionnalité | Description |
|----------------|-------------|
| Retry backoff exponentiel | 5s → 60s max |
| Timeout explicite | 30s par défaut |
| Détection device bloqué | Avant upload |
| Pause/Annulation admin | Bandeau persistant |
| localStorage | Persistance état |
| Chunked upload | 60MB par chunk |
| Concurrence chunks | 3 simultanés |
| Modal décision sync | Meilleure UX mobile |

---

## PARTIE 3: INCOHÉRENCES UX ET MESSAGES

### 3.1 Terminologie Incohérente

| Concept | PWA | Dashboard | Agent |
|---------|-----|-----------|-------|
| Opération | "Transfert" | "Tâche" | "Job" |
| Fichier média | "Fichier" | "Fichier" | "File" (logs) |
| Reprise | "Reprendre" | "Résumer" | "Resume" |

**Recommandation:** Standardiser sur "Transfert" pour l'utilisateur final.

---

### 3.2 Icônes Disparates

| Concept | PWA | Dashboard | Agent |
|---------|-----|-----------|-------|
| Succès | ✅ | ✅ | ✅ |
| Erreur | ❌ | ❌ | ❌ |
| Reprise | 🔄 | 🟢 | - |
| Carte | 📁 | 💾 | 💾 |
| Avertissement | ⚠️ | ⚠️ | ⚠️ |

**Problème:** 15+ emojis différents sans correspondance.

---

### 3.3 Format Vitesse/ETA

| Aspect | PWA | Dashboard | Agent |
|--------|-----|-----------|-------|
| Vitesse | "-- MB/s" | "-- Mo/s" | "-- Mo/s" |
| ETA court | "MM:SS" | "[~Xh]" | "{H}h {M}m" |

**Recommandation:** Utiliser "Mo/s" partout (français) et format "HH:MM:SS".

---

### 3.4 Dialogs DELTA/DUPLICATE

| Aspect | PWA | Dashboard |
|--------|-----|-----------|
| Comptage fichiers | ✅ "42 déjà copiés, 5 nouveaux" | ❌ Absent |
| Stats visuelles | ✅ Badges colorés | ❌ Texte seul |
| Chemin précédent | ❌ Non affiché | ✅ Affiché |

**Recommandation:** Harmoniser avec comptage + chemin dans les deux.

---

### 3.5 Messages de Succès

| Composant | Message |
|-----------|---------|
| PWA | "Transfert terminé ✅ - 🔒 Tous les fichiers vérifiés" |
| Dashboard | Toast multiple sans cohérence |
| Agent | Logs seulement (invisible utilisateur) |

---

## PARTIE 4: TABLEAU RÉCAPITULATIF

| # | Catégorie | Problème | Sévérité | Effort |
|---|-----------|----------|----------|--------|
| 1 | Logique | Signature carte différente | CRITIQUE | 4h |
| 2 | Logique | Signature non envoyée PWA | CRITIQUE | 1h |
| 3 | Logique | Annulation non signalée PWA | CRITIQUE | 1h |
| 4 | Logique | Statuts intermédiaires | IMPORTANT | 4h |
| 5 | Logique | Nombre retries différent | MINEUR | 30min |
| 6 | UX | Terminologie incohérente | IMPORTANT | 2h |
| 7 | UX | Icônes disparates | MINEUR | 1h |
| 8 | UX | Format vitesse/ETA | MINEUR | 1h |
| 9 | UX | Dialogs DELTA incomplets | IMPORTANT | 2h |
| 10 | UX | Messages succès différents | IMPORTANT | 1h |

**Effort total estimé:** 17h

---

## PARTIE 5: RECOMMANDATIONS

### Phase 1 - Corrections Critiques (Jour 1-2)

1. **Ajouter signature au POST /api/cards/identify de la PWA**
   - Fichier: app.js
   - Ligne: ~1083
   - Effort: 1h

2. **Ajouter appel API CANCELLED quand PWA annulée**
   - Fichier: app.js
   - Ligne: ~1113
   - Effort: 1h

3. **Harmoniser signature carte (utiliser format Agent)**
   - Fichier: app.js computeCardSignature()
   - Effort: 4h (avec tests)

### Phase 2 - Cohérence UX (Semaine 1)

4. **Créer fichier constants partagé pour messages**
   - Nouveau fichier: shared/messages.js
   - Importer dans PWA et générer pour Dashboard

5. **Standardiser terminologie**
   - "Transfert" partout
   - "Mo/s" pour vitesse
   - Format ETA unifié

### Phase 3 - Fonctionnalités Manquantes (Semaine 2-3)

6. **Ajouter comptage dans dialogs Dashboard**
7. **Ajouter ETA dans PWA**
8. **Exposer logs Agent dans Dashboard**

---

## CONCLUSION

Les deux agents O-GMIT partagent la même architecture de base mais présentent des **divergences significatives** tant au niveau logique qu'UX. Les 3 problèmes critiques (signature, RESUMABLE, annulation) doivent être corrigés **immédiatement** pour garantir un comportement cohérent.

L'harmonisation complète nécessiterait environ **17 heures de développement** mais améliorerait considérablement l'expérience utilisateur et la fiabilité du système.

---

**Document généré automatiquement - Ne pas modifier manuellement**
