# Synthèse Recherche Infrastructure O-GMIT

**Date :** 2025-12-16
**Sources :** Rapports d'audit Unraid ZFS / DIT Apps
**Pertinence :** Configuration production NAS O-GMIT

---

## Résumé Exécutif

Ces rapports d'audit détaillent la configuration optimale d'une station DIT (Digital Imaging Technician) sur Unraid avec ZFS. Les recommandations sont **directement applicables** au projet O-GMIT qui utilise la même infrastructure.

---

## 1. Configuration ZFS - Critique pour Performance

### 1.1 Paramètre `recordsize` (CRITIQUE)

| Type de données | `recordsize` recommandé | Raison |
|-----------------|-------------------------|--------|
| **Vidéo (rushes, proxies)** | `1M` (1 Mo) | Réduit les IOPS d'un facteur 8, sature le 10GbE |
| **Bases de données (SQLite)** | `16K` ou `64K` | Doit correspondre à la taille de page du moteur DB |
| **Docker appdata** | `64K` | Évite l'amplification d'écriture |

**Commandes d'application :**
```bash
# Dataset vidéo (ingest, proxies)
zfs set recordsize=1M pool_nvme/ingest
zfs set recordsize=1M pool_nvme/projects

# Dataset bases de données
zfs set recordsize=64K pool_nvme/appdata
```

> **Impact O-GMIT :** Les bases SQLite de B1/B2/B3/B4 (`files_index.db`, `operators_notes.db`) doivent être sur un dataset avec `recordsize=64K`, pas 1M !

### 1.2 ARC Cache (Mémoire)

Unraid limite l'ARC à 1/8ème de la RAM par défaut. Pour 64GB RAM :

**Fichier :** `/boot/config/modprobe.d/zfs.conf`
```
options zfs zfs_arc_max=34359738368
```

Cela alloue 32GB à l'ARC (cache lecture ZFS), laissant 32GB pour Docker/système.

### 1.3 Scrubbing (Vérification d'intégrité)

| Pool | Fréquence | Durée estimée |
|------|-----------|---------------|
| NVMe (cache/projets) | Mensuel | ~1-2h |
| HDD (archive) | Mensuel | Plusieurs jours |

> **Ne jamais lancer les scrubs simultanément** - sature le CPU et le bus PCIe.

### 1.4 Danger RAIDZ1 sur gros disques

> **ALERTE :** RAIDZ1 sur des disques 24TB est risqué. Probabilité élevée d'erreur de lecture (URE) lors d'une reconstruction.

**Recommandation :** Ce pool ne doit JAMAIS être considéré comme sauvegarde unique. Les rushes doivent exister sur cartes sources ou LTO.

---

## 2. Optimisation Réseau (10GbE)

### 2.1 SMB Single-Thread

Le démon Samba est mono-thread par connexion. La vitesse dépend de la fréquence d'un seul cœur CPU.

**Solution : CPU Governor en mode Performance**
```bash
# Via plugin "Tips and Tweaks"
# Empêche le downclocking pendant les transferts
```

### 2.2 Tuning TCP (Alternative aux Jumbo Frames)

> **Éviter les Jumbo Frames (MTU 9000)** - source majeure d'instabilité.

**Alternative plus sûre - Augmenter les tampons TCP :**

Fichier `/boot/config/modprobe.d/sysctl.conf` ou script `go` :
```bash
net.core.rmem_max=16777216
net.core.wmem_max=16777216
```

### 2.3 SMB Multi-Channel

Si plusieurs interfaces réseau (10GbE + Thunderbolt) :
- Utiliser des sous-réseaux IP distincts
- Monter explicitement via l'IP la plus rapide
- Éviter l'auto-négociation hasardeuse

---

## 3. Docker et Applications Python/FastAPI

### 3.1 Docker Compose Manager

Pour les stacks complexes (FastAPI + Nginx + Streamlit), utiliser le plugin **Docker Compose Manager** au lieu des templates XML Unraid.

