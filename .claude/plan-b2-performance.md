# Plan B2 Prep - Investigation Performance Encodage

## Phase EXPLORE - Résultats

### Issue 1: Audio Mapping (-map 0:a? vs -map 0)

**RÉSOLU** - Pas de problème pour Premiere Pro

| Commande | Comportement |
|----------|--------------|
| `-map 0` | TOUS les flux (vidéo + audio + metadata + thumbnails) |
| `-map 0:a` | TOUS les flux audio |
| `-map 0:a?` | TOUS les flux audio, optionnel (pas d'erreur si aucun) |
| `-map 0:a:0` | Premier flux audio UNIQUEMENT |

**Conclusion**: `-map 0:a?` préserve TOUS les canaux audio comme `-map 0:a`.
Le `?` signifie juste "optionnel" (pas d'erreur si pas d'audio).
Premiere Pro pourra relinker correctement.

### Issue 2: Vitesse d'encodage lente (x0.2 au lieu de x0.5-0.9)

**CAUSE IDENTIFIÉE** - `-threads 4` ajouté dans commit 711bffa

| Version | Commande | CPU utilisé |
|---------|----------|-------------|
| Avant 711bffa | Sans `-threads` | 60%+ (auto) |
| Après 711bffa | `-threads 4` | ~30% (limité) |

Le Synology DS1621+ a un AMD Ryzen V1500B (4 cores / 8 threads).
`-threads 4` limite artificiellement l'utilisation CPU.

**Solution**: Supprimer `-threads 4` ou augmenter à `-threads 0` (auto)

### Issue 3: Parallélisation non active

**CONFIGURATION ACTUELLE** (docker-compose.yml ligne 286):
```yaml
prep-worker-proxy:
  environment:
    - MAX_CONCURRENT=1  # Un seul fichier à la fois
```

Le code supporte déjà `MAX_CONCURRENT` (worker.py ligne 272):
```python
MAX_CONCURRENT = int(os.environ.get("MAX_CONCURRENT", "1"))
```

**Solution**: Changer `MAX_CONCURRENT=1` → `MAX_CONCURRENT=3`

---

## Phase PLAN - Modifications à faire

### Modification 1: Supprimer la limitation de threads FFmpeg
**Fichier**: `/Volumes/O-GMIT_Server/prep/worker/src/worker.py`
**Ligne**: 663
**Action**: Supprimer `-threads 4` (laisser FFmpeg auto-détecter)

```python
# AVANT
"-threads", "4",           # Limite threads (réduit charge CPU)

# APRÈS
# (ligne supprimée - FFmpeg utilise tous les threads disponibles)
```

### Modification 2: Activer la parallélisation (3 fichiers)
**Fichier**: `/Volumes/O-GMIT_Server/docker-compose.yml`
**Ligne**: 286
**Action**: Changer MAX_CONCURRENT de 1 à 3

```yaml
# AVANT
- MAX_CONCURRENT=1

# APRÈS
- MAX_CONCURRENT=3
```

### Modification 3: Ajouter un commentaire explicatif pour le mapping audio
**Fichier**: `/Volumes/O-GMIT_Server/prep/worker/src/worker.py`
**Ligne**: 683
**Action**: Clarifier que `-map 0:a?` = TOUS les flux audio

```python
# AVANT
"-map", "0:a?",            # Flux audio si présent (? = optionnel)

# APRÈS
"-map", "0:a?",            # TOUS les flux audio (? = optionnel si aucun)
                           # NOTE: -map 0:a? ≠ -map 0:a:0 (premier seulement)
```

---

## Impact attendu

| Métrique | Avant | Après (estimé) |
|----------|-------|----------------|
| CPU utilisé | ~30% | ~60-80% |
| Vitesse encodage | x0.2 | x0.4-0.6 |
| Fichiers parallèles | 1 | 3 |
| Throughput global | x0.2 | x1.2-1.8 (6-9x mieux) |

---

## Redémarrage requis

Après modifications:
```bash
ssh nas-ogmit "cd /volume1/O-GMIT_Server && sudo /usr/local/bin/docker-compose up -d --build prep-worker-proxy"
```
