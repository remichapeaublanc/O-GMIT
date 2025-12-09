# Demande de Recherche - Validation Architecture Système de Backup Média

**Date** : 6 décembre 2025
**Type** : Audit et validation externe
**Pièce jointe** : `AUDIT_TECHNIQUE_BRIQUE_1_v11.5.md` (à fournir avec cette demande)

---

## Objectif de la Recherche Approfondie

**Titre** : Validation Architecture et Bonnes Pratiques d'un Système Distribué de Sauvegarde de Fichiers Médias avec Vérification d'Intégrité

**Cible** : Analyser l'architecture et le code d'un système de sauvegarde de rushes vidéo pour identifier les faiblesses potentielles, valider les choix techniques, et proposer des améliorations basées sur les bonnes pratiques de l'industrie.

**Contexte d'utilisation** : Système de sauvegarde automatisé pour productions vidéo professionnelles. Le système transfère des fichiers volumineux (1 Go à 50 Go) depuis des cartes mémoire de caméras (Sony, DJI, GoPro, Canon) vers un NAS central via réseau local. La fiabilité absolue est critique car les rushes sont irremplaçables. Le système est utilisé sur le terrain avec des conditions réseau variables.

---

## Architecture du Système Audité

### Composants

| Composant | Technologie | Rôle |
|-----------|-------------|------|
| **API Server** | Python FastAPI | Cerveau central, orchestration |
| **Dashboard** | React TypeScript | Interface utilisateur web |
| **PWA Agent** | JavaScript vanilla | Transfert depuis navigateur (mobile) |
| **Agent Desktop** | Python + rsync | Transfert depuis poste macOS |
| **Stockage** | NAS Synology | Destination des sauvegardes |
| **Base doublons** | SQLite | Index des fichiers déjà transférés |
| **État système** | JSON file | Persistence des jobs et états |

### Flux de Données

1. Détection carte mémoire (agent desktop) ou sélection manuelle (PWA)
2. Calcul d'une signature de carte (taille totale + hash premier fichier)
3. Génération d'un manifest (hash rapide de chaque fichier)
4. Identification via API : nouvelle carte, doublon, ou reprise possible
5. Création d'un job avec métadonnées (cadreur, caméra, date)
6. Transfert (rsync pour desktop, upload chunké pour PWA)
7. Vérification d'intégrité (comparaison hash source vs destination)
8. Indexation des fichiers pour détection doublons futurs

### Volumes de Données

- **Fichiers typiques** : 1 Go à 50 Go par fichier
- **Cartes typiques** : 50 à 500 fichiers, 50 Go à 500 Go total
- **Débit réseau** : 100-300 Mo/s sur réseau local gigabit
- **Volume quotidien** : 200 Go à 2 To en production intensive

---

## Questions Techniques à Analyser

### Section 1 : Fiabilité du Stockage d'État

| Question | Contexte |
|----------|----------|
| L'utilisation d'un fichier JSON unique pour stocker l'état du système (jobs, agents, cartes) est-elle une bonne pratique pour un système critique ? | Actuellement, `tasks.json` est la seule source de vérité. Sauvegarde atomique via rename, mais pas de WAL ni de backup automatique. |
| Quelles sont les alternatives recommandées pour la persistence d'état dans un système distribué léger sans base de données lourde ? | Contrainte : système offline, pas de cloud, doit rester simple. Options envisagées : SQLite, LMDB, fichiers avec WAL maison. |
| Comment implémenter un mécanisme de recovery robuste en cas de corruption du fichier d'état ? | Actuellement, si `tasks.json` est corrompu, l'état est perdu. Pas de snapshot ni de journal. |

### Section 2 : Algorithme de Hash et Détection de Doublons

| Question | Contexte |
|----------|----------|
| L'utilisation de xxHash64 (hash non cryptographique) pour la vérification d'intégrité des fichiers est-elle suffisante ? | xxHash64 choisi pour sa vitesse (~10 Go/s). Risque de collision théorique faible mais non nul. Alternative : xxHash128, Blake3. |
| La méthode du "quick hash" (hash du premier Mo + dernier Mo) pour les gros fichiers est-elle fiable pour détecter les corruptions ? | Optimisation pour éviter de hasher 50+ Go. Risque : corruption au milieu du fichier non détectée. |
| Comment les systèmes professionnels de backup média (Silverstack, Hedge, Pomfort) gèrent-ils la détection de doublons ? | Notre approche : signature carte + index fichiers par hash. Est-ce conforme aux standards de l'industrie ? |

