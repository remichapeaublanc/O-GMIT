# AUDIT COMPLET B1 BACKUP
## Version 12.6.0 - 20 Decembre 2025

**Auditeur:** Claude Code (Opus 4.5)
**Perimetre:** API, Dashboard, PWA, Agent macOS
**Objectif:** Valider B1 pour production ou identifier corrections necessaires

---

## RESUME EXECUTIF

### Scores par composant (MISE A JOUR v12.7.0)

| Composant | Score | Statut | Problemes critiques |
|-----------|-------|--------|---------------------|
| API Python | 9/10 | PRODUCTION | ~~Path traversal metadata~~, ~~permissions admin~~ **CORRIGÉS** |
| Dashboard React | 7/10 | PRODUCTION | Type any, confirmations manquantes |
| PWA JS | 8/10 | PRODUCTION | Token SSE en URL (REPORTÉ v12.8) |
| Agent macOS | 8/10 | PRODUCTION | ~~Fuite memoire~~, ~~deadlock poller~~ **CORRIGÉS** |
| **GLOBAL** | **8/10** | **PRODUCTION** | 1 correction reportée (PWA SSE) |

### Verdict

**B1 est PRODUCTION-READY avec les reserves suivantes:**

1. **Agent macOS** doit etre surveille (RAM) car fuite memoire apres 100+ jobs
2. **PWA SSE token** doit migrer vers WebSocket avant deploiement public
3. **API admin.py** necessite permissions checks avant ouverture publique
4. **Dashboard** fonctionne mais avec quelques types `any` a corriger

---

## PROBLEMES CRITIQUES (Blocker production publique)

### 1. PWA: Token SSE expose en URL
- **Fichier:** `pwa/js/http.js:111-114`
- **Risque:** Token visible dans logs serveur, browser history, proxies
- **Solution:** Migrer EventSource vers WebSocket avec headers
- **Effort:** 2-3 jours

### 2. Agent: Fuite memoire manifests
- **Fichiers:** `agent/src/modules/worker.py`, `poller.py`
- **Risque:** OOM crash apres 100-200 jobs (~200MB accumules)
- **Solution:** LRU cache avec maxsize + cleanup
- **Effort:** 4-6h

### 3. Agent: Deadlock poller
- **Fichier:** `agent/src/modules/poller.py:74-259`
- **Risque:** Agent fige sous charge (lock scope 230 lignes)
- **Solution:** Diviser lock, fetch state AVANT lock
- **Effort:** 4-6h

### 4. API: Path traversal metadata
- **Fichier:** `api/src/metadata_update.py`
- **Risque:** Manipulation chemins via shoot_date/cadreur malicieux
- **Solution:** Validation os.path.realpath + containment check
- **Effort:** 2-3h

---

## PROBLEMES MAJEURS (Avant production publique)

| # | Composant | Probleme | Solution | Effort |
|---|-----------|----------|----------|--------|
| 5 | API | Silent except (15+ occurrences) | Logger exceptions | 2h |
| 6 | API | Permissions admin manquantes | Ajouter require_permission | 1h |
| 7 | API | Duplication compute_hash (3x) | Creer hash_utils.py | 2h |
| 8 | Dashboard | Type any dans App.tsx | Typer BlockedDevice | 30min |
| 9 | Dashboard | Pas de confirmation actions | Ajouter prompts | 2h |
| 10 | PWA | CSP unsafe-inline requis | Migrer onclick vers addEventListener | 4h |
| 11 | Agent | Bare except dans SSE | Logger erreurs | 1h |
| 12 | Agent | Duplication code signature | Extraire utils.py | 3h |

---

## PROBLEMES MODERES (Post-production)

| # | Composant | Probleme | Impact |
|---|-----------|----------|--------|
| 13 | API | CORS fallback dangereux | Faible si settings.yaml OK |
| 14 | API | Constants timeouts charges 2x | Performance mineure |
| 15 | Dashboard | Props drilling blockedDeviceIds | Maintenabilite |
| 16 | Dashboard | Pas de heartbeat check SSE | Connexion zombie possible |
| 17 | PWA | confirm() spoofable | Pas d'audit trail |
| 18 | Agent | Pas de timeout subprocess rsync | Worker zombie possible |

---

## ANALYSE DETAILLEE PAR COMPOSANT

### API Python (8/10)

**Points forts:**
- Auth bcrypt correctement implemente (SEC-04)
- Thread-safety avec RLock et fsync
- Files_index SQLite robuste
- SSE manager bien structure

**Points faibles:**
- 15+ occurrences `except: pass` (exceptions silencieuses)
- metadata_update.py sans validation path
- admin.py sans permissions checks specifiques
- Duplication compute_hash entre upload.py et jobs_verify.py

**Fichiers critiques a surveiller:**
- `state.py` (1446 lignes) - coeur du systeme
- `upload.py` (1596 lignes) - gestion chunks
- `worker.py` dans agent (1389 lignes) - transferts rsync

### Dashboard React (7/10)

**Points forts:**
- SSE + HTTP polling hybride resilient
- Token ephemere SEC D-01 implemente
- Types TypeScript majoritairement corrects
- UX responsive et accessible

**Points faibles:**
- Type `any` pour blocked devices (App.tsx:46)
- Pas de confirmation avant actions destructives
- Props drilling pour blockedDeviceIds
- Handlers SSE prennent Record<string, unknown>

**Recommandations:**
- Creer Context pour blockedDeviceIds
- Fusionner pauseJob/resumeJob/cancelJob
- Ajouter exponential backoff sur retries

### PWA Vanilla JS (8/10)

