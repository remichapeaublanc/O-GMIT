# Brique 3 - Questions d'Architecture (Operators Notes)

**Date** : 6 décembre 2025
**Objectif** : Affiner les choix d'architecture avant implémentation

---

## Instructions

Pour chaque question, **remplace `[ ]` par `[x]`** pour indiquer ton choix, ou ajoute ta réponse dans la section "Réponse libre" si proposée.

---

## 1. Interface et expérience utilisateur

### Q1.1 - Type d'interface pour la saisie des notes ?

- [ ] **PWA plein écran** : Application web installable, look natif
- [ ] **Widget flottant** : Petit formulaire accessible rapidement
- [ ] **Les deux** : PWA principale + widget quick-note

### Q1.2 - Mode de saisie principal attendu ?

- [ ] **Texte libre** : Champ texte simple, l'utilisateur écrit ce qu'il veut
- [ ] **Formulaire structuré** : Champs prédéfinis (action, personnage, émotion, etc.)
- [ ] **Hybride** : Quelques champs structurés + zone de texte libre
- [ ] **Vocal** : Dictée vocale avec transcription automatique

### Q1.3 - Taille typique d'une note ?

- [ ] **Courte** (< 50 caractères) : "Bonne prise", "À refaire"
- [ ] **Moyenne** (50-200 caractères) : Description d'une action
- [ ] **Longue** (> 200 caractères) : Notes détaillées avec contexte
- [ ] **Variable** : Toutes les tailles possibles

### Q1.4 - Fréquence de saisie sur le terrain ?

- [ ] **Rare** (< 10/jour) : Seulement les moments importants
- [ ] **Modérée** (10-50/jour) : Notes régulières
- [ ] **Intensive** (> 50/jour) : Logging quasi-continu
- [ ] **Variable** : Dépend du type de tournage

### Q1.5 - Besoin de catégorisation des notes ?

- [ ] **Aucune** : Juste du texte brut
- [ ] **Tags simples** : Quelques mots-clés (ex: "bonne prise", "problème son")
- [ ] **Catégories structurées** : Types prédéfinis (Action, Dialogue, Technique, etc.)
- [ ] **Les deux** : Catégories + tags libres

**Remarques libres :**
```
(écris ici si tu as des précisions)
```

---

## 2. Liaison avec les rushes

### Q2.1 - À quoi rattacher une note ?

- [ ] **Carte/Backup** : Une note = un groupe de fichiers (carte entière)
- [ ] **Dossier** : Un sous-dossier spécifique de la carte
- [ ] **Fichier individuel** : Un rush précis (complexe sur le terrain)
- [ ] **Plage temporelle** : Timecode de début + fin
- [ ] **Configurable** : L'utilisateur choisit le niveau de précision

### Q2.2 - Comment identifier le contexte au moment de la saisie ?

- [ ] **Manuel** : L'opérateur sélectionne la carte/fichier concerné
- [ ] **Semi-automatique** : Suggestion basée sur l'heure + cartes actives
- [ ] **Automatique** : Association par timecode si possible
- [ ] **Hybride** : Auto-suggestion avec correction manuelle

### Q2.3 - Gestion des notes sans contexte précis ?

- [ ] **Refuser** : Obligation de rattacher à quelque chose
- [ ] **Autoriser** : Notes "flottantes" sans liaison
- [ ] **Demander confirmation** : "Voulez-vous rattacher cette note ?"

**Remarques libres :**
```
(écris ici si tu as des précisions)
```

---

## 3. Synchronisation et offline

### Q3.1 - Durée maximale d'utilisation offline attendue ?

- [ ] **Quelques heures** : WiFi disponible régulièrement
- [ ] **1-2 jours** : Reconnexion quotidienne possible
- [ ] **1 semaine+** : Tournages en zone isolée
- [ ] **Illimité** : Doit fonctionner indéfiniment offline

### Q3.2 - En cas de conflit (même note modifiée sur 2 appareils) ?

- [ ] **Last-Write-Wins** : La dernière modification gagne
- [ ] **First-Write-Wins** : La première modification est conservée
- [ ] **Merge automatique** : Fusionner si possible
- [ ] **Demander à l'utilisateur** : Afficher les deux versions pour choix
- [ ] **Garder les deux** : Créer une copie de la note en conflit

### Q3.3 - Stratégie de synchronisation ?

