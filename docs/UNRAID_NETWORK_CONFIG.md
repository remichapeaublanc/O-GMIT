# Configuration Réseau et Performance Unraid

**Date:** 2026-01-15
**Version Unraid:** 7.2.3
**Serveur:** Orico CF56 Pro

---

## Résumé

Ce document trace l'analyse et la résolution d'un problème de performances réseau sur le serveur Unraid O-GMIT, ainsi que les configurations optimales identifiées.

---

## Problème Initial

**Symptôme:** Débits réseau effondrés (1-200 MB/s au lieu de 900+ MB/s sur eth1 10GbE et 1.2 GB/s sur Thunderbolt).

**Contexte:** Les performances étaient normales la veille, aucune modification apparente.

---

## Diagnostic

### Cause principale identifiée : `fuse_remember=0`

Le processus `shfs` (Share File System d'Unraid, basé sur FUSE) était lancé avec `remember=0` au lieu de `remember=330`.

```bash
# Commande pour vérifier
ps aux | grep shfs
# Résultat problématique
/usr/libexec/unraid/shfs /mnt/user -disks 1 -o remember=0  # MAUVAIS
# Résultat attendu
/usr/libexec/unraid/shfs /mnt/user -disks 1 -o remember=330  # BON
```

### Explication du paramètre `remember`

| Valeur | Comportement |
|--------|--------------|
| `remember=0` | Pas de cache métadonnées — chaque accès interroge les disques |
| `remember=330` | Cache 5.5 minutes — métadonnées gardées en RAM |
| `remember=-1` | Cache infini (risque mémoire) |

### Pourquoi `remember=0` était appliqué ?

**Comportement d'Unraid:** Quand NFS est désactivé (`shareNFSEnabled="no"`), Unraid ignore le paramètre `fuse_remember` configuré et force `remember=0`.

C'est une décision de design d'Unraid : le cache FUSE est considéré comme "principalement utile pour NFS". En réalité, il améliore aussi significativement les performances SMB.

---

## Solutions Appliquées

### 1. Activer NFS (même sans l'utiliser)

**Chemin:** Settings → NFS → Enable NFS: Yes → Apply

Cela permet à Unraid de respecter le paramètre `fuse_remember=330`.

**Important:** Un Stop/Start de l'array est nécessaire pour que shfs redémarre avec les nouveaux paramètres.

### 2. Configuration DHCP dnsmasq pour Thunderbolt

**Problème:** L'adresse MAC des interfaces Thunderbolt macOS change à chaque reconnexion, causant des conflits de baux DHCP.

**Solution:** Étendre la plage DHCP et réduire la durée des baux.

**Fichier:** `/mnt/user/appdata/dnsmasq/dnsmasq.conf`

```conf
# Avant (problématique)
dhcp-range=interface:thunderbolt0,10.10.1.2,10.10.1.2,255.255.255.0,24h

# Après (corrigé)
dhcp-range=interface:thunderbolt0,10.10.1.2,10.10.1.20,255.255.255.0,1h
dhcp-range=interface:thunderbolt1,10.10.2.2,10.10.2.20,255.255.255.0,1h
```

### 3. Allocation RAM optimisée

**Configuration:** 64 GB RAM totale

| Ressource | Allocation | Fichier/Paramètre |
|-----------|------------|-------------------|
| ZFS ARC | 24 GB (37.5%) | Script Thunderbolt : `zfs_arc_max` |
| Applications | ~5 GB | Docker, O-GMIT |
| Page/Dentry Cache | ~35 GB disponibles | Pour shfs/FUSE, SMB |

**Script Thunderbolt — paramètre ZFS:**
```bash
# 24 GB pour ZFS ARC (au lieu de 32 GB)
echo 25769803776 > /sys/module/zfs/parameters/zfs_arc_max
```

**Justification:** Avec des NVMe Samsung 990 Pro (~7 GB/s), le cache ZFS est moins critique. Laisser plus de RAM pour le cache FUSE/dentry améliore les performances SMB sur les User Shares.

---

## Configurations de Référence

### Interfaces Réseau

| Interface | IP | Usage | MTU |
|-----------|-----|-------|-----|
| br0 (eth0) | 192.168.0.1 | WiFi plateau | 1500 |
| br1 (eth1) | 192.168.1.100 | 10GbE via routeur | 9000 |
| thunderbolt0 | 10.10.1.1 | Connexion directe Mac | 9000 |
| thunderbolt1 | 10.10.2.1 | Second port TB (backup) | 9000 |

### Débits Attendus

| Interface | Gros fichiers | Petits fichiers (milliers) |
|-----------|---------------|----------------------------|
| Thunderbolt | 1.2 GB/s | 30-100 MB/s |
| eth1 10GbE | 900+ MB/s | 30-100 MB/s |

**Note:** Les petits fichiers sont limités par l'overhead du protocole SMB (open/write/close/sync par fichier), pas par le réseau ou les disques.

### Paramètres ZFS Optimaux

```bash
# Tampon RAM pour absorber les bursts (8 GB)
echo 8589934592 > /sys/module/zfs/parameters/zfs_dirty_data_max

# Délai d'écriture disque (10s pour gros blocs séquentiels)
echo 10 > /sys/module/zfs/parameters/zfs_txg_timeout

# Cache ARC (24 GB sur 64 GB de RAM)
echo 25769803776 > /sys/module/zfs/parameters/zfs_arc_max
```

### Paramètres Réseau Optimaux (sysctl)

```bash
# Buffers 64 MB pour haut débit
sysctl -w net.core.rmem_max=67108864
sysctl -w net.core.wmem_max=67108864
sysctl -w net.core.rmem_default=67108864
sysctl -w net.core.wmem_default=67108864
sysctl -w net.core.netdev_max_backlog=250000

# TCP optimisé
sysctl -w net.ipv4.tcp_rmem="4096 87380 67108864"
sysctl -w net.ipv4.tcp_wmem="4096 65536 67108864"
sysctl -w net.ipv4.tcp_congestion_control=bbr
sysctl -w net.ipv4.tcp_mtu_probing=1
```

---

## Commandes de Diagnostic

### Vérifier shfs
```bash
ps aux | grep shfs | grep -v grep
# Doit afficher: remember=330
```

### Vérifier ZFS ARC
```bash
cat /proc/spl/kstat/zfs/arcstats | grep -E '^size|^c_max|^hits|^misses'
# Hit ratio = hits / (hits + misses) — viser > 95%
```

### Mesurer débit réseau
```bash
# Deux mesures espacées de 3 secondes
cat /proc/net/dev | grep eth1 | awk '{print $2}'
sleep 3
cat /proc/net/dev | grep eth1 | awk '{print $2}'
# Différence / 3 = bytes/seconde
```

### Vérifier DHCP Thunderbolt
```bash
docker logs dnsmasq --tail 20 | grep -E 'DHCP|thunderbolt'
```

---

## Leçons Apprises

1. **NFS doit rester activé** même si on utilise uniquement SMB, pour que `fuse_remember` soit respecté.

2. **Les petits fichiers sont lents** — c'est l'overhead SMB, pas un problème de configuration. Solution : archiver (tar/zip) avant transfert si possible.

3. **L'adresse MAC Thunderbolt change** sur macOS — prévoir une plage DHCP et des baux courts.

4. **ZFS ARC vs Cache FUSE** — trouver le bon équilibre. Avec des NVMe rapides, privilégier le cache FUSE (réduire ZFS ARC).

5. **Toujours vérifier `ps aux | grep shfs`** après un redémarrage d'array pour confirmer les paramètres.

---

## Historique

| Date | Modification |
|------|--------------|
| 2026-01-15 | Documentation initiale — diagnostic et résolution problème remember=0 |
