# Brique 4 - Questions d'Architecture (Editor Assistant)

**Date** : 6 décembre 2025
**Objectif** : Affiner les choix d'architecture avant implémentation

---

## Instructions

Pour chaque question, **remplace `[ ]` par `[x]`** pour indiquer ton choix, ou ajoute ta réponse dans la section "Réponse libre" si proposée.

---

## 1. Logiciels de montage cibles

### Q1.1 - Priorité des logiciels de montage ?

Classe par ordre de priorité (1 = le plus important) :

- [ ] **Adobe Premiere Pro** - Priorité : ___
- [ ] **DaVinci Resolve** - Priorité : ___
- [ ] **Final Cut Pro X** - Priorité : ___
- [ ] **Avid Media Composer** - Priorité : ___
- [ ] **Autre** (précise) : ___ - Priorité : ___

### Q1.2 - Versions minimales à supporter ?

- [ ] **Dernières versions uniquement** : Premiere 2024+, Resolve 19+, FCPX 11+
- [ ] **2-3 ans en arrière** : Premiere 2022+, Resolve 17+, FCPX 10.5+
- [ ] **Maximum de compatibilité** : Versions les plus anciennes possibles
- [ ] **Configurable** : L'utilisateur précise sa version

### Q1.3 - Format d'échange prioritaire ?

- [ ] **XML FCP7** : Compatible Premiere + FCPX (+ Resolve avec import)
- [ ] **AAF** : Standard broadcast, meilleur pour Avid
- [ ] **EDL** : Ultra-compatible mais limité
- [ ] **Format natif par logiciel** : .prproj, .drp, .fcpxml selon la cible
- [ ] **Plusieurs formats** : Générer XML + EDL + autres selon besoin

**Remarques libres :**
```
(écris ici si tu as des précisions)
```

---

## 2. Structure du projet généré

### Q2.1 - Organisation des bins/dossiers dans le projet ?

- [ ] **Par jour de tournage** : DAY_01, DAY_02...
- [ ] **Par cadreur/caméra** : CAM_A, CAM_B, DRONE...
- [ ] **Par type de média** : Video, Audio, Photos
- [ ] **Mixte** : Jours > Caméras > Types
- [ ] **Configurable** : Templates personnalisables

### Q2.2 - Nomenclature des clips dans la timeline ?

- [ ] **Nom original** : C0001.MP4
- [ ] **Renommé avec métadonnées** : DAY01_CAMA_001.MP4
- [ ] **Préfixe projet** : PROJET_DAY01_001.MP4
- [ ] **Configurable** : Pattern défini par l'utilisateur

### Q2.3 - Créer une timeline de référence automatiquement ?

- [ ] **Non** : Juste importer les médias organisés
- [ ] **Timeline simple** : Tous les clips bout à bout chronologiquement
- [ ] **Timeline multicam** : Clips synchronisés par timecode si possible
- [ ] **Les deux** : Timeline simple + multicam séparées

### Q2.4 - Que faire des fichiers non-vidéo (photos, audio seul) ?

- [ ] **Ignorer** : Ne pas les inclure dans le projet
- [ ] **Bin séparé** : Les importer dans un dossier "Autres médias"
- [ ] **Intégrés** : Les placer avec les vidéos du même jour/caméra

**Remarques libres :**
```
(écris ici si tu as des précisions)
```

---

## 3. Gestion des proxies

### Q3.1 - Méthode de liaison proxy → original ?

- [ ] **Chemin relatif** : Proxy et original côte à côte, même structure
- [ ] **Métadonnées intégrées** : Chemin original dans le proxy (XMP, etc.)
- [ ] **Fichier de mapping** : CSV/JSON listant les correspondances
- [ ] **Script d'attachement** : ExtendScript/Lua qui relie automatiquement
- [ ] **À déterminer** : Selon le rapport de recherche NLE

### Q3.2 - Si le monteur travaille sur un autre poste, comment gérer les chemins ?

- [ ] **Chemins absolus** : Le monteur doit avoir la même structure
- [ ] **Chemins relatifs** : Structure portable
- [ ] **Variables d'environnement** : $PROJECT_ROOT, $PROXY_ROOT
- [ ] **Relink automatique** : Script qui adapte les chemins au lancement
- [ ] **Documentation** : On documente la procédure de relink manuel

### Q3.3 - Préférence pour le workflow proxy du monteur ?

- [ ] **Toggle dans le logiciel** : Premiere/Resolve gère le switch proxy/full
- [ ] **Deux projets séparés** : Un projet proxy, un projet full res
- [ ] **Projet unique avec relink** : Proxy au début, relink vers full à la fin
- [ ] **À définir avec le monteur** : Selon ses habitudes

