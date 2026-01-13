# O-GMIT - Statistiques Système Unraid

**Version:** 1.0.0
**Date:** 2026-01-10
**Auteur:** Claude Code

---

## Vue d'ensemble

Le système de statistiques O-GMIT collecte et affiche en temps réel les métriques du serveur Unraid dans les dashboards de toutes les briques. Ces informations permettent de surveiller la charge du système pendant les opérations de backup, transcodage et traitement des médias.

## Architecture

```
┌─────────────────────────────────────────────────────────────────────────┐
│                        COLLECTE DES STATISTIQUES                         │
├─────────────────────────────────────────────────────────────────────────┤
│                                                                          │
│  [Unraid Host]                                                           │
│       │                                                                  │
│       ▼                                                                  │
│  system_stats_daemon.sh (toutes les 5s)                                  │
│       │                                                                  │
│       ▼                                                                  │
│  collect_system_stats.sh                                                 │
│       │                                                                  │
│       ├── /proc/stat          → CPU %                                    │
│       ├── intel_gpu_top       → GPU % (Intel QSV)                        │
│       ├── sensors             → Températures (CPU, MB, NVMe)             │
│       ├── /proc/net/dev       → Débit réseau (RX/TX)                     │
│       └── shares.ini          → Espace disque DATA                       │
│       │                                                                  │
│       ▼                                                                  │
│  /mnt/user/appdata/o-gmit/shared/data/system_stats.json                  │
│       │                                                                  │
│       ▼                                                                  │
│  [API B1/B2/B3/B4] GET /api/system/stats                                 │
│       │                                                                  │
│       ▼                                                                  │
│  [Dashboards React] Header + Sidebar                                     │
│                                                                          │
└─────────────────────────────────────────────────────────────────────────┘
```

## Métriques collectées

### CPU (%)
- **Source:** `/proc/stat`
- **Méthode:** Calcul delta entre deux mesures (même méthode que le dashboard Unraid)
- **Fichier state:** `/tmp/ogmit_cpu_stats.state`
- **Seuils couleur:**
  - Vert : < 50%
  - Orange : < 80%
  - Rouge : >= 80%

### GPU (%)
- **Source:** `intel_gpu_top -J -s 500`
- **Matériel:** Intel Iris Xe (i5-1235U)
- **Engines:** Video (prioritaire) ou Render/3D
- **Usage:** Encodage QSV (HEVC/H.264)
- **Seuils couleur:**
  - Vert : < 50%
  - Orange : < 80%
  - Rouge : >= 80%

### Températures (°C)
- **Source:** `sensors` (lm-sensors)
- **Capteurs utilisés:**
  - `coretemp-isa` → CPU Temp (même que plugin Dynamix System Temperature)
  - `it8613-isa` → MB Temp (carte mère)
  - `nvme-*` → Composite (max des NVMe)
- **Seuils couleur:**
  - Vert : < 65°C
  - Orange : < 80°C
  - Rouge : >= 80°C

### Réseau (bytes/s)
- **Source:** `/proc/net/dev`
- **Interfaces:** eth0, eth1, thunderbolt0, thunderbolt1 (pas les bridges br0/br1)
- **Méthode:** Calcul delta entre deux mesures
- **Fichier state:** `/tmp/ogmit_net_stats.state`
- **Affichage:** Download (↓) et Upload (↑)
- **Seuils couleur:**
  - Vert : < 100 Mo/s
  - Orange : < 800 Mo/s
  - Rouge : >= 800 Mo/s

### Espace disque
- **Source:** `/var/local/emhttp/shares.ini` (share DATA)
- **Fallback:** `df -B1 /mnt/user/DATA`
- **Affichage:** Barre de progression + valeurs (utilisé / total)
- **Seuils couleur:**
  - Vert : < 40% utilisé
  - Orange : < 60% utilisé
  - Rouge : >= 60% utilisé

## Fichiers

### Scripts (Host Unraid)

| Fichier | Description |
|---------|-------------|
| `/mnt/user/appdata/o-gmit/shared/scripts/collect_system_stats.sh` | Script de collecte principal |
| `/mnt/user/appdata/o-gmit/shared/scripts/system_stats_daemon.sh` | Daemon qui lance le collecteur toutes les 5s |

### Données

| Fichier | Description |
|---------|-------------|
| `/mnt/user/appdata/o-gmit/shared/data/system_stats.json` | Stats JSON (mise à jour toutes les 5s) |
| `/tmp/ogmit_cpu_stats.state` | État précédent CPU (pour calcul delta) |
| `/tmp/ogmit_net_stats.state` | État précédent réseau (pour calcul delta) |

## Format JSON

```json
{
    "cpu_percent": 12.5,
    "gpu_percent": 85.2,
    "disk_used_bytes": 1234567890123,
    "disk_total_bytes": 9876543210987,
    "temp_cpu": 52.0,
    "temp_mb": 46.0,
    "temp_nvme": 48.0,
    "net_rx_bytes": 123456789012,
    "net_tx_bytes": 987654321098,
    "net_rx_speed": 52428800,
    "net_tx_speed": 1048576,
    "timestamp": "2026-01-10T14:30:00Z"
}
```

## API Endpoint

### GET /api/system/stats

Disponible sur toutes les briques (B1, B2, B3, B4).

**Réponse:**
```json
{
    "status": "ok",
    "cpu_percent": 12.5,
    "gpu_percent": 85.2,
    "disk_used_bytes": 1234567890123,
    "disk_total_bytes": 9876543210987,
    "temp_cpu": 52.0,
    "temp_mb": 46.0,
    "temp_nvme": 48.0,
    "net_rx_bytes": 123456789012,
    "net_tx_bytes": 987654321098,
    "net_rx_speed": 52428800,
    "net_tx_speed": 1048576,
    "timestamp": "2026-01-10T14:30:00Z"
}
```

**Status possibles:**
- `ok` : Toutes les stats disponibles
- `partial` : Certaines stats manquantes
- `error` : Fichier stats non trouvé ou invalide

## Affichage Dashboard

### Header (barre supérieure)
- **CPU/GPU:** Barres horizontales avec pourcentage affiché dedans
- **Température:** Icône thermomètre + valeur (CPU prioritaire)
- **Réseau:** Flèches ↓↑ avec débit formaté (Ko/s, Mo/s, Go/s)

### Sidebar (panneau latéral)
- **Stockage DATA:** Barre de progression + valeurs utilisé/total

## Démarrage du daemon

Le daemon doit être lancé au démarrage d'Unraid via le script go :

```bash
# /boot/config/go
nohup /mnt/user/appdata/o-gmit/shared/scripts/system_stats_daemon.sh > /var/log/ogmit_stats.log 2>&1 &
```

Ou manuellement :
```bash
nohup /mnt/user/appdata/o-gmit/shared/scripts/system_stats_daemon.sh &
```

## Vérification

```bash
# Vérifier que le daemon tourne
ps aux | grep system_stats_daemon

# Vérifier le fichier JSON
cat /mnt/user/appdata/o-gmit/shared/data/system_stats.json

# Tester l'API
curl -s http://192.168.0.1:9002/api/system/stats | python3 -m json.tool
```

## Dépendances

- `intel-gpu-tools` : Pour `intel_gpu_top` (monitoring GPU Intel)
- `lm-sensors` : Pour la commande `sensors`
- Plugin Unraid recommandé : "Dynamix System Temperature" (utilise les mêmes capteurs)

## Historique

| Date | Version | Changements |
|------|---------|-------------|
| 2026-01-10 | 1.0.0 | Version initiale avec CPU, GPU, températures, réseau, disque |
