# AUDIT DEPENDANCES ET AUTONOMIE - BRIQUES 1 & 2 O-GMIT

**Date:** 2025-12-08
**Version auditee:** v12.0.0
**Scope:** Communications et dependances entre Brique 1 (Backup) et Brique 2 (Prep)

---

## RESUME EXECUTIF

| Aspect | Brique 1 (Backup) | Brique 2 (Prep) |
|--------|-------------------|-----------------|
| **Autonomie** | TOTALE | PARTIELLE |
| **Dependance externe** | Aucune | Brique 1 pour source des taches |
| **Mode manuel** | OUI | OUI (avec limitations) |
| **Impact crash autre brique** | AUCUN | Pas de nouvelles taches auto |

**Conclusion:** Brique 1 est totalement autonome. Brique 2 peut fonctionner sans Brique 1 mais necessite creation manuelle des taches.

---

## 1. ARCHITECTURE DES COMMUNICATIONS

### 1.1 Flux de donnees

```
┌─────────────────────────────────────────────────────────────────┐
│                    FLUX NORMAL DE DONNEES                        │
└─────────────────────────────────────────────────────────────────┘

BRIQUE 1 (BACKUP)                     BRIQUE 2 (PREP)
┌─────────────────┐                   ┌─────────────────┐
│                 │                   │                 │
│  Job VERIFIED_OK│ ───Webhook───────►│  Tache PENDING  │
│                 │    (optionnel)    │                 │
│  tasks.json     │                   │  prep_index.db  │
│                 │                   │                 │
│  /nas/RUSHES/   │ ◄──Lecture───────│  Pipeline       │
│  (fichiers)     │    fichiers       │  Worker         │
│                 │                   │                 │
└─────────────────┘                   └─────────────────┘
        │                                     │
        │                                     │
        ▼                                     ▼
   Port 9001                            Port 9002
   (API Backup)                         (API Prep)
```

### 1.2 Points de communication identifies

| ID | Source | Destination | Type | Fichier | Critique |
|----|--------|-------------|------|---------|----------|
| COM-01 | B1 API | B2 API | Webhook HTTP POST | prep_webhook.py | NON |
| COM-02 | B2 API | B1 API | HTTP GET (sync) | brique1_sync.py | NON |
| COM-03 | B2 Worker | NAS | Lecture fichiers | pipeline.py | OUI |
| COM-04 | B2 Worker | NAS | Ecriture proxies | proxy_generator.py | OUI |

---

## 2. ANALYSE BRIQUE 1 (BACKUP)

### 2.1 Dependances externes

| Composant | Dependance | Type | Impact si indisponible |
|-----------|------------|------|------------------------|
| API | NAS (shared/data/) | Stockage | BLOQUANT - API crash |
| API | NAS (RUSHES/) | Stockage | BLOQUANT - Pas d'upload |
| Dashboard | API Backup | HTTP | BLOQUANT - Pas d'interface |
| PWA | API Backup | HTTP | BLOQUANT - Pas d'upload |
| Agent | API Backup | HTTP | BLOQUANT - Pas de sync |

### 2.2 Dependance vers Brique 2

**AUCUNE DEPENDANCE IDENTIFIEE**

Le code de Brique 1 ne fait aucune reference a Brique 2. Le webhook vers Prep est optionnel:

```python
# backup/api/src/prep_webhook.py - Ligne 45-60
async def notify_prep_service(job: dict):
    """Notification optionnelle vers Brique 2"""
    try:
        async with httpx.AsyncClient(timeout=5) as client:
            await client.post(PREP_WEBHOOK_URL, json=job)
    except Exception as e:
        # IMPORTANT: Erreur ignoree - n'impacte pas Brique 1
        logger.warning(f"Prep webhook failed: {e}")
```

**Comportement si Brique 2 indisponible:**
- Le webhook echoue silencieusement (warning log)
- Brique 1 continue de fonctionner normalement
- Les jobs passent quand meme a VERIFIED_OK
- Aucune fonctionnalite Brique 1 n'est impactee

### 2.3 Score d'autonomie: 100%

---

## 3. ANALYSE BRIQUE 2 (PREP)

### 3.1 Dependances externes

| Composant | Dependance | Type | Impact si indisponible |
|-----------|------------|------|------------------------|
| API | NAS (prep/) | Stockage | BLOQUANT - DB inaccessible |
| API | Brique 1 API | HTTP (sync) | NON BLOQUANT - Mode manuel |
| Worker | NAS (RUSHES/) | Lecture | BLOQUANT - Pas de fichiers |
| Worker | NAS (PROXIES/) | Ecriture | BLOQUANT - Pas de sortie |
| Worker | FFmpeg | Binaire | BLOQUANT - Pas de conversion |
| Dashboard | API Prep | HTTP | BLOQUANT - Pas d'interface |

