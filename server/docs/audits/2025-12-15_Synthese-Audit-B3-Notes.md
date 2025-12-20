# Synthèse Audit B3 Notes - Confrontation Architecture Actuelle

**Date:** 15 décembre 2025
**Contexte:** Analyse du rapport d'audit externe sur les PWA offline-first
**Objectif:** Évaluer notre architecture B3 et définir une feuille de route d'amélioration

---

## 1. RÉSUMÉ EXÉCUTIF

### Verdict Global

| Aspect | Risque Audit | Notre Situation | Action Requise |
|--------|--------------|-----------------|----------------|
| **Éviction iOS 7 jours** | CRITIQUE | VULNÉRABLE | Migration Capacitor recommandée |
| **Storage Pressure iOS** | ÉLEVÉ | VULNÉRABLE | Migration Capacitor recommandée |
| **HTTPS/SSL Local** | MOYEN | RÉSOLU | Reverse proxy existant (comme B1/B2) |
| **Base serveur** | PostgreSQL recommandé | SQLite utilisé | OK pour notre échelle |
| **Protocole Sync** | RxDB recommandé | Custom REST | OK, similaire conceptuellement |
| **GPS Background** | Limité PWA | Limité | Acceptable pour notre usage |

### Conclusion Principale

**L'audit confirme un risque CRITIQUE pour iOS** : notre PWA pure utilisant IndexedDB est vulnérable à l'éviction des données après 7 jours d'inactivité. Ce risque est réel dans le contexte de tournages où les cadreurs peuvent ne pas utiliser l'app pendant plusieurs jours.

**MAIS** plusieurs recommandations du rapport ne s'appliquent pas directement à notre contexte :
- Notre NAS est x86_64 (Intel Celeron J4125), pas ARM
- Notre échelle (< 10 utilisateurs, < 10,000 notes) ne justifie pas PostgreSQL
- Nous avons déjà une infrastructure reverse proxy fonctionnelle

---

## 2. ANALYSE DÉTAILLÉE PAR THÈME

### 2.1 Risque iOS - Éviction des Données (CRITIQUE)

#### Ce que dit l'audit
> "Tout stockage accessible par script (IndexedDB, LocalStorage) est susceptible d'être effacé après 7 jours d'inactivité sur iOS."

#### Notre situation actuelle
- **Stockage:** IndexedDB via Dexie.js
- **Service Worker:** Cache API pour assets
- **Vulnérabilité:** CONFIRMÉE - Nous sommes exposés

#### Scénario de risque concret O-GMIT
```
Jour 1-3: Cadreur utilise l'app intensivement (20 notes créées)
Jour 4-10: Tournage sans prise de notes (installation, déplacements)
Jour 11: Cadreur rouvre l'app pour synchroniser
→ RISQUE: iOS a potentiellement purgé IndexedDB
→ IMPACT: Perte de 20 notes non synchronisées
```

#### Recommandation
**Court terme:** Ajouter un avertissement visible + rappels
**Moyen terme:** Migration vers Capacitor + SQLite natif

---

### 2.2 HTTPS et Certificats SSL (RÉSOLU)

#### Ce que dit l'audit
> "http://192.168.x.x est considéré comme insécurisé. Les PWA nécessitent un Secure Context."

#### Notre situation actuelle
- B1 Backup: Reverse proxy Traefik avec certificats
- B2 Prep: Reverse proxy fonctionnel
- **B3 Notes:** Non configuré (nouveau)

#### Solution existante applicable
Notre infrastructure Traefik permet déjà :
- Certificats auto-signés acceptés par les apps
- URLs en `https://notes.ogmit.local` possibles
- Configuration identique à B1/B2

#### Action requise
Simplement étendre la configuration Traefik existante pour inclure B3.

---

### 2.3 Base de Données Serveur (OK)

#### Ce que dit l'audit
> "PostgreSQL recommandé pour sa fiabilité éprouvée."

#### Notre situation actuelle
- **B1/B2/B3:** SQLite
- **Raison:** Simplicité, pas de service supplémentaire, fichier portable

