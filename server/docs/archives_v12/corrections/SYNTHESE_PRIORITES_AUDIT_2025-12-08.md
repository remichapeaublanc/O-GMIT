# SYNTHESE GLOBALE DES PRIORITES - AUDITS O-GMIT

**Date:** 2025-12-08
**Version:** v12.0.0
**Rapports sources:**
- AUDIT_BRIQUE1_BACKUP_2025-12-08.md (158 problemes)
- AUDIT_BRIQUE2_PREP_2025-12-08.md (73 problemes)
- AUDIT_DEPENDANCES_BRIQUES_2025-12-08.md (8 problemes)

---

## STATISTIQUES GLOBALES

| Brique | Critiques | Importants | Mineurs | Total |
|--------|-----------|------------|---------|-------|
| B1 Backup | 37 | 58 | 63 | 158 |
| B2 Prep | 32 | 20 | 21 | 73 |
| Dependances | 1 | 3 | 4 | 8 |
| **TOTAL** | **70** | **81** | **88** | **239** |

---

## PRIORITE 0 - BLOQUANT IMMEDIAT

Ces problemes empechent le fonctionnement de base. **A corriger en premier.**

| ID | Brique | Description | Impact |
|----|--------|-------------|--------|
| **P-07** | B2 | `run_pipeline()` async jamais await | Taches PENDING indefiniment |
| **D-01** | B2 | `formatDate()` * 1000 sur ISO string | "Invalid Date" |
| **D-03** | B2 | Champ `cadreur` vs `operator_name` | "Sans nom" |
| **D-02** | B2 | `formatBytes(undefined)` | "undefined o" |
| **P-01** | B2 | Endpoint `/classify` n'existe pas | Bouton inactif |

**Estimation correction:** 1 jour

---

## PRIORITE 1 - SECURITE CRITIQUE

Vulnerabilites pouvant etre exploitees. **A corriger rapidement.**

| ID | Brique | Description | Risque |
|----|--------|-------------|--------|
| **C-01** | B1 | Path Traversal dans uploads.py | Acces fichiers systeme |
| **C-02** | B1 | Injection project_name | Chemins malicieux |
| **C-03** | B1 | Pas de limite taille upload | DoS serveur |
| **P-01** | B1/B2 | Token SSE en query string | Exposition credentials |
| **I-02** | B1 | CORS `allow_origins=["*"]` | CSRF possible |
| **I-04** | B1 | Tokens en clair dans config | Fuite credentials |

**Estimation correction:** 2-3 jours

---

## PRIORITE 2 - FIABILITE CRITIQUE

Problemes causant pertes de donnees ou blocages. **A corriger apres securite.**

| ID | Brique | Description | Impact |
|----|--------|-------------|--------|
| **C-07** | B1 | Race condition JSON writes | Corruption tasks.json |
| **C-08** | B1 | Jobs orphelins non geres | Jobs bloques |
| **C-09** | B1 | Chunks non nettoyes | Fuite espace disque |
| **A-05** | B1 | Boucle rsync sans timeout | Job bloque 3h |
| **A-09** | B1 | Jobs annules repris | Comportement erratique |
| **P-08** | B2 | Race condition pipeline | Double execution |
| **W-03** | B2 | Exception non catchee worker | Crash silencieux |

**Estimation correction:** 3-5 jours

---

## PRIORITE 3 - FONCTIONNALITES MANQUANTES B2

Endpoints et fonctions necessaires pour Dashboard Prep.

| ID | Endpoint/Fonction | Status actuel |
|----|-------------------|---------------|
| P-02 | `POST /api/tasks/{id}/extract` | Non implemente |
| P-03 | `POST /api/tasks/{id}/proxy/start` | Non implemente |
| P-04 | `POST /api/tasks/{id}/pause` | Non implemente |
| P-05 | `POST /api/tasks/{id}/resume` | Non implemente |
| D-11 | Vite proxy config | Mauvaise cible |
| D-15 | SSE temps reel | TODO dans code |

**Estimation correction:** 2-3 jours

---

## PRIORITE 4 - COHERENCE TYPES ET DONNEES

Alignement frontend/backend necessaire.

| Aspect | Frontend | Backend | Solution |
|--------|----------|---------|----------|
| Operateur | `cadreur` | `operator_name` | Renommer frontend |
| Fichiers | `rush_files` | `rush_count` | Renommer frontend |
| Timestamp | `number` | ISO string | Adapter formatDate() |
| Taille | `number` (requis) | `INTEGER NULL` | Guard undefined |
| Stats | `{storage, files}` | `{tasks_count...}` | Aligner structure |

**Estimation correction:** 1-2 jours

---

## PRIORITE 5 - QUALITE DE CODE

Nettoyage et maintenance.

| Categorie | Actions |
|-----------|---------|
| Code mort | Supprimer card_registry.py, statuts legacy |
| Duplication | Centraliser cleanAgentName(), formatBytes() |
| Version | Mettre a jour sidebar "v11.1" → "v12.0.0" |
| Tests | Ajouter tests unitaires critiques |
| Documentation | OpenAPI specs, JSDoc |

**Estimation correction:** 1 semaine

---

## PRIORITE 6 - DEPENDANCES INTER-BRIQUES

Ameliorations optionnelles communication.

| ID | Amelioration | Benefice |
|----|--------------|----------|
| DEP-01 | Health checks mutuels | Detection pannes |
| DEP-02 | Webhook avec retry | Garantie livraison |
| DEP-05 | Clarifier mapping champs | Moins de bugs |

**Estimation correction:** 2-3 jours

---

## PLAN DE CORRECTION RECOMMANDE

### Semaine 1 - Rendre B2 Prep fonctionnel

| Jour | Taches |
|------|--------|
| J1 | Fix formatDate(), formatBytes(), noms champs |
| J2 | Fix pipeline async, implémenter /classify |
| J3 | Autres endpoints manquants |
| J4 | Tests et validation |

### Semaine 2 - Securite B1

| Jour | Taches |
|------|--------|
| J1-J2 | Path traversal, validation inputs |
| J3 | Limite upload, rate limiting |
| J4 | CORS restrictif, tokens hashe |

### Semaine 3 - Fiabilite

| Jour | Taches |
|------|--------|
| J1-J2 | Race conditions JSON |
| J3 | Jobs orphelins, timeouts |
| J4 | Cleanup automatique |

### Semaine 4+ - Qualite

- Suppression code mort
- Tests unitaires
- Documentation

---

## QUICK WINS (< 30 min chacun)

1. `formatBytes()` - ajouter guard `if (!bytes) return '0 o'`
2. `formatDate()` - detecter type avant * 1000
3. Renommer `task.cadreur` → `task.operator_name`
4. Renommer `task.rush_files` → `task.rush_count`
5. Mettre version sidebar a jour
6. Supprimer bouton "Classifier" si endpoint non pret

---

## FICHIERS CLES A MODIFIER

### Brique 2 - Corrections urgentes

| Fichier | Modifications |
|---------|---------------|
| `/prep/dash/src/utils/format.ts` | formatDate(), formatBytes() |
| `/prep/dash/src/components/TaskCard.tsx` | Noms de champs |
| `/prep/api/src/main.py` | Pipeline async fix, endpoints |
| `/prep/dash/vite.config.ts` | Proxy target |

### Brique 1 - Securite

| Fichier | Modifications |
|---------|---------------|
| `/backup/api/src/routes/uploads.py` | Validation path |
| `/backup/api/src/state.py` | Race condition, validation |
| `/backup/api/src/main.py` | CORS, rate limiting |

---

*Synthese generee le 2025-12-08*