### 3.2 Dependance vers Brique 1

**DEPENDANCE CONDITIONNELLE**

```python
# prep/api/src/brique1_sync.py - Ligne 29-78
async def fetch_verified_jobs() -> List[Dict[str, Any]]:
    """Recupere les jobs VERIFIED_OK depuis Brique 1"""
    url = f"{BACKUP_API_URL}/api/state"

    try:
        async with httpx.AsyncClient(timeout=SYNC_TIMEOUT) as client:
            response = await client.get(url, headers=headers)
            # ... traitement

    except httpx.ConnectError:
        # Brique 1 indisponible - retourne liste vide
        logger.warning(f"Impossible de se connecter a Brique 1: {BACKUP_API_URL}")
        return []  # Mode degrade - pas de sync auto

    except Exception as e:
        logger.error(f"Erreur sync Brique 1: {e}")
        return []  # Mode degrade - pas de sync auto
```

**Comportement si Brique 1 indisponible:**
- La synchronisation automatique echoue (warning log)
- Aucune nouvelle tache n'est creee automatiquement
- Les taches existantes continuent leur traitement
- Le mode manuel reste disponible

### 3.3 Mode manuel disponible

```python
# prep/api/src/brique1_sync.py - Ligne 198-230
def create_manual_task(
    source_path: str,
    operator_name: Optional[str] = None,
    camera_name: Optional[str] = None,
    shoot_date: Optional[str] = None,
    priority: int = 1,
) -> str:
    """Cree une tache manuelle (mode sans Brique 1)"""
    task_id = db.create_task(
        source_path=source_path,
        job_id=None,  # Pas de lien avec Brique 1
        # ...
    )
    return task_id
```

### 3.4 Score d'autonomie: 75%

| Fonctionnalite | Sans Brique 1 | Commentaire |
|----------------|---------------|-------------|
| Sync automatique | NON | Necessite API Brique 1 |
| Creation manuelle taches | OUI | Via `create_manual_task()` |
| Pipeline traitement | OUI | Independant |
| Generation proxies | OUI | Independant |
| Dashboard | OUI | Avec limitations |

---

## 4. SCENARIOS DE CRASH

### 4.1 Scenario: Brique 1 crash, Brique 2 fonctionne

| Aspect | Comportement |
|--------|--------------|
| **Impact immediat** | Warning dans logs Brique 2 |
| **Sync automatique** | Desactivee (retourne liste vide) |
| **Taches existantes** | Continuent normalement |
| **Nouvelles taches** | Mode manuel uniquement |
| **Dashboard Prep** | Fonctionnel |
| **Fichiers source** | Accessibles (sur NAS) |

**Actions requises:**
1. Aucune action urgente pour Brique 2
2. Creer taches manuellement si besoin
3. Attendre redemarrage Brique 1

### 4.2 Scenario: Brique 2 crash, Brique 1 fonctionne

| Aspect | Comportement |
|--------|--------------|
| **Impact immediat** | Webhook echoue silencieusement |
| **Backup en cours** | Non affecte |
| **Nouveaux backups** | Fonctionnent normalement |
| **Jobs VERIFIED_OK** | Crees normalement |
| **Dashboard Backup** | Fonctionnel |

**Actions requises:**
1. Aucune action urgente pour Brique 1
2. Redemarrer Brique 2
3. Lancer sync manuelle pour rattraper les jobs

### 4.3 Scenario: Les deux briques crash

| Aspect | Comportement |
|--------|--------------|
| **Backup agent** | Echec connexion API |
| **PWA upload** | Echec connexion API |
| **Fichiers NAS** | Intacts (persistance) |
| **Donnees** | Intactes (tasks.json, prep_index.db) |

**Actions requises:**
1. Redemarrer Docker Compose complet
2. Verifier integrite des donnees
3. Reprendre operations normales

---

## 5. PROBLEMES IDENTIFIES

### 5.1 Problemes critiques

| ID | Probleme | Impact | Severite |
|----|----------|--------|----------|
| DEP-01 | Pas de health check mutuel | Pas de detection crash | IMPORTANT |
| DEP-02 | Webhook sans retry | Perte de notifications | MINEUR |
| DEP-03 | Pas de queue de messages | Ordre non garanti | MINEUR |
| DEP-04 | Sync unidirectionnelle | B2 ne peut pas notifier B1 | DESIGN |

### 5.2 Problemes de coherence