- [ ] **Manuelle** : Bouton "Synchroniser" explicite
- [ ] **Automatique en arrière-plan** : Dès que le réseau est disponible
- [ ] **Périodique** : Toutes les X minutes si connecté
- [ ] **Les trois** : Auto + périodique + bouton manuel

### Q3.4 - Notification lors de la sync ?

- [ ] **Silencieuse** : Aucune indication (background)
- [ ] **Indicateur discret** : Petite icône de sync
- [ ] **Notification explicite** : "X notes synchronisées"
- [ ] **Configurable** : L'utilisateur choisit

**Remarques libres :**
```
(écris ici si tu as des précisions)
```

---

## 4. Multi-utilisateurs et collaboration

### Q4.1 - Combien d'opérateurs saisissent des notes simultanément ?

- [ ] **1 seul** : Un note-taker dédié
- [ ] **2-3** : Quelques personnes clés (réal, scripte, son)
- [ ] **5+** : Équipe complète peut prendre des notes
- [ ] **Variable** : Dépend du projet

### Q4.2 - Identification de l'auteur d'une note ?

- [ ] **Obligatoire** : Chaque note a un auteur identifié
- [ ] **Optionnelle** : Auteur si connu, sinon anonyme
- [ ] **Par appareil** : L'appareil est identifié, pas forcément la personne

### Q4.3 - Visibilité des notes entre utilisateurs ?

- [ ] **Toutes visibles** : Chacun voit toutes les notes du projet
- [ ] **Notes personnelles** : Par défaut privées, option de partage
- [ ] **Par rôle** : Certaines notes visibles selon le rôle (réal, monteur, etc.)

### Q4.4 - Modification des notes d'un autre utilisateur ?

- [ ] **Interdit** : Lecture seule des notes des autres
- [ ] **Autorisé** : Tout le monde peut modifier
- [ ] **Par permission** : Selon le rôle/niveau d'accès
- [ ] **Commentaires seulement** : On peut commenter, pas modifier

**Remarques libres :**
```
(écris ici si tu as des précisions)
```

---

## 5. Types de notes spéciales

### Q5.1 - Besoin de noter des timecodes manuellement ?

- [ ] **Non** : L'heure de saisie suffit
- [ ] **Oui, champ optionnel** : Si l'opérateur veut préciser
- [ ] **Oui, champ obligatoire** : Toujours demander le timecode
- [ ] **Automatique si possible** : Lecture depuis l'appareil/clap

### Q5.2 - Ratings/notations rapides des prises ?

- [ ] **Non** : Pas de système de rating
- [ ] **Étoiles** (1-5) : Classique et simple
- [ ] **OK/KO** : Binaire (bonne prise / à refaire)
- [ ] **Couleurs** : Code couleur (vert/orange/rouge)
- [ ] **Personnalisable** : L'utilisateur définit ses niveaux

### Q5.3 - Notes techniques (problèmes son, cadre, etc.) ?

- [ ] **Même type que les autres** : Pas de distinction
- [ ] **Catégorie dédiée** : Type "Technique" avec sous-catégories
- [ ] **Formulaire spécifique** : Champs adaptés (type de problème, gravité)

### Q5.4 - Marqueurs de continuité (raccord costume, décor) ?

- [ ] **Non nécessaire** : Pas dans le scope
- [ ] **Oui, notes simples** : Texte décrivant le raccord
- [ ] **Oui, avec photos** : Texte + pièces jointes images

**Remarques libres :**
```
(écris ici si tu as des précisions)
```

---

## 6. Pièces jointes et médias

### Q6.1 - Permettre d'ajouter des photos aux notes ?

- [ ] **Non** : Notes textuelles uniquement
- [ ] **Oui, optionnel** : Photo si l'utilisateur veut
- [ ] **Oui, recommandé** : Encourager les photos (raccords, etc.)

### Q6.2 - Permettre d'ajouter des enregistrements audio ?

- [ ] **Non** : Pas de vocal
- [ ] **Oui, mémo vocal** : Enregistrement court (< 1 min)
- [ ] **Oui, avec transcription** : Audio + texte généré

### Q6.3 - Limite de taille pour les pièces jointes ?

- [ ] **Petite** (< 1 Mo) : Photos compressées uniquement
- [ ] **Moyenne** (< 5 Mo) : Photos haute qualité
- [ ] **Grande** (< 20 Mo) : Photos + courts audios
- [ ] **Illimitée** : Pas de limite (attention au stockage)

