# Plan de correction - Progression multi-fichiers en parallèle

## Problème identifié

### Architecture actuelle (mono-thread)
```
Worker                          API                         Dashboard
   |                             |                              |
   | _current_progress (1 seul)  | _encoding_progress (1 seul) |
   | ─────────────────────────>  | ───────────────────────────> |
   |      heartbeat avec         |    worker/status retourne   |
   |      1 fichier              |    1 progression            |
```

### Problème en mode parallèle (3 threads)
```
Thread 1 ─┐
Thread 2 ─┼─> _current_progress ─> API ─> Dashboard
Thread 3 ─┘   (ÉCRASEMENT!)         (1 seul affiché)
```

Les 3 threads écrivent tous dans la même variable `_current_progress`, causant :
1. **Race conditions** : la progression saute d'un fichier à l'autre
2. **Perte de données** : seul le dernier thread à écrire est visible
3. **ETA incorrect** : calculé sur 1 fichier au lieu de 3

## Variables globales à modifier

### Worker (`worker.py`)
```python
# ACTUEL (ligne 132)
_current_progress: Optional[FFmpegProgress] = None
_progress_lock = threading.Lock()

# PROPOSÉ
_progresses: Dict[str, FFmpegProgress] = {}  # Keyed by rush_id
_progresses_lock = threading.Lock()
```

### API (`main.py`)
```python
# ACTUEL (ligne 552)
_encoding_progress: Optional[Dict[str, Any]] = None

# PROPOSÉ
_encoding_progresses: Dict[str, Dict[str, Any]] = {}  # Keyed by rush_id
```

---

## Plan de correction

### Étape 1 : Worker - Tracking multi-fichiers

**Fichier**: `/Volumes/O-GMIT_Server/prep/worker/src/worker.py`

1. Remplacer `_current_progress` par `_progresses: Dict[str, FFmpegProgress]`
2. Dans `generate_proxy()`, stocker la progression avec `rush_id` comme clé
3. Nettoyer l'entrée quand le fichier est terminé
4. Modifier le heartbeat pour envoyer TOUTES les progressions actives

### Étape 2 : API - Stocker multi-progressions

**Fichier**: `/Volumes/O-GMIT_Server/prep/api/src/main.py`

1. Remplacer `_encoding_progress` par `_encoding_progresses: Dict`
2. Modifier `/api/v2/worker/heartbeat` pour accepter une liste de progressions
3. Modifier `/api/v2/worker/status` pour retourner toutes les progressions actives
4. Ajouter une agrégation (vitesse moyenne, ETA global)

### Étape 3 : Dashboard - Affichage multi-progressions

**Fichier**: `/Volumes/O-GMIT_Server/prep/dash/src/components/EncodingProgress.tsx`

1. Modifier `GlobalProgress` pour gérer N progressions parallèles
2. Afficher "3 fichiers en cours" avec vitesse agrégée
3. Calculer ETA global basé sur tous les fichiers actifs

---

## Option simplifiée (correction rapide)

Si la correction complète est trop complexe, une solution intermédiaire :

1. **Worker** : Agréger les progressions avant envoi
   - Calculer % moyen des fichiers en cours
   - Calculer vitesse moyenne
   - Envoyer comme une seule progression "agrégée"

2. **Dashboard** : Afficher la progression agrégée
   - "3 fichiers en cours - x0.45 avg"
   - Barre de progression globale basée sur fichiers terminés

---

## Estimation de complexité

| Approche | Fichiers à modifier | Complexité |
|----------|---------------------|------------|
| Correction complète | worker.py, main.py, EncodingProgress.tsx, types/api.ts | Haute |
| Version simplifiée | worker.py uniquement | Moyenne |
| Désactiver progression parallèle | worker.py | Basse |

---

## Recommandation

Je recommande la **version simplifiée** comme première étape :
1. Le worker agrège les progressions des threads parallèles
2. Une seule "progression moyenne" est envoyée à l'API
3. Le dashboard fonctionne sans modification
4. L'ETA global sera plus précis car basé sur la vitesse moyenne

Cela nécessite de modifier uniquement `worker.py` (environ 30 lignes).

---

## IMPLÉMENTÉ - Version simplifiée (v0.6.0)

### Changements effectués dans worker.py

1. **Nouveau dictionnaire global** (lignes 165-167):
```python
_progresses: Dict[str, FFmpegProgress] = {}  # Keyed by rush_id
_progress_lock = threading.Lock()
```

2. **Fonctions helper** (lignes 170-222):
```python
def get_aggregated_progress() -> Optional[Dict[str, Any]]:
    """Agrège toutes les progressions actives."""
    # speed: SOMME (throughput cumulatif)
    # percent: MOYENNE (indicateur du batch)
    # eta_seconds: MAX (temps jusqu'au plus lent)
    # active_files: COUNT

def register_progress(rush_id: str) -> FFmpegProgress:
    """Crée et enregistre une progression pour un rush."""

def unregister_progress(rush_id: str) -> None:
    """Supprime la progression d'un rush terminé."""
```

3. **Modification de generate_proxy()**:
   - Utilise `register_progress(rush_id)` au lieu de `_current_progress`
   - Envoie des données agrégées dans le heartbeat via `get_aggregated_progress()`
   - Utilise `unregister_progress(rush_id)` pour le cleanup

4. **Modification de ffmpeg_stderr_reader()**:
   - Suppression de la mise à jour globale `_current_progress = progress`
   - L'objet progress est déjà référencé dans le dictionnaire

### Logique d'agrégation

| Métrique | Logique | Justification |
|----------|---------|---------------|
| **Speed** | SOMME | Throughput cumulatif des encodages parallèles (x0.2 + x0.3 = x0.5) |
| **Percent** | MOYENNE | Indication de l'avancement du batch en cours |
| **ETA** | MAX | Le fichier le plus lent détermine la fin du batch |
| **active_files** | COUNT | Nombre de fichiers en cours de traitement |

### Tests à effectuer

```bash
# Rebuild le worker
ssh nas-ogmit "cd /volume1/O-GMIT_Server && sudo /usr/local/bin/docker-compose up -d --build prep-worker-proxy"

# Observer les logs
ssh nas-ogmit "sudo /usr/local/bin/docker logs -f ogmit-prep-worker-proxy"

# Vérifier la progression sur le dashboard
# - La vitesse devrait être la somme des vitesses individuelles
# - L'ETA devrait correspondre au fichier le plus lent
# - "active_files" devrait indiquer le nombre de fichiers en cours
```
