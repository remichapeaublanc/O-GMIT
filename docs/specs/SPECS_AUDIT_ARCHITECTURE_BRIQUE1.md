# Spécifications : Audit Architecture Brique 1 - Analyse Critique

**Version** : 1.0
**Date** : 2025-12-06
**Source** : Rapport de recherche "Audit Système Sauvegarde Médias Critiques"
**Brique concernée** : Brique 1 (Rushes Backup)

---

## 1. Contexte de l'Audit

Ce document analyse les recommandations du rapport d'audit externe et les confronte aux **contraintes et choix assumés** du projet O-GMIT.

### 1.1 Contraintes spécifiques O-GMIT

| Contrainte | Impact sur les choix |
|------------|---------------------|
| **Projet personnel/petit budget** | Pas de ressources pour infrastructure complexe |
| **Utilisateur unique principal** | Concurrence limitée (pas de multi-utilisateurs simultanés) |
| **Volume modeste** | ~10-50 cartes/mois, pas millions de fichiers |
| **NAS Synology existant** | Architecture fixée, pas de ZFS |
| **Simplicité de maintenance** | Préférer solutions lisibles et debuggables |
| **Beta testeurs non-techniques** | Interface simple, pas de configuration complexe |

---

## 2. Recommandations et Analyse Critique

### 2.1 JSON vs SQLite pour la persistance

#### Recommandation audit
> "Abandonner JSON pour SQLite en mode WAL. C'est la seule garantie contre la corruption."

#### Notre analyse

| Aspect | JSON (actuel) | SQLite | Verdict O-GMIT |
|--------|---------------|--------|----------------|
| **Risque corruption** | Réel si crash pendant écriture | Négligeable (WAL) | ⚠️ Point valide |
| **Lisibilité debug** | Excellent (cat, jq) | Nécessite outils | ✅ Avantage JSON |
| **Concurrence** | Problématique | Excellente | ➖ Non pertinent (1 agent) |
| **Performance millions fichiers** | Catastrophique | Excellente | ➖ Non pertinent (~1000 fichiers/carte) |
| **Complexité code** | Simple | Plus complexe | ✅ Avantage JSON |

#### Décision O-GMIT

**CHOIX ASSUMÉ : Conserver JSON avec mitigations**

Justification :
1. **Volume réel** : Nos transferts concernent ~100-1000 fichiers/carte, pas des millions
2. **Concurrence limitée** : Un seul agent actif à la fois par design
3. **Debuggabilité** : Pouvoir faire `cat tasks.json | jq` est crucial pour le support
4. **Risque mesuré** : La corruption JSON = perte de l'état des jobs en cours, pas des fichiers eux-mêmes

**Mitigations implémentées** :
```python
# Pattern "Write-to-Temp-and-Rename" déjà utilisé
def save_state(data, filepath):
    temp_path = filepath + ".tmp"
    with open(temp_path, 'w') as f:
        json.dump(data, f, indent=2)
        f.flush()
        os.fsync(f.fileno())  # Force écriture disque
    os.rename(temp_path, filepath)  # Atomique sur même FS
```

**Mitigations à ajouter** :
- [ ] Backup automatique de tasks.json avant chaque modification majeure
- [ ] Validation JSON au chargement avec fallback sur backup

#### Quand migrer vers SQLite ?

Considérer SQLite si :
- Multi-agents simultanés sur même NAS
- Volume > 10 000 fichiers/jour
- Besoin de requêtes complexes (recherche, agrégation)

---

### 2.2 Algorithme de hachage : xxHash vs MD5

#### Recommandation audit
> "Standardiser sur xxHash64 (ou XXH128). Le gain de performance rend la double vérification viable."

#### Notre analyse

| Aspect | MD5 (pas utilisé) | xxHash64 (actuel) | Verdict |
|--------|-------------------|-------------------|---------|
| **Performance** | ~500 Mo/s | ~10 Go/s | ✅ xxHash |
| **Risque collision** | Négligeable | Négligeable (4 milliards fichiers) | = Équivalent |
| **Compatibilité ASC-MHL** | Oui | Oui | = Équivalent |
| **Implémentation** | Stdlib Python | Lib externe (xxhash) | ➖ Léger avantage MD5 |

#### Décision O-GMIT

**DÉJÀ CONFORME** : O-GMIT utilise xxHash64

```python
# Implémentation actuelle
import xxhash
def compute_hash(filepath):
    hasher = xxhash.xxh64()
    with open(filepath, 'rb') as f:
        for chunk in iter(lambda: f.read(65536), b''):
            hasher.update(chunk)
    return hasher.hexdigest()
```

**Point à vérifier** : Confirmer que la vérification est bien Source & Destination (pas Source Only).

