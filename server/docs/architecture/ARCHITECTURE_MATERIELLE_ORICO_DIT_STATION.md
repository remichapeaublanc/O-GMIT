# Architecture Matérielle : Projet "Orico DIT Station"

**Version** : 1.0
**Date** : 2025-12-06
**Type** : Référence de déploiement cible
**Usage** : Estimations de charge, dimensionnement, benchmarks

---

## 1. Vue d'Ensemble du Projet

### 1.1 Mission

Ingérer, sécuriser, transcoder et servir **64 To de rushes** sur 8 jours de tournage.

### 1.2 Contraintes Critiques

| Contrainte | Valeur | Impact O-GMIT |
|------------|--------|---------------|
| **Volume quotidien** | 8 To/jour | Dimensionnement transferts |
| **Durée tournage** | 8 jours | Planification stockage |
| **Volume total** | 64 To | Capacité archive |
| **Qualité source** | 4K HEVC 10-bit S-Log3 (~150 Mbps) | Taille fichiers ~70 Go/h |
| **Réseau** | Air-Gapped (sans Internet) | Pas de cloud, tout local |
| **Utilisateurs monteurs** | 3 (Thunderbolt/10GbE) | Haute performance requise |
| **Utilisateurs invités** | 150 (Wi-Fi) | Brique 3 PWA critique |
| **Délai traitement** | Nocturne (20h → 8h) | 12h pour tout traiter |

---

## 2. Architecture Matérielle

### 2.1 Serveur Central : NAS Orico CF56 Pro

```
┌─────────────────────────────────────────────────────────────┐
│                    ORICO CF56 PRO                           │
├─────────────────────────────────────────────────────────────┤
│  CPU: Intel Core i5-1240P                                   │
│       - 12 Cores (4P + 8E)                                  │
│       - iGPU Iris Xe 96EU Gen12 (QSV)                       │
│                                                             │
│  RAM: 64 Go DDR5 4800 MHz                                   │
│       - Cache ARC ZFS                                       │
│       - Buffer transcodage                                  │
├─────────────────────────────────────────────────────────────┤
│  STOCKAGE HOT (Cache & Work) - Pool ZFS RAIDZ1              │
│  ┌─────┐ ┌─────┐ ┌─────┐ ┌─────┐ ┌─────┐ ┌─────┐          │
│  │ 4To │ │ 4To │ │ 4To │ │ 4To │ │ 4To │ │ 4To │          │
│  │NVMe │ │NVMe │ │NVMe │ │NVMe │ │NVMe │ │NVMe │          │
│  └─────┘ └─────┘ └─────┘ └─────┘ └─────┘ └─────┘          │
│  Samsung 990 Pro x6 = 24 To brut → ~20 To utile            │
│  Lecture: >4000 Mo/s | Écriture: >3000 Mo/s                │
├─────────────────────────────────────────────────────────────┤
│  STOCKAGE COLD (Archive) - Pool ZFS RAIDZ1                  │
│  ┌──────┐ ┌──────┐ ┌──────┐ ┌──────┐ ┌──────┐              │
│  │ 28To │ │ 28To │ │ 28To │ │ 28To │ │ 28To │              │
│  │ HDD  │ │ HDD  │ │ HDD  │ │ HDD  │ │ HDD  │              │
│  └──────┘ └──────┘ └──────┘ └──────┘ └──────┘              │
│  Seagate Exos X28 x5 = 140 To brut → ~101 To utile         │
│  Lecture/Écriture: ~600 Mo/s (séquentiel)                  │
├─────────────────────────────────────────────────────────────┤
│  RÉSEAU                                                     │
│  - 2x 10GbE RJ45 (monteurs + Wi-Fi AP)                     │
│  - 2x Thunderbolt 4 USB-C (~40 Gbps chacun)                │
└─────────────────────────────────────────────────────────────┘
```

### 2.2 Périphériques

| Équipement | Specs | Rôle | Débit |
|------------|-------|------|-------|
| **WD My Book Duo 36 To x2** | RAID 0 = 72 To | Backup Master (USB) | ~260 Mo/s |
| **SSD Externe 8 To** | Thunderbolt | Navette Shuttle (proxies) | ~2000 Mo/s |
| **TP-Link Omada BE9300** | Wi-Fi 7 | AP pour 150 invités | 10GbE uplink |

### 2.3 Récapitulatif Stockage

| Pool | Type | Capacité Brute | Capacité Utile | Usage |
|------|------|----------------|----------------|-------|
| **pool_nvme** | NVMe RAIDZ1 | 24 To | ~20 To | Ingest + Work + Proxies |
| **pool_archive** | HDD RAIDZ1 | 140 To | ~101 To | Archive long terme |
| **BACKUP_A/B** | USB HDD | 72 To | 72 To | Copie de sécurité externe |
| **SHUTTLE** | SSD TB | 8 To | 8 To | Kit mobile monteur |

---

## 3. Architecture Réseau

### 3.1 Topologie

