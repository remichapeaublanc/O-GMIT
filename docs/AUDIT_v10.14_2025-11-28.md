# 🔍 RAPPORT D'AUDIT COMPLET - O-GMIT v10.14
**Date**: 28 novembre 2025
**Auditeur**: Claude Code (Opus 4.5)
**Version auditée**: O-GMIT v10.14.1

---

## 📋 TABLE DES MATIÈRES

1. [Résumé Exécutif](#résumé-exécutif)
2. [Fichiers Audités](#fichiers-audités)
3. [Problèmes Critiques](#🔴-problèmes-critiques)
4. [Problèmes Importants](#🟠-problèmes-importants)
5. [Problèmes Mineurs](#🟡-problèmes-mineurs)
6. [Améliorations Suggérées](#🔵-améliorations-suggérées)
7. [Points Positifs](#✅-points-positifs)
8. [Recommandations](#recommandations)

---

## Résumé Exécutif

L'audit complet du système O-GMIT v10.14 révèle une architecture **globalement solide** avec plusieurs bonnes pratiques de sécurité et de gestion d'état. Cependant, quelques problèmes ont été identifiés, classés par criticité.

| Criticité | Nombre | Impact |
|-----------|--------|--------|
| 🔴 Critique | 3 | Perte de données / Sécurité |
| 🟠 Important | 5 | Dysfonctionnement / UX |
| 🟡 Mineur | 7 | Cosmétique / Optimisation |
| 🔵 Suggestion | 4 | Amélioration future |

---

## Fichiers Audités

### API Server (FastAPI)
- `/Volumes/O-GMIT_Server/api/src/main.py` (~1200 lignes)
- `/Volumes/O-GMIT_Server/api/src/state.py` (~500 lignes)
- `/Volumes/O-GMIT_Server/api/src/upload.py` (~1300 lignes)
- `/Volumes/O-GMIT_Server/api/src/auth.py` (~280 lignes)
- `/Volumes/O-GMIT_Server/api/src/blocked_devices.py` (~240 lignes)
- `/Volumes/O-GMIT_Server/api/src/progress_cache.py` (~410 lignes)

### Dashboard (Streamlit)
- `/Volumes/O-GMIT_Server/ui/src/main.py` (~1550 lignes)

### PWA (Agent Web)
- `/Volumes/O-GMIT_Server/ui/pwa/index.html` (~3310 lignes)

### Agent macOS
- `/Users/.../O-GMIT_Master/agent/src/main.py` (~95 lignes)
- `/Users/.../O-GMIT_Master/agent/src/api_client.py` (~118 lignes)
- `/Users/.../O-GMIT_Master/agent/src/modules/poller.py` (~93 lignes)
- `/Users/.../O-GMIT_Master/agent/src/modules/worker.py` (~558 lignes)
- `/Users/.../O-GMIT_Master/agent/src/modules/scanner.py` (~48 lignes)

### Configuration
- `/Volumes/O-GMIT_Server/docker-compose.yml`
- `/Volumes/O-GMIT_Server/api/tokens.yaml`
- `/Volumes/O-GMIT_Server/config/settings.yaml`
- `/Volumes/O-GMIT_Server/data/tasks.json`

---

## 🔴 PROBLÈMES CRITIQUES

### 1. Progress dépassant 100% dans tasks.json
**Fichier**: `tasks.json` / `upload.py`
**Ligne**: Data observée - job avec `"progress": 107`

**Description**:
Un job enregistré montre une progression de 107%, ce qui est impossible et indique un bug de calcul.

```json
{
    "id": "job_1764294822_27184e67",
    "status": "TRANSFER_ERROR",
    "progress": 107,  // ❌ Impossible - devrait être plafonné à 100
    ...
}
```

**Cause probable**: Dans `upload.py:_update_job_progress()`, le calcul peut dépasser 100% si les bytes des chunks en cours sont surestimés.

**Impact**:
- Affichage incorrect dans le dashboard
- Confusion utilisateur
- Potentiellement indicateur d'un problème de comptage de bytes plus grave

**Correction suggérée**:
```python
# upload.py ligne ~174
progress = min(progress, 100)  # Plafonner TOUJOURS à 100
```

---

### 2. Completed_files incohérent avec total_files
**Fichier**: `tasks.json`
**Observation**: Plusieurs jobs montrent `completed_files` > `total_files`

```json
{
    "total_files": 4,
    "completed_files": 3,  // OK pour ce job
    ...
}
// Mais ailleurs:
{
    "total_files": 14,
    "completed_files": 13,
    "status": "VERIFIED_OK"  // ✅ terminé mais manque 1 fichier?
}
```

**Impact**:
- Le statut VERIFIED_OK est attribué même si tous les fichiers ne sont pas complétés
- Risque de perte de données silencieuse

**Recommandation**: Vérifier la logique de `complete_upload()` dans `upload.py` ligne 676+

---

### 3. IP Docker bridge au lieu de vraie IP client
**Fichier**: `tasks.json` / `main.py`
**Observation**: `"local_ip": "192.168.160.1"` (IP Docker bridge)

**Description**:
Le système récupère l'IP de la passerelle Docker au lieu de l'IP réelle du client. Cette IP (192.168.160.1) est l'interface Docker bridge, pas l'IP du réseau local de l'utilisateur.

**Impact**:
- Le blocage par IP serait inefficace (bloquerait potentiellement tous les clients Docker)
- Traçabilité des utilisateurs compromise

**Statut**: Problème connu, IP abandonnée dans l'affichage (v10.14.1)

---

## 🟠 PROBLÈMES IMPORTANTS

### 4. Race condition potentielle dans poll_server
**Fichier**: `agent/src/modules/poller.py` ligne 21-74

**Description**:
Le lock `_workers_lock` protège les accès aux `active_workers` et `active_tasks`, mais la lecture de l'état serveur (`get_state_from_api()`) se fait en dehors du lock. Si le serveur répond avec un état modifié pendant le traitement, des incohérences peuvent survenir.

```python
async def poll_server(agent_id: str, available_drives: list):
    loop = asyncio.get_running_loop()
    state = await loop.run_in_executor(None, get_state_from_api)  # ❌ Hors du lock

    if not state: return

    async with _workers_lock:  # Lock acquis après fetch
        for job in state.get("jobs", []):
            # Traitement...
```

**Impact**: Risque de traitement du même job deux fois si deux polls s'exécutent rapidement.

**Correction suggérée**: Acquérir le lock plus tôt ou utiliser un mécanisme de deduplication.

---

### 5. Token API visible en clair dans tokens.yaml
**Fichier**: `/Volumes/O-GMIT_Server/api/tokens.yaml`

**Description**:
Les tokens sont stockés en clair dans le fichier YAML. Bien que le fichier soit monté en `:ro` dans Docker, il reste lisible sur le système hôte.

```yaml
tokens:
  - token: "demo_admin_xxxxxxxxxxxxxxxx"  # ❌ En clair
    name: "admin Remi"
    role: "admin"
```

**Recommandation**:
- Hacher les tokens avec bcrypt/argon2
- Ou utiliser des variables d'environnement pour les tokens sensibles

---

### 6. Exception silencieuse dans fetch_config_lists
**Fichier**: `ui/src/main.py` lignes 47-55

```python
try:
    resp = requests.get(CONFIG_LISTS_ENDPOINT, headers=get_auth_headers(), timeout=2)
    if resp.status_code == 200:
        # ...
except:  # ❌ Except nu - avale toutes les erreurs
    pass
```

**Impact**: Les erreurs réseau/API sont silencieusement ignorées, rendant le debug difficile.

**Correction**: Logger l'exception avec `logging.debug()` ou `logging.warning()`

---

### 7. Boucle infinie potentielle dans complete_upload
**Fichier**: `upload.py` lignes 725-733

```python
while True:
    folder_name = self.folder_template.format(idx=idx)
    full_path = os.path.join(self.dest_root_local, folder_name)
    if not os.path.exists(full_path):
        break
    idx += 1
    if index > 999:  # ❌ Variable "index" au lieu de "idx"
        raise ValueError(f"Trop de dossiers existants pour {clean_source_name}")
```

**Bug**: La variable `index` n'existe pas, c'est `idx` qui devrait être utilisée. Cette sécurité anti-boucle infinie ne fonctionnera jamais.

**Correction**:
```python
if idx > 999:  # ✅ Bonne variable
```

---

### 8. localStorage utilisé pour le token (XSS vulnérable)
**Fichier**: `ui/pwa/index.html`

**Description**:
Le token API est stocké dans `localStorage`, ce qui le rend vulnérable aux attaques XSS.

```javascript
localStorage.setItem('ogmit_api_token', token);
```

**Recommandation**: Utiliser `sessionStorage` (déjà fait pour certaines données) ou des cookies HttpOnly.

---

## 🟡 PROBLÈMES MINEURS

### 9. Version console obsolète
**Fichier**: `ui/pwa/index.html` ligne 3308

```javascript
console.log('O-GMIT PWA Uploader v10.9 initialized...');  // ❌ Version obsolète
```

La version affichée en console est v10.9 alors que le système est en v10.14.

---

### 10. Commentaire obsolète dans docker-compose.yml
**Fichier**: `docker-compose.yml` ligne 20-21

```yaml
# --- MODIFICATION V7.0 (PHASE A1) ---
```

Commentaire référençant une ancienne version, source de confusion.

---

### 11. Fallback hardcodé dans fetch_config_lists
**Fichier**: `ui/src/main.py` lignes 61-67

```python
return {
    "operators": ["REMI", "SANDRO", "JAVIER"],  # Hardcodé
    "cameras": ["FX3", "FX6", "Ronin4D"],
    ...
}
```

Ces valeurs devraient être dans un fichier de config, pas dans le code.

---

### 12. Double définition de ERROR_STATUSES
**Fichier**: `ui/src/main.py` lignes 672-674 et ailleurs

Le set `ERROR_STATUSES` est défini à plusieurs endroits dans le code. Une seule définition centralisée serait préférable.

---

### 13. Manque de validation sur shoot_date
**Fichier**: `upload.py` / `main.py`

La date de tournage n'est pas validée côté serveur (format, plage acceptable). Seule la PWA/dashboard valide.

---

### 14. Log de debug avec f-string coûteux
**Fichier**: `agent/src/modules/scanner.py` ligne 47

```python
logger.debug(f"Disques détectés : {drives}")  # ❌ f-string évaluée même si DEBUG désactivé
```

**Recommandation**: Utiliser `logger.debug("Disques détectés : %s", drives)`

---

### 15. CSS inline dans showBlockedUI
**Fichier**: `ui/pwa/index.html` lignes 2940-2952

Le style CSS est défini inline dans JavaScript au lieu d'utiliser une classe CSS.

---

## 🔵 AMÉLIORATIONS SUGGÉRÉES

### 16. Ajouter rate limiting sur /api/uploads/chunk
L'endpoint de réception des chunks n'a pas de rate limiting explicite, ce qui pourrait permettre un DoS.

### 17. Implémenter un healthcheck Docker
Le docker-compose.yml ne définit pas de healthcheck, rendant difficile la détection de services non-fonctionnels.

### 18. Ajouter des tests unitaires
Aucun fichier de test n'a été trouvé dans le projet. Les fonctions critiques (hash, vérification, state) devraient être testées.

### 19. Centraliser les constantes de configuration
Les constantes sont dispersées dans plusieurs fichiers (`CHUNK_SIZE_DEFAULT`, `QUICK_HASH_THRESHOLD`, etc.). Un fichier `constants.py` centralisé serait bénéfique.

---

## ✅ POINTS POSITIFS

1. **Sécurité SEC-01**: Protection path traversal bien implémentée dans `upload.py` et `worker.py`

2. **Gestion d'état robuste**: Le système de state avec lock et backup automatique dans `state.py` est bien conçu

3. **Quick Hash intelligent**: L'optimisation quick_hash (premier + dernier Mo) est un excellent compromis performance/sécurité

4. **Système de permissions granulaire**: La structure roles/permissions dans `tokens.yaml` est bien pensée

5. **Gestion des erreurs améliorée**: Les messages d'erreur sont clairs et orientés utilisateur (v10.14.1)

6. **Write-Ahead Log (WAL)**: Le cache de progression avec WAL dans `progress_cache.py` assure la durabilité

7. **Documentation inline**: Les commentaires avec numéros de version (v10.14, etc.) facilitent le suivi des changements

8. **Gestion de la reprise d'upload**: Le système de reprise avec `completedFiles` et `currentFileIndex` est robuste

---

## RECOMMANDATIONS

### Court terme (à corriger rapidement)
1. ✅ Corriger le bug `index` → `idx` dans `upload.py` (critique)
2. ✅ Plafonner `progress` à 100 dans tous les calculs
3. ✅ Mettre à jour la version dans le log console de la PWA

### Moyen terme
1. Logger les exceptions au lieu de `except: pass`
2. Hasher les tokens dans `tokens.yaml`
3. Ajouter des tests unitaires pour les fonctions critiques

### Long terme
1. Migrer le stockage de token vers sessionStorage/HttpOnly cookies
2. Implémenter un système de monitoring (healthcheck, métriques)
3. Documenter l'architecture avec des diagrammes

---

## CONCLUSION

Le système O-GMIT v10.14 est **fonctionnel et raisonnablement sécurisé** pour un usage en environnement contrôlé (réseau local, utilisateurs de confiance). Les problèmes critiques identifiés sont principalement des bugs de calcul qui n'affectent pas la sécurité mais peuvent impacter l'expérience utilisateur.

La priorité devrait être donnée à:
1. La correction du bug `index`/`idx` (potentielle boucle infinie)
2. La normalisation des valeurs de progression
3. L'amélioration de la gestion des erreurs silencieuses

---

*Rapport généré le 28/11/2025 par Claude Code*
*🤖 Generated with [Claude Code](https://claude.com/claude-code)*
