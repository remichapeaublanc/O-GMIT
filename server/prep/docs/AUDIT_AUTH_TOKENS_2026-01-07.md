# Audit Authentification Tokens O-GMIT

**Date:** 2026-01-07
**Version:** v13.0.0
**Statut:** ECHEC - NECESSITE NOUVELLE APPROCHE

---

## Historique des tentatives (3h de travail)

### Tentative 1 : Ajout cookie `ogmit_role`
- Ajout du cookie role dans B0, B1, B2, B3, B4
- Revalidation automatique si cookies manquants
- **Résultat** : Partiellement fonctionnel

### Tentative 2 : Rebuild Docker
- Build local npm + rebuild Docker --no-cache
- Vérification du code dans les containers
- **Résultat** : Code à jour mais problèmes backend

---

## État actuel (21h30)

| Interface | Résultat | Attendu |
|-----------|----------|---------|
| `https://hub.example.com/` | Remi | Remi (admin) |
| `http://192.168.0.1:8090/` | Utilisateur | Remi (admin) |
| `https://backup.example.com/` | Remi | Remi (admin) |
| `http://192.168.0.1:8501/` | **Remi (admin)** | Remi (admin) |
| `https://prep.example.com/` | Remi | Remi (admin) |
| `http://192.168.0.1:8502/` | **ERREUR tokens.yaml manquant** | Remi (admin) |
| `https://notes.example.com/` | Remi | Remi (admin) |
| `http://192.168.0.1:8503/` | **ERREUR Token invalide** | Remi (admin) |
| `https://edit.example.com/` | Remi | Remi (admin) |
| `http://192.168.0.1:8504/` | **ERREUR Service non configuré** | Remi (admin) |

### Problèmes identifiés

1. **B1 seul fonctionne sur IP** - Les autres briques ont des erreurs backend
2. **Aucune brique n'affiche le rôle via URL** - Cookie role pas partagé correctement
3. **B0 Hub ne revalide pas correctement** - Affiche "Utilisateur" sur IP

---

## Diagnostic des erreurs backend

| Brique | Port API | Erreur sur IP | Cause probable |
|--------|----------|---------------|----------------|
| B2 Prep | 9002 | tokens.yaml manquant | Volume non monté |
| B3 Notes | 9003 | Token invalide | API rejette le token |
| B4 Edit | 9004 | Service non configuré | Volume non monté |

**Pourquoi les URLs marchent ?**
→ Traefik (reverse proxy) route différemment, peut-être vers d'autres containers ou avec des headers différents.

---

## Plan d'action proposé (Claude)

### Phase 1 : Diagnostic backend (priorité)

```bash
# 1. Vérifier health de chaque API via IP
curl -s http://192.168.0.1:9001/health
curl -s http://192.168.0.1:9002/health
curl -s http://192.168.0.1:9003/health
curl -s http://192.168.0.1:9004/health

# 2. Vérifier tokens.yaml dans chaque container
docker exec ogmit-backup-api ls -la /app/tokens.yaml
docker exec ogmit-prep-api ls -la /app/tokens.yaml
docker exec ogmit-notes-api ls -la /app/tokens.yaml
docker exec ogmit-edit-api ls -la /app/tokens.yaml

# 3. Comparer les compose.yaml de chaque stack
```

### Phase 2 : Aligner les configs Docker

Copier exactement la config tokens.yaml de B1 vers B2, B3, B4.

### Phase 3 : Simplifier le frontend

Utiliser B1 comme template et copier son code auth identique vers les autres.

---

## Proposition alternative (utilisateur)

*À compléter après discussion*

---

## Fichiers modifiés lors des tentatives

### B2 Prep
- `prep/dash/src/services/api.ts` - Ajout COOKIE_ROLE_KEY
- `prep/dash/src/App.tsx` - Revalidation + userRole state
- `prep/dash/src/components/Header.tsx` - Affichage userRole
- `prep/dash/src/components/LoginForm.tsx` - Passage du rôle

### B3 Notes
- `notes/dash/src/services/api.ts` - Ajout COOKIE_ROLE_KEY
- `notes/dash/src/App.tsx` - Revalidation + userRole state
- `notes/dash/src/components/LoginForm.tsx` - Passage du rôle

### B4 Edit
- `edit/dash/src/services/api.ts` - Ajout COOKIE_ROLE_KEY
- `edit/dash/src/App.tsx` - Revalidation + userRole state
- `edit/dash/src/components/Header.tsx` - Affichage userRole
- `edit/dash/src/components/LoginForm.tsx` - Passage du rôle

### B0 Hub
- `hub/src/main.py` - JavaScript inline modifié pour role

---

## Leçons apprises

1. **Toujours diagnostiquer le backend avant le frontend**
2. **Docker build --no-cache obligatoire** pour les dashboards React
3. **Les erreurs "tokens.yaml manquant" indiquent un problème Docker, pas frontend**
4. **Le reverse proxy (Traefik) peut masquer des problèmes** en routant différemment

---

## Question clé à résoudre

**Pourquoi B1 fonctionne sur IP mais pas B2/B3/B4 ?**

La réponse à cette question débloquera probablement tout le reste.