---

### 2.3 Vérification Source & Destination vs Source Only

#### Recommandation audit
> "Vérification Source & Destination obligatoire. Source Only est dangereuse pour le Master Backup."

#### Notre analyse

| Mode | Sécurité | Performance | Cas d'usage |
|------|----------|-------------|-------------|
| **Source Only** | ⚠️ Ne détecte pas corruption écriture | 1x lecture | Copies de travail rapides |
| **Source & Destination** | ✅ Détecte toute corruption | 2x lecture | Master Backup |

#### Décision O-GMIT

**À VÉRIFIER** : Le code actuel fait-il bien la double vérification ?

```python
# Pattern attendu (à confirmer dans le code)
def transfer_and_verify(source, dest):
    # 1. Hash source pendant lecture
    source_hash = compute_hash_during_copy(source, dest)

    # 2. Hash destination APRÈS écriture (relecture complète)
    dest_hash = compute_hash(dest)

    # 3. Comparaison
    return source_hash == dest_hash
```

**Action** : Auditer `worker.py` pour confirmer cette logique.

---

### 2.4 ASC-MHL (Media Hash List)

#### Recommandation audit
> "Adopter le standard ASC-MHL pour générer des preuves d'intégrité auditables et pérennes."

#### Notre analyse

| Aspect | Impact | Priorité O-GMIT |
|--------|--------|-----------------|
| **Interopérabilité** | Standard industrie (Silverstack, Hedge) | Moyenne |
| **Traçabilité** | Historique des copies (générations) | Utile |
| **Complexité** | Format XML riche, lib Python disponible | Modérée |
| **Utilisateurs cibles** | Pros qui connaissent MHL | Minorité |

#### Décision O-GMIT

**REPORT À BRIQUE 2** : Pas prioritaire pour Brique 1

Justification :
1. Nos utilisateurs (freelances, petites prods) n'utilisent pas MHL
2. Notre propre système de vérification (hash en BDD) suffit pour l'usage interne
3. L'export MHL peut être ajouté plus tard comme fonctionnalité optionnelle

**Roadmap** :
- Brique 1 : Pas de MHL (vérification interne)
- Brique 2 : Considérer génération MHL optionnelle à l'export

---

### 2.5 Fichiers en croissance ("Growing Files")

#### Recommandation audit
> "Implémenter un Watcher qui surveille la stabilité des fichiers avant transfert."

#### Notre analyse

**Contexte O-GMIT** : Nous copions des cartes mémoire APRÈS tournage, pas pendant. Les fichiers sont stables.

| Scénario | Pertinent pour O-GMIT ? |
|----------|------------------------|
| Caméra écrit en live | ❌ Non (on copie après éjection) |
| Fichier modifié pendant scan | ⚠️ Possible mais rare |
| Transcodage en cours | ❌ Non (pas notre workflow) |

#### Décision O-GMIT

**MITIGATION LÉGÈRE** : Vérifier stabilité mtime avant transfert

```python
def is_file_stable(filepath, delay=5):
    """Vérifie que le fichier n'a pas été modifié depuis X secondes."""
    mtime1 = os.path.getmtime(filepath)
    time.sleep(delay)
    mtime2 = os.path.getmtime(filepath)
    return mtime1 == mtime2
```

**Implémentation** : Optionnel, à activer uniquement si problèmes reportés.

---

### 2.6 Sécurité API : HMAC vs Token simple

#### Recommandation audit
> "Utiliser signature HMAC pour authentifier les commandes sans envoyer de mots de passe en clair."

#### Notre analyse

| Aspect | Token simple (actuel) | HMAC | Verdict |
|--------|----------------------|------|---------|
| **Sécurité** | Token fixe en header | Signature par requête | HMAC plus sécurisé |
| **Replay attack** | Possible | Protégé (nonce+timestamp) | HMAC plus sécurisé |
| **Complexité** | Triviale | Modérée | Token plus simple |
| **Réseau local isolé** | Suffisant | Overkill | Token acceptable |

#### Décision O-GMIT

**CHOIX ASSUMÉ : Conserver token simple**

Justification :
1. **Réseau isolé** : O-GMIT fonctionne sur réseau local de production, pas exposé à Internet
2. **Vecteur d'attaque limité** : Un attaquant sur ce réseau a déjà accès physique
3. **Complexité vs gain** : HMAC ajouterait de la complexité pour un gain marginal

**Mitigation actuelle** :
- Token différent par rôle (admin vs agent)
- API écoute uniquement sur IP locale du NAS

**Évolution future si besoin** :
- Migration vers JWT si multi-sites
- HTTPS si exposition Internet (jamais prévu)