### Section 3 : Robustesse des Transferts

| Question | Contexte |
|----------|----------|
| Les options rsync utilisées (`--partial --inplace` pour reprise, `--info=progress2` pour progression) sont-elles optimales pour des fichiers volumineux sur NAS ? | Commande actuelle : `rsync -av --info=progress2 --outbuf=L --no-inc-recursive --partial --inplace` |
| La stratégie de retry (3 tentatives, backoff exponentiel) est-elle appropriée pour gérer les instabilités réseau ? | Délai : 5s, 10s, 20s. Classification erreurs : fatales (carte éjectée) vs récupérables (timeout réseau). |
| Comment gérer le cas où un fichier est modifié sur la source pendant le transfert (ex: caméra qui écrit encore) ? | Actuellement : hash mismatch → job marqué CORRUPTED. Pas de détection proactive. |

### Section 4 : Upload Chunké (PWA)

| Question | Contexte |
|----------|----------|
| La taille de chunk de 4 Mo est-elle appropriée pour des uploads sur réseau local ? | Choix empirique. Trade-off : overhead HTTP vs granularité de reprise. |
| La vérification hash par chunk côté serveur avant écriture est-elle nécessaire, ou une vérification globale suffit-elle ? | Actuellement : hash envoyé avec chaque chunk, vérifié avant assemblage. Overhead CPU non négligeable. |
| Comment les systèmes professionnels de transfert de médias (Frame.io, Aspera) gèrent-ils l'upload de gros fichiers ? | Références : protocoles UDP accélérés (FASP), chunking intelligent, reprise automatique. |

### Section 5 : Concurrence et Race Conditions

| Question | Contexte |
|----------|----------|
| Comment éviter qu'un même job soit traité simultanément par deux workers/agents différents ? | Mécanisme actuel : claim via API + vérification `job_id in active_workers` côté agent. |
| Comment gérer le cas où deux agents détectent la même carte insérée (ex: carte sur hub USB partagé) ? | Actuellement : premier arrivé premier servi via API. Risque de scan/transfert dupliqué. |
| Le polling toutes les 2 secondes par tous les agents est-il scalable avec 10+ agents simultanés ? | Actuellement 2-3 agents max. Scaling prévu : 10-20 agents sur un NAS unique. |

### Section 6 : Sécurité

| Question | Contexte |
|----------|----------|
| L'authentification par token statique (header X-API-Token) est-elle suffisante pour un réseau local isolé ? | Tokens stockés en clair dans `tokens.yaml`. Pas de chiffrement, pas d'expiration. |
| La protection contre le path traversal dans le code de gestion des chemins est-elle complète ? | Implémentation : `os.path.normpath()` + vérification `startswith(base_path)`. |
| Quelles sont les bonnes pratiques pour sécuriser un système de backup sur réseau local sans accès internet ? | Contrainte : système 100% offline, pas de PKI externe possible. |

### Section 7 : Performance et Scalabilité

| Question | Contexte |
|----------|----------|
| L'index SQLite des fichiers (détection doublons) va-t-il supporter 1 million de fichiers avec des performances acceptables ? | Actuellement ~10000 fichiers. Projection : 1M+ fichiers sur plusieurs mois de production. |
| Le chargement complet de l'état en mémoire (all jobs, all agents) à chaque requête `/api/state` est-il viable à grande échelle ? | Actuellement : JSON complet renvoyé, parsé côté client toutes les 2s. |
| Quelles optimisations seraient nécessaires pour supporter 100+ jobs simultanés ? | Actuellement testé avec 5-10 jobs max en parallèle. |

### Section 8 : Comparaison avec Standards de l'Industrie

| Question | Contexte |
|----------|----------|
| Comment notre architecture se compare-t-elle aux solutions professionnelles de backup média (Silverstack, Hedge, Shotput Pro, Pomfort) ? | Points de comparaison : vérification intégrité, gestion doublons, rapports MHL, reprise sur erreur. |
| Le format de manifest utilisé (JSON avec hash xxHash64) est-il compatible ou convertible vers les standards (MHL, ASC-MHL) ? | Actuellement format propriétaire. Standard ASC-MHL utilise xxHash128 et XML structuré. |
| Quelles certifications ou validations existent pour les systèmes de backup média en production professionnelle ? | Ex: certifications Netflix, standards DCI, workflow AMPAS. |

