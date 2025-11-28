# Estimation de charge O-GMIT - Production 8 jours

**Version:** 1.0
**Date:** 2025-11-28
**Contexte:** Estimation pour un événement de 8 jours avec cadreurs professionnels et invités

---

## 1. Données de référence

### Test de performance réalisé
| Métrique | Valeur |
|----------|--------|
| Fichiers | 1 471 |
| Volume | 194,25 Go |
| Temps transfert | 15 min 03 sec |
| **Débit moyen** | **215 Mo/s** |

> Carte SD classique via Agent macOS sur réseau local.

---

## 2. Infrastructure serveur

### Réseau
| Interface | Technologie | Débit théorique | Usage prévu |
|-----------|-------------|-----------------|-------------|
| Interface 1 | Thunderbolt 4 | 40 Gbps | Agents macOS (cadreurs) |
| Interface 2 | Thunderbolt 4 | 40 Gbps | Agents macOS (cadreurs) |
| Interface 3 | 10 GbE | 10 Gbps | Backup / Admin |
| Interface 4 | 10 GbE | 10 Gbps | Routeur WiFi (invités PWA) |

**Débit total disponible :** 100 Gbps (théorique), ~60 Gbps (pratique avec overhead)

### Stockage HDD (données)
| Paramètre | Valeur |
|-----------|--------|
| Configuration | RAID 5 |
| Nombre de disques | 5 × HDD 28 To |
| Capacité brute constructeur | 140 To |
| Capacité réelle par disque (×0.909) | 25,45 To |
| Capacité totale réelle | 127,27 To |
| Capacité utilisable RAID 5 (n-1) | **101,82 To** |
| Marge recommandée (80%) | **~81 To utilisables** |

> Note : 1 To constructeur = 1 000 000 000 000 octets = 0,909 Tio réel

### Cache SSD
| Paramètre | Valeur |
|-----------|--------|
| Configuration | RAID 5 |
| Nombre de SSD | 6 × 4 To |
| Capacité brute constructeur | 24 To |
| Capacité réelle par SSD (×0.909) | 3,64 To |
| Capacité totale réelle | 21,82 To |
| Capacité utilisable RAID 5 (n-1) | **18,18 To** |

> Le cache SSD accélère les écritures et absorbe les pics de charge.

---

## 3. Profils d'utilisateurs

### Cadreurs officiels (Agent macOS)
| Paramètre | Fourchette basse | Fourchette haute |
|-----------|------------------|------------------|
| Nombre de cadreurs | 6 | 6 |
| Cartes par cadreur/jour | 2 | 2 |
| **Cartes par jour** | **12** | **12** |
| Fichiers par carte | 2 500 | 10 000 |
| Volume par carte | 250 Go | 1 To |
| Débit transfert | 215 Mo/s | 215 Mo/s |

### Invités (Agent Web / PWA)
| Paramètre | Fourchette basse | Fourchette haute |
|-----------|------------------|------------------|
| Nombre d'invités/jour | 5 | 15 |
| Cartes par invité | 1 | 1 |
| **Cartes par jour** | **5** | **15** |
| Fichiers par carte | 1 000 | 1 000 |
| Volume par carte | 100 Go | 100 Go |
| Débit transfert (WiFi, ~2x plus lent) | ~107 Mo/s | ~107 Mo/s |

---

## 4. Calculs de charge par jour

### Cadreurs officiels

#### Fourchette basse (cartes 250 Go)
| Métrique | Calcul | Résultat |
|----------|--------|----------|
| Cartes | 6 × 2 | 12 cartes |
| Fichiers | 12 × 2 500 | **30 000 fichiers** |
| Volume | 12 × 250 Go | **3 To** |
| Temps par carte | (250 / 194,25) × 15 min | 19,3 min |
| Temps total (séquentiel) | 12 × 19,3 min | **3h 52min** |

#### Fourchette haute (cartes 1 To)
| Métrique | Calcul | Résultat |
|----------|--------|----------|
| Cartes | 6 × 2 | 12 cartes |
| Fichiers | 12 × 10 000 | **120 000 fichiers** |
| Volume | 12 × 1 To | **12 To** |
| Temps par carte | (1000 / 194,25) × 15 min | 77,2 min |
| Temps total (séquentiel) | 12 × 77,2 min | **15h 27min** |

### Invités (Agent Web)

#### Fourchette basse (5 invités)
| Métrique | Calcul | Résultat |
|----------|--------|----------|
| Cartes | 5 × 1 | 5 cartes |
| Fichiers | 5 × 1 000 | **5 000 fichiers** |
| Volume | 5 × 100 Go | **500 Go** |
| Temps par carte (×2 lenteur WiFi) | (100 / 194,25) × 15 × 2 | 15,4 min |
| Temps total (séquentiel) | 5 × 15,4 min | **1h 17min** |

