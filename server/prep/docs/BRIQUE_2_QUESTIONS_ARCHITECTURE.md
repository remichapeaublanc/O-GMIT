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
- [X] **Les deux** : Auto par défaut, avec possibilité de relancer manuellement : il est très important que les deux fonctions soient possibles, car dans le cas idéale la préparation des rushs se fait même pendant que la brique 1 est toujours en train  de sauvegarder des rsush pour parrléliser et gagner du temps (je pense qu'il est plus sage de faire un mécanisme où la préparation des ruushs se fasse à chaque fois qu'une tâche de sauvegarder est noté en statut `VERIFIED_OK`, et que la brique 1 puisse continuer de traiter d'autres sauvegardes, pendant que la brique 2 commence à la préparation et notamment la création des proxies qui va être très longue. Par contre si jamais la brique 1 venait à crasher ou autre problème, il est important que notre brique 2 ait la possibilité de scanner les dossiers pour découvrir elle même manuellement quels sont les nouveaux dossiers non traité, et ainsi lancer une préparation manuelle des rushs, ou semi-automatique, c'est à dire soit la brique 1 lui dit `VERIFIED_OK` tu peux traiter cette sauvegarde, soit la brique 2 fait un scanne toutes les 10 minutes des nouveaux dossiers, soit l'utilisateur fait un clic sur un bouton pour lancer un batch manuel. Attention, l'approche hybride du scan automatique pourrait être dangereuse, car il ne sait pas si le nouveau dossier découvert est une sauvegarde en cours ou finie.)

### Q1.2 - Pour les proxies, quel mode de génération ?

- [ ] **Batch nocturne planifié** : Ex: tous les soirs à 22h, traite tout ce qui est nouveau
- [ ] **À la demande** : Bouton "Générer les proxies maintenant"
- [X] **Hybride** : Les deux options disponibles : comme expliqué pour la Q1.1 je pense qu'il est important que les deux fonctionnements soit possibles.

**Remarques libres :**
```
(écris ici si tu as des précisions)
```

---

## 2. Gestion des doublons

### Q2.1 - Quand un doublon exact est détecté (même hash), que faire ?

- [ ] **Ignorer silencieusement** : Ne pas l'indexer du tout
- [X] **Indexer mais marquer** : L'ajouter à la base avec flag `is_duplicate=true` : étant donné que nos deux points critiques sont l'espace disponible et le temps de calcul des proxies, il ne faut surtout pas générer des proxies inutiles, ce serait une perte d'espace et de temps. Par contre, si jamais le système se trompe et que c'était un doublon faux positif, alors il faut indiquer à l'utilisateur qu'on a pas créé de proxy pour ce rush là, mais qu'il peut forcer le système pour en créer un, si jamais c'était un faux doublon.
- [ ] **Alerter l'utilisateur** : Notification dans le Dashboard pour décision

### Q2.2 - Pour les fichiers avec le même nom mais contenu différent (ex: deux `C0001.MP4` de cartes différentes), comment les distinguer ?

- [ ] Préfixe avec le nom de la carte source (ex: `DJI_01_C0001.MP4`)
- [ ] Préfixe avec un numéro séquentiel global (ex: `001_C0001.MP4`, `002_C0001.MP4`)
- [ ] Suffixe avec une partie du hash (ex: `C0001_a3f2b1.MP4`)
- [X] Autre (précise ci-dessous) : Alors en effet c'est un cas complexe, et peux être que la bonne méthode c'est d'avoir différentes options pour l'utilisateur, soit dans l'interface, soit dans un fichier de config. Car premièrement il faut respecter la règle ultime: ON TE TOUCHE JAMAIS AUX RUSHS ORIGINAUX, seulement de la lecture sur ces fichiers, qu'ils aient le même nom ou pas. Par contre pour les proxies, on pourrait envisager de leur donner des noms différents, mais alors ce serait le logiciel de montage qui ne va pas aimer. Je vais faire une recherche complémentaire sur comment les 3 gros logiciels de montages gèrent leurs proxies, et les chemins, pour ensuite retrouver automatiquement les rushs originaux à partir des proxies. En tout cas en à apriori, je pense qu'il faut absolument respecter la structure de dossier des rushs originaux (ou simlink qu'on a créé) déjà pour éviter des doublons (deux fichiers au nom identique, certes mais dans des dossiers différents). Mais ensuite il faut attendre mon rapport de recherche pour savoir comment se comporter. C'est un point d'attention important à noter pour plus tard.

**Remarques libres :**
```
(écris ici si tu as des précisions)
```

---

## 3. Organisation des fichiers

### Q3.1 - Pour le calcul des "DAY_01, DAY_02...", comment déterminer le premier jour ?