**Architecture recommandée O-GMIT :**
```yaml
# docker-compose.yml
services:
  backend:
    # FastAPI sur réseau interne Docker
    expose:
      - "9001"

  frontend:
    # PWA/Dashboard
    depends_on:
      - backend

  proxy:
    # Nginx pour routage
    ports:
      - "80:80"
```

### 3.2 Optimisation Dockerfiles

```dockerfile
# Builds multi-étapes pour réduire taille
FROM python:3.11-slim as builder
RUN pip install --no-cache-dir -r requirements.txt

FROM python:3.11-slim
COPY --from=builder ...
```

> L'option `--no-cache-dir` est **essentielle** pour ne pas remplir le `docker.img` d'Unraid.

### 3.3 Performance Docker

**Critique :** S'assurer que `docker.img` et `appdata` résident sur le pool NVMe, PAS sur les HDD mécaniques.

### 3.4 Environnement de développement

| Outil | Rôle | Notes |
|-------|------|-------|
| **binhex-code-server** | VS Code dans navigateur | IDE complet pour éditer sur le serveur |
| **Adminer** | GUI bases de données | Supporte SQLite, MySQL, PostgreSQL |
| **User Scripts** | Automatisation | Planifier checksums, backups |

---

## 4. Accélération Matérielle (Intel QuickSync)

### 4.1 Plugin Obligatoire

Installer **"Intel GPU Top"** via Community Apps :
- Installe les pilotes `intel-media-driver`
- Expose `/dev/dri/renderD128` aux conteneurs

### 4.2 Configuration Docker pour QSV

```bash
# Extra Parameters du conteneur
--device=/dev/dri
```

**Vérification dans le conteneur :**
```bash
ls -la /dev/dri
# Doit lister card0 et renderD128
```

### 4.3 CPU Pinning (Alder Lake)

| Cœurs | Affectation | Usage |
|-------|-------------|-------|
| P-Cores (0-7) | Système, ZFS, SMB | Ingest critique, temps-réel |
| E-Cores (8-15) | Docker Python, indexation | Tâches de fond |

> **Impact O-GMIT :** Épingler les conteneurs B1/B2/B3/B4 sur les E-Cores pour ne pas impacter l'ingest.

---

## 5. Gestion Thermique

### 5.1 Plugin recommandé : FanCtrl Plus

Le plugin standard "Dynamix Auto Fan" échoue souvent avec les boîtiers compacts (Orico, Asustor).

**Configuration FanCtrl Plus :**
- Source : température MAX des NVMe
- Courbe agressive : 100% dès 50°C
- Ne pas attendre 60°C (inertie thermique)

### 5.2 NVMe Thermal Throttling

Les NVMe entrent en throttling à 70°C → baisse de débit drastique.

### 5.3 HDD Spin Down

Le plugin **ZFS Master** empêche la mise en veille des HDD (polling constant).

**Correction :** ZFS Master → intervalle de rafraîchissement = "No Refresh"

---

## 6. Sécurité Réseau

### 6.1 VPN

| Solution | Usage | Complexité |
|----------|-------|------------|
| **Tailscale** | Accès distant simple | Faible (plugin natif) |
| **Headscale** | Auto-hébergé / Air-gapped | Élevée |

### 6.2 HTTPS Local (Split-Horizon DNS)

Pour HTTPS sans Internet (plateau de tournage) :

1. **AdGuard Home** : DNS local, réécrire `*.production.lan` → IP Unraid
2. **Nginx Proxy Manager** : Reverse proxy
3. **CA Racine personnalisée** : Certificat wildcard `*.production.lan`

> **Impact O-GMIT :** Permet d'avoir HTTPS sur les PWA B1/B3 même en air-gapped.

---

## 7. Intégrité des Données (Focus DIT)

### 7.1 Checksums

Unraid inclut `xxhash` nativement - plus rapide que MD5/SHA1 pour vidéo.

**User Script pour vérification :**
```bash
#!/bin/bash
# Calculer checksums du dossier Ingest
xxhsum -r /mnt/user/ingest > /mnt/user/ingest/checksums.xxh
```

### 7.2 FileFlows

