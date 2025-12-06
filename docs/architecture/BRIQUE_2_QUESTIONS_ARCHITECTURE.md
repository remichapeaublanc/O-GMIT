# Brique 2 - Questions d'Architecture

**Date** : 6 décembre 2025
**Objectif** : Affiner les choix d'architecture avant implémentation

---

## Instructions

Pour chaque question, **remplace `[ ]` par `[x]`** pour indiquer ton choix, ou ajoute ta réponse dans la section "Réponse libre" si proposée.

---

## 1. Déclenchement et workflow

### Q1.1 - Comment déclencher la préparation des rushes ?

- [ ] **Automatique** : Dès qu'un backup Brique 1 passe en `VERIFIED_OK`
- [ ] **Manuel** : Bouton dans le Dashboard pour lancer sur demande
- [ ] **Les deux** : Auto par défaut, avec possibilité de relancer manuellement

### Q1.2 - Pour les proxies, quel mode de génération ?

- [ ] **Batch nocturne planifié** : Ex: tous les soirs à 22h, traite tout ce qui est nouveau
- [ ] **À la demande** : Bouton "Générer les proxies maintenant"
- [ ] **Hybride** : Les deux options disponibles

**Remarques libres :**
```
(écris ici si tu as des précisions)
```

---

## 2. Gestion des doublons

### Q2.1 - Quand un doublon exact est détecté (même hash), que faire ?

- [ ] **Ignorer silencieusement** : Ne pas l'indexer du tout
- [ ] **Indexer mais marquer** : L'ajouter à la base avec flag `is_duplicate=true`
- [ ] **Alerter l'utilisateur** : Notification dans le Dashboard pour décision

### Q2.2 - Pour les fichiers avec le même nom mais contenu différent (ex: deux `C0001.MP4` de cartes différentes), comment les distinguer ?

- [ ] Préfixe avec le nom de la carte source (ex: `DJI_01_C0001.MP4`)
- [ ] Préfixe avec un numéro séquentiel global (ex: `001_C0001.MP4`, `002_C0001.MP4`)
- [ ] Suffixe avec une partie du hash (ex: `C0001_a3f2b1.MP4`)
- [ ] Autre (précise ci-dessous)

**Remarques libres :**
```
(écris ici si tu as des précisions)
```

---

## 3. Organisation des fichiers

### Q3.1 - Pour le calcul des "DAY_01, DAY_02...", comment déterminer le premier jour ?

- [ ] **Premier jour de tournage** : Le plus ancien `shoot_date` du projet
- [ ] **Date définie manuellement** : À la création du projet
- [ ] **Configurable par projet**

### Q3.2 - Où créer la structure monteur (symlinks) ?

- [ ] `/volume1/O-GMIT_Data/{PROJECT}/EDIT/` (à côté des RUSHES)
- [ ] `/volume1/EDIT/{PROJECT}/` (dossier séparé, même niveau que O-GMIT_Data)
- [ ] Configurable via settings

### Q3.3 - Les proxies doivent-ils suivre la même structure que les symlinks ?

- [ ] **Miroir parfait** : Même arborescence exacte
- [ ] **Structure simplifiée** : Ex: tous les proxies à plat par jour
- [ ] **Configurable**

**Remarques libres :**
```
(écris ici si tu as des précisions)
```

---

## 4. Métadonnées et base de données

### Q4.1 - Pouvoir éditer manuellement certaines métadonnées depuis le Dashboard ?

- [ ] **Oui** : Corriger un cadreur, ajouter une note, etc.
- [ ] **Non** : Lecture seule, les métadonnées viennent uniquement des sources automatiques

### Q4.2 - Conserver un historique des modifications de métadonnées ?

- [ ] **Oui** : Audit trail complet (qui a modifié quoi et quand)
- [ ] **Non** : Juste la valeur courante

### Q4.3 - Pour les métadonnées incertaines (conflit entre sources), comment les présenter ?

- [ ] **Warning visuel** dans le Dashboard avec les deux valeurs
- [ ] **Log seulement** : Pas d'affichage spécial, on prend la valeur prioritaire
- [ ] **Validation utilisateur** : Demander de choisir avant de continuer

**Remarques libres :**
```
(écris ici si tu as des précisions)
```

---

## 5. Proxy Factory - Choix techniques