- [ ] **Premier jour de tournage** : Le plus ancien `shoot_date` du projet
- [ ] **Date définie manuellement** : À la création du projet
- [X] **Configurable par projet** : Alors oui idéalement cela devrait être configurable, car de manière générale j'aimerais que l'utilisateur puisse décider de comment sont ranger ses rushs pour le montage, car chaque monteur a ses habitudes ou préférence de travail. Mais par contre il faut gérer la problématique : Si un rushs à été sauvegardé le jour X, alors que les métadonnées nous disent qu'il a été filmé le jour Y ? Que faire ? Pour l'instant je n'ai pas la réponse, mais il faudra y réfléchir dans la gestion des métadonnées. En apriori je dirais qu'il faut croire les informations rentré à la sauvegarde manuellement, car parfoisles caméra perdent la date et l'heure, et donc mettent des dates abérantes.

### Q3.2 - Où créer la structure monteur (symlinks) ?

- [ ] `/volume1/O-GMIT_Data/{PROJECT}/EDIT/` (à côté des RUSHES)
- [ ] `/volume1/EDIT/{PROJECT}/` (dossier séparé, même niveau que O-GMIT_Data)
- [X] Configurable via settings : moi j'aimerais plutôt "`/volume1/{PROJECT}/EDIT/`" à côté de "`/volume1/{PROJECT}/RUSHES/`" mais une configuration est nécessaire pour que l'utilisateur ai la main sur la structure.

### Q3.3 - Les proxies doivent-ils suivre la même structure que les symlinks ?