---

## Exemples de Code à Analyser

### Sauvegarde Atomique (state.py)

```python
def save_state(state: dict, state_file: str):
    """Sauvegarde atomique via rename."""
    temp_path = f"{state_file}.tmp"
    with open(temp_path, 'w') as f:
        json.dump(state, f, indent=2)
    os.rename(temp_path, state_file)
```

**Question** : Cette approche est-elle suffisamment robuste pour un système critique ?

### Quick Hash (hash.js / worker.py)

```python
# Fichiers > 50 Mo : hash premier Mo + dernier Mo
if file_size > 50_000_000:
    hasher = xxhash.xxh64()
    with open(file_path, 'rb') as f:
        hasher.update(f.read(1_000_000))  # Premier Mo
        f.seek(-1_000_000, 2)
        hasher.update(f.read(1_000_000))  # Dernier Mo
    return hasher.hexdigest()

# Fichiers < 50 Mo : signature virtuelle
else:
    hasher = xxhash.xxh64()
    hasher.update(f"{file_size}_{relative_path}".encode())
    return f"small_{hasher.hexdigest()}"
```

**Question** : Cette méthode offre-t-elle un bon compromis vitesse/fiabilité ?

### Retry rsync (worker.py)

```python
MAX_RETRIES = 3
RETRY_DELAY_BASE = 5  # secondes
RETRY_BACKOFF = 2     # multiplicateur

while retry_count <= MAX_RETRIES:
    return_code, stderr = await execute_rsync(cmd)

    if return_code in [0, 24]:
        break  # Succès

    error = classify_rsync_error(return_code, stderr)

    if isinstance(error, RsyncFatalError):
        return "FAILED", str(error)

    retry_count += 1
    delay = RETRY_DELAY_BASE * (RETRY_BACKOFF ** (retry_count - 1))
    await asyncio.sleep(delay)

    cmd = build_rsync_command("RESUME")  # Reprendre avec --partial
```

**Question** : Cette logique de retry est-elle conforme aux bonnes pratiques ?

---

## Format de Réponse Souhaité

### Structure

1. **Validation** : Pour chaque point, indiquer si l'approche actuelle est conforme aux bonnes pratiques
2. **Risques** : Identifier les faiblesses potentielles avec leur niveau de criticité (critique, important, mineur)
3. **Recommandations** : Proposer des améliorations concrètes et réalistes
4. **Références** : Citer les standards, normes ou pratiques de l'industrie pertinentes

### Tone

- Technique et factuel
- Orienté production (pas de sur-ingénierie théorique)
- Pragmatique (solutions réalistes pour un projet open-source)

### Tableaux Récapitulatifs Souhaités

1. **Matrice des risques** : Probabilité × Impact pour chaque faiblesse identifiée
2. **Comparatif solutions** : Approche actuelle vs alternatives recommandées
3. **Priorités d'action** : Quick wins vs améliorations long terme

---

## Contraintes du Système

À prendre en compte dans l'analyse :

| Contrainte | Impact |
|------------|--------|
| **100% offline** | Pas de cloud, pas de services externes |
| **Ressources limitées** | NAS Synology avec 8-16 Go RAM, Intel Celeron |
| **Multi-plateforme** | macOS (agent desktop), Any browser (PWA) |
| **Fichiers volumineux** | 1-50 Go par fichier, pas de streaming |
| **Budget limité** | Open source, pas de licences logicielles |
| **Équipe réduite** | 1-2 développeurs, maintenance minimaliste |

---

## Pièce Jointe

Le document `AUDIT_TECHNIQUE_BRIQUE_1_v11.5.md` (fourni séparément) contient :
- Architecture détaillée avec diagrammes
- Structure complète des données (modèles, schémas)
- Liste exhaustive des endpoints API
- Code source des algorithmes critiques
- Métriques et statistiques du code
- Patterns et anti-patterns identifiés
- Configuration et déploiement

**Longueur** : ~800 lignes de documentation technique

---

*Demande de recherche générée le 6 décembre 2025*