### Q5.1 - Si un rush est en format vertical (9:16, story Instagram), comment gérer ?

- [ ] **Conserver le ratio** : Proxy en 720x1280 (vertical)
- [ ] **Pivoter** : Forcer en horizontal
- [ ] **Ignorer** : Ne pas générer de proxy pour ces fichiers

### Q5.2 - Pour les formats RAW (RED R3D, BRAW) qui ne peuvent pas utiliser QSV :

- [ ] **Transcoder en CPU** : Plus lent (~5x) mais fonctionnel
- [ ] **Ignorer et signaler** : Ne pas générer de proxy, juste un warning
- [ ] **Queue séparée basse priorité** : Les traiter après les autres, la nuit

### Q5.3 - En cas d'échec de transcodage, combien de retries automatiques ?

- [ ] **0** : Signaler immédiatement, pas de retry
- [ ] **1-2 retries** : Retenter automatiquement
- [ ] **Configurable** : Paramètre dans les settings

### Q5.4 - Générer une miniature/thumbnail en plus du proxy ?

- [ ] **Oui, première frame** : JPEG de la frame 0
- [ ] **Oui, frame à 10%** : Évite les noirs de début
- [ ] **Oui, plusieurs frames** : Mosaïque ou timeline visuelle
- [ ] **Non** : Pas nécessaire

**Remarques libres :**
```
(écris ici si tu as des précisions)
```

---

## 6. Performance et ressources

### Q6.1 - Limiter l'impact des proxies sur les autres services ?

- [ ] **Non** : Priorité aux proxies (surtout si batch nocturne)
- [ ] **Oui** : Limiter à ~50% des ressources pour ne pas impacter les backups
- [ ] **Configurable** : Selon l'heure (nuit = 100%, jour = 50%)

### Q6.2 - Alertes en cas de problème ?

- [ ] **Email** : Quand un batch échoue
- [ ] **Dashboard uniquement** : Notification visuelle
- [ ] **Les deux** : Email + Dashboard

**Remarques libres :**
```
(écris ici si tu as des précisions)
```

---

## 7. Intégration future (Briques 3 et 4)

### Q7.1 - Comment la Brique 3 (Operators Notes) devra lier les notes aux rushes ?

- [ ] **Par ID unique** : Référence directe à l'UUID du rush
- [ ] **Par timecode + date + cadreur** : Matching intelligent
- [ ] **Les deux** : ID si précis, matching sinon
- [ ] **À définir plus tard**

### Q7.2 - Quels exports seraient utiles pour la Brique 4 (Editor Assistant) ?

- [ ] CSV des métadonnées
- [ ] XML FCP7 des clips
- [ ] JSON structuré
- [ ] EDL (Edit Decision List)
- [ ] Tous les formats ci-dessus
- [ ] **À définir plus tard**

**Remarques libres :**
```
(écris ici si tu as des précisions)
```

---

## 8. Interface utilisateur

### Q8.1 - Granularité du monitoring des proxies dans le Dashboard ?

- [ ] **Global seulement** : X/Y terminés, temps restant estimé
- [ ] **Par fichier** : Voir chaque proxy en cours avec sa progression
- [ ] **Les deux** : Vue globale par défaut, détails sur demande

### Q8.2 - Prévisualisation des rushes dans le Dashboard ?

- [ ] **Non** : Juste les métadonnées textuelles
- [ ] **Miniature statique** : Image thumbnail
- [ ] **Lecture vidéo intégrée** : Player dans le Dashboard (plus complexe)

**Remarques libres :**
```
(écris ici si tu as des précisions)
```

---

## 9. Questions ouvertes

### Q9.1 - Y a-t-il des caméras/formats spécifiques que tu utilises souvent et qu'il faut absolument supporter ?

```
(liste tes caméras/formats ici)
```

### Q9.2 - As-tu des contraintes particulières sur le NAS Synology (espace disque, autres services qui tournent) ?

```
(précisions ici)
```

### Q9.3 - Autres remarques, idées ou contraintes à prendre en compte ?

```
(tout ce qui te semble important)
```

---

## Récapitulatif

Une fois que tu as répondu, **sauvegarde le fichier** et dis-moi. Je lirai tes réponses et mettrai à jour l'architecture en conséquence.

---

*Document généré le 6 décembre 2025*