```
                          ┌─────────────────┐
                          │  ORICO CF56 Pro │
                          │  192.168.10.1   │
                          └────────┬────────┘
                                   │
        ┌──────────────────────────┼──────────────────────────┐
        │                          │                          │
   ┌────┴────┐               ┌─────┴─────┐              ┌─────┴─────┐
   │ 10GbE   │               │ 10GbE     │              │Thunderbolt│
   │ Port 1  │               │ Port 2    │              │  1 & 2    │
   └────┬────┘               └─────┬─────┘              └─────┬─────┘
        │                          │                          │
   ┌────┴────┐               ┌─────┴─────┐         ┌──────────┴──────────┐
   │ TP-Link │               │  Switch   │         │                     │
   │ BE9300  │               │  10GbE    │    ┌────┴────┐          ┌────┴────┐
   │ (Wi-Fi) │               │(optionnel)│    │ Mac M4  │          │ Mac M3  │
   └────┬────┘               └───────────┘    │10.10.1.2│          │10.10.2.2│
        │                                     └─────────┘          └─────────┘
   ┌────┴────┐                                   Monteur 1           Monteur 2
   │ 150     │
   │ Invités │
   │ (Wi-Fi) │
   └─────────┘
```

### 3.2 Plan d'Adressage IP

| Réseau | Interface | IP NAS | Masque | DHCP | Clients |
|--------|-----------|--------|--------|------|---------|
| **LAN Principal** | br0 (10GbE) | 192.168.10.1 | /23 (255.255.254.0) | .10.10 → .11.250 | 510 max |
| **Thunderbolt 1** | tb1 | 10.10.1.1 | /24 | Non (statique) | Mac M4 |
| **Thunderbolt 2** | tb2 | 10.10.2.1 | /24 | Non (statique) | Mac M3 |

### 3.3 DNS Local (Docker Blocky)

| Domaine | IP | Usage |
|---------|-----|-------|
| `nas.prod` | 192.168.10.1 | Accès général (Wi-Fi, LAN) |
| `nas-tb1.prod` | 10.10.1.1 | Force route Thunderbolt Mac M4 |
| `nas-tb2.prod` | 10.10.2.1 | Force route Thunderbolt Mac M3 |

### 3.4 Configuration Wi-Fi

| SSID | Bandes | Sécurité | Cible |
|------|--------|----------|-------|
| **STUDIO_PROD** | 5 GHz + 6 GHz | WPA3 | Macs, iPads, invités récents |
| **STUDIO_LEGACY** | 2.4 GHz | WPA2 | Appareils anciens |

---

## 4. Intégration O-GMIT

### 4.1 Déploiement Docker

```yaml
# Extrait docker-compose pour Orico DIT Station
services:
  ogmit-api:
    image: ogmit-api:latest
    volumes:
      - /mnt/pool_nvme/INGEST:/data/ingest
      - /mnt/pool_nvme/PROJETS:/data/projets
      - /mnt/pool_archive/ARCHIVE:/data/archive
    devices:
      - /dev/dri:/dev/dri  # Accès GPU pour transcodage QSV
    tmpfs:
      - /dev/shm:size=8G   # RAM disk pour uploads temporaires
    networks:
      - ogmit-net
    environment:
      - DATA_DIR=/data
```

### 4.2 Chemins de Stockage O-GMIT

| Chemin | Pool | Usage Brique |
|--------|------|--------------|
| `/mnt/pool_nvme/INGEST/CARTES/` | NVMe | Brique 1 - Destination transferts cartes |
| `/mnt/pool_nvme/INGEST/INVITES/` | NVMe | Brique 3 - Uploads invités (PWA) |
| `/mnt/pool_nvme/PROJETS/` | NVMe | Brique 2 - Rushes organisés + Proxies |
| `/mnt/pool_archive/ARCHIVE/` | HDD | Brique 1 - Archive long terme |

### 4.3 Protocole TUS (Resumable Upload)

Pour les 150 invités Wi-Fi, O-GMIT doit implémenter le protocole **TUS** :
- Uploads reprenables après interruption Wi-Fi
- Chunks de 5-10 Mo
- Stockage temporaire en RAM (`/dev/shm`) pour épargner les SSD

---

## 5. Estimations de Performance

### 5.1 Débits Théoriques vs Réels

| Chemin | Théorique | Réel estimé | Limitant |
|--------|-----------|-------------|----------|
| **Carte SD → NVMe** | 300 Mo/s | 250 Mo/s | Lecteur carte |
| **NVMe → HDD Archive** | 600 Mo/s | 500 Mo/s | HDD RAIDZ1 |
| **NVMe → USB Backup** | 260 Mo/s | 220 Mo/s | USB 3.2 |
| **NVMe → Thunderbolt** | 2000 Mo/s | 1500 Mo/s | SMB overhead |
| **Wi-Fi → NVMe** | 300 Mo/s | 50-100 Mo/s | Wi-Fi multi-clients |

### 5.2 Temps de Traitement (8 To/jour)

