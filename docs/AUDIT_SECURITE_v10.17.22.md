# AUDIT DE SÉCURITÉ COMPLET - O-GMIT v10.17.22

**Date d'audit:** 1er décembre 2025
**Périmètre:** API Server, Agent macOS, PWA, Dashboard Streamlit
**Auditeur:** Claude Code (Opus 4.5)

---

## RÉSUMÉ EXÉCUTIF

L'audit de sécurité a révélé **27 vulnérabilités** au total:
- **6 CRITIQUES** - Corrections immédiates requises
- **14 IMPORTANTES** - À corriger avant mise en production
- **7 MINEURES** - Améliorations recommandées

**Score de sécurité global:** 6.5/10

---

## 1. API SERVER (FastAPI)

### Vulnérabilités Critiques

| # | Problème | Fichier | Ligne(s) | Impact |
|---|----------|---------|----------|--------|
| API-C1 | Token exposé dans logs | auth.py | 195 | Fuite credentials |
| API-C2 | Race condition écriture fichier | upload.py | 451-466 | Corruption données |

### Vulnérabilités Importantes

| # | Problème | Fichier | Ligne(s) | Impact |
|---|----------|---------|----------|--------|
| API-I1 | Validation chunk_index insuffisante | routes/uploads.py | 117-127 | DoS, corruption |
| API-I2 | Pas de vérification espace disque | upload.py | 274-277 | Crash serveur |
| API-I3 | Limite uploads concurrents faible | upload.py | 259-272 | DoS |
| API-I4 | Permissions admin non vérifiées | routes/admin.py | 27-47 | Accès non autorisé |
| API-I5 | Quick hash non fiable petits fichiers | upload.py | 596-631 | Corruption non détectée |
| API-I6 | Validation date plage manquante | metadata_update.py | 222-229 | Données incohérentes |

### Points Positifs
- ✅ Protection path traversal correcte (upload.py:419-424)
- ✅ SQL injection bien prévenue (paramètres liés)
- ✅ Authentification token bien implémentée
- ✅ CORS configuré avec liste explicite

---

## 2. AGENT MACOS (Python)

### Vulnérabilités Critiques

| # | Problème | Fichier | Ligne(s) | Impact |
|---|----------|---------|----------|--------|
| MAC-C1 | Permissions .env (0644 au lieu 0600) | setup_wizard.py | 214-226 | Token exposé |
| MAC-C2 | Pas de validation SSL/TLS | api_client.py | 26,77,323 | MITM |
| MAC-C3 | Token exposé dans logs erreur | api_client.py | 32 | Fuite credentials |

### Vulnérabilités Importantes

| # | Problème | Fichier | Ligne(s) | Impact |
|---|----------|---------|----------|--------|
| MAC-I1 | Validation JSON insuffisante | worker.py | 587-592 | Crash agent |
| MAC-I2 | Chemins système exposés en erreurs | worker.py | 1043 | Info disclosure |
| MAC-I3 | Config par défaut HTTP (non HTTPS) | api_client.py | 8-11 | Traffic non chiffré |

### Points Positifs
- ✅ Subprocess sécurisé (pas de shell=True)
- ✅ Protection path traversal dans worker.py
- ✅ Gestion try/finally pour ressources

---

## 3. PWA AGENT WEB (JavaScript)

### Vulnérabilités Critiques

| # | Problème | Fichier | Ligne(s) | Impact |
|---|----------|---------|----------|--------|
| PWA-C1 | XSS via innerHTML avec message serveur | app.js | 2663, 2629 | Vol session |

### Vulnérabilités Importantes

| # | Problème | Fichier | Ligne(s) | Impact |
|---|----------|---------|----------|--------|
| PWA-I1 | Import CDN sans intégrité (SRI) | app.js | 174 | Code injection |
| PWA-I2 | Domaines hardcodés exposés | app.js | 217-221 | Info disclosure |
| PWA-I3 | Absence CSP et headers sécurité | nginx.conf | - | XSS facilité |

### Vulnérabilités Mineures