- [X] **Miroir parfait** : Même arborescence exacte : on va attendre le rapport de recherche sur comment les gros logiciels de montage gèrent leurs proxies, mais je pense qu'il est préférable d'avoir un miroir parfait.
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
- [X] **Non** : Lecture seule, les métadonnées viennent uniquement des sources automatiques : les métadonnées sont déjà modifiables dans la sauvegarde, mais en cas de problèmes (deux métadonnées contradictoires, ou absence d'une métadonnée, il serait intéressant de pouvoir les modifier par lots, et non pas fichier par fichiers)

### Q4.2 - Conserver un historique des modifications de métadonnées ?

- [X] **Oui** : Audit trail complet (qui a modifié quoi et quand)
- [ ] **Non** : Juste la valeur courante

### Q4.3 - Pour les métadonnées incertaines (conflit entre sources), comment les présenter ?

- [ ] **Warning visuel** dans le Dashboard avec les deux valeurs
- [ ] **Log seulement** : Pas d'affichage spécial, on prend la valeur prioritaire
- [X] **Validation utilisateur** : Demander de choisir avant de continuer : peux être qu'une approche hybride serait possible, le système décide ce qui lui parait le plus pertinant, mais averti l'utilisateur qu'il a fait tel ou tel choix sur ces sauvegardes là qui n'avaient pas les bonne métadonnées, et laisse l'utilisateur corriger ce choix par lots si cela ne lui convient pas ?

**Remarques libres :**
```
(écris ici si tu as des précisions)
```

---

## 5. Proxy Factory - Choix techniques

### Q5.1 - Si un rush est en format vertical (9:16, story Instagram), comment gérer ?

- [X] **Conserver le ratio** : Proxy en 720x1280 (vertical) : toute information qui peux être conserver, mis à la part évidemment la résolution et la compression, doit être conserver (par exemple un fichier en 8 bit, ne doit pas être converti en 10 bit, cela serait inutile et chronophage, par contre un fichier en 10 bit doit bien être converti en 10 bits, idem pour les résolutions, les profils de couleur, etc.)
- [ ] **Pivoter** : Forcer en horizontal
- [ ] **Ignorer** : Ne pas générer de proxy pour ces fichiers

### Q5.2 - Pour les formats RAW (RED R3D, BRAW) qui ne peuvent pas utiliser QSV :

- [ ] **Transcoder en CPU** : Plus lent (~5x) mais fonctionnel
- [ ] **Ignorer et signaler** : Ne pas générer de proxy, juste un warning
- [X] **Queue séparée basse priorité** : Les traiter après les autres, la nuit

### Q5.3 - En cas d'échec de transcodage, combien de retries automatiques ?

- [ ] **0** : Signaler immédiatement, pas de retry
- [ ] **1-2 retries** : Retenter automatiquement
- [X] **Configurable** : Paramètre dans les settings

### Q5.4 - Générer une miniature/thumbnail en plus du proxy ?

- [ ] **Oui, première frame** : JPEG de la frame 0
- [ ] **Oui, frame à 10%** : Évite les noirs de début
- [ ] **Oui, plusieurs frames** : Mosaïque ou timeline visuelle
- [X] **Non** : Pas nécessaire

**Remarques libres :**
```
(écris ici si tu as des précisions)
```

---

## 6. Performance et ressources

### Q6.1 - Limiter l'impact des proxies sur les autres services ?

- [ ] **Non** : Priorité aux proxies (surtout si batch nocturne)
- [ ] **Oui** : Limiter à ~50% des ressources pour ne pas impacter les backups
- [X] **Configurable** : Selon l'heure (nuit = 100%, jour = 50%)

### Q6.2 - Alertes en cas de problème ?

- [ ] **Email** : Quand un batch échoue
- [ ] **Dashboard uniquement** : Notification visuelle
- [X] **Les deux** : Email + Dashboard : idéalement les deux, mais pour notre projet de production l'application ne sera pas connecté à internet, donc pas d'email possible. Par contre dans le future c'est une bonne idée. Cependant j'en profite pour préciser que notre application doit fonctionner 100% off-line, aucun accès extérieur ou internet. Donc tout les programmes ou librairies qu'on a besoin devront être présent en local sur le serveur. AUCUN ACCES EXTERIEUR.

**Remarques libres :**
```
(écris ici si tu as des précisions)
```

---

## 7. Intégration future (Briques 3 et 4)

### Q7.1 - Comment la Brique 3 (Operators Notes) devra lier les notes aux rushes ?

- [ ] **Par ID unique** : Référence directe à l'UUID du rush
- [X] **Par timecode + date + cadreur** : Matching intelligent : idéalement un matching intélligent, mais je pense de manière globale qu'il faut mieux faire matcher les notes des cadreurs à des ensembles de rushs (carte mémoire sauvegardée en brique 1), plutôt qu'à des rushs simples, ce qui serait plus complexe et peut-être imprécis. Si on a une temps, date ou timecode approximatif, alors le monteur aura déjà sa note et saura globalement ou trouver son action dans les rushs.
- [ ] **Les deux** : ID si précis, matching sinon
- [ ] **À définir plus tard**

### Q7.2 - Quels exports seraient utiles pour la Brique 4 (Editor Assistant) ?

- [ ] CSV des métadonnées
- [ ] XML FCP7 des clips
- [ ] JSON structuré
- [ ] EDL (Edit Decision List)
- [ ] Tous les formats ci-dessus
- [X] **À définir plus tard** : j'aurais dit à priori JSON, car facile à manipuler par une machine, mais aussi un humain. Mais honnêtement il faudra y réfléchir et le définir à la brique 3, pour l'instant je n'ai pas assez de vision pour prendre ce choix.

**Remarques libres :**
```
(écris ici si tu as des précisions)
```

---

## 8. Interface utilisateur

### Q8.1 - Granularité du monitoring des proxies dans le Dashboard ?

- [ ] **Global seulement** : X/Y terminés, temps restant estimé
- [ ] **Par fichier** : Voir chaque proxy en cours avec sa progression
- [X] **Les deux** : Vue globale par défaut, détails sur demande : cette partie va âtre complexe, car oui il faut que l'utilisateur puisse voir fichier par fichiers, s'il y a eu un problème et pourquoi. Mais à la fin du projet il va peut être avoir engloutis plus de 1 million de fichiers ! Donc il faut penser un système très granulaire, mais très intéligent dans l'affichage, le tri, le groupage, la modification par lots, etc. Pour l'instant j'aime bien l'affichage des archives dans la brique 1 avec des selecteurs intéligents, qui peuvent grouper, trier, classer, et donneer des statistiques dynamiquement sur l'historique. C'est un exemple intéressant dont tu peux t'inspirer, mais pour 1 million de fichiers il faudra un système très bien pensé, et surtout avec un option de modification par lots et selection intéligente.

### Q8.2 - Prévisualisation des rushes dans le Dashboard ?

- [X] **Non** : Juste les métadonnées textuelles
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
DJI, GoPro et Sony sont les trois plus grosses marques qu'on doit supporter en priorité pour ce projet (donc en vrac quelques noms, Sony FX3, DJI Ronin 4D, GoPro 12, DJI Osmo Action 5, DJI Mavic 3 Pro, Sony A6900, etc.)
```

### Q9.2 - As-tu des contraintes particulières sur le NAS Synology (espace disque, autres services qui tournent) ?

```
Oui, car normalement les 4 briques ne devraient pas toutes tourner en même temps, mais dans un moment de rush il est possible, en tout cas à prévoir, que les 4 briques puissent fonctioner en parallèle, mais le backup est la priorité absolue, ensuite les proxies, ensuite les notes, ensuite la création des timlines est la moins importante. Par contre le NAS de production, ce sera une nouvelle machine neuve et vierge, un NAS Orico CF56 Pro avec un ZFS Pool (RAIDZ1) de 20 To de SSD, un  ZFS Pool (RAIDZ2) de 100 To de HDD, de 64 Go de RAM rapide.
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