#### Fourchette haute (15 invités)
| Métrique | Calcul | Résultat |
|----------|--------|----------|
| Cartes | 15 × 1 | 15 cartes |
| Fichiers | 15 × 1 000 | **15 000 fichiers** |
| Volume | 15 × 100 Go | **1,5 To** |
| Temps par carte (×2 lenteur WiFi) | (100 / 194,25) × 15 × 2 | 15,4 min |
| Temps total (séquentiel) | 15 × 15,4 min | **3h 51min** |

### Totaux par jour

| Métrique | Fourchette basse | Fourchette haute |
|----------|------------------|------------------|
| **Cartes** | 17 | 27 |
| **Fichiers** | 35 000 | 135 000 |
| **Volume** | 3,5 To | 13,5 To |
| **Temps séquentiel** | 5h 09min | 19h 18min |

---

## 5. Temps de transfert avec parallélisation

### Hypothèses
- 4 à 6 transferts simultanés sans saturer le réseau
- Cadreurs sur Thunderbolt (40 Gbps par interface)
- Invités sur WiFi via 10 GbE (interface dédiée)

### Calcul du temps parallélisé

#### Fourchette basse
| Scénario | Calcul | Temps réel |
|----------|--------|------------|
| 4 transferts parallèles | 5h 09min / 4 | **~1h 17min** |
| 6 transferts parallèles | 5h 09min / 6 | **~52 min** |

#### Fourchette haute
| Scénario | Calcul | Temps réel |
|----------|--------|------------|
| 4 transferts parallèles | 19h 18min / 4 | **~4h 50min** |
| 6 transferts parallèles | 19h 18min / 6 | **~3h 13min** |

---

## 6. Charge totale sur 8 jours

| Métrique | Fourchette basse | Fourchette haute |
|----------|------------------|------------------|
| **Cartes totales** | 136 | 216 |
| **Fichiers totaux** | 280 000 | 1 080 000 |
| **Volume total** | 28 To | 108 To |

### Vérification stockage

| Scénario | Volume requis | Stockage disponible (81 To) | Statut |
|----------|---------------|----------------------------|--------|
| Fourchette basse | 28 To | 81 To | ✅ OK (35% utilisé) |
| Fourchette haute | 108 To | 81 To | ❌ **INSUFFISANT** |
| Fourchette moyenne | 68 To | 81 To | ✅ OK (84% utilisé) |

> **ATTENTION :** En fourchette haute, le stockage est insuffisant de 27 To.

---

## 7. Mémoire et index SQLite

### Taille estimée par fichier dans `files_index.db`
| Champ | Taille estimée |
|-------|----------------|
| path (VARCHAR ~100) | 100 bytes |
| xxhash64 (VARCHAR 16) | 16 bytes |
| size (BIGINT) | 8 bytes |
| mtime (FLOAT) | 8 bytes |
| card_id (VARCHAR 50) | 50 bytes |
| project_name (VARCHAR 50) | 50 bytes |
| metadata JSON | ~50 bytes |
| **Total par fichier** | **~280 bytes** |

### Taille de la base de données

| Fichiers | Calcul | Taille DB |
|----------|--------|-----------|
| 280 000 (fourchette basse) | 280 000 × 280 bytes | **~75 Mo** |
| 1 080 000 (fourchette haute) | 1 080 000 × 280 bytes | **~290 Mo** |

### Mémoire RAM API

| Composant | Taille estimée |
|-----------|----------------|
| Manifeste en mémoire (1 carte) | ~2,8 Mo (10 000 fichiers × 280 bytes) |
| 6 transferts parallèles | ~17 Mo |
| State.json en cache | ~1 Mo |
| Cartes disponibles | ~100 Ko |
| Overhead Python/FastAPI | ~50 Mo |
| **Total RAM estimé** | **< 100 Mo** |

---

## 8. Analyse réseau

### Débit par type de transfert
| Source | Débit unitaire | Débit bits |
|--------|----------------|------------|
| Agent macOS (Thunderbolt) | 215 Mo/s | 1,72 Gbps |
| Agent Web (WiFi → 10 GbE) | 107 Mo/s | 0,86 Gbps |

### Scénarios de charge réseau

#### 4 transferts parallèles (2 macOS + 2 Web)
| Interface | Charge | Disponible | Utilisation |
|-----------|--------|------------|-------------|
| Thunderbolt (2 × macOS) | 3,44 Gbps | 40 Gbps | 8,6% |
| 10 GbE WiFi (2 × Web) | 1,72 Gbps | 10 Gbps | 17,2% |

#### 6 transferts parallèles (4 macOS + 2 Web)
| Interface | Charge | Disponible | Utilisation |
|-----------|--------|------------|-------------|
| Thunderbolt (4 × macOS) | 6,88 Gbps | 80 Gbps (2 interfaces) | 8,6% |
| 10 GbE WiFi (2 × Web) | 1,72 Gbps | 10 Gbps | 17,2% |

