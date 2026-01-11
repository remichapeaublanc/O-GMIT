# Sauvegarde Configuration Réseau/CPU - Unraid Orico CF56 Pro

**Date de sauvegarde:** 2026-01-10 16:43 CET
**Raison:** Avant test RPS pour optimisation Thunderbolt vs Proxies
**Serveur:** unRAID 6.12.54-Unraid

---

## 1. INFORMATIONS SYSTÈME

```
Kernel: Linux unRAID 6.12.54-Unraid #1 SMP PREEMPT_DYNAMIC
CPU: 12th Gen Intel(R) Core(TM) i5-1240P
  - Total CPUs: 16 (12 cores, HT activé sur P-cores)
  - P-cores (0-7): 4.4 GHz, Hyper-Threading
  - E-cores (8-15): 3.3 GHz, pas de HT
```

---

## 2. RPS/XPS SETTINGS (État original = TOUT DÉSACTIVÉ)

### thunderbolt0

| File | Valeur originale |
|------|------------------|
| `/sys/class/net/thunderbolt0/queues/rx-0/rps_cpus` | `0000` |
| `/sys/class/net/thunderbolt0/queues/rx-0/rps_flow_cnt` | `0` |
| `/sys/class/net/thunderbolt0/queues/tx-0/xps_cpus` | N/A |

### eth0 (WiFi bridge)

| Queue | rps_cpus |
|-------|----------|
| rx-0 | `0000` |
| rx-1 | `0000` |
| rx-2 | `0000` |
| rx-3 | `0000` |
| rx-4 | `0000` |
| rx-5 | `0000` |
| rx-6 | `0000` |
| rx-7 | `0000` |

### eth1 (Ethernet bridge)

| Queue | rps_cpus |
|-------|----------|
| rx-0 | `0000` |
| rx-1 | `0000` |
| rx-2 | `0000` |
| rx-3 | `0000` |
| rx-4 | `0000` |
| rx-5 | `0000` |
| rx-6 | `0000` |
| rx-7 | `0000` |

---

## 3. IRQ AFFINITY SETTINGS

### Thunderbolt IRQs (287-290)

| IRQ | smp_affinity | smp_affinity_list |
|-----|--------------|-------------------|
| 287 | `ffff` | 0-15 |
| 288 | `ffff` | 0-15 |
| 289 | `ffff` | 0-15 |
| 290 | `ffff` | 0-15 |

### eth1 IRQs (313-321)

| IRQ | smp_affinity | smp_affinity_list |
|-----|--------------|-------------------|
| 313 | `0001` | 0 |
| 314 | `0002` | 1 |
| 315 | `0004` | 2 |
| 316 | `0008` | 3 |
| 317 | `0010` | 4 |
| 318 | `0020` | 5 |
| 319 | `0040` | 6 |
| 320 | `0080` | 7 |
| 321 | `ffff` | 0-15 |

---

## 4. KERNEL NETWORK SETTINGS

```
net.core.rps_sock_flow_entries = 0
net.core.netdev_budget = 300
net.core.netdev_budget_usecs = 2000
```

---

## 5. THUNDERBOLT INTERFACE CONFIG

```
Interface: thunderbolt0
IP: 10.10.1.1/24
MTU: 9000 (jumbo frames)
qdisc: fq (fair queue)
qlen: 20000
State: UP
```

### QDISC Details

```
qdisc fq 0: root refcnt 2
  limit 10000p
  flow_limit 100p
  buckets 1024
  orphan_mask 1023
  bands 3
  priomap 1 2 2 2 1 2 0 0 1 1 1 1 1 1 1 1
  weights 589824 196608 65536
  quantum 3052b
  initial_quantum 15260b
  low_rate_threshold 550Kbit
  refill_delay 40ms
  timer_slack 10us
  horizon 10s
  horizon_drop
```

---

## 6. WORKER CPU PINNING (Database)

```sql
-- prep_queues.db -> workers_state
id | preferred_pipeline | default_pinning | enabled | status
1  | HYBRID             | 0-9             | 1       | STANDBY
2  | GPU                | 12-15           | 1       | STANDBY
3  | GPU                | 12-15           | 1       | STANDBY
```

---

## 7. COMMANDES DE RESTAURATION

### Restaurer RPS thunderbolt0 (si modifié)

```bash
echo '0000' > /sys/class/net/thunderbolt0/queues/rx-0/rps_cpus
```

### Restaurer IRQ affinity Thunderbolt (si modifié)

```bash
echo 'ffff' > /proc/irq/287/smp_affinity
echo 'ffff' > /proc/irq/288/smp_affinity
echo 'ffff' > /proc/irq/289/smp_affinity
echo 'ffff' > /proc/irq/290/smp_affinity
```

### Restaurer worker pinning (si modifié)

```bash
sqlite3 /mnt/user/appdata/o-gmit/shared/data/prep_queues.db \
  "UPDATE workers_state SET default_pinning='0-9' WHERE id=1;"
```

---

## 8. NOTES IMPORTANTES

1. **Tous les changements RPS/IRQ sont volatils** - perdus au reboot
2. **Ne pas modifier les fichiers de config Unraid** dans /boot/config/
3. **Pour rendre permanent** : ajouter dans /boot/config/go (script de démarrage)
4. **Test actuel** : Uniquement RPS sur thunderbolt0

---

## 9. WORKER FFMPEG COMMAND (Configuration originale)

```python
# Fichier: /mnt/user/appdata/o-gmit/prep/worker/src/worker.py
# Ligne 1494-1495 (fonction build_ffmpeg_command_v4)

# Base command avec taskset pour CPU pinning
cmd = ["taskset", "-c", strategy.pinning, "ffmpeg", "-y", "-hide_banner"]
```

### Restaurer la commande FFmpeg originale (si nice/ionice ajouté)

Remplacer la ligne 1495 par :
```python
cmd = ["taskset", "-c", strategy.pinning, "ffmpeg", "-y", "-hide_banner"]
```

Puis rebuild le worker :
```bash
cd /mnt/user/appdata/o-gmit/prep && docker-compose build ogmit-prep-worker-1
docker-compose up -d ogmit-prep-worker-1
```

---

## 10. HISTORIQUE DES MODIFICATIONS

| Date | Modification | Résultat | Annulé |
|------|--------------|----------|--------|
| 2026-01-10 16:45 | RPS thunderbolt0 → ff00 (E-cores) | Aucun effet (~200 MB/s pendant proxy) | OUI ✓ |
| 2026-01-10 17:00 | nice -n 10 / ionice -c 2 -n 7 | GPU OK (700-1000 MB/s), CPU toujours ~200 MB/s | OUI ✓ |
| 2026-01-10 17:30 | nice -n 19 / ionice -c 3 (IDLE) | Non testé complètement | OUI ✓ |
| 2026-01-10 16:30 | Worker 1 pinning 0-11 → 0-9 | Partie des tests RPS | OUI ✓ |

---

## 11. ÉTAT FINAL - CONFIGURATION RESTAURÉE

**Date de restauration:** 2026-01-10 ~18:00 CET

### Vérifications effectuées
- [x] RPS thunderbolt0 = `0000` (original)
- [x] Worker 1 pinning = `0-11` (original)
- [x] FFmpeg command = `taskset -c ... ffmpeg` (sans nice/ionice)
- [x] Schema SQL mis à jour

### Conclusion
Tous les tests d'optimisation ont été abandonnés. La coexistence transferts Thunderbolt / création proxies sera gérée manuellement (pause des workers pendant les transferts).