**Remarques libres :**
```
(écris ici si tu as des précisions)
```

---

## 4. Métadonnées et marqueurs

### Q4.1 - Intégrer les notes de la Brique 3 comment ?

- [ ] **Marqueurs sur les clips** : Notes visibles dans la timeline
- [ ] **Métadonnées clip** : Dans les propriétés du clip (non visible timeline)
- [ ] **Document annexe** : PDF/Excel séparé, pas intégré au projet
- [ ] **Les trois** : Maximum d'intégration

### Q4.2 - Couleur des marqueurs selon le type de note ?

- [ ] **Non** : Tous les marqueurs de la même couleur
- [ ] **Par catégorie** : Technique = rouge, Bonne prise = vert, etc.
- [ ] **Par rating** : Couleur selon la notation (1-5 étoiles)
- [ ] **Configurable** : L'utilisateur définit le mapping couleur

### Q4.3 - Quelles métadonnées importer dans le projet ?

- [ ] **Minimales** : Nom, durée, date
- [ ] **Complètes** : Cadreur, caméra, lieu, codec, résolution...
- [ ] **Sélectionnables** : L'utilisateur choisit les champs à inclure

### Q4.4 - Métadonnées dans quel champ du NLE ?

- [ ] **Description/Comments** : Champ texte libre
- [ ] **Scene/Shot/Take** : Champs structurés standard
- [ ] **Custom fields** : Métadonnées personnalisées si le NLE le permet
- [ ] **Tous disponibles** : Remplir un maximum de champs

**Remarques libres :**
```
(écris ici si tu as des précisions)
```

---

## 5. Multicam et synchronisation

### Q5.1 - Générer automatiquement des clips multicam ?

- [ ] **Non** : Le monteur crée ses multicams lui-même
- [ ] **Oui, par défaut** : Grouper automatiquement par timecode
- [ ] **Optionnel** : Proposer la création, le monteur valide
- [ ] **Semi-automatique** : Suggérer des groupes, monteur ajuste

### Q5.2 - Méthode de synchronisation multicam ?

- [ ] **Timecode** : Si les caméras sont synchronisées
- [ ] **Audio waveform** : Synchronisation par le son
- [ ] **Heure de fichier** : Date de création (moins précis)
- [ ] **Manuelle** : L'utilisateur indique les offsets
- [ ] **Automatique intelligent** : Essayer timecode, puis audio, puis heure

### Q5.3 - Tolérance de synchronisation multicam ?

- [ ] **Stricte** (< 1 frame) : Timecode parfait requis
- [ ] **Normale** (< 1 seconde) : Petite marge acceptable
- [ ] **Souple** (< 5 secondes) : Pour caméras non synchronisées
- [ ] **Configurable** : L'utilisateur définit la tolérance

### Q5.4 - Nomenclature des angles multicam ?

- [ ] **Par caméra** : CAM_A, CAM_B, DRONE
- [ ] **Par cadreur** : Nom du cadreur
- [ ] **Par type de plan** : WIDE, MEDIUM, CLOSE
- [ ] **Numérique** : Angle 1, Angle 2...
- [ ] **Configurable** : Pattern personnalisable

**Remarques libres :**
```
(écris ici si tu as des précisions)
```

---

## 6. LUTs et color management

### Q6.1 - Inclure des LUTs dans le projet généré ?

- [ ] **Non** : Le coloriste applique ses propres LUTs
- [ ] **LUTs de visualisation** : LUTs constructeur pour preview (S-Log → Rec709)
- [ ] **LUTs personnalisées** : LUTs maison du projet
- [ ] **Les deux** : Constructeur + personnalisées disponibles

### Q6.2 - Appliquer automatiquement les LUTs aux clips ?

- [ ] **Non** : LUTs disponibles mais non appliquées
- [ ] **Par profil caméra** : Auto-détection Sony S-Log3 → LUT Sony
- [ ] **Demander** : Proposer à l'import, l'utilisateur valide
- [ ] **Configurable** : Règles définies dans les settings

### Q6.3 - Où placer les LUTs ?

- [ ] **Dans le projet** : Copiées dans le dossier projet
- [ ] **Chemin centralisé** : Référence vers un dossier LUTs commun
- [ ] **Intégrées au clip** : Si le format le permet (metadata)

**Remarques libres :**
```
(écris ici si tu as des précisions)
```

---

## 7. Workflow d'utilisation

### Q7.1 - Quand générer le projet NLE ?

- [ ] **À la demande** : Bouton dans le Dashboard
- [ ] **Automatique** : Après chaque backup vérifié (Brique 1)
- [ ] **Après préparation** : Quand Brique 2 a fini (proxies générés)
- [ ] **Fin de journée** : Batch quotidien
- [ ] **Configurable** : L'utilisateur choisit le moment

