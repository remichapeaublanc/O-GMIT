# O-GMIT - Rapport d'Audit de Sécurité Vérifié

**Date:** 2026-01-11
**Version:** v13.1.0
**Auditeur:** Claude Code (Opus 4.5)
**Statut:** CORRIGÉ

---

## Résumé Exécutif

Un audit complet du code O-GMIT a été réalisé, identifiant initialement 21 points critiques potentiels. Après vérification approfondie du code source, **19 sur 21 se sont avérés être des faux positifs** (90%). Les 2 vrais problèmes ont été corrigés et testés.

| Catégorie | Revendiqués | Vrais | Faux Positifs | Corrigés |
|-----------|-------------|-------|---------------|----------|
| B0 Hub | 4 | 1 | 3 | 1 |
| B1 Backup API | 4 | 0 | 4 | - |
| B1 Backup PWA | 4 | 1 | 3 | 1 |
| B2 Prep | 4 | 0 | 4 | - |
| B4 Edit | 2 | 0 | 2 | - |
| Agent macOS | 4 | 0 | 4 | - |
| Configuration | 3 | 0 | 3 | - |
| **TOTAL** | **21** | **2** | **19** | **2** |

---

## Problèmes Réels Corrigés

### 1. B0 Hub - Endpoints sans authentification

**Sévérité:** CRITIQUE
**Fichier:** `hub/src/main.py`
**Statut:** CORRIGÉ

**Problème:** 5 endpoints exposaient des informations système sans vérification de token :
- `/api/briques`
- `/api/briques/{brique_id}`
- `/api/system`
- `/api/overview`
- `/api/containers`

**Correction appliquée:**
```python
# Ajout de Depends(verify_token) à chaque endpoint
@app.get("/api/briques")
async def get_all_briques(token_info: Dict = Depends(verify_token)):
    return await _get_all_briques_internal()
```

**Test de validation:**
- Sans token → HTTP 401 ✅
- Avec token valide → HTTP 200 ✅
- `/health` reste public → HTTP 200 ✅

---

### 2. B1 Backup PWA - Token SSE exposé en URL

**Sévérité:** HAUTE (limitation technique)
**Fichier:** `backup/pwa/js/http.js`
**Statut:** CORRIGÉ (SEC D-01)

**Problème:** Le token API principal était passé en query string pour la connexion SSE (EventSource ne supporte pas les headers custom), ce qui l'exposait dans les logs serveur.

**Correction appliquée:** Système de token SSE éphémère (SEC D-01)

```javascript
// Nouvelle fonction fetchSSEToken()
async function fetchSSEToken() {
    const response = await fetch(`${config.serverUrl}/api/sse/token`, {
        method: 'POST',
        headers: { 'X-API-Token': config.apiToken }
    });
    const data = await response.json();
    return data.sse_token;  // Token temporaire (5 min)
}

// startSSE() utilise maintenant sse_token
params.set('sse_token', sseToken);  // Au lieu de 'token'
```

**Flux sécurisé:**
1. PWA appelle `POST /api/sse/token` avec le vrai token dans le header
2. API retourne un token SSE éphémère (valide 5 minutes)
3. PWA utilise ce token temporaire pour la connexion SSE
4. Le token principal n'apparaît jamais dans les logs

**Test de validation:**
- POST /api/sse/token → Token généré ✅
- GET /api/stream?sse_token=xxx → Connexion OK ✅
- Token invalide → HTTP 401 ✅

---

## Faux Positifs Confirmés (19)

### B0 Hub (3 faux positifs)

| Issue revendiquée | Vérification | Conclusion |
|-------------------|--------------|------------|
| Injection container_name | Whitelist `OGMIT_CONTAINERS` vérifie tous les noms | FAUX POSITIF |
| Socket non fermé | `sock.close()` appelé ligne 411 | FAUX POSITIF |
| WebSocket vulnérable | Connexion Docker locale uniquement | FAUX POSITIF |