#### 8 transferts parallèles (6 macOS + 2 Web)
| Interface | Charge | Disponible | Utilisation |
|-----------|--------|------------|-------------|
| Thunderbolt (6 × macOS) | 10,32 Gbps | 80 Gbps | 12,9% |
| 10 GbE WiFi (2 × Web) | 1,72 Gbps | 10 Gbps | 17,2% |

> **Conclusion :** Le réseau n'est PAS le goulot d'étranglement. La limite sera la vitesse des cartes SD.

---

## 9. Goulots d'étranglement potentiels

### Analyse par composant

| Composant | Limite théorique | Charge max estimée | Statut |
|-----------|------------------|-------------------|--------|
| CPU | Négligeable (hash rapide) | < 5% | ✅ OK |
| RAM | ~100 Mo | Serveur moderne > 8 Go | ✅ OK |
| Réseau Thunderbolt | 80 Gbps | 10 Gbps max | ✅ OK |
| Réseau WiFi | 10 Gbps | 2 Gbps max | ✅ OK |
| SQLite | Millions de lignes OK | 1M fichiers | ✅ OK |
| **Stockage HDD** | 81 To | 28-108 To | ⚠️ **ATTENTION** |
| Cache SSD | 18 To | Burst d'écriture | ✅ OK |

### Le vrai goulot : Vitesse des cartes SD
- Carte SD classique : 90-100 Mo/s en lecture
- Carte SD UHS-II : 250-300 Mo/s en lecture
- Carte CFexpress : 1000-1700 Mo/s en lecture

> Le débit observé (215 Mo/s) suggère des cartes UHS-II ou agrégation.

---

## 10. Recommandations

### Stockage

| Priorité | Recommandation |
|----------|----------------|
| ⚠️ **CRITIQUE** | En fourchette haute, prévoir 30 To de stockage supplémentaire |
| 🔶 IMPORTANT | Surveiller l'espace disque quotidiennement |
| 🔷 CONSEILLÉ | Prévoir un plan de purge/archivage après l'événement |

### Réseau

| Priorité | Recommandation |
|----------|----------------|
| ✅ OK | Infrastructure réseau largement suffisante |
| 🔷 CONSEILLÉ | Dédier l'interface 10 GbE #4 au WiFi invités |
| 🔷 CONSEILLÉ | Répartir les 6 cadreurs sur les 2 interfaces Thunderbolt |

### Parallélisation

| Priorité | Recommandation |
|----------|----------------|
| ✅ RECOMMANDÉ | 4 à 6 transferts parallèles optimal |
| 🔷 CONSEILLÉ | Jusqu'à 8 transferts possibles sans problème réseau |
| ⚠️ ATTENTION | Au-delà de 8, surveiller les I/O disque |

### Monitoring

| Métrique | Seuil d'alerte | Action |
|----------|----------------|--------|
| Espace disque | < 20% libre | Archiver les anciennes données |
| Temps transfert/jour | > 5h | Vérifier les cartes SD lentes |
| files_index.db | > 500 Mo | Optimiser / Vacuum |
| Transferts échoués | > 5% | Vérifier réseau WiFi |

### Backup

| Élément | Fréquence | Taille estimée |
|---------|-----------|----------------|
| files_index.db | Quotidien | 75-290 Mo |
| state.json | Quotidien | < 1 Mo |
| cards_index.json | Quotidien | < 5 Mo |

---

## 11. Tableau récapitulatif

### Par jour

| Métrique | Fourchette basse | Moyenne | Fourchette haute |
|----------|------------------|---------|------------------|
| Cartes | 17 | 22 | 27 |
| Fichiers | 35 000 | 85 000 | 135 000 |
| Volume | 3,5 To | 8,5 To | 13,5 To |
| Temps (6 parallèles) | 52 min | 2h | 3h 13min |

### Total 8 jours

| Métrique | Fourchette basse | Moyenne | Fourchette haute |
|----------|------------------|---------|------------------|
| Cartes | 136 | 176 | 216 |
| Fichiers | 280 000 | 680 000 | 1 080 000 |
| Volume | 28 To | 68 To | 108 To |
| Stockage OK ? | ✅ (35%) | ✅ (84%) | ❌ (+27 To requis) |
| Taille SQLite | 75 Mo | 182 Mo | 290 Mo |

---

## 12. Conclusion

### Points forts
- ✅ Infrastructure réseau largement dimensionnée (Thunderbolt + 10 GbE)
- ✅ Cache SSD absorbe les pics d'écriture
- ✅ SQLite performant pour 1M+ fichiers
- ✅ RAM/CPU négligeables

### Points d'attention
- ⚠️ **Stockage limite en fourchette haute** : 81 To disponibles vs 108 To requis
- ⚠️ Prévoir un plan B si les cadreurs filment plus que prévu

### Recommandation finale
> Pour un événement de 8 jours avec 6 cadreurs et 5-15 invités/jour, l'infrastructure est **adaptée en fourchette basse à moyenne**. En fourchette haute, prévoir **30 To de stockage supplémentaire** ou un plan d'archivage quotidien.