| Opération | Volume | Débit | Durée |
|-----------|--------|-------|-------|
| **Ingestion cartes** | 8 To | 250 Mo/s | ~9h (mais parallélisé) |
| **Transcodage proxies** | 8 To source | ~15x temps réel | ~8h |
| **Backup USB** | 8 To | 220 Mo/s | ~10h |
| **Archivage HDD** | 8 To | 500 Mo/s | ~4.5h |

### 5.3 Planning Nocturne (Pire Cas)

```
20h00 ─────────────────────────────────────────────────────── 08h00
  │                                                              │
  ├─ INGESTION ────────┤ (1h50)                                  │
  │                    │                                         │
  ├─────── TRANSCODAGE PROXIES ────────────────────────┤ (8h)   │
  │                                                    │         │
  │       ├─ ARCHIVAGE HDD ──────────┤ (3h45)          │         │
  │       │                          │                 │         │
  │       ├───────── BACKUP USB ──────────────────────────┤(8h30)│
  │       │                                               │      │
  │       22h00                                        06h30     │
  │                                                              │
  └──────────────────────────────────────────────────────────────┘

MARGE DE SÉCURITÉ:
- Archivage HDD: +6h15 avant 8h
- Transcodage: +3h45 avant 8h
- Backup USB: +1h30 avant 8h ⚠️ (point de vigilance)
```

---

## 6. Dimensionnement par Brique O-GMIT

### 6.1 Brique 1 : Rushes Backup

| Métrique | Valeur | Commentaire |
|----------|--------|-------------|
| **Volume/jour** | 8 To | ~50-80 fichiers MXF/MOV |
| **Taille fichier moyen** | 100-200 Go | 4K HEVC 10-bit |
| **Transferts simultanés** | 2-3 cartes | Parallélisation possible |
| **Vérification hash** | ~16 To/jour | Source + Destination |
| **Jobs actifs max** | 5-10 | Selon workflow |

### 6.2 Brique 2 : Rushes Preparation

| Métrique | Valeur | Commentaire |
|----------|--------|-------------|
| **Source transcodage** | 8 To/nuit | 4K → 720p |
| **Ratio compression** | ~40:1 | HEVC HQ → HEVC proxy |
| **Volume proxies/jour** | ~200 Go | 720p HEVC 4 Mbps |
| **Jobs FFmpeg QSV** | 2-3 en parallèle | Limité par GPU |
| **Temps/fichier 1h** | ~4 min | 15x temps réel |

### 6.3 Brique 3 : Operators Notes (PWA)

| Métrique | Valeur | Commentaire |
|----------|--------|-------------|
| **Utilisateurs simultanés** | 150 max | Invités Wi-Fi |
| **Uploads vidéo/jour** | 50-100 | Smartphones, petites caméras |
| **Taille upload moyen** | 500 Mo - 5 Go | Variable |
| **Bande passante Wi-Fi** | ~100 Mbps partagés | Contention 150 users |
| **Notes textuelles** | ~500/jour | Sync offline-first |

### 6.4 Brique 4 : Editor Assistant

| Métrique | Valeur | Commentaire |
|----------|--------|-------------|
| **Clips à indexer** | 500-1000/projet | Après organisation |
| **Taille projet XML** | ~5-50 Mo | Dépend nombre clips |
| **Monteurs simultanés** | 3 | Thunderbolt + 10GbE |

---

## 7. Points d'Attention pour O-GMIT

### 7.1 Contraintes Critiques

| Contrainte | Impact | Action O-GMIT |
|------------|--------|---------------|
| **Air-Gapped** | Pas de mise à jour online | Mode offline complet |
| **150 clients Wi-Fi** | Contention bande passante | TUS + petits chunks |
| **Nuit blanche** | Automatisation obligatoire | Watchfolder + scripts |
| **Pas de second backup** | Le backup USB est unique | Vérification renforcée |

### 7.2 Optimisations Spécifiques

1. **Upload RAM** : Utiliser `/dev/shm` pour les uploads temporaires (épargne SSD)
2. **Watchfolder proxy** : Déclencher transcodage dès qu'un fichier arrive
3. **Priorité GPU** : QSV dédié au transcodage, pas de concurrence
4. **Batch nocturne** : Programmer les tâches lourdes après 22h

### 7.3 Monitoring Recommandé

| Métrique | Seuil alerte | Action |
|----------|--------------|--------|
| **Pool NVMe** | > 80% | Archiver vers HDD |
| **Température SSD** | > 70°C | Réduire charge |
| **Queue transcodage** | > 50 fichiers | Augmenter parallélisme |
| **Wi-Fi clients** | > 100 | Activer limitation bande passante |

---

## 8. Références

- **Document source** : `DOSSIER D'ARCHITECTURE _ PROJET _ORICO DIT STATION_.md`
- **Specs FFmpeg QSV** : `docs/specs/SPECS_PROXY_PREMIERE_PRO.md`
- **Specs rsync** : `docs/specs/SPECS_RSYNC_ROBUSTESSE.md`
- **Specs PWA** : `docs/specs/SPECS_PWA_OFFLINE_FIRST.md`