| ID | Probleme | Fichiers concernes |
|----|----------|-------------------|
| DEP-05 | Mapping champs incomplet | brique1_sync.py:134 |
| DEP-06 | `final_path` vs `destination_path` confusion | brique1_sync.py:134 |
| DEP-07 | Timestamps non alignes | Unix vs ISO string |
| DEP-08 | IDs potentiellement dupliques | Pas de namespace |

### 5.3 Code de synchronisation

```python
# brique1_sync.py:130-144 - Probleme de mapping
source_path = job.get("final_path") or job.get("destination_path") or job.get("dest_path")
# PROBLEME: final_path contient le dossier camera
#           destination_path contient le dossier operateur (parent)
#           Risque de pointer vers mauvais dossier
```

---

## 6. RECOMMANDATIONS

### 6.1 Court terme (Stabilite)

1. **Ajouter health check mutuel**
   ```python
   # Dans chaque brique
   @app.get("/api/health")
   async def health():
       return {"status": "ok", "version": "12.0.0"}
   ```

2. **Implementer retry webhook**
   ```python
   async def notify_with_retry(url, data, max_retries=3):
       for i in range(max_retries):
           try:
               await client.post(url, json=data)
               return True
           except Exception:
               await asyncio.sleep(2 ** i)
       return False
   ```

3. **Clarifier mapping source_path**
   ```python
   # Toujours utiliser final_path (chemin complet avec dossier camera)
   source_path = job.get("final_path")
   if not source_path:
       logger.error(f"Job {job_id} sans final_path")
       return None
   ```

### 6.2 Moyen terme (Robustesse)

1. **Queue de messages Redis/RabbitMQ**
   - Garantit ordre et delivrance
   - Permet replay en cas de crash

2. **Event sourcing**
   - Log d'evenements immutable
   - Reconstruction etat possible

3. **Circuit breaker**
   - Evite cascade d'erreurs
   - Fallback automatique

### 6.3 Long terme (Architecture)

1. **API Gateway centralisee (Hub)**
   - Routage intelligent
   - Health monitoring
   - Load balancing

2. **Service mesh**
   - Communication securisee
   - Tracing distribue
   - Retry automatique

---

## 7. MATRICE DE DEPENDANCE

```
              ┌─────────┬─────────┬─────────┬─────────┬─────────┐
              │ B1 API  │ B1 Dash │ B1 PWA  │ B1 Agent│ B2 API  │
┌─────────────┼─────────┼─────────┼─────────┼─────────┼─────────┤
│ B1 API      │    -    │         │         │         │ Webhook │
│             │         │         │         │         │ (opt)   │
├─────────────┼─────────┼─────────┼─────────┼─────────┼─────────┤
│ B1 Dashboard│ CRITIQUE│    -    │         │         │         │
├─────────────┼─────────┼─────────┼─────────┼─────────┼─────────┤
│ B1 PWA      │ CRITIQUE│         │    -    │         │         │
├─────────────┼─────────┼─────────┼─────────┼─────────┼─────────┤
│ B1 Agent    │ CRITIQUE│         │         │    -    │         │
├─────────────┼─────────┼─────────┼─────────┼─────────┼─────────┤
│ B2 API      │ Sync    │         │         │         │    -    │
│             │ (opt)   │         │         │         │         │
├─────────────┼─────────┼─────────┼─────────┼─────────┼─────────┤
│ B2 Dashboard│         │         │         │         │ CRITIQUE│
├─────────────┼─────────┼─────────┼─────────┼─────────┼─────────┤
│ B2 Worker   │         │         │         │         │ CRITIQUE│
└─────────────┴─────────┴─────────┴─────────┴─────────┴─────────┘

Legende:
- CRITIQUE = Dependance bloquante
- Webhook (opt) = Notification optionnelle
- Sync (opt) = Synchronisation optionnelle
```

---

## 8. CONCLUSION

### Brique 1 (Backup)
- **Autonomie totale** - Aucune dependance vers Brique 2
- **Mode standalone** - Peut fonctionner indefiniment seule
- **Robustesse** - Webhook failures n'impactent pas le fonctionnement

### Brique 2 (Prep)
- **Autonomie partielle** - Dependance optionnelle vers Brique 1
- **Mode manuel disponible** - Peut creer taches sans sync
- **Limitation** - Pas de nouvelles taches auto si B1 down

### Communication
- **Unidirectionnelle** - B1 notifie B2, jamais l'inverse
- **Optionnelle** - Failures ne cassent pas le systeme
- **Sans garantie** - Pas de queue, pas de retry

### Recommandation globale
Le design actuel est acceptable pour un usage normal. Pour une production critique, ajouter:
1. Health checks mutuels
2. Queue de messages pour garantir delivrance
3. Monitoring centralise des deux briques

---

*Rapport genere le 2025-12-08*