**Remarques libres :**
```
(écris ici si tu as des précisions)
```

---

## 7. Export et intégration

### Q7.1 - Formats d'export des notes ?

- [ ] **PDF** : Rapport imprimable
- [ ] **CSV/Excel** : Tableur pour traitement
- [ ] **JSON** : Pour intégration technique
- [ ] **Tous les formats** : Maximum de flexibilité

### Q7.2 - Export vers logiciels de script/continuité ?

- [ ] **Non nécessaire** : Pas d'intégration prévue
- [ ] **Movie Magic Scheduling** : Format compatible
- [ ] **Celtx** : Export adapté
- [ ] **À définir plus tard** : Selon les besoins

### Q7.3 - Comment la Brique 4 (Editor Assistant) doit recevoir les notes ?

- [ ] **Requête API** : Brique 4 interroge Brique 3
- [ ] **Export fichier** : Brique 3 génère un fichier, Brique 4 le lit
- [ ] **Base partagée** : SQLite commun (lecture seule pour Brique 4)
- [ ] **À définir dans Brique 4** : Pas encore décidé

**Remarques libres :**
```
(écris ici si tu as des précisions)
```

---

## 8. Interface Dashboard (serveur)

### Q8.1 - Visualisation des notes dans le Dashboard O-GMIT ?

- [ ] **Non** : Notes visibles uniquement dans la PWA
- [ ] **Lecture seule** : Voir les notes, pas les modifier
- [ ] **Complète** : Créer/modifier/supprimer depuis le Dashboard

### Q8.2 - Filtrage et recherche des notes ?

- [ ] **Basique** : Recherche texte simple
- [ ] **Avancé** : Filtres par date, auteur, catégorie, rating
- [ ] **Très avancé** : Requêtes complexes, sauvegarde de filtres

### Q8.3 - Regroupement des notes dans l'affichage ?

- [ ] **Chronologique** : Par date/heure
- [ ] **Par carte/backup** : Groupées par source
- [ ] **Par auteur** : Qui a écrit quoi
- [ ] **Configurable** : L'utilisateur choisit le groupement

**Remarques libres :**
```
(écris ici si tu as des précisions)
```

---

## 9. Sécurité et confidentialité

### Q9.1 - Authentification sur la PWA ?

- [ ] **Aucune** : Accès libre (réseau local sécurisé)
- [ ] **PIN simple** : Code à 4-6 chiffres
- [ ] **Token comme les agents** : Même système que Brique 1
- [ ] **Login/mot de passe** : Compte utilisateur complet

### Q9.2 - Données sensibles dans les notes (noms, lieux) ?

- [ ] **Non applicable** : Pas de données sensibles prévues
- [ ] **Oui, attention requise** : Chiffrement ou précautions
- [ ] **À évaluer par projet** : Dépend du contenu

### Q9.3 - Rétention des notes après fin de projet ?

- [ ] **Conservation illimitée** : Archive permanente
- [ ] **Suppression manuelle** : Quand l'utilisateur décide
- [ ] **Archivage automatique** : Déplacées après X jours/mois
- [ ] **Politique par projet** : Définie à la création du projet

**Remarques libres :**
```
(écris ici si tu as des précisions)
```

---

## 10. Questions ouvertes

### Q10.1 - Y a-t-il des apps de notes de tournage existantes dont tu t'inspires ?

```
(noms d'apps, fonctionnalités appréciées)
```

### Q10.2 - Qui prend habituellement les notes sur tes tournages ?

```
(scripte, assistant réal, toi-même, plusieurs personnes ?)
```

### Q10.3 - Quels sont les types de notes les plus fréquents ?

```
(bonnes prises, problèmes techniques, indications de montage, autre ?)
```

### Q10.4 - Contraintes matérielles des appareils de saisie ?

```
(téléphones anciens, tablettes, conditions terrain difficiles ?)
```

### Q10.5 - Autres remarques ou idées ?

```
(tout ce qui te semble important pour la Brique 3)
```

---

## Récapitulatif

Une fois que tu as répondu, **sauvegarde le fichier** et dis-moi. Je lirai tes réponses et mettrai à jour l'architecture en conséquence.

---

*Document généré le 6 décembre 2025*
