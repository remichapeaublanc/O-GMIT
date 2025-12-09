# Spécifications Techniques : Robustesse et Optimisation Rsync

**Version** : 1.0
**Date** : 2025-12-06
**Source** : Rapport de recherche "Robustesse et Optimisation Transferts Rsync"
**Brique concernée** : Brique 1 (Rushes Backup) - Agent macOS

---

## 1. Contexte et Objectifs

### 1.1 Problématique

Les transferts de fichiers vidéo volumineux (rushes 4K/8K, fichiers RAW multi-To) vers un NAS présentent des risques :
- **Interruptions réseau** : Coupures WiFi, déconnexions
- **Corruption silencieuse** : Bit rot, erreurs I/O non détectées
- **Fichiers partiels** : Fichiers incomplets visibles dans le répertoire destination
- **Performance** : Goulots d'étranglement CPU (chiffrement SSH)

### 1.2 Objectifs de robustesse

| Objectif | Description |
|----------|-------------|
| **Atomicité** | Le fichier destination n'est visible que s'il est complet et vérifié |
| **Reprise** | Reprendre un transfert interrompu sans re-télécharger les données déjà acquises |
| **Intégrité** | Vérification cryptographique des données transférées |
| **Performance** | Maximiser le débit sur réseau 10GbE |

---

## 2. Architecture de Transfert Rsync

### 2.1 Algorithme Delta

Rsync utilise un algorithme de transfert delta :
1. Divise les fichiers en blocs de taille fixe
2. Calcule deux checksums par bloc : faible (rolling) + fort (xxHash/MD5)
3. Compare les signatures source/destination
4. Ne transfère que les blocs différents

**Point critique pour la vidéo** : Sur des fichiers volumineux (>100 Go), le calcul des checksums peut être plus coûteux que le transfert lui-même sur un réseau rapide.

### 2.2 Modèle Générateur-Récepteur

```
┌─────────────┐                      ┌─────────────┐
│   SOURCE    │                      │ DESTINATION │
│  (Sender)   │                      │ (Receiver)  │
├─────────────┤                      ├─────────────┤
│ 1. Scan     │──── Liste fichiers ──▶│             │
│    fichiers │                      │             │
│             │◀── Checksums blocs ──│ 2. Calcul   │
│             │                      │    checksums│
│ 3. Compare  │                      │             │
│    + Envoie │──── Blocs delta ────▶│ 4. Assemble │
│    delta    │                      │    fichier  │
└─────────────┘                      └─────────────┘
```

---

## 3. Stratégies de Robustesse

### 3.1 Gestion des fichiers partiels

#### ❌ `--partial` seul (À ÉVITER)

```bash
# DANGEREUX : fichier incomplet visible dans le répertoire destination
rsync --partial source/ dest/
```

**Problème** : Laisse des fichiers incomplets avec le nom définitif → risque d'ingestion d'un fichier corrompu par les systèmes automatisés.

#### ✅ `--partial-dir` (RECOMMANDÉ)

```bash
# SÉCURISÉ : fichiers incomplets isolés
rsync --partial-dir=.rsync-partial source/ dest/
```

**Avantages** :
1. **Atomicité visuelle** : Destination ne contient que des fichiers validés
2. **Reprise optimisée** : Rsync retrouve les fichiers partiels automatiquement
3. **Nettoyage simplifié** : Exclure `.rsync-partial/` des sauvegardes

### 3.2 Reprise de transfert

#### ❌ `--append` seul (DANGEREUX)

```bash
# RISQUE DE CORRUPTION : pas de vérification
rsync --append source/ dest/
```