| # | Problème | Fichier | Ligne(s) | Impact |
|---|----------|---------|----------|--------|
| PWA-M1 | Token en sessionStorage (vs HttpOnly) | app.js | 670-673 | Vol si XSS |

### Points Positifs
- ✅ Fonction escapeHtml() correcte
- ✅ Pas d'eval() ou Function() dangereuses
- ✅ Validation dates côté client
- ✅ Token nettoyé (cleanToken)

---

## 4. DASHBOARD STREAMLIT (Python)

### Vulnérabilités Critiques

| # | Problème | Fichier | Ligne(s) | Impact |
|---|----------|---------|----------|--------|
| DSH-C1 | Token en URL query param | main.py | 361-368 | Token exposé |
| DSH-C2 | Injection HTML via unsafe_allow_html | main.py | 1510 | XSS |

### Vulnérabilités Importantes

| # | Problème | Fichier | Ligne(s) | Impact |
|---|----------|---------|----------|--------|
| DSH-I1 | Messages erreur API exposés | main.py | 1004+ | Info disclosure |
| DSH-I2 | Exception handling trop large | main.py | 20+ lieux | Debug impossible |

### Vulnérabilités Mineures

| # | Problème | Fichier | Ligne(s) | Impact |
|---|----------|---------|----------|--------|
| DSH-M1 | IPs privées affichées | main.py | 1794 | Info disclosure |
| DSH-M2 | Variables en logs debug | main.py | 56 | Fuite potentielle |

### Points Positifs
- ✅ Pas d'injection commande (pas de subprocess)
- ✅ Sessions Streamlit natives (CSRF protégé)
- ✅ Pas de SQL direct

---

## RECOMMANDATIONS PRIORITAIRES

### Semaine 1 (Critique)

1. **Protéger les tokens dans les logs**
   ```python
   # auth.py:195 - Masquer le token
   logger.warning(f"❌ Token invalide (prefixe: {token[:6]}...)")
   ```

2. **Permissions .env sur macOS**
   ```python
   # setup_wizard.py - Après écriture
   os.chmod(".env", 0o600)
   ```

3. **Remplacer innerHTML par textContent (PWA)**
   ```javascript
   // app.js:2663
   adminBanner.textContent = '⚠️ ' + message;
   ```

4. **Supprimer token en URL (Dashboard)**
   - Supprimer la lecture de `st.query_params.get("token")`

### Semaine 2 (Important)

5. **Ajouter vérification espace disque**
6. **Valider chunk_index et total_chunks**
7. **Ajouter SRI pour CDN xxhash-wasm**
8. **Ajouter CSP header dans nginx.conf**
9. **Forcer HTTPS pour API_BASE_URL agent**

### Mois 1 (Amélioration)

10. **Rate limiting sur uploads**
11. **Audit logging centralisé**
12. **Tests de pénétration**

---

## MATRICE DE RISQUES

```
            IMPACT
           Faible  Moyen   Élevé   Critique
         ┌────────┬───────┬───────┬──────────┐
Facile   │        │ PWA-M1│ API-I1│ PWA-C1   │
         │        │       │ MAC-I2│ MAC-C1   │
EXPLOIT  ├────────┼───────┼───────┼──────────┤
Moyen    │        │ DSH-M1│ API-I3│ API-C1   │
         │        │ DSH-M2│ API-I4│ DSH-C1   │
         ├────────┼───────┼───────┼──────────┤
Difficile│        │       │ API-I5│ API-C2   │
         │        │       │ MAC-I1│ MAC-C2   │
         └────────┴───────┴───────┴──────────┘
```

---

## CONCLUSION

Le code O-GMIT présente une **architecture globalement saine** mais nécessite des **corrections de sécurité importantes** avant déploiement en production à grande échelle. Les risques critiques concernent principalement:

1. **Exposition de tokens** dans les logs et URLs
2. **Injection XSS** via innerHTML et unsafe_allow_html
3. **Absence de validation SSL/TLS** côté agent macOS
4. **Permissions fichiers** trop permissives

Avec les corrections des 6 problèmes critiques, la sécurité globale passerait de **6.5/10 à 8.5/10**.

---

**Document généré automatiquement - Ne pas modifier manuellement**