---

### 2.7 Path Traversal

#### Recommandation audit
> "Validation stricte des chemins avec racine de confiance."

#### Notre analyse

**POINT CRITIQUE** : Cette recommandation est valide et importante.

#### Décision O-GMIT

**À IMPLÉMENTER** : Validation des chemins côté API

```python
# Pattern à implémenter
ALLOWED_ROOTS = [
    "/volume1/O-GMIT_Data",
    "/volume1/O-GMIT_Proxies"
]

def validate_path(user_path: str) -> str:
    """Valide et normalise un chemin utilisateur."""
    abs_path = os.path.abspath(user_path)

    # Vérifier que le chemin est sous une racine autorisée
    for root in ALLOWED_ROOTS:
        if abs_path.startswith(root + os.sep):
            return abs_path

    raise ValueError(f"Path not allowed: {user_path}")
```

**Action** : Auditer les endpoints API qui acceptent des chemins.

---

### 2.8 Verrouillage distribué (fichiers .lock)

#### Recommandation audit
> "Utiliser fichiers de verrou avec O_CREAT | O_EXCL pour mutex atomique."

#### Notre analyse

| Aspect | Pertinent O-GMIT ? |
|--------|-------------------|
| **Multi-agents simultanés** | ❌ Non (1 agent par carte) |
| **Même fichier traité 2x** | Protégé par BDD (job unique) |
| **Concurrence Dashboard** | Possible (2 users) |

#### Décision O-GMIT

**IMPLÉMENTÉ PARTIELLEMENT** : Protection via état des jobs

Notre architecture évite le problème :
1. Un job est créé avec un ID unique
2. L'agent claim le job (status = RUNNING)
3. Aucun autre agent ne peut claim un job RUNNING

**Amélioration possible** : Ajouter `.lock` sur le dossier destination pendant transfert.

---

## 3. Tableau Récapitulatif des Décisions

| Recommandation | Décision O-GMIT | Justification |
|----------------|-----------------|---------------|
| JSON → SQLite | ❌ Conservé avec mitigations | Volume limité, debuggabilité |
| xxHash64 | ✅ Déjà conforme | - |
| Vérification S&D | ⚠️ À vérifier | Critique si non implémenté |
| ASC-MHL | ⏸️ Reporté Brique 2 | Pas prioritaire pour nos users |
| Growing Files | ➖ Mitigation légère | Cartes copiées après tournage |
| HMAC auth | ❌ Token conservé | Réseau local isolé |
| Path Traversal | ✅ À implémenter | Sécurité critique |
| Fichiers .lock | ➖ Optionnel | Architecture évite le problème |

---

## 4. Actions à Entreprendre

### Priorité Haute (Sécurité)
- [ ] **PATH-001** : Implémenter validation des chemins dans l'API
- [ ] **VERIFY-001** : Auditer que la vérification est bien Source & Destination

### Priorité Moyenne (Robustesse)
- [ ] **JSON-001** : Ajouter backup automatique de tasks.json
- [ ] **JSON-002** : Validation JSON au chargement avec fallback

### Priorité Basse (Améliorations)
- [ ] **MHL-001** : Étudier export ASC-MHL optionnel pour Brique 2
- [ ] **LOCK-001** : Considérer fichiers .lock si multi-agents

---

## 5. Points Forts Validés par l'Audit

L'audit confirme que certains choix O-GMIT sont conformes aux bonnes pratiques :

| Aspect | Statut O-GMIT |
|--------|--------------|
| xxHash64 pour le hashing | ✅ Conforme |
| Pattern Write-to-Temp-and-Rename | ✅ Implémenté |
| rsync avec --partial-dir | ✅ Recommandé (voir SPECS_RSYNC) |
| Vérification d'intégrité post-transfert | ✅ Implémenté |
| Chunking PWA avec hash par chunk | ✅ Implémenté |

---

## 6. Conclusion

Le rapport d'audit apporte des recommandations valides pour un système critique à grande échelle. Cependant, **O-GMIT a des contraintes différentes** :

- **Échelle modeste** : Pas de millions de fichiers
- **Utilisateur unique** : Pas de concurrence massive
- **Budget limité** : Simplicité > exhaustivité
- **Maintenance solo** : Debuggabilité critique

Les recommandations sont donc **adoptées sélectivement** :
- ✅ Sécurité (Path Traversal) : Implémentation obligatoire
- ⚠️ Robustesse (JSON backup) : Amélioration planifiée
- ❌ Complexité (SQLite, HMAC, ASC-MHL) : Report ou rejet justifié

Cette approche pragmatique permet de **bénéficier de l'expertise** du rapport tout en **restant adapté** à notre contexte réel.