**Scénario de risque** : Si le fichier source a été modifié au début (métadonnées d'en-tête), rsync colle la nouvelle fin à l'ancienne tête → fichier "Frankenstein" corrompu.

#### ✅ `--append-verify` (OBLIGATOIRE)

```bash
# SÉCURISÉ : vérifie les données existantes avant ajout
rsync --append-verify source/ dest/
```

**Comportement** :
1. Calcule le checksum des données existantes sur destination
2. Compare avec la source
3. Si identique → reprend par ajout (économie bande passante)
4. Si différent → invalide et re-transfère

---

## 4. Vérification d'Intégrité

### 4.1 Modes de vérification

| Mode | Option | Description | Performance |
|------|--------|-------------|-------------|
| **Quick Check** | (défaut) | Compare taille + mtime | Rapide mais aveugle aux corruptions |
| **Checksum** | `--checksum` | Hash intégral de chaque fichier | Lent (5h+ pour 10 To) |
| **xxHash** | `--checksum-choice=xxh128` | Hash rapide non-crypto | Recommandé (plusieurs Go/s) |

### 4.2 Stratégie recommandée

Pour O-GMIT, la vérification est faite **après transfert** par l'API serveur (comparaison hash source vs destination), pas par rsync lui-même. Cela permet :
- Transfert rapide sans overhead checksum
- Vérification indépendante et traçable
- Possibilité de re-vérifier ultérieurement

---

## 5. Optimisation Performance

### 5.1 Goulot d'étranglement SSH

Sur un lien 10GbE (1250 Mo/s théorique), le chiffrement SSH peut saturer à 300-500 Mo/s avec un seul cœur CPU.

#### Choix du cipher

| Cipher | Performance | Sécurité | Recommandation |
|--------|-------------|----------|----------------|
| `aes128-gcm@openssh.com` | ★★★★★ | ★★★★★ | **Recommandé** (AES-NI) |
| `aes128-ctr` | ★★★★☆ | ★★★★★ | Alternative |
| `chacha20-poly1305` | ★★★★☆ | ★★★★★ | Si pas d'AES-NI |
| `arcfour` | ★★★★★ | ★☆☆☆☆ | **Obsolète - NE PAS UTILISER** |

#### Configuration SSH optimisée

```bash
-e "ssh -T -c aes128-gcm@openssh.com -o Compression=no -o ServerAliveInterval=15"
```

**Points critiques** :
- `-T` : Désactive l'allocation de pseudo-terminal
- `-o Compression=no` : **CRITIQUE** - La compression est catastrophique pour la vidéo (déjà compressée)
- `-o ServerAliveInterval=15` : Maintient la connexion active

### 5.2 Optimisations réseau (prérequis système)

| Paramètre | Valeur recommandée | Impact |
|-----------|-------------------|--------|
| MTU (Jumbo Frames) | 9000 | Réduit overhead CPU |
| TCP Window Scaling | Activé | Meilleur débit WAN |
| TCP Buffer Size | 16-64 MB | Meilleur throughput |

### 5.3 Option `--inplace`

#### ⚠️ À ÉVITER sur ZFS/Btrfs

```bash
# ÉVITER sur systèmes CoW (Copy-on-Write)
rsync --inplace source/ dest/  # ❌ Cause fragmentation extrême
```

**Explication** : Sur ZFS/Btrfs, l'écriture "sur place" alloue de nouveaux blocs → fragmentation → dégradation des lectures futures.

**Recommandation** : Utiliser le comportement par défaut (fichier temporaire + renommage atomique).

---

## 6. Gestion des Erreurs

### 6.1 Codes de retour rsync

| Code | Signification | Action |
|------|---------------|--------|
| **0** | Succès | ✅ Terminer |
| **23** | Transfert partiel (erreur I/O ou permission) | 🔄 Réessayer |
| **24** | Fichiers disparus (vanished) | ✅ Ignorer (fichiers temp supprimés) |
| **30** | Timeout | 🔄 Réessayer |
| **255** | Erreur SSH | 🔄 Réessayer |
| **10-12** | Erreurs I/O | 🔄 Réessayer + vérifier matériel |

### 6.2 Logique de réessai (Retry avec backoff exponentiel)

```python
# Pseudo-code Python pour O-GMIT Agent
MAX_RETRIES = 5
INITIAL_DELAY = 30  # secondes

def transfer_with_retry(source: str, dest: str) -> bool:
    delay = INITIAL_DELAY

    for attempt in range(MAX_RETRIES):
        exit_code = run_rsync(source, dest)

        if exit_code == 0:
            return True  # Succès

        if exit_code == 24:
            # Fichiers disparus = OK (fichiers temp)
            logger.warning("Fichiers disparus pendant transfert (code 24)")
            return True

        if exit_code in [23, 30, 255, 10, 11, 12]:
            # Erreurs récupérables
            logger.warning(f"Erreur transitoire (code {exit_code}), retry dans {delay}s")
            time.sleep(delay)
            delay *= 2  # Backoff exponentiel
            continue

        # Erreur fatale
        logger.error(f"Erreur fatale rsync (code {exit_code})")
        return False

    return False  # Max retries atteint
```

---

## 7. Commande Rsync "Gold Standard" pour O-GMIT

### 7.1 Commande complète

```bash
rsync \
  --archive \                       # Préserve permissions, temps, liens
  --verbose \                       # Logs détaillés
  --human-readable \                # Lisibilité
  --partial-dir=.rsync-partial \    # Isolation fichiers incomplets
  --append-verify \                 # Reprise avec vérification
  --progress \                      # Suivi temps réel
  --timeout=60 \                    # Timeout I/O (permet retry script)
  --exclude='*.tmp' \               # Exclusion temporaires
  --exclude='*.lock' \              # Exclusion verrous
  --exclude='.DS_Store' \           # Exclusion macOS
  --exclude='Thumbs.db' \           # Exclusion Windows
  --numeric-ids \                   # Évite résolution noms
  -e "ssh -T -c aes128-gcm@openssh.com -o Compression=no -o ServerAliveInterval=15" \
  "$SOURCE_PATH/" \
  "$USER@$NAS:$DEST_PATH/"
```

### 7.2 Justification des options

| Option | Pourquoi |
|--------|----------|
| `--archive` | Préserve tous les attributs (timestamps critiques pour tri rushes) |
| `--partial-dir` | Atomicité : destination toujours propre |
| `--append-verify` | Reprise sécurisée avec vérification intégrité |
| `--timeout=60` | Permet au script de reprendre si connexion morte |
| `aes128-gcm` | Performance optimale avec AES-NI |
| `Compression=no` | Vidéo déjà compressée → overhead CPU inutile |
| `ServerAliveInterval=15` | Évite timeout pare-feu inactif |

---

## 8. Intégration dans O-GMIT Agent

### 8.1 Modifications à apporter

**Fichier** : `agent/src/modules/worker.py`

```python
# Configuration rsync optimisée
RSYNC_BASE_CMD = [
    "rsync",
    "--archive",
    "--verbose",
    "--human-readable",
    "--partial-dir=.rsync-partial",
    "--append-verify",
    "--progress",
    "--timeout=60",
    "--exclude=*.tmp",
    "--exclude=*.lock",
    "--exclude=.DS_Store",
    "--exclude=Thumbs.db",
    "--numeric-ids",
]

SSH_OPTIONS = "-T -c aes128-gcm@openssh.com -o Compression=no -o ServerAliveInterval=15"

def build_rsync_command(source: str, dest: str, ssh_options: str = SSH_OPTIONS) -> list:
    """Construit la commande rsync optimisée."""
    cmd = RSYNC_BASE_CMD.copy()
    cmd.extend(["-e", f"ssh {ssh_options}"])
    cmd.append(source)
    cmd.append(dest)
    return cmd
```

### 8.2 Codes retour à gérer

```python
# Codes rsync considérés comme succès
RSYNC_SUCCESS_CODES = {0, 24}  # 0 = OK, 24 = vanished files (OK)

# Codes rsync récupérables (retry)
RSYNC_RETRY_CODES = {23, 30, 255, 10, 11, 12}

# Tous les autres = erreurs fatales
```

---

## 9. Cas Particuliers

### 9.1 Fichiers en cours d'écriture

**Problème** : Si un logiciel de montage ou transcodage a un fichier ouvert, rsync peut échouer ou copier un fichier incomplet.

**Solution O-GMIT** : Le scan de carte identifie les fichiers "stables" (non modifiés depuis X secondes) avant de lancer le transfert.

### 9.2 Très gros fichiers (>100 Go)

Pour les fichiers individuels très volumineux (RED R3D, ARRI RAW) :
- L'algorithme delta peut être contre-productif
- Considérer `--whole-file` sur réseau local rapide
- Mais garder `--append-verify` pour la reprise

### 9.3 Milliers de petits fichiers (séquences DPX/EXR)

Pour les séquences d'images (VFX) :
- La récursivité incrémentale (rsync 3.x) est critique
- Considérer le transfert par batch pour réduire l'overhead

---

## 10. Checklist Implémentation

- [ ] Remplacer la commande rsync actuelle par la version Gold Standard
- [ ] Implémenter la logique de retry avec backoff exponentiel
- [ ] Gérer correctement le code 24 (vanished files)
- [ ] Ajouter les logs détaillés pour diagnostic
- [ ] Tester la reprise après interruption (kill -9)
- [ ] Vérifier la performance sur lien 10GbE
- [ ] Documenter la configuration SSH requise côté serveur

---

## 11. Références

- [rsync(1) manpage](https://download.samba.org/pub/rsync/rsync.1)
- [Fedora Magazine: Copying large files with Rsync](https://fedoramagazine.org/copying-large-files-with-rsync-and-some-misconceptions/)
- [Medium: Efficient File Transfers with rsync](https://medium.com/neural-engineer/efficient-file-transfers-with-rsync-how-to-resume-interrupted-transfers-f9bb818376d0)
- [Stack Exchange: Optimizing rsync for huge files](https://serverfault.com/questions/386657/optimizing-rsync-for-transferring-huge-files-quickly)