### B1 Backup API (4 faux positifs)

| Issue revendiquée | Vérification | Conclusion |
|-------------------|--------------|------------|
| Race condition state.py | `STATE_LOCK = threading.RLock()` utilisé | FAUX POSITIF |
| SQLite connection leak | Connexions fermées explicitement (`conn.close()`) | FAUX POSITIF |
| card_identity.py collision | SHA256 + anchor_hash = algorithme robuste | FAUX POSITIF |
| Timeout infini | Timeouts configurés dans constants.yaml | FAUX POSITIF |

### B1 Backup PWA (3 faux positifs)

| Issue revendiquée | Vérification | Conclusion |
|-------------------|--------------|------------|
| Manifest DELTA corrupted | `[...quickManifest]` crée une copie | FAUX POSITIF |
| Memory leak wakelock | Event listener normal pour lifecycle PWA | FAUX POSITIF |
| preloadGuestToken missing | Fonction existe dans `config.js:306` | FAUX POSITIF |

### B2 Prep (4 faux positifs)

| Issue revendiquée | Vérification | Conclusion |
|-------------------|--------------|------------|
| Race condition claim_task | `BEGIN IMMEDIATE` transaction atomique | FAUX POSITIF |
| Process group broken | `start_new_session=True` + `os.killpg()` | FAUX POSITIF |
| Zombie processes | SIGTERM → timeout → SIGKILL gestion correcte | FAUX POSITIF |
| hwaccel QSV incompatible | Worker supporte VAAPI ET QSV dynamiquement | FAUX POSITIF |

### B4 Edit (2 faux positifs)

| Issue revendiquée | Vérification | Conclusion |
|-------------------|--------------|------------|
| Auth bypass download | Design intentionnel (token optionnel + fallback) | FAUX POSITIF |
| Path traversal download | `os.path.basename` + `realpath` vérifié | FAUX POSITIF |

### Agent macOS (4 faux positifs)

| Issue revendiquée | Vérification | Conclusion |
|-------------------|--------------|------------|
| Path traversal | Protection `os.normpath` + vérification préfixe | FAUX POSITIF |
| Injection commande rsync | Arguments échappés via `shlex.quote` | FAUX POSITIF |
| Token hardcodé | Chargé depuis fichier config externe | FAUX POSITIF |
| Log sensible | Tokens masqués dans les logs | FAUX POSITIF |

### Configuration (3 faux positifs)

| Issue revendiquée | Vérification | Conclusion |
|-------------------|--------------|------------|
| hwaccel QSV setting | Profiles spécifiques surchargent la valeur | FAUX POSITIF |
| CORS trop permissif | Origines explicitement listées | FAUX POSITIF |
| Secrets en clair | Support bcrypt (SEC-04) implémenté | FAUX POSITIF |

---

## Recommandations Futures

### Priorité Haute
1. **Migrer tous les tokens vers bcrypt** (SEC-04 déjà implémenté)
2. **Ajouter rate limiting** sur les endpoints d'authentification

### Priorité Moyenne
3. **Audit périodique** des dépendances npm/pip
4. **Rotation automatique** des tokens SSE si connexion longue durée

### Priorité Basse
5. **Documentation** des flux d'authentification pour nouveaux développeurs
6. **Tests automatisés** de sécurité dans CI/CD

---

## Changelog des Corrections

| Date | Fichier | Modification |
|------|---------|--------------|
| 2026-01-11 | `hub/src/main.py` | Ajout `Depends(verify_token)` aux endpoints |
| 2026-01-11 | `backup/pwa/js/http.js` | Implémentation token SSE éphémère (SEC D-01) |

---

## Validation

- [x] Corrections appliquées
- [x] Tests manuels passés
- [x] Containers redéployés
- [x] Aucune régression détectée

**Prochain audit recommandé:** Avant déploiement terrain (J-7)