#### Analyse contextuelle
| Critère | PostgreSQL | SQLite (Notre choix) |
|---------|------------|---------------------|
| Utilisateurs concurrent | > 100 | < 20 (notre cas) |
| Volume données | Millions de lignes | Milliers (notre cas) |
| Complexité déploiement | Élevée | Nulle |
| Backup | Export/Restore | Copie fichier |
| Ressources NAS | ~500MB RAM | Négligeable |

#### Verdict
**SQLite est approprié pour notre échelle.** Migrer vers PostgreSQL ajouterait de la complexité sans bénéfice réel pour < 10 utilisateurs et < 10,000 notes.

---

### 2.4 Moteur de Synchronisation (OK avec améliorations)

#### Ce que dit l'audit
> "RxDB avec protocole Pull/Push basé sur timestamps. Le serveur renvoie les documents modifiés depuis le dernier checkpoint."

#### Notre implémentation actuelle
```python
# Notre API B3 (simplifié)
POST /api/sync
- Client envoie: { notes: [...], device_id, last_sync }
- Serveur répond: { synced_ids: [...], server_time }

POST /api/sync/confirm-archive
- Client confirme réception
- Serveur marque comme archivé
```

#### Comparaison
| Aspect | RxDB (Recommandé) | Notre Implémentation |
|--------|-------------------|---------------------|
| Checkpoints | ✅ Oui | ✅ Oui (last_sync) |
| Idempotence | ✅ Oui | ✅ Oui (UUID) |
| Gestion conflits | Client-side merge | ⚠️ Last-write-wins |
| Retry automatique | ✅ Intégré | ⚠️ Manuel |

#### Améliorations possibles
1. Ajouter gestion de conflits intelligente (merge des notes)
2. Ajouter retry automatique côté client
3. Ajouter endpoint `/pull` séparé pour récupérer les notes modifiées serveur

---

### 2.5 GPS et Géolocalisation (ACCEPTABLE)

#### Ce que dit l'audit
> "Le Background Geolocation consomme de la batterie. PWA n'a pas accès au GPS en arrière-plan sur iOS."

#### Notre situation
- GPS activé uniquement sur le formulaire de note
- Arrêt automatique quand formulaire fermé (corrigé récemment)
- Pas de tracking continu en arrière-plan

#### Verdict
**Notre approche est correcte.** Le GPS n'est nécessaire qu'au moment de la création de la note, pas en continu. La limitation PWA ne nous impacte pas.

---

### 2.6 Découverte de Service mDNS (NON NÉCESSAIRE)

#### Ce que dit l'audit
> "Implémenter mDNS (Bonjour/Avahi) pour découvrir l'IP du NAS automatiquement."

#### Notre contexte
- IP NAS fixe : 192.168.1.200
- Réseau WiFi bivouac : toujours le même SSID
- Configuration une seule fois par appareil

#### Verdict
**mDNS serait du sur-engineering.** Notre réseau est stable et l'IP ne change pas. La découverte automatique n'apporte pas de valeur pour 6 cadreurs qui configurent leur app une fois.

---

## 3. RECOMMANDATIONS PAR PRIORITÉ

### PRIORITÉ 1 : CRITIQUE (< 1 mois)

#### A. Mitigation du risque iOS (immédiat)

**Objectif:** Réduire le risque de perte de données en attendant une migration vers Capacitor

**Actions:**
1. **Avertissement explicite dans la PWA**
   ```
   "⚠️ iOS peut supprimer vos notes après 7 jours sans utilisation.
   Synchronisez régulièrement ou installez l'app sur l'écran d'accueil."
   ```

2. **Bouton "Exporter mes notes" (JSON/CSV)**
   - Permet un backup manuel sur iCloud/Files
   - Récupérable même si IndexedDB est purgé

3. **Notification locale de rappel**
   - Si > 3 jours sans ouverture, rappeler d'ouvrir l'app
   - (Note: limité sur PWA, mais possible avec Notification API)

4. **Ajout "Sur l'écran d'accueil" obligatoire**
   - Guide pas-à-pas pour iOS
   - Vérification au premier lancement