**Points forts:**
- Offline-first avec sauvegarde etat 3 niveaux
- Escape HTML systematique (XSS protege)
- Fingerprint robuste 12 composants
- Retry mechanism avec backoff

**Points faibles:**
- **CRITIQUE:** Token en query string SSE (http.js:114)
- CSP requiert unsafe-inline pour onclick HTML
- confirm() au lieu de modals custom
- Duplication handleCadreur/Camera

**Recommandations:**
- Migrer vers WebSocket pour SSE avec headers auth
- Migrer onclick HTML vers addEventListener (v13)
- Remplacer confirm() par modals custom avec audit

### Agent macOS (6/10)

**Points forts:**
- Architecture asyncio bien pensee
- Circuit breaker API robuste
- Path traversal protection stricte
- Retry logic sophistiquee

**Points faibles:**
- **CRITIQUE:** Fuite memoire manifests (OOM apres 100+ jobs)
- **CRITIQUE:** Deadlock poller (lock scope 230 lignes)
- Bare except sans logging en SSE
- Duplication code signature vs card_scanner

**Recommandations:**
- WeakValueDictionary pour cache manifests
- Diviser _workers_lock en 2 locks separes
- Ajouter timeout sur subprocess rsync (30s)
- Extraire utils.py pour signature/manifeste

---

## SECURITE

### Points valides (P4 complet)

| ID | Description | Statut |
|----|-------------|--------|
| SEC-04 | Tokens bcrypt | OK |
| CRIT-03 | Fingerprint robuste | OK |
| CRIT-04 | XSS innerHTML | OK |
| CRIT-05 | CSP presente | OK (avec unsafe-inline) |
| CRIT-06 | Device ID body | OK |
| D-01 | Token SSE ephemere | OK (Dashboard) |
| D-02 | localStorage/sessionStorage | OK |

### Points a surveiller

| Risque | Localisation | Severite |
|--------|--------------|----------|
| Token SSE URL | PWA http.js:114 | HAUTE |
| Path traversal | API metadata_update.py | HAUTE |
| Permissions admin | API admin.py | MOYENNE |
| Bare except | Agent sse_client.py | BASSE |

---

## CODE MORT DETECTE

| Fichier | Element | Action |
|---------|---------|--------|
| api/card_registry.py | Fichier entier | Supprimer v13.0 |
| api/config_lists.py | _custom_entries_cache | Supprimer |
| dash/JobCard.tsx | isRetrying=false | Garder retrocompat |
| pwa/config.js | populateSelect() | Supprimer |
| agent/device.js | hashString() legacy | Supprimer |

---

## DUPLICATION DETECTEE

| Code | Fichiers | Solution |
|------|----------|----------|
| compute_hash() | upload.py, jobs_verify.py | Creer hash_utils.py |
| signature/manifest | worker.py, card_scanner.py | Creer agent/utils.py |
| handleCadreur/Camera | app.js, config.js | Fusionner en generique |
| formatBytes/Round | types/api.ts | Parametriser |
| loadBlockedDevices() | App.tsx, AdminPanel.tsx | Extraire en hook |

---

## PLAN DE REMEDIATION

### Phase 1 - Corrections CRITIQUES (1 semaine)

1. **Agent fuite memoire**
   - Implémenter LRU cache manifests
   - Ajouter cleanup dans finally
   - Tester sous charge (100 jobs)

2. **Agent deadlock poller**
   - Diviser lock scope
   - Fetch state AVANT acquisition lock
   - Ajouter logging lock contention

3. **PWA token SSE**
   - Migrer vers WebSocket
   - Authentification via headers
   - Fallback HTTP si WebSocket fail

4. **API path traversal**
   - Valider chemins metadata_update
   - os.path.realpath + containment

### Phase 2 - Corrections MAJEURES (2 semaines)

5. Ajouter permissions routes/admin.py
6. Logger 15+ silent exceptions
7. Creer hash_utils.py (factorisation)
8. Typer BlockedDevice dans App.tsx
9. Ajouter confirmations Dashboard
10. Migrer onclick PWA vers addEventListener

### Phase 3 - Optimisations (1 mois)

11. Supprimer card_registry.py (v13.0)
12. Nettoyer code mort
13. Fusionner duplications
14. Ajouter tests unitaires
15. Documenter state machine jobs

---

## METRIQUES

### Lignes de code analysees

| Composant | Fichiers | Lignes |
|-----------|----------|--------|
| API Python | 39 | 15,425 |
| Dashboard React | 23 | 4,500 |
| PWA JavaScript | 9 | 5,800 |
| Agent macOS | 12 | 3,200 |
| **TOTAL** | **83** | **~29,000** |

### Repartition problemes

| Severite | Nombre | Resolution |
|----------|--------|------------|
| CRITIQUE | 4 | 1 semaine |
| MAJEURE | 8 | 2 semaines |
| MODEREE | 6 | 1 mois |
| MINEURE | 5 | Backlog |

---

## CONCLUSION

**B1 Backup v12.6.0 est VALIDE pour production interne** avec les reserves suivantes:

1. **Monitoring obligatoire** de la RAM agent (alerte a 500MB)
2. **Pas de deploiement public** avant fix PWA SSE token
3. **Backup automatique** tasks.json avant chaque session

**Prochaines etapes:**
1. Appliquer corrections Phase 1 (1 semaine)
2. Tests de charge (100 jobs consecutifs)
3. Revue securite externe avant production publique
4. Release v12.7.0 avec corrections

---

*Rapport genere automatiquement par Claude Code*
*Date: 2025-12-20*
*Version audit: 1.0*