### Q7.2 - Projet incrémental ou régénération complète ?

- [ ] **Régénération** : Nouveau projet complet à chaque fois
- [ ] **Incrémental** : Ajouter les nouveaux médias au projet existant
- [ ] **Les deux** : Choix à chaque génération

### Q7.3 - Où déposer le projet généré ?

- [ ] **Dossier EDIT du projet** : À côté des rushes/proxies
- [ ] **Dossier de téléchargement** : Le monteur récupère et place où il veut
- [ ] **Configurable** : Chemin défini dans les settings

### Q7.4 - Notification quand le projet est prêt ?

- [ ] **Aucune** : Le monteur vérifie lui-même
- [ ] **Dashboard** : Indicateur visuel
- [ ] **Email** : Si configuré (hors scope offline ?)
- [ ] **Les deux** : Dashboard + option email si connecté

**Remarques libres :**
```
(écris ici si tu as des précisions)
```

---

## 8. Automatisation dans le NLE

### Q8.1 - Scripts d'automatisation (ExtendScript, Lua, AppleScript) ?

- [ ] **Non** : Juste le fichier projet, pas de script
- [ ] **Scripts optionnels** : Fournis si le monteur veut les utiliser
- [ ] **Intégration poussée** : Panneau/extension dans le NLE
- [ ] **À définir** : Selon les besoins réels du monteur

### Q8.2 - Quelles automatisations seraient utiles ?

(Coche toutes celles qui t'intéressent)

- [ ] Relink automatique proxy → originaux
- [ ] Import des LUTs et application par caméra
- [ ] Création des bins selon la structure voulue
- [ ] Génération de séquences multicam
- [ ] Import des marqueurs/notes
- [ ] Renommage en masse des clips
- [ ] Export de rapport (clips utilisés, durée, etc.)
- [ ] Autre : ___

### Q8.3 - Niveau de complexité acceptable pour le monteur ?

- [ ] **Zero config** : Tout doit marcher sans réglage
- [ ] **Config initiale simple** : 5 min de setup, puis automatique
- [ ] **Power user** : Options avancées pour ceux qui veulent
- [ ] **Les deux** : Mode simple par défaut, mode avancé disponible

**Remarques libres :**
```
(écris ici si tu as des précisions)
```

---

## 9. Gestion des erreurs et cas limites

### Q9.1 - Si un média est manquant/corrompu au moment de la génération ?

- [ ] **Ignorer** : Ne pas l'inclure, log seulement
- [ ] **Placeholder** : Clip offline visible dans le projet
- [ ] **Bloquer** : Ne pas générer tant que tout n'est pas OK
- [ ] **Demander** : Notification pour décision

### Q9.2 - Si les proxies ne sont pas encore générés ?

- [ ] **Attendre** : Ne pas générer le projet
- [ ] **Projet sans proxy** : Utiliser les originaux
- [ ] **Projet partiel** : Ce qui est prêt, marqueur pour le reste
- [ ] **Configurable** : Selon l'urgence du monteur

### Q9.3 - Si le format de média n'est pas supporté par le NLE cible ?

- [ ] **Ignorer** : Le clip n'apparaît pas
- [ ] **Transcodage automatique** : Convertir vers format compatible
- [ ] **Warning** : Inclure avec avertissement
- [ ] **Demander** : Proposer des options à l'utilisateur

**Remarques libres :**
```
(écris ici si tu as des précisions)
```

---

## 10. Questions ouvertes

### Q10.1 - Quel logiciel de montage utilises-tu principalement ?

```
(Premiere, Resolve, FCPX, autre ? Version ?)
```

### Q10.2 - Comment organises-tu habituellement tes projets de montage ?

```
(structure de bins, nomenclature, workflows existants)
```

### Q10.3 - Quels sont les problèmes récurrents lors de l'import de rushes ?

```
(relink, métadonnées perdues, formats non supportés, etc.)
```

### Q10.4 - As-tu des scripts ou templates de projet que tu réutilises ?

```
(si oui, peux-tu les partager ou les décrire ?)
```

### Q10.5 - Quelles fonctionnalités seraient "game changer" pour toi ?

```
(la feature qui te ferait gagner le plus de temps)
```

### Q10.6 - Autres remarques ou contraintes ?

```
(tout ce qui te semble important pour la Brique 4)
```

---

## Récapitulatif

Une fois que tu as répondu, **sauvegarde le fichier** et dis-moi. Je lirai tes réponses et mettrai à jour l'architecture en conséquence.

---

*Document généré le 6 décembre 2025*