#### B. Configuration HTTPS pour B3

**Objectif:** Sécuriser les communications et éviter les problèmes de Secure Context

**Actions:**
1. Ajouter B3 au reverse proxy Traefik existant
2. Créer entrée DNS locale `notes.ogmit.local`
3. Configurer certificat (auto-signé ou Let's Encrypt si possible)

---

### PRIORITÉ 2 : HAUTE (1-3 mois)

#### C. Migration vers Capacitor

**Objectif:** Éliminer définitivement le risque d'éviction iOS

**Stratégie:**
1. **Wrapper l'existant** - Notre HTML/CSS/JS actuel fonctionne tel quel dans Capacitor
2. **Remplacer Dexie par SQLite natif** - Plugin `@capacitor-community/sqlite`
3. **Conserver l'API REST** - Pas de changement backend
4. **Distribution:** APK Android direct, TestFlight pour iOS

**Effort estimé:** 2-3 jours de développement

**Bénéfices:**
- Stockage SQLite sanctuarisé (jamais purgé par iOS)
- Accès Background Fetch pour sync automatique
- Possibilité future de Background Geolocation
- Même codebase UI

#### D. Amélioration du protocole de sync

**Actions:**
1. Ajouter endpoint `GET /api/notes/pull?since=timestamp`
2. Implémenter retry automatique (3 tentatives avec backoff)
3. Ajouter détection de conflits (timestamp serveur vs client)
4. Option de merge intelligent pour les notes

---

### PRIORITÉ 3 : MOYENNE (3-6 mois)

#### E. Fonctionnalités avancées (si migration Capacitor)

1. **Background Sync** - Sync automatique quand WiFi détecté
2. **Background Geolocation** - Tracking continu optionnel
3. **Live Update** - Mise à jour de l'app sans App Store
4. **Chiffrement SQLCipher** - Si données sensibles

---

## 4. FEUILLE DE ROUTE PROPOSÉE

```
PHASE 1 - Sécurisation Immédiate (Décembre 2025)
├── [1.1] Avertissement iOS dans PWA
├── [1.2] Bouton export JSON
├── [1.3] Configuration HTTPS via Traefik
└── [1.4] Guide installation écran d'accueil

PHASE 2 - Migration Capacitor (Janvier 2026)
├── [2.1] Setup projet Capacitor
├── [2.2] Intégration code existant
├── [2.3] Migration Dexie → SQLite natif
├── [2.4] Tests iOS/Android
└── [2.5] Distribution TestFlight/APK

PHASE 3 - Optimisations (Février 2026)
├── [3.1] Background Sync
├── [3.2] Amélioration protocole sync
└── [3.3] Retry automatique
```

---

## 5. CE QUI NE CHANGE PAS

L'audit valide plusieurs de nos choix :

| Élément | Notre Choix | Statut |
|---------|-------------|--------|
| Backend Python/FastAPI | ✅ | Recommandé par l'audit |
| Déploiement Docker | ✅ | Recommandé par l'audit |
| UUID pour clés primaires | ✅ | Recommandé par l'audit |
| Sync manuel (bouton) | ✅ | Acceptable pour notre contexte |
| GPS à la demande | ✅ | Plus économe en batterie |
| SQLite serveur | ✅ | Adapté à notre échelle |

---

## 6. CONCLUSION

Le rapport d'audit externe apporte une **alerte légitime sur le risque iOS** que nous devons adresser. Cependant, plusieurs recommandations sont **surdimensionnées** pour notre contexte (PostgreSQL, mDNS, RxDB complet).

**Action prioritaire:** Implémenter les mitigations immédiates (avertissements, export) puis planifier la migration Capacitor pour Q1 2026.

**Risque résiduel accepté:** En attendant Capacitor, les cadreurs iOS doivent :
1. Installer l'app sur l'écran d'accueil
2. Ouvrir l'app au moins tous les 5 jours
3. Synchroniser dès que possible au bivouac

---

*Document rédigé le 15/12/2025 - À réviser après implémentation des recommandations*