Système de traitement fichiers par nœuds (Node-RED pour fichiers) :
- Surveillance dossier
- Calcul checksum automatique à l'ingest
- Logging des résultats

---

## 8. Checklist de Configuration O-GMIT

### 8.1 Actions Prioritaires (Production)

| # | Action | Fichier/Commande | Statut |
|---|--------|------------------|--------|
| 1 | Vérifier `recordsize` datasets vidéo | `zfs get recordsize pool/...` | ⬜ |
| 2 | Vérifier `recordsize` datasets DB | Doit être 64K | ⬜ |
| 3 | Configurer ARC max 32GB | `/boot/config/modprobe.d/zfs.conf` | ⬜ |
| 4 | CPU Governor → Performance | Tips and Tweaks plugin | ⬜ |
| 5 | Tampons TCP 16MB | sysctl.conf | ⬜ |
| 6 | Installer Intel GPU Top | Community Apps | ⬜ |
| 7 | Vérifier `/dev/dri` dans containers | `ls -la /dev/dri` | ⬜ |
| 8 | Planifier scrubs mensuels | Scheduler Unraid | ⬜ |
| 9 | Configurer FanCtrl Plus | PWM basé sur temp NVMe | ⬜ |

### 8.2 Actions Développement

| # | Action | Impact |
|---|--------|--------|
| 1 | Migrer vers Docker Compose | Meilleure gestion des stacks multi-containers |
| 2 | Dataset dédié pour appdata | `recordsize=64K` |
| 3 | CPU Pinning E-Cores | Conteneurs Python B1-B4 |
| 4 | SSL local via CA racine | HTTPS sur PWA sans Internet |

---

## 9. Recommandations pour O-GMIT

### 9.1 Stockage

1. **Créer des datasets séparés** :
   - `pool/ingest` → `recordsize=1M`
   - `pool/projects` → `recordsize=1M`
   - `pool/appdata` → `recordsize=64K`
   - `pool/databases` → `recordsize=64K`

2. **Snapshots automatiques** :
   - Sanoid/Syncoid pour snapshots fréquents (15 min)
   - Réplication différentielle vers disque externe

### 9.2 Conteneurs Docker O-GMIT

```yaml
# Exemple: backup-api avec QSV et CPU pinning
extra_params: >
  --device=/dev/dri
  --cpuset-cpus="8-15"
```

### 9.3 Réseau

1. Éviter Jumbo Frames → utiliser tuning TCP
2. Séparer trafic ingest (10GbE) du trafic management
3. CPU Governor Performance obligatoire

### 9.4 Monitoring

1. **Intel GPU Top** : Vérifier que transcodage utilise iGPU
2. **FanCtrl Plus** : Alertes température NVMe
3. **ZFS Master** : Visualiser compression, espace

---

## 10. Points de Vigilance

### ⚠️ Risques Identifiés

| Risque | Probabilité | Impact | Mitigation |
|--------|-------------|--------|------------|
| RAIDZ1 sur 24TB | Modérée | Critique | Backup externe obligatoire |
| Throttling NVMe | Élevée | Modéré | FanCtrl Plus agressif |
| Écriture sur dummy array | Faible | Critique | Secondary Storage = None |
| Docker sur HDD | Faible | Élevé | Vérifier emplacement docker.img |

### ⚠️ Unraid 7.0

- Permet de démarrer sans array (légitimise Full ZFS)
- **ATTENTION** : Mise à jour ZFS Feature Flags rend pools illisibles pour 6.12
- Recommandation : Rester sur 6.12 stable en production

---

## Références

- Rapport 1 : "Unraid DIT / Apps pour O-GMIT" - Architecture applicative
- Rapport 2 : "Audit Unraid ZFS, Réseau, Matériel Intel" - Configuration technique
- Forums Unraid : [forums.unraid.net](https://forums.unraid.net)
- Documentation ZFS : [docs.unraid.net/zfs-storage](https://docs.unraid.net/unraid-os/advanced-configurations/optimize-storage/zfs-storage/)

---

## Historique

| Date | Modification |
|------|--------------|
| 2025-12-16 | Création - Synthèse des 2 rapports de recherche |
